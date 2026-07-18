"""ooei — a menu-driven TUI for managing an Ubuntu server.

Styled after a system installer: a black desktop with a centered white window in
a separated white frame. The UI lives here; hardware reads live in data.py, the
file browser in filebrowser.py, and persisted options in settings.py.

Layout: MainMenu lists the categories. System Info / Network open a CategoryScreen;
Storage opens a submenu (Disk Usage / File Browser); Preferences opens settings.
"""

from __future__ import annotations

import socket

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Center, Middle, Vertical
from textual.screen import Screen
from textual.widgets import Footer, Header, Label, ListItem, ListView, Static

from ooei import __version__ as VERSION
from ooei import data, settings
from ooei.filebrowser import FileBrowserScreen
from ooei.terminal import TerminalScreen

# The display name shown in the UI. Change this one line to rename the app.
APP_NAME = "ooei"

# This machine's hostname — shown in the header and on the main menu.
HOSTNAME = socket.gethostname()

# Top-level menu, in order.
MENU_ITEMS = [
    "Dashboard", "System Info", "Storage", "Network", "Terminal", "Power", "Preferences",
]

# Loading spinner frames — loops until data is ready.
SPINNER_FRAMES = ["[.  ]", "[ - ]", "[  .]", "[ - ]"]

# Preferences rows: (settings key, display label, list of options to cycle).
PREF_DEFS = [
    ("highlight", "Highlight color", list(settings.HIGHLIGHTS)),
    ("size", "Display size", list(settings.SIZES)),
    ("frame", "Frame style", settings.FRAMES),
    ("language", "Language", settings.LANGUAGES),
    ("clock", "Clock", settings.CLOCKS),
    ("hidden", "Hidden files", settings.HIDDEN),
    ("layout", "File layout", settings.LAYOUTS),
]


def _tr(app, text: str) -> str:
    """Translate `text` into the app's current language."""
    return settings.tr(text, app.user_settings["language"])

# Styles are inlined (not a separate .tcss file) so the whole app bundles into a
# single deployable file. $highlight / $boxpad / $rowpad / $menuwidth come from
# settings.py via OoeiApp.get_css_variables(), so they change live.
STYLES = """
Screen { background: #000000; color: #ffffff; align: center middle; }

Header { background: #000000; color: #ffffff; text-style: bold; }
Footer { background: #000000; color: #ffffff; }
HeaderClock { display: $clock; }

/* the shared window: a white box inside a separated white frame (reusable) */
.win-frame {
    width: auto; height: auto;
    padding: 1 2;
    background: #000000;
    border: $framestyle;
}
.win-box {
    width: $menuwidth; height: auto;
    padding: $boxpad;
    background: #ffffff; color: #000000;
    border: none;
}
#stack { width: auto; height: auto; }
#stack > .win-frame { margin-bottom: 1; }   /* gap between the two boxes */
#brand { text-align: center; text-style: bold; color: #000000; width: 100%; }
#subtitle { text-align: center; color: #333333; width: 100%; margin-bottom: 1; }
#stats-title { text-align: center; text-style: bold; color: #000000; width: 100%; margin-bottom: 1; }
#stats { width: 100%; color: #000000; }

#menu { height: auto; background: #ffffff; color: #000000; border: none; }
ListView > ListItem { padding: $rowpad; background: #ffffff; color: #000000; }
ListView > ListItem.-highlight {
    background: $highlight; color: #ffffff; text-style: bold;
}

/* category detail content */
#content { height: auto; width: 100%; }
#spinner { width: 100%; text-align: center; color: #000000; padding: 1 0; }
.row { padding: $rowpad; background: #ffffff; color: #000000; }

/* file browser (layout chosen in Preferences) */
#pathbar { background: $highlight; color: #ffffff; text-style: bold; width: 100%; padding: 0 1; }
#browser { height: 1fr; }
#listing { background: #ffffff; color: #000000; }
#browser.b-single #listing { width: 1fr; }
#browser.b-two #listing { width: 44; }
#browser.b-columns #listing { width: 34; }
#parent { width: 30; background: #000000; color: #9aa4ad; padding: 0 1; }
#parent-body { width: auto; }
#preview { width: 1fr; background: #000000; color: #ffffff; padding: 0 1; }
#preview-body { width: auto; }

/* full-screen file viewer + game board */
#viewer { height: 1fr; background: #000000; color: #ffffff; padding: 0 1; }
#viewer-body { width: auto; }
#board { color: #ffffff; }

/* terminal (command runner) */
#term-scroll { height: 1fr; background: #000000; color: #ffffff; padding: 0 1; }
#term-output { width: auto; }
#cmd { background: #000000; color: #ffffff; border: round #555555; margin: 0 1 1 1; }

#power-msg { width: 100%; color: #000000; }
"""


class Spinner(Static):
    """A tiny looping ASCII loading animation."""

    def on_mount(self) -> None:
        self._frame = 0
        self.update(f"{SPINNER_FRAMES[0]}  loading")
        self.set_interval(0.18, self._advance)

    def _advance(self) -> None:
        self._frame = (self._frame + 1) % len(SPINNER_FRAMES)
        self.update(f"{SPINNER_FRAMES[self._frame]}  loading")


def _window(*children):
    """Yield the shared centered white-window layout wrapping the given children."""
    with Middle():
        with Center():
            with Vertical(classes="win-frame"):
                with Vertical(classes="win-box"):
                    for child in children:
                        yield child


class CategoryScreen(Screen):
    """Drill-down screen. Loads its rows in a worker, showing the spinner."""

    BINDINGS = [Binding("escape,backspace,q", "app.pop_screen", "Back")]

    def __init__(self, title: str, fetch) -> None:
        super().__init__()
        self._title = title
        self._fetch = fetch

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        note = (
            "live data from this machine"
            if data.LIVE
            else "sample data — real hardware shows when run on the server"
        )
        yield from _window(
            Static(_tr(self.app, self._title), id="brand"),
            Static(note, id="subtitle"),
            Vertical(id="content"),
        )
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#content").mount(Spinner(id="spinner"))
        self._load()

    @work(thread=True, exclusive=True)
    def _load(self) -> None:
        import time

        start = time.monotonic()
        try:
            rows = self._fetch()
        except Exception:
            rows = [("error", "could not read this screen")]
        remaining = 0.5 - (time.monotonic() - start)
        if remaining > 0:
            time.sleep(remaining)
        self.app.call_from_thread(self._populate, rows)

    def _populate(self, rows: list[tuple[str, str]]) -> None:
        try:
            content = self.query_one("#content")
        except Exception:
            return  # screen was closed before loading finished
        content.remove_children()
        content.mount(
            *[Static(f"[b]{label:<12}[/b]  {value}", classes="row") for label, value in rows]
        )


class StorageMenu(Screen):
    """Submenu for Storage: disk usage bars or the file browser."""

    BINDINGS = [Binding("escape,backspace,q", "app.pop_screen", "Back")]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield from _window(
            Static(_tr(self.app, "Storage"), id="brand"),
            Static("", id="subtitle"),
            ListView(
                ListItem(Label(_tr(self.app, "Disk Usage")), id="s-usage"),
                ListItem(Label(_tr(self.app, "File Browser")), id="s-files"),
                id="menu",
            ),
        )
        yield Footer()

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if event.item.id == "s-usage":
            self.app.push_screen(CategoryScreen("Disk Usage", data.get_usage))
        elif event.item.id == "s-files":
            self.app.push_screen(FileBrowserScreen())


class PowerScreen(Screen):
    """Battery readout + reboot / shutdown (each behind a confirmation)."""

    BINDINGS = [Binding("escape,backspace,q", "app.pop_screen", "Back")]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        battery = data.get_battery()
        if battery is not None:
            pct, status = battery
            subtitle = f"Battery  {data.battery_bar(pct)}  {status}"
        else:
            subtitle = "No battery detected"
        yield from _window(
            Static(_tr(self.app, "Power"), id="brand"),
            Static(subtitle, id="subtitle"),
            ListView(
                ListItem(Label(_tr(self.app, "Reboot")), id="p-reboot"),
                ListItem(Label(_tr(self.app, "Shut down")), id="p-shutdown"),
                id="menu",
            ),
        )
        yield Footer()

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if event.item.id == "p-reboot":
            self.app.push_screen(ConfirmScreen("Reboot", "reboot"))
        elif event.item.id == "p-shutdown":
            self.app.push_screen(ConfirmScreen("Shut down", "poweroff"))


class ConfirmScreen(Screen):
    """Yes/No guard in front of a destructive power action (defaults to Cancel)."""

    BINDINGS = [Binding("escape,backspace,q", "app.pop_screen", "Cancel")]

    def __init__(self, label: str, command: str) -> None:
        super().__init__()
        self.label = label
        self.command = command

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield from _window(
            Static(f"{_tr(self.app, self.label)}?", id="brand"),
            Static("This affects the server immediately.", id="subtitle"),
            ListView(
                ListItem(Label(_tr(self.app, "Cancel")), id="c-no"),
                ListItem(Label(f"{_tr(self.app, 'Yes')}, {_tr(self.app, self.label).lower()}"), id="c-yes"),
                id="menu",
            ),
        )
        yield Footer()

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if event.item.id == "c-yes":
            self.app.switch_screen(PowerResultScreen(self.label, self.command))
        else:
            self.app.pop_screen()


class PowerResultScreen(Screen):
    """Runs the systemctl command and shows the result (or the error)."""

    BINDINGS = [Binding("escape,backspace,q", "app.pop_screen", "Back")]

    def __init__(self, label: str, command: str) -> None:
        super().__init__()
        self.label = label
        self.command = command

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield from _window(
            Static(self.label, id="brand"),
            Static("", id="subtitle"),
            Static("working…", id="power-msg"),
        )
        yield Footer()

    def on_mount(self) -> None:
        self._run_power()

    @work(thread=True)
    def _run_power(self) -> None:
        import subprocess

        try:
            result = subprocess.run(
                ["systemctl", self.command], capture_output=True, text=True, timeout=15
            )
            if result.returncode == 0:
                msg = f"{self.label} initiated — the connection will drop."
            else:
                err = (result.stderr or result.stdout).strip()
                msg = (f"Could not {self.label.lower()}:\n{err}\n\n"
                       "This usually needs privileges — launch ooei with sudo\n"
                       "(sudo python3 ~/ooei.pyz) to reboot/shut down.")
        except Exception as exc:
            msg = f"Error: {exc}"
        self.app.call_from_thread(self._show, msg)

    def _show(self, msg: str) -> None:
        try:
            self.query_one("#power-msg", Static).update(Text(msg))
        except Exception:
            pass


class SettingsScreen(Screen):
    """Preferences — cycle each option with Enter."""

    BINDINGS = [Binding("escape,backspace,q", "app.pop_screen", "Back")]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield from _window(
            Static(_tr(self.app, "Preferences"), id="brand"),
            Static("Enter to change · Esc to go back", id="subtitle"),
            ListView(
                *[
                    ListItem(Label(self._row_label(i)), id=f"pref-{i}")
                    for i in range(len(PREF_DEFS))
                ],
                id="menu",
            ),
        )
        yield Footer()

    def _row_label(self, i: int) -> str:
        _key, label, _options = PREF_DEFS[i]
        value = self.app.user_settings[PREF_DEFS[i][0]]
        return f"{label:<15} <  {value:<9}>"

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if not event.item.id or not event.item.id.startswith("pref-"):
            return
        i = int(event.item.id.split("-")[1])
        key, _label, options = PREF_DEFS[i]
        current = self.app.user_settings
        current[key] = settings.cycle(options, current[key])
        event.item.query_one(Label).update(self._row_label(i))
        self.app.apply_settings()  # save + restyle everything live


class MainMenu(Screen):
    """The top-level menu."""

    BINDINGS = [Binding("q", "app.quit", "Quit")]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        items = [
            ListItem(Label(_tr(self.app, title)), id=f"item-{i}")
            for i, title in enumerate(MENU_ITEMS)
        ]
        with Middle():
            with Center():
                with Vertical(id="stack"):
                    # box 1: system stats
                    with Vertical(classes="win-frame"):
                        with Vertical(classes="win-box"):
                            yield Static("System", id="stats-title")
                            yield Static("loading stats…", id="stats")
                    # box 2: the menu
                    with Vertical(classes="win-frame"):
                        with Vertical(classes="win-box"):
                            yield Static(HOSTNAME, id="brand")
                            yield Static(APP_NAME, id="subtitle")
                            yield ListView(*items, id="menu")
        yield Footer()

    def on_mount(self) -> None:
        self._load_stats()

    def on_screen_resume(self) -> None:
        # re-translate the menu (after a Language change) and refresh the stats
        for i, item in enumerate(self.query("#menu > ListItem")):
            item.query_one(Label).update(_tr(self.app, MENU_ITEMS[i]))
        self._load_stats()

    @work(thread=True, exclusive=True)
    def _load_stats(self) -> None:
        try:
            rows = data.get_dashboard()
        except Exception:
            rows = []
        lines = "\n".join(
            f"[b]{label:<8}[/b] {value}" for label, value in rows if label != "Host"
        )
        self.app.call_from_thread(self._set_stats, lines or "(stats unavailable)")

    def _set_stats(self, lines: str) -> None:
        try:
            self.query_one("#stats", Static).update(lines)
        except Exception:
            pass

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        title = MENU_ITEMS[int((event.item.id or "item-0").split("-")[1])]
        app = self.app
        if title == "Dashboard":
            app.push_screen(CategoryScreen("Dashboard", data.get_dashboard))
        elif title == "System Info":
            app.push_screen(CategoryScreen("System Info", data.get_system_overview))
        elif title == "Storage":
            app.push_screen(StorageMenu())
        elif title == "Network":
            app.push_screen(CategoryScreen("Network", data.get_network))
        elif title == "Terminal":
            app.push_screen(TerminalScreen())
        elif title == "Power":
            app.push_screen(PowerScreen())
        elif title == "Preferences":
            app.push_screen(SettingsScreen())


class OoeiApp(App):
    CSS = STYLES
    TITLE = f"{APP_NAME} {VERSION}"
    SUB_TITLE = HOSTNAME
    BINDINGS = [Binding("q", "quit", "Quit")]

    def __init__(self) -> None:
        # Load BEFORE super().__init__(): the base constructor parses the
        # stylesheet and calls get_css_variables(), which needs these.
        self.user_settings = settings.load()
        super().__init__()

    def get_css_variables(self) -> dict[str, str]:
        variables = super().get_css_variables()
        variables.update(settings.css_variables(self.user_settings))
        return variables

    def apply_settings(self) -> None:
        """Persist current settings and re-apply the stylesheet live."""
        settings.save(self.user_settings)
        self.refresh_css()

    def on_mount(self) -> None:
        self.push_screen(MainMenu())


def main() -> None:
    import sys

    if "--selftest" in sys.argv:
        _selftest()
        return
    OoeiApp().run()


def _selftest() -> None:
    """Open every screen headlessly (no terminal needed) and report."""
    import asyncio

    categories = [
        ("Dashboard", data.get_dashboard),
        ("System Info", data.get_system_overview),
        ("Network", data.get_network),
        ("Disk Usage", data.get_usage),
    ]

    async def run() -> None:
        app = OoeiApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            for title, fn in categories:
                app.push_screen(CategoryScreen(title, fn))
                await asyncio.sleep(0.7)
                app.pop_screen()
                await pilot.pause()
            app.push_screen(StorageMenu())
            await pilot.pause()
            app.pop_screen()
            await pilot.pause()
            # each file-browser layout composes and navigates
            for layout in settings.LAYOUTS:
                app.user_settings["layout"] = layout
                app.push_screen(FileBrowserScreen("~"))
                await asyncio.sleep(0.6)
                assert app.screen.query("#listing"), f"{layout}: no listing"
                await pilot.press("down")
                await pilot.pause()
                await pilot.press("right")   # into folder (or open file)
                await asyncio.sleep(0.4)
                await pilot.press("backspace")
                await asyncio.sleep(0.4)
                app.pop_screen()
                await pilot.pause()
            # the hidden game (from the default layout)
            app.user_settings["layout"] = "two-pane"
            app.push_screen(FileBrowserScreen("~"))
            await asyncio.sleep(0.6)
            for ch in "xyzzy":
                await pilot.press(ch)
            await pilot.pause()
            assert type(app.screen).__name__ == "SnakeGame", app.screen
            await asyncio.sleep(0.3)
            app.pop_screen()  # leave game
            await pilot.pause()
            app.pop_screen()  # leave browser
            await pilot.pause()
            term = TerminalScreen()
            app.push_screen(term)
            await pilot.pause()
            term.query_one("#cmd").value = "echo ooei_terminal_ok"
            await pilot.press("enter")
            await pilot.pause()
            await asyncio.sleep(0.4)
            assert any("ooei_terminal_ok" in (out or "") for _, out in term.history), "terminal did not run"
            app.pop_screen()
            await pilot.pause()
            # Power screens: render only — never actually reboot during a test
            app.push_screen(PowerScreen())
            await pilot.pause()
            app.push_screen(ConfirmScreen("Reboot", "reboot"))
            await pilot.pause()
            app.pop_screen()
            await pilot.pause()
            app.pop_screen()
            await pilot.pause()
            app.push_screen(SettingsScreen())
            await pilot.pause()
            # exercise the new settings live, without persisting to disk
            app.user_settings["frame"] = "none"
            app.user_settings["clock"] = "off"
            app.user_settings["language"] = "español"
            app.refresh_css()
            await pilot.pause()
            app.pop_screen()  # back to main menu -> on_screen_resume re-translates
            await pilot.pause()
            first = app.screen.query("#menu > ListItem")[0].query_one(Label)
            assert "Panel" in str(first.render()), f"menu did not translate: {first.render()!r}"

    asyncio.run(run())
    print("selftest OK — dashboard + browser + categories + terminal + power + preferences + settings")


if __name__ == "__main__":
    main()

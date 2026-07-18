"""ooei_tui — a menu-driven TUI for managing an Ubuntu server.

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

from ooei_tui import data, settings
from ooei_tui.filebrowser import FileBrowserScreen
from ooei_tui.terminal import TerminalScreen

# The display name shown in the UI. Change this one line to rename the app.
APP_NAME = "ooei tui"

# This machine's hostname — shown in the header and on the main menu.
HOSTNAME = socket.gethostname()

# Top-level menu, in order.
MENU_ITEMS = [
    "Dashboard", "System Info", "Storage", "Network", "Terminal", "Power", "Preferences",
]

# Loading spinner frames — loops until data is ready.
SPINNER_FRAMES = ["[.  ]", "[ - ]", "[  .]", "[ - ]"]

# Styles are inlined (not a separate .tcss file) so the whole app bundles into a
# single deployable file. $highlight / $boxpad / $rowpad / $menuwidth come from
# settings.py via OoeiTuiApp.get_css_variables(), so they change live.
STYLES = """
Screen { background: #000000; color: #ffffff; align: center middle; }

Header { background: #000000; color: #ffffff; text-style: bold; }
Footer { background: #000000; color: #ffffff; }

/* the shared window: a white box inside a separated white frame */
#menu-frame {
    width: auto; height: auto;
    padding: 1 2;
    background: #000000;
    border: round #ffffff;
}
#menu-box {
    width: $menuwidth; height: auto;
    padding: $boxpad;
    background: #ffffff; color: #000000;
    border: none;
}
#brand { text-align: center; text-style: bold; color: #000000; width: 100%; }
#subtitle { text-align: center; color: #333333; width: 100%; margin-bottom: 1; }

#menu { height: auto; background: #ffffff; color: #000000; border: none; }
ListView > ListItem { padding: $rowpad; background: #ffffff; color: #000000; }
ListView > ListItem.-highlight {
    background: $highlight; color: #ffffff; text-style: bold;
}

/* category detail content */
#content { height: auto; width: 100%; }
#spinner { width: 100%; text-align: center; color: #000000; padding: 1 0; }
.row { padding: $rowpad; background: #ffffff; color: #000000; }

/* file browser (full screen, two panes) */
#pathbar { background: $highlight; color: #ffffff; text-style: bold; width: 100%; padding: 0 1; }
#browser { height: 1fr; }
#listing { width: 42; background: #ffffff; color: #000000; }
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
            with Vertical(id="menu-frame"):
                with Vertical(id="menu-box"):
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
            Static(self._title, id="brand"),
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
            Static("Storage", id="brand"),
            Static("", id="subtitle"),
            ListView(
                ListItem(Label("Disk Usage"), id="s-usage"),
                ListItem(Label("File Browser"), id="s-files"),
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
            Static("Power", id="brand"),
            Static(subtitle, id="subtitle"),
            ListView(
                ListItem(Label("Reboot"), id="p-reboot"),
                ListItem(Label("Shut down"), id="p-shutdown"),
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
            Static(f"{self.label}?", id="brand"),
            Static("This affects the server immediately.", id="subtitle"),
            ListView(
                ListItem(Label("Cancel"), id="c-no"),
                ListItem(Label(f"Yes, {self.label.lower()}"), id="c-yes"),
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
                       "This usually needs privileges — launch ooei_tui with sudo\n"
                       "(sudo python3 ~/ooei_tui.pyz) to reboot/shut down.")
        except Exception as exc:
            msg = f"Error: {exc}"
        self.app.call_from_thread(self._show, msg)

    def _show(self, msg: str) -> None:
        try:
            self.query_one("#power-msg", Static).update(Text(msg))
        except Exception:
            pass


class SettingsScreen(Screen):
    """Preferences — highlight color and display size. Enter cycles a value."""

    BINDINGS = [Binding("escape,backspace,q", "app.pop_screen", "Back")]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield from _window(
            Static("Preferences", id="brand"),
            Static("Enter to change · Esc to go back", id="subtitle"),
            ListView(
                ListItem(Label(self._highlight_label()), id="set-highlight"),
                ListItem(Label(self._size_label()), id="set-size"),
                id="menu",
            ),
        )
        yield Footer()

    def _highlight_label(self) -> str:
        return f"Highlight color    <   {self.app.user_settings['highlight']:<7}>"

    def _size_label(self) -> str:
        return f"Display size       <   {self.app.user_settings['size']:<7}>"

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        current = self.app.user_settings
        if event.item.id == "set-highlight":
            current["highlight"] = settings.cycle(
                list(settings.HIGHLIGHTS), current["highlight"]
            )
            event.item.query_one(Label).update(self._highlight_label())
        elif event.item.id == "set-size":
            current["size"] = settings.cycle(list(settings.SIZES), current["size"])
            event.item.query_one(Label).update(self._size_label())
        else:
            return
        self.app.apply_settings()  # save + restyle everything live


class MainMenu(Screen):
    """The top-level menu."""

    BINDINGS = [Binding("q", "app.quit", "Quit")]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        items = [ListItem(Label(title), id=f"item-{i}") for i, title in enumerate(MENU_ITEMS)]
        yield from _window(
            Static(APP_NAME, id="brand"),
            Static(HOSTNAME, id="subtitle"),
            ListView(*items, id="menu"),
        )
        yield Footer()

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


class OoeiTuiApp(App):
    CSS = STYLES
    TITLE = APP_NAME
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
    OoeiTuiApp().run()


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
        app = OoeiTuiApp()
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
            app.push_screen(FileBrowserScreen("~"))
            await asyncio.sleep(0.8)
            # type the secret to launch the hidden game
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
            term.query_one("#cmd").value = "echo ooei_tui_terminal_ok"
            await pilot.press("enter")
            await pilot.pause()
            await asyncio.sleep(0.4)
            assert any("ooei_tui_terminal_ok" in (out or "") for _, out in term.history), "terminal did not run"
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
            app.user_settings["highlight"] = settings.cycle(
                list(settings.HIGHLIGHTS), app.user_settings["highlight"]
            )
            app.refresh_css()
            await pilot.pause()

    asyncio.run(run())
    print("selftest OK — dashboard + browser + categories + terminal + power + preferences")


if __name__ == "__main__":
    main()

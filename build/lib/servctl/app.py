"""servctl — a menu-driven TUI for managing an Ubuntu server.

Styled after a system installer: a black desktop with a centered white window in
a separated white frame. Every screen uses that same window. The UI lives here;
hardware reads live in data.py and persisted options live in settings.py.

Layout: MainMenu lists the categories (+ Preferences). Selecting a category
pushes a CategoryScreen (which loads its data in a background worker, showing a
spinner); Preferences pushes SettingsScreen. Esc / q goes back.
"""

from __future__ import annotations

from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Center, Middle, Vertical
from textual.screen import Screen
from textual.widgets import Footer, Header, Label, ListItem, ListView, Static

from servctl import data, settings

# The display name shown in the UI. Change this one line to rename the app.
APP_NAME = "servctl"

# Each entry: (title, data function to call).
MENU = [
    ("System Info", data.get_system_overview),
    ("Storage", data.get_storage),
    ("Network", data.get_network),
]

# Loading spinner frames — loops until data is ready.
SPINNER_FRAMES = ["[.  ]", "[ - ]", "[  .]", "[ - ]"]

# Styles are inlined (not a separate .tcss file) so the whole app bundles into a
# single deployable file. $highlight / $boxpad / $rowpad / $menuwidth come from
# settings.py via ServctlApp.get_css_variables(), so they change live.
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
        rows = self._fetch()
        # keep the spinner up for a beat so the animation reads, never longer
        # than needed once data is ready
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
        items = [
            ListItem(Label(title), id=f"item-{i}") for i, (title, _fn) in enumerate(MENU)
        ]
        items.append(ListItem(Label("Preferences"), id="item-settings"))
        yield from _window(
            Static(APP_NAME, id="brand"),
            Static("Ubuntu Server Control", id="subtitle"),
            ListView(*items, id="menu"),
        )
        yield Footer()

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        item_id = event.item.id or ""
        if item_id == "item-settings":
            self.app.push_screen(SettingsScreen())
            return
        title, fn = MENU[int(item_id.split("-")[1])]
        self.app.push_screen(CategoryScreen(title, fn))


class ServctlApp(App):
    CSS = STYLES
    TITLE = APP_NAME
    SUB_TITLE = "Ubuntu Server Control"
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
    ServctlApp().run()


def _selftest() -> None:
    """Open every screen headlessly (no terminal needed) and report."""
    import asyncio

    async def run() -> None:
        app = ServctlApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            for title, fn in MENU:
                app.push_screen(CategoryScreen(title, fn))
                await asyncio.sleep(0.7)   # let the loader/spinner finish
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
    print(f"selftest OK — LIVE={data.LIVE}, {len(MENU)} categories + preferences")


if __name__ == "__main__":
    main()

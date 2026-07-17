"""servctl — a menu-driven TUI for managing an Ubuntu server.

Styled after a system installer (black desktop, white windows, colored highlight).
The UI lives here; the "read the real hardware" logic lives in data.py and the
persisted user options live in settings.py, so we can build the look on a Mac
and run the real thing on the server.

Layout: MainMenu lists the categories (+ Settings). Selecting a category pushes
a CategoryScreen; selecting Settings pushes SettingsScreen. Esc / q goes back.
"""

from __future__ import annotations

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Center, Middle, Vertical
from textual.screen import Screen
from textual.widgets import Footer, Header, Label, ListItem, ListView, Static

from servctl import data, settings

# The display name shown in the UI. Change this one line to rename the app.
APP_NAME = "servctl"

# Each entry: (title, one-line description, data function to call).
MENU = [
    ("System Overview", "Hostname, OS, CPU, memory, uptime", data.get_system_overview),
    ("Storage & Drives", "Disks, partitions, USB drives, free space", data.get_storage),
    ("Network", "Interfaces, IP addresses, the wireless card", data.get_network),
    ("USB & Peripherals", "Everything plugged in + PCI devices", data.get_usb),
]

# Styles are inlined (not a separate .tcss file) so the whole app bundles into a
# single deployable file. $highlight / $boxpad / $rowpad / $menuwidth come from
# settings.py via ServctlApp.get_css_variables(), so they change live.
STYLES = """
Screen { background: #000000; color: #ffffff; }

Header { background: #000000; color: #ffffff; text-style: bold; }
Footer { background: #000000; color: #ffffff; }

/* main menu: white window inside a separated white frame */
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

/* category detail: white window */
#detail { padding: $boxpad; background: #ffffff; color: #000000; }
#detail-title {
    background: $highlight; color: #ffffff; text-style: bold;
    padding: 0 1; width: 100%;
}
#detail-note { color: #555555; margin-bottom: 1; }
.row { padding: $rowpad; background: #ffffff; color: #000000; }
"""


class CategoryScreen(Screen):
    """Drill-down screen showing one category's rows."""

    BINDINGS = [Binding("escape,backspace,q", "app.pop_screen", "Back")]

    def __init__(self, title: str, rows: list[tuple[str, str]]) -> None:
        super().__init__()
        self._title = title
        self._rows = rows

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        note = (
            "live data from this machine"
            if data.LIVE
            else "sample data — real hardware shows when run on the server"
        )
        with Vertical(id="detail"):
            yield Static(f" {self._title} ", id="detail-title")
            yield Static(note, id="detail-note")
            for label, value in self._rows:
                yield Static(f"[b]{label:<12}[/b]  {value}", classes="row")
        yield Footer()


class SettingsScreen(Screen):
    """Change the highlight color and display size. Enter cycles a value."""

    BINDINGS = [Binding("escape,backspace,q", "app.pop_screen", "Back")]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Middle():
            with Center():
                with Vertical(id="menu-frame"):
                    with Vertical(id="menu-box"):
                        yield Static("Settings", id="brand")
                        yield Static("Enter to change · Esc to go back", id="subtitle")
                        yield ListView(
                            ListItem(Label(self._highlight_label()), id="set-highlight"),
                            ListItem(Label(self._size_label()), id="set-size"),
                            id="menu",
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
    """The top-level menu, centered like an installer's welcome screen."""

    BINDINGS = [Binding("q", "app.quit", "Quit")]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        items = [
            ListItem(Label(f"{title}   —   {desc}"), id=f"item-{i}")
            for i, (title, desc, _fn) in enumerate(MENU)
        ]
        items.append(
            ListItem(Label("Settings   —   Highlight color and display size"), id="item-settings")
        )
        with Middle():
            with Center():
                with Vertical(id="menu-frame"):
                    with Vertical(id="menu-box"):
                        yield Static(APP_NAME, id="brand")
                        yield Static("Ubuntu Server Control", id="subtitle")
                        yield ListView(*items, id="menu")
        yield Footer()

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        item_id = event.item.id or ""
        if item_id == "item-settings":
            self.app.push_screen(SettingsScreen())
            return
        index = int(item_id.split("-")[1])
        title, _desc, fn = MENU[index]
        self.app.push_screen(CategoryScreen(title, fn()))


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
    """Open every screen headlessly (no terminal needed) and report.

    On the server this also exercises the real hardware reads and a live
    settings change, so a clean pass means nothing choked on real data.
    """
    import asyncio

    async def run() -> None:
        app = ServctlApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            for title, _desc, fn in MENU:
                app.push_screen(CategoryScreen(title, fn()))
                await pilot.pause()
                app.pop_screen()
                await pilot.pause()
            app.push_screen(SettingsScreen())
            await pilot.pause()
            app.user_settings["highlight"] = settings.cycle(
                list(settings.HIGHLIGHTS), app.user_settings["highlight"]
            )
            app.user_settings["size"] = settings.cycle(
                list(settings.SIZES), app.user_settings["size"]
            )
            app.refresh_css()  # apply without writing to disk during a test
            await pilot.pause()

    asyncio.run(run())
    print(f"selftest OK — LIVE={data.LIVE}, {len(MENU)} categories + settings screen")


if __name__ == "__main__":
    main()

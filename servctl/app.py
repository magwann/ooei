"""servctl — a menu-driven TUI for managing an Ubuntu server.

Styled after a system installer (black desktop, white windows, blue highlight).
The UI lives here; all the "read the real hardware" logic lives in data.py, so
we can build the look on a Mac and run the real thing on the server.

Layout: a MainMenu screen lists the categories. Selecting one pushes a
CategoryScreen showing that category's rows. Esc / q goes back.
"""

from __future__ import annotations

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Center, Middle, Vertical
from textual.screen import Screen
from textual.widgets import Footer, Header, Label, ListItem, ListView, Static

from servctl import data

# The display name shown in the UI. Change this one line to rename the app.
APP_NAME = "servctl"

# Each entry: (title, one-line description, data function to call).
MENU = [
    ("System Overview", "Hostname, OS, CPU, memory, uptime", data.get_system_overview),
    ("Storage & Drives", "Disks, partitions, USB drives, free space", data.get_storage),
    ("Network", "Interfaces, IP addresses, the wireless card", data.get_network),
    ("USB & Peripherals", "Everything plugged in + PCI devices", data.get_usb),
]

# Styles are inlined (not a separate .tcss file) so the whole app can be bundled
# into a single file for deployment. Desktop black, windows white, highlight blue.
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
    width: 66; height: auto;
    padding: 1 2;
    background: #ffffff; color: #000000;
    border: none;
}
#brand { text-align: center; text-style: bold; color: #000000; width: 100%; }
#subtitle { text-align: center; color: #333333; width: 100%; margin-bottom: 1; }
#menu { height: auto; background: #ffffff; color: #000000; border: none; }

ListView > ListItem { padding: 0 1; background: #ffffff; color: #000000; }
ListView > ListItem.-highlight {
    background: #2f81f7; color: #ffffff; text-style: bold;
}

/* category detail: white window */
#detail { padding: 1 2; background: #ffffff; color: #000000; }
#detail-title {
    background: #000000; color: #ffffff; text-style: bold;
    padding: 0 1; width: 100%;
}
#detail-note { color: #555555; margin-bottom: 1; }
.row { padding: 0 1; background: #ffffff; color: #000000; }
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


class MainMenu(Screen):
    """The top-level menu, centered like an installer's welcome screen."""

    BINDINGS = [Binding("q", "app.quit", "Quit")]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Middle():
            with Center():
                with Vertical(id="menu-frame"):
                    with Vertical(id="menu-box"):
                        yield Static(APP_NAME, id="brand")
                        yield Static("Ubuntu Server Control", id="subtitle")
                        yield ListView(
                            *[
                                ListItem(Label(f"{title}   —   {desc}"), id=f"item-{i}")
                                for i, (title, desc, _fn) in enumerate(MENU)
                            ],
                            id="menu",
                        )
        yield Footer()

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        index = int(event.item.id.split("-")[1])
        title, _desc, fn = MENU[index]
        self.app.push_screen(CategoryScreen(title, fn()))


class ServctlApp(App):
    CSS = STYLES
    TITLE = APP_NAME
    SUB_TITLE = "Ubuntu Server Control"
    BINDINGS = [Binding("q", "quit", "Quit")]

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

    Handy for verifying a deploy: on the server this also exercises the real
    hardware reads, so a clean pass means the parsing didn't choke on real data.
    """
    import asyncio

    async def run() -> None:
        app = ServctlApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            for _ in range(len(MENU)):
                await pilot.press("down", "enter")
                await pilot.pause()
                assert app.screen.__class__.__name__ == "CategoryScreen"
                await pilot.press("escape")
                await pilot.pause()

    asyncio.run(run())
    print(f"selftest OK — LIVE={data.LIVE}, all {len(MENU)} screens open")


if __name__ == "__main__":
    main()

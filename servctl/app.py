"""servctl — a menu-driven TUI for managing an Ubuntu server.

Styled after a system installer (blue palette). The UI lives here; all the
"read the real hardware" logic lives in data.py, so we can build the look on a
Mac and run the real thing on the server.

Layout: a MainMenu screen lists the categories. Selecting one pushes a
CategoryScreen that shows that category's rows. Esc / q goes back.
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


class CategoryScreen(Screen):
    """Drill-down screen showing one category's rows."""

    BINDINGS = [Binding("escape,backspace,q", "app.pop_screen", "Back")]

    def __init__(self, title: str, rows: list[tuple[str, str]]) -> None:
        super().__init__()
        self._title = title
        self._rows = rows

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical(id="detail"):
            yield Static(f" {self._title} ", id="detail-title")
            yield Static(
                "sample data — real hardware shows when run on the server",
                id="detail-note",
            )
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
    CSS_PATH = "styles.tcss"
    TITLE = APP_NAME
    SUB_TITLE = "Ubuntu Server Control"
    BINDINGS = [Binding("q", "quit", "Quit")]

    def on_mount(self) -> None:
        self.push_screen(MainMenu())


def main() -> None:
    ServctlApp().run()


if __name__ == "__main__":
    main()

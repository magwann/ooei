"""A little command-runner terminal for ooei_tui.

Type a command, press Enter, see its output. It runs one-off (non-interactive)
commands via the shell in a background thread, tracks the working directory so
`cd` works, and keeps a scrollback. Interactive programs (top, vim, ...) won't
work here — those need a real terminal.

Output is rendered as literal ANSI text, never parsed as markup, so nothing a
command prints can crash the UI.
"""

from __future__ import annotations

import os
import subprocess

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Header, Input, Static

_TIMEOUT = 20        # seconds before a command is killed
_MAX_HISTORY = 50    # scrollback entries kept


class TerminalScreen(Screen):
    """Run shell commands and view their output."""

    BINDINGS = [Binding("escape", "app.pop_screen", "Back")]

    def __init__(self) -> None:
        super().__init__()
        self.cwd = os.path.expanduser("~")
        self.history: list[list] = [[
            "ooei_tui terminal",
            "Runs one-off commands (no interactive apps like top/vim).\n"
            "Type 'clear' to clear, 'exit' or Esc to leave.\n",
        ]]

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Static("", id="pathbar")
        with VerticalScroll(id="term-scroll"):
            yield Static("", id="term-output")
        yield Input(placeholder="type a command…", id="cmd")
        yield Footer()

    def on_mount(self) -> None:
        self._update_pathbar()
        self._render_log()
        self.query_one("#cmd", Input).focus()

    def _update_pathbar(self) -> None:
        self.query_one("#pathbar", Static).update(f" {self.cwd}  $")

    def _prompt(self, cmd: str) -> str:
        return f"{self.cwd} $ {cmd}"

    def _render_log(self) -> None:
        log = Text()
        for prompt, output in self.history:
            log.append(prompt + "\n", style="bold #4aa3ff")
            log.append_text(Text.from_ansi(output))
            if not output.endswith("\n"):
                log.append("\n")
        self.query_one("#term-output", Static).update(log)
        try:
            self.query_one("#term-scroll").scroll_end(animate=False)
        except Exception:
            pass

    def on_input_submitted(self, event: Input.Submitted) -> None:
        cmd = event.value.strip()
        event.input.value = ""
        if not cmd:
            return
        if cmd == "clear":
            self.history = []
            self._render_log()
            return
        if cmd in ("exit", "quit"):
            self.app.pop_screen()
            return
        if cmd.split()[0] == "cd":
            self._chdir(cmd)
            return
        entry = [self._prompt(cmd), "(running…)\n"]
        self.history.append(entry)
        self.history = self.history[-_MAX_HISTORY:]
        self._render_log()
        self._run_command(cmd, entry)

    def _chdir(self, cmd: str) -> None:
        parts = cmd.split(maxsplit=1)
        target = os.path.expanduser(parts[1].strip()) if len(parts) > 1 else os.path.expanduser("~")
        if not os.path.isabs(target):
            target = os.path.join(self.cwd, target)
        target = os.path.normpath(target)
        output = ""
        if os.path.isdir(target):
            self.cwd = target
            self._update_pathbar()
        else:
            output = f"cd: no such directory: {target}\n"
        self.history.append([self._prompt(cmd), output])
        self.history = self.history[-_MAX_HISTORY:]
        self._render_log()

    @work(thread=True)
    def _run_command(self, cmd: str, entry: list) -> None:
        try:
            result = subprocess.run(
                cmd, shell=True, cwd=self.cwd,
                capture_output=True, text=True, timeout=_TIMEOUT,
            )
            output = result.stdout + result.stderr
            if not output.strip():
                output = "(no output)\n"
        except subprocess.TimeoutExpired:
            output = f"(timed out after {_TIMEOUT}s)\n"
        except Exception as exc:
            output = f"(error: {exc})\n"
        self.app.call_from_thread(self._finish, entry, output)

    def _finish(self, entry: list, output: str) -> None:
        entry[1] = output
        self._render_log()

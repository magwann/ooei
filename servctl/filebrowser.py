"""File browser screen for servctl.

Two panes: a directory listing with icons on the left, a preview on the right.
Folders show their contents, text files show their text, images render as colored
block art via `chafa` (if installed), and everything else shows metadata.

Read-only by design — no deleting, moving, or renaming — so browsing is safe.
"""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
from datetime import datetime

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Header, Label, ListItem, ListView, Static

# How many entries to show in one folder before truncating (keeps huge dirs snappy).
_MAX_ENTRIES = 300

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff", ".ico"}

_KIND_ICON = {
    "dir": "📁", "image": "🖼", "python": "🐍", "archive": "📦",
    "audio": "🎵", "video": "🎬", "config": "⚙", "text": "📄",
}
_EXT_KIND = {
    ".py": "python",
    ".zip": "archive", ".tar": "archive", ".gz": "archive", ".xz": "archive",
    ".bz2": "archive", ".7z": "archive", ".zst": "archive",
    ".mp3": "audio", ".wav": "audio", ".flac": "audio", ".ogg": "audio", ".m4a": "audio",
    ".mp4": "video", ".mkv": "video", ".mov": "video", ".avi": "video", ".webm": "video",
    ".conf": "config", ".cfg": "config", ".ini": "config", ".yaml": "config",
    ".yml": "config", ".toml": "config", ".json": "config", ".env": "config",
}
for _e in IMAGE_EXTS:
    _EXT_KIND[_e] = "image"


def _icon(path: pathlib.Path, is_dir: bool) -> str:
    if is_dir:
        return _KIND_ICON["dir"]
    return _KIND_ICON.get(_EXT_KIND.get(path.suffix.lower(), "text"), "📄")


def _safe_is_dir(path: pathlib.Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def _is_text(path: pathlib.Path) -> bool:
    try:
        with path.open("rb") as handle:
            return b"\x00" not in handle.read(4096)
    except OSError:
        return False


def _human(num_bytes: float) -> str:
    num = float(num_bytes)
    for unit in ("B", "K", "M", "G", "T"):
        if num < 1024 or unit == "T":
            return f"{num:.0f}{unit}" if unit in ("B", "K") else f"{num:.1f}{unit}"
        num /= 1024
    return f"{num:.1f}T"


def _run_chafa(path: pathlib.Path, width: int, height: int) -> str | None:
    try:
        result = subprocess.run(
            ["chafa", "-f", "symbols", "-s", f"{width}x{height}", "--animate", "off", str(path)],
            capture_output=True, text=True, timeout=8,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


class FileBrowserScreen(Screen):
    """Navigate the disk and preview files."""

    BINDINGS = [
        Binding("escape,q", "app.pop_screen", "Back"),
        Binding("backspace,left", "up", "Up a folder"),
    ]

    def __init__(self, start: str = "~") -> None:
        super().__init__()
        self.path = pathlib.Path(os.path.expanduser(start)).resolve()
        self.entries: list[pathlib.Path | None] = []

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Static("", id="pathbar")
        with Horizontal(id="browser"):
            yield ListView(id="listing")
            with VerticalScroll(id="preview"):
                yield Static("", id="preview-body")
        yield Footer()

    def on_mount(self) -> None:
        self._reload()

    # --- navigation ------------------------------------------------------- #

    def action_up(self) -> None:
        parent = self.path.parent
        if parent != self.path:
            self.path = parent
            self._reload()

    def _reload(self) -> None:
        self.query_one("#pathbar", Static).update(f" 📂  {self.path}")
        listing = self.query_one("#listing", ListView)
        listing.clear()
        self.entries = [None]  # index 0 is always the parent ".."
        listing.append(ListItem(Label("📁  .."), id="e0"))
        try:
            children = sorted(
                self.path.iterdir(),
                key=lambda p: (not _safe_is_dir(p), p.name.lower()),
            )
        except (PermissionError, OSError):
            children = []
            self.query_one("#preview-body", Static).update("(cannot read this folder)")
        for i, child in enumerate(children[:_MAX_ENTRIES], start=1):
            listing.append(
                ListItem(Label(f"{_icon(child, _safe_is_dir(child))}  {child.name}"), id=f"e{i}")
            )
            self.entries.append(child)
        if len(children) > _MAX_ENTRIES:
            listing.append(ListItem(Label(f"… {len(children) - _MAX_ENTRIES} more"), id="emore"))
        self.call_after_refresh(self._after_reload)

    def _after_reload(self) -> None:
        listing = self.query_one("#listing", ListView)
        listing.focus()
        listing.index = 0
        self._preview_for(0)

    # --- events ----------------------------------------------------------- #

    def on_list_view_highlighted(self, event: ListView.Highlighted) -> None:
        if event.item is not None and event.item.id and event.item.id.startswith("e") and event.item.id != "emore":
            self._preview_for(int(event.item.id[1:]))

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        if not event.item.id or not event.item.id.startswith("e") or event.item.id == "emore":
            return
        target = self.entries[int(event.item.id[1:])]
        if target is None:
            self.action_up()
        elif _safe_is_dir(target):
            self.path = target
            self._reload()

    # --- preview ---------------------------------------------------------- #

    def _preview_for(self, index: int) -> None:
        target = self.entries[index] if 0 <= index < len(self.entries) else None
        self.query_one("#preview-body", Static).update("rendering…")
        size = self.query_one("#preview").size
        self._render_preview(target, max(10, size.width - 2), max(5, size.height - 3))

    @work(thread=True, exclusive=True)
    def _render_preview(self, target, width: int, height: int) -> None:
        body = self._build_preview(target, width, height)
        self.app.call_from_thread(self._set_preview, body)

    def _set_preview(self, body) -> None:
        try:
            self.query_one("#preview-body", Static).update(body)
        except Exception:
            pass  # screen closed mid-render

    def _build_preview(self, target, width: int, height: int):
        if target is None:
            return "Parent directory  (..)"
        try:
            if _safe_is_dir(target):
                return self._dir_preview(target)
            if target.suffix.lower() in IMAGE_EXTS:
                return self._image_preview(target, width, height)
            if _is_text(target):
                return self._text_preview(target)
            return self._meta(target) + "\n\n(binary file — no text preview)"
        except PermissionError:
            return "(permission denied)"
        except Exception as exc:  # never let a preview crash the browser
            return f"(couldn't preview: {exc})"

    def _dir_preview(self, path: pathlib.Path) -> str:
        try:
            names = sorted(os.listdir(path))
        except OSError:
            return "(cannot read folder)"
        lines = [("📁 " if _safe_is_dir(path / n) else "📄 ") + n for n in names[:80]]
        return f"{path.name}/   —   {len(names)} items\n\n" + "\n".join(lines)

    def _text_preview(self, path: pathlib.Path) -> str:
        text = path.read_bytes()[:65536].decode("utf-8", errors="replace")
        body = "\n".join(text.splitlines()[:300])
        return f"{self._meta(path)}\n{'─' * 20}\n{body}"

    def _image_preview(self, path: pathlib.Path, width: int, height: int):
        if not shutil.which("chafa"):
            return Text(
                f"{self._meta(path)}\n\nImage preview needs 'chafa'.\n"
                "On the server:  sudo apt install chafa"
            )
        art = _run_chafa(path, width, height)
        if art is None:
            return Text(f"{self._meta(path)}\n\n(chafa couldn't render this image)")
        rendered = Text.from_ansi(art)
        rendered.append(f"\n{self._meta(path)}")
        return rendered

    def _meta(self, path: pathlib.Path) -> str:
        try:
            stat = path.stat()
            size, when = _human(stat.st_size), datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
        except OSError:
            size, when = "?", "?"
        kind = path.suffix.lower().lstrip(".") or "file"
        return f"{path.name}\n{kind} · {size} · {when}"

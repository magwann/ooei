"""File browser screen for ooei.

Two panes: a directory listing (with type badges) on the left, a live preview on
the right. Folders show their contents, text files show their text, images render
as colored block art via `chafa`. Pressing Enter opens a file full-screen.

Read-only by design — no deleting, moving, or renaming — so browsing is safe.
Everything untrusted (file names, paths, file contents) is rendered as literal
text, never parsed as markup, so odd names/contents can't crash the UI.

(There's also a small secret in here. Type the old magic word and see.)
"""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
from datetime import datetime

from rich.markup import escape
from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Header, Label, ListItem, ListView, Static

from ooei.game import SnakeGame

_MAX_ENTRIES = 300
_MAGIC = "xyzzy"
_PSEUDO_ROOTS = ("/proc", "/sys", "/dev")  # reading files here can block/misbehave

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff", ".ico"}

# Type badges — plain letters so they render on ANY terminal (unlike emoji).
_TAG = {
    "dir": "DIR", "image": "IMG", "python": "PY", "code": "COD", "archive": "ZIP",
    "audio": "AUD", "video": "VID", "config": "CFG", "text": "TXT",
}
_EXT_KIND = {
    ".py": "python",
    ".sh": "code", ".js": "code", ".ts": "code", ".c": "code", ".h": "code",
    ".rs": "code", ".go": "code", ".rb": "code", ".java": "code", ".cpp": "code",
    ".html": "code", ".css": "code",
    ".zip": "archive", ".tar": "archive", ".gz": "archive", ".xz": "archive",
    ".bz2": "archive", ".7z": "archive", ".zst": "archive",
    ".mp3": "audio", ".wav": "audio", ".flac": "audio", ".ogg": "audio", ".m4a": "audio",
    ".mp4": "video", ".mkv": "video", ".mov": "video", ".avi": "video", ".webm": "video",
    ".conf": "config", ".cfg": "config", ".ini": "config", ".yaml": "config",
    ".yml": "config", ".toml": "config", ".json": "config", ".env": "config",
    ".txt": "text", ".md": "text", ".log": "text", ".rst": "text",
}
for _e in IMAGE_EXTS:
    _EXT_KIND[_e] = "image"


def _entry_label(path: pathlib.Path, is_dir: bool) -> str:
    name = escape(path.name)  # a name like "foo[1]" must not be read as markup
    if is_dir:
        return f"[b]DIR  {name}/[/]"
    tag = _TAG.get(_EXT_KIND.get(path.suffix.lower(), ""), "")
    return f"{tag:<3}  {name}"


def _safe_is_dir(path: pathlib.Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def _is_readable_file(path: pathlib.Path) -> bool:
    """A regular file we can safely read (not a dir/device/fifo, not under /proc)."""
    try:
        if not path.is_file():
            return False
    except OSError:
        return False
    text = str(path)
    return not any(text == root or text.startswith(root + "/") for root in _PSEUDO_ROOTS)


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


def _meta(path: pathlib.Path) -> str:
    try:
        stat = path.stat()
        size = _human(stat.st_size)
        when = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")
    except OSError:
        size, when = "?", "?"
    kind = path.suffix.lower().lstrip(".") or "file"
    return f"{path.name}\n{kind} · {size} · {when}"


def _run_chafa(path: pathlib.Path, width: int, height: int) -> str | None:
    try:
        result = subprocess.run(
            ["chafa", "-f", "symbols", "-s", f"{width}x{height}", "--animate", "off", str(path)],
            capture_output=True, text=True, timeout=8,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


class FileViewScreen(Screen):
    """Full-screen view of one file: text scrolls; images render large."""

    BINDINGS = [
        Binding("escape,backspace,q", "app.pop_screen", "Back"),
        Binding("down,j", "scroll_down", "", show=False),
        Binding("up,k", "scroll_up", "", show=False),
        Binding("pagedown,space", "page_down", "", show=False),
        Binding("pageup", "page_up", "", show=False),
    ]

    def __init__(self, path: pathlib.Path) -> None:
        super().__init__()
        self.path = path

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Static(escape(f" {self.path}"), id="pathbar")
        with VerticalScroll(id="viewer"):
            yield Static("loading…", id="viewer-body")
        yield Footer()

    def on_mount(self) -> None:
        self.call_after_refresh(lambda: self._load_view(self.size.width, self.size.height))

    @work(thread=True, exclusive=True)
    def _load_view(self, width: int, height: int) -> None:  # NB: not "_render" (Textual owns that)
        try:
            body = self._build(width, height)
        except Exception as exc:
            body = Text(f"(couldn't open: {exc})")
        self.app.call_from_thread(self._set, body)

    def _set(self, body) -> None:
        try:
            self.query_one("#viewer-body", Static).update(body)
        except Exception:
            pass

    def _build(self, width: int, height: int) -> Text:
        path = self.path
        try:
            if path.suffix.lower() in IMAGE_EXTS:
                if not shutil.which("chafa"):
                    return Text(f"{_meta(path)}\n\nImage view needs 'chafa'.\n"
                                "On the server:  sudo apt install chafa")
                art = _run_chafa(path, max(10, width - 2), max(6, height - 4))
                return Text.from_ansi(art) if art else Text("(couldn't render image)")
            if _is_readable_file(path) and _is_text(path):
                content = path.read_bytes()[:1_000_000].decode("utf-8", errors="replace")
                return Text(content or "(empty file)")
            return Text(f"{_meta(path)}\n\n(no text preview for this file)")
        except PermissionError:
            return Text("(permission denied)")
        except Exception as exc:
            return Text(f"(couldn't open: {exc})")

    def action_scroll_down(self) -> None:
        self.query_one("#viewer").scroll_down()

    def action_scroll_up(self) -> None:
        self.query_one("#viewer").scroll_up()

    def action_page_down(self) -> None:
        self.query_one("#viewer").scroll_page_down()

    def action_page_up(self) -> None:
        self.query_one("#viewer").scroll_page_up()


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
        self._magic = ""

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        yield Static("", id="pathbar")
        with Horizontal(id="browser"):
            yield ListView(id="listing")
            with VerticalScroll(id="preview"):
                yield Static("", id="preview-body")
        yield Footer()

    async def on_mount(self) -> None:
        await self._reload()

    # --- secret ----------------------------------------------------------- #

    def on_key(self, event) -> None:
        char = getattr(event, "character", None)
        if char and char.isalpha():
            self._magic = (self._magic + char.lower())[-len(_MAGIC):]
            if self._magic == _MAGIC:
                self._magic = ""
                self.app.push_screen(SnakeGame())

    # --- navigation ------------------------------------------------------- #

    async def action_up(self) -> None:
        parent = self.path.parent
        if parent != self.path:
            self.path = parent
            await self._reload()

    async def _reload(self) -> None:
        self.query_one("#pathbar", Static).update(escape(f" {self.path}"))
        listing = self.query_one("#listing", ListView)
        await listing.clear()  # await so old items are gone before re-adding same IDs
        self.entries = [None]  # index 0 is always the parent ".."
        listing.append(ListItem(Label("[b]DIR  ..[/]"), id="e0"))
        try:
            children = sorted(
                self.path.iterdir(),
                key=lambda p: (not _safe_is_dir(p), p.name.lower()),
            )
        except (PermissionError, OSError):
            children = []
            self.query_one("#preview-body", Static).update("(cannot read this folder)")
        if self.app.user_settings.get("hidden") != "show":
            children = [c for c in children if not c.name.startswith(".")]
        for i, child in enumerate(children[:_MAX_ENTRIES], start=1):
            listing.append(ListItem(Label(_entry_label(child, _safe_is_dir(child))), id=f"e{i}"))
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
        item = event.item
        if item is not None and item.id and item.id.startswith("e") and item.id != "emore":
            self._preview_for(int(item.id[1:]))

    async def on_list_view_selected(self, event: ListView.Selected) -> None:
        if not event.item.id or not event.item.id.startswith("e") or event.item.id == "emore":
            return
        target = self.entries[int(event.item.id[1:])]
        if target is None:
            await self.action_up()
        elif _safe_is_dir(target):
            self.path = target
            await self._reload()
        else:
            self.app.push_screen(FileViewScreen(target))

    # --- preview ---------------------------------------------------------- #

    def _preview_for(self, index: int) -> None:
        target = self.entries[index] if 0 <= index < len(self.entries) else None
        self.query_one("#preview-body", Static).update("rendering…")
        size = self.query_one("#preview").size
        self._render_preview(target, max(10, size.width - 2), max(5, size.height - 3))

    @work(thread=True, exclusive=True)
    def _render_preview(self, target, width: int, height: int) -> None:
        try:
            body = self._build_preview(target, width, height)
        except Exception as exc:
            body = Text(f"(preview error: {exc})")
        self.app.call_from_thread(self._set_preview, body)

    def _set_preview(self, body) -> None:
        try:
            self.query_one("#preview-body", Static).update(body)
        except Exception:
            pass  # screen closed mid-render

    def _build_preview(self, target, width: int, height: int) -> Text:
        if target is None:
            return Text("Parent directory  (..)")
        try:
            if _safe_is_dir(target):
                return self._dir_preview(target)
            if target.suffix.lower() in IMAGE_EXTS:
                return self._image_preview(target, width, height)
            if _is_readable_file(target) and _is_text(target):
                return self._text_preview(target)
            return Text(f"{_meta(target)}\n\n(no text preview for this file)")
        except PermissionError:
            return Text("(permission denied)")
        except Exception as exc:
            return Text(f"(couldn't preview: {exc})")

    def _dir_preview(self, path: pathlib.Path) -> Text:
        try:
            names = sorted(os.listdir(path))
        except OSError:
            return Text("(cannot read folder)")
        lines = [(n + "/" if _safe_is_dir(path / n) else n) for n in names[:80]]
        return Text(f"{path.name}/   —   {len(names)} items\n\n" + "\n".join(lines))

    def _text_preview(self, path: pathlib.Path) -> Text:
        text = path.read_bytes()[:65536].decode("utf-8", errors="replace")
        body = "\n".join(text.splitlines()[:300])
        return Text(f"{_meta(path)}\n{'─' * 20}\n{body}\n\n(press Enter to open full-screen)")

    def _image_preview(self, path: pathlib.Path, width: int, height: int) -> Text:
        if not shutil.which("chafa"):
            return Text(f"{_meta(path)}\n\nImage preview needs 'chafa'.\n"
                        "On the server:  sudo apt install chafa")
        art = _run_chafa(path, width, height)
        if art is None:
            return Text(f"{_meta(path)}\n\n(chafa couldn't render this image)")
        rendered = Text.from_ansi(art)
        rendered.append(f"\n{_meta(path)}")
        return rendered

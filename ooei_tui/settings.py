"""Persistent user settings for ooei_tui.

Two knobs for now — highlight color and display size — saved as JSON at
~/.config/ooei_tui/settings.json so choices survive restarts. Everything is
validated on load, so a hand-edited or corrupt file falls back to defaults
instead of crashing.
"""

from __future__ import annotations

import json
import os

_CONFIG_DIR = os.path.expanduser("~/.config/ooei_tui")
_CONFIG_PATH = os.path.join(_CONFIG_DIR, "settings.json")

# Highlight presets — name -> hex. Order here is the cycle order (Enter advances).
HIGHLIGHTS = {
    "blue": "#2f81f7",
    "green": "#2ea043",
    "purple": "#a371f7",
    "orange": "#e3742f",
    "red": "#f85149",
    "cyan": "#39c5cf",
}

# Display-size presets — element spacing + menu width (font size is the
# terminal's job and can't be set from here).
SIZES = {
    "compact": {"boxpad": "0 1", "rowpad": "0 1", "width": "60"},
    "normal": {"boxpad": "1 2", "rowpad": "0 1", "width": "66"},
    "large": {"boxpad": "2 4", "rowpad": "1 2", "width": "76"},
}

DEFAULTS = {"highlight": "blue", "size": "normal"}


def load() -> dict:
    """Return validated settings, falling back to defaults for missing/bad keys."""
    try:
        with open(_CONFIG_PATH, encoding="utf-8") as handle:
            stored = json.load(handle)
    except (OSError, json.JSONDecodeError):
        stored = {}
    result = dict(DEFAULTS)
    if stored.get("highlight") in HIGHLIGHTS:
        result["highlight"] = stored["highlight"]
    if stored.get("size") in SIZES:
        result["size"] = stored["size"]
    return result


def save(current: dict) -> None:
    """Write settings to disk. Non-fatal if it fails (choices just won't persist)."""
    try:
        os.makedirs(_CONFIG_DIR, exist_ok=True)
        with open(_CONFIG_PATH, "w", encoding="utf-8") as handle:
            json.dump(current, handle, indent=2)
    except OSError:
        pass


def css_variables(current: dict) -> dict[str, str]:
    """Turn settings into the CSS variables the stylesheet references."""
    size = SIZES[current["size"]]
    return {
        "highlight": HIGHLIGHTS[current["highlight"]],
        "boxpad": size["boxpad"],
        "rowpad": size["rowpad"],
        "menuwidth": size["width"],
    }


def cycle(keys: list[str], current: str) -> str:
    """Return the next key after `current`, wrapping around."""
    return keys[(keys.index(current) + 1) % len(keys)]

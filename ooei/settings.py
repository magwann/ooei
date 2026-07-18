"""Persistent user settings for ooei.

Saved as JSON at ~/.config/ooei/settings.json so choices survive restarts.
Everything is validated on load, so a hand-edited or corrupt file falls back to
defaults instead of crashing.
"""

from __future__ import annotations

import json
import os

_CONFIG_DIR = os.path.expanduser("~/.config/ooei")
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

# Display-size presets — element spacing + menu width.
SIZES = {
    "compact": {"boxpad": "0 1", "rowpad": "0 1", "width": "60"},
    "normal": {"boxpad": "1 2", "rowpad": "0 1", "width": "66"},
    "large": {"boxpad": "2 4", "rowpad": "1 2", "width": "76"},
}

# Window frame styles (the separated border around each menu window).
FRAMES = ["round", "heavy", "double", "none"]

# UI languages (see _STRINGS below).
LANGUAGES = ["english", "español", "français", "deutsch", "日本語"]

# Simple on/off style options.
CLOCKS = ["on", "off"]
HIDDEN = ["hide", "show"]

# File browser layouts.
LAYOUTS = ["two-pane", "single", "columns"]

DEFAULTS = {
    "highlight": "blue",
    "size": "normal",
    "frame": "round",
    "language": "english",
    "clock": "on",
    "hidden": "hide",
    "layout": "two-pane",
}

_VALID = {
    "highlight": set(HIGHLIGHTS),
    "size": set(SIZES),
    "frame": set(FRAMES),
    "language": set(LANGUAGES),
    "clock": set(CLOCKS),
    "hidden": set(HIDDEN),
    "layout": set(LAYOUTS),
}


def load() -> dict:
    """Return validated settings, falling back to defaults for missing/bad keys."""
    try:
        with open(_CONFIG_PATH, encoding="utf-8") as handle:
            stored = json.load(handle)
    except (OSError, json.JSONDecodeError):
        stored = {}
    result = dict(DEFAULTS)
    for key, valid in _VALID.items():
        if isinstance(stored, dict) and stored.get(key) in valid:
            result[key] = stored[key]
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
    frame = current["frame"]
    return {
        "highlight": HIGHLIGHTS[current["highlight"]],
        "boxpad": size["boxpad"],
        "rowpad": size["rowpad"],
        "menuwidth": size["width"],
        "framestyle": "none" if frame == "none" else f"{frame} #ffffff",
        "clock": "none" if current["clock"] == "off" else "block",
    }


def cycle(keys: list[str], current: str) -> str:
    """Return the next key after `current`, wrapping around."""
    return keys[(keys.index(current) + 1) % len(keys)] if current in keys else keys[0]


# --------------------------------------------------------------------------- #
# Translations — only the navigation chrome; data values stay as they are.
# --------------------------------------------------------------------------- #

_STRINGS = {
    "english": {},
    "español": {
        "Dashboard": "Panel", "System Info": "Sistema", "Storage": "Almacenamiento",
        "Network": "Red", "Terminal": "Terminal", "Power": "Energía",
        "Preferences": "Preferencias", "Disk Usage": "Uso de disco",
        "File Browser": "Archivos", "Reboot": "Reiniciar", "Shut down": "Apagar",
        "Cancel": "Cancelar", "Yes": "Sí",
    },
    "français": {
        "Dashboard": "Tableau de bord", "System Info": "Système", "Storage": "Stockage",
        "Network": "Réseau", "Terminal": "Terminal", "Power": "Alimentation",
        "Preferences": "Préférences", "Disk Usage": "Utilisation disque",
        "File Browser": "Fichiers", "Reboot": "Redémarrer", "Shut down": "Éteindre",
        "Cancel": "Annuler", "Yes": "Oui",
    },
    "deutsch": {
        "Dashboard": "Übersicht", "System Info": "System", "Storage": "Speicher",
        "Network": "Netzwerk", "Terminal": "Terminal", "Power": "Energie",
        "Preferences": "Einstellungen", "Disk Usage": "Speichernutzung",
        "File Browser": "Dateien", "Reboot": "Neustart", "Shut down": "Herunterfahren",
        "Cancel": "Abbrechen", "Yes": "Ja",
    },
    "日本語": {
        "Dashboard": "ダッシュボード", "System Info": "システム情報", "Storage": "ストレージ",
        "Network": "ネットワーク", "Terminal": "ターミナル", "Power": "電源",
        "Preferences": "設定", "Disk Usage": "ディスク使用量",
        "File Browser": "ファイル", "Reboot": "再起動", "Shut down": "シャットダウン",
        "Cancel": "キャンセル", "Yes": "はい",
    },
}


def tr(text: str, language: str) -> str:
    """Translate a UI string; falls back to the original (English) text."""
    return _STRINGS.get(language, {}).get(text, text)

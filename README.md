# ooei

> ⚠️ **`2.0-beta` branch — in development, may be unstable.** For the stable
> version use the [v1.0 release](https://github.com/magwann/ooei/releases/tag/v1.0)
> or the `main` branch.

A menu-driven TUI (terminal user interface) for managing a headless Ubuntu
server — styled after a system installer (black desktop, white windows).
Built with [Textual](https://textual.textualize.io/).

The goal: make the things that are hard to see on a no-GUI server — storage, the
wireless card, system health — visible and navigable through nice, extremely
organized menus.

## Menu

- **Dashboard** — quick overview: host, OS, uptime, CPU, memory, root disk, battery, IP
- **System Info** — hostname, OS, kernel, CPU, uptime, load
- **Storage** — Disk Usage (CPU/memory/filesystem bars) and a **File Browser**
  (navigate the disk, preview text files, and see colored image previews)
- **Network** — interfaces, IP addresses, the wireless card
- **Terminal** — run one-off shell commands and see the output
- **Power** — battery %, and reboot / shut down (with confirmation)
- **Preferences** — highlight color, display size, frame style, language, clock,
  hidden-file visibility, and file-browser layout (all saved between runs)

The **File Browser** has three layouts (Preferences → File layout): two-pane
(list + preview), single (one focused column), and columns (parent | current |
preview, Finder/ranger style).

Image previews in the file browser use [`chafa`](https://hpjansson.org/chafa/) if
it's installed (`sudo apt install chafa`); without it, images show their metadata.

## Run it

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
./run.sh
```

Keys: arrows to move, Enter to open, Esc/q to go back, q to quit.

## Deploy to the server

```bash
./deploy.sh            # build a single-file bundle, copy to frankenserver, self-test
```

Then on the server: `python3 ~/ooei.pyz`.

## How it's built

- `ooei/app.py` — the UI: screens, menus, navigation, styles (inline so the
  whole app bundles into one file), and the loading spinner.
- `ooei/data.py` — the data layer: returns hardware info (real Linux reads,
  with sample data as a fallback off-Linux so the UI runs anywhere).
- `ooei/settings.py` — persisted preferences (highlight color, display size).

Develop the look on any machine; run it on the Ubuntu server for real data.

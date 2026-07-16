# servctl

A menu-driven TUI (terminal user interface) for managing a headless Ubuntu
server — styled after a system installer, in a blue palette. Built with
[Textual](https://textual.textualize.io/).

The goal: make the things that are hard to see on a no-GUI server — USB drives,
the wireless card, storage, network — visible and navigable through nice,
extremely organized menus. Plus a file browser for getting around the disk.

## Menu (v1)

- **System Overview** — hostname, OS, kernel, CPU, memory, uptime
- **Storage & Drives** — disks, partitions, USB drives, free space
- **Network** — interfaces, IP addresses, the wireless card
- **USB & Peripherals** — connected USB + PCI devices
- _(coming: File Browser, Installed Software, Power)_

## Run it

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
./run.sh
```

Keys: arrows to move, Enter to open, Esc/q to go back, q to quit.

## How it's built

- `servctl/app.py` — the UI: screens, menus, navigation.
- `servctl/data.py` — the data layer: returns hardware info. Ships with sample
  data so the UI runs anywhere; real Linux commands get wired in per function
  when running on the server.
- `servctl/styles.tcss` — the blue installer theme.

Develop the look on any machine; run it on the Ubuntu server for real data.

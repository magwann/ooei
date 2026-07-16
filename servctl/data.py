"""Data layer for servctl.

Every function returns a list of (label, value) rows — one row per line on the
detail screen. On Linux it reads the *real* hardware (via /proc and the standard
tools); anywhere else (developing on a Mac) it returns clearly-labelled sample
data so the UI still runs. `LIVE` tells the UI which one it's showing.
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import socket
import subprocess

# True when we're on the server (Linux) and can read real hardware.
LIVE = platform.system() == "Linux"


def _run(cmd: list[str], timeout: int = 5) -> str | None:
    """Run a command; return its stdout, or None if it fails / isn't installed."""
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def _read(path: str) -> str | None:
    """Read a text file (e.g. from /proc); return None if it isn't there."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return None


# --------------------------------------------------------------------------- #
# System overview  —  hostname, OS, CPU, memory, uptime, load
# --------------------------------------------------------------------------- #

def get_system_overview() -> list[tuple[str, str]]:
    if not LIVE:
        return _SAMPLE_SYSTEM
    return [
        ("Hostname", socket.gethostname()),
        ("OS", _os_pretty_name()),
        ("Kernel", platform.release()),
        ("CPU", _cpu_info()),
        ("Memory", _mem_info()),
        ("Uptime", _uptime()),
        ("Load avg", _loadavg()),
    ]


def _os_pretty_name() -> str:
    for line in (_read("/etc/os-release") or "").splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip().strip('"')
    return platform.platform()


def _cpu_info() -> str:
    model, cores = "?", 0
    for line in (_read("/proc/cpuinfo") or "").splitlines():
        if line.startswith("model name"):
            model = line.split(":", 1)[1].strip()
        elif line.startswith("processor"):
            cores += 1
    return f"{model}  ({cores} cores)" if cores else model


def _mem_info() -> str:
    vals: dict[str, int] = {}
    for line in (_read("/proc/meminfo") or "").splitlines():
        key, _, rest = line.partition(":")
        try:
            vals[key.strip()] = int(rest.split()[0])  # kibibytes
        except (ValueError, IndexError):
            continue
    total = vals.get("MemTotal", 0)
    used = total - vals.get("MemAvailable", 0)
    gib = lambda kib: kib / 1024 / 1024
    return f"{gib(used):.1f} GiB / {gib(total):.1f} GiB used"


def _uptime() -> str:
    try:
        secs = int(float((_read("/proc/uptime") or "").split()[0]))
    except (ValueError, IndexError):
        return "?"
    days, rem = divmod(secs, 86400)
    hours, mins = divmod(rem, 3600)[0], (rem % 3600) // 60
    return f"{days} days, {hours:02d}:{mins:02d}" if days else f"{hours:02d}:{mins:02d}"


def _loadavg() -> str:
    parts = (_read("/proc/loadavg") or "").split()
    return "  ".join(parts[:3]) if len(parts) >= 3 else "?"


# --------------------------------------------------------------------------- #
# Storage & drives  —  lsblk (disks, partitions, USB drives, mounts)
# --------------------------------------------------------------------------- #

def get_storage() -> list[tuple[str, str]]:
    if not LIVE:
        return _SAMPLE_STORAGE
    out = _run(["lsblk", "-J", "-o", "NAME,SIZE,TYPE,MOUNTPOINT,TRAN,MODEL"])
    if not out:
        return _SAMPLE_STORAGE
    try:
        tree = json.loads(out)
    except json.JSONDecodeError:
        return _SAMPLE_STORAGE
    rows: list[tuple[str, str]] = []
    for dev in tree.get("blockdevices", []):
        _add_block(dev, rows, depth=0)
    return rows or _SAMPLE_STORAGE


def _add_block(dev: dict, rows: list, depth: int) -> None:
    name = ("  " * depth) + dev.get("name", "?")
    usb = "  (USB)" if (dev.get("tran") or "") == "usb" else ""
    model = (dev.get("model") or "").strip()
    mount = dev.get("mountpoint") or ""
    parts = [dev.get("size", ""), (dev.get("type", "") + usb)]
    if model:
        parts.append(model)
    if mount:
        parts.append("-> " + mount)
    rows.append((name, "  ".join(p for p in parts if p)))
    for child in dev.get("children", []):
        _add_block(child, rows, depth + 1)


# --------------------------------------------------------------------------- #
# Network  —  ip addr (interfaces, IPs, wireless card)
# --------------------------------------------------------------------------- #

def get_network() -> list[tuple[str, str]]:
    if not LIVE:
        return _SAMPLE_NETWORK
    out = _run(["ip", "-j", "addr"])
    if not out:
        return _SAMPLE_NETWORK
    try:
        ifaces = json.loads(out)
    except json.JSONDecodeError:
        return _SAMPLE_NETWORK
    rows: list[tuple[str, str]] = []
    for iface in ifaces:
        name = iface.get("ifname", "?")
        state = iface.get("operstate", "?")
        v4 = [
            f"{a['local']}/{a['prefixlen']}"
            for a in iface.get("addr_info", [])
            if a.get("family") == "inet"
        ]
        wifi = "  Wi-Fi" if os.path.exists(f"/sys/class/net/{name}/wireless") else ""
        addr = v4[0] if v4 else "(no IPv4)"
        rows.append((name, f"{state:<5} {addr}{wifi}"))
    return rows or _SAMPLE_NETWORK


# --------------------------------------------------------------------------- #
# USB & peripherals  —  lsusb + lspci
# --------------------------------------------------------------------------- #

def get_usb() -> list[tuple[str, str]]:
    if not LIVE:
        return _SAMPLE_USB
    rows: list[tuple[str, str]] = []
    if shutil.which("lsusb"):
        for line in (_run(["lsusb"]) or "").splitlines():
            desc = line.split(": ", 1)[-1]           # after "Bus.. Device..:"
            bits = desc.split(None, 2)                # drop "ID xxxx:xxxx"
            rows.append(("USB", bits[2] if len(bits) >= 3 else desc))
    else:
        rows.append(("USB", "lsusb not found  ->  sudo apt install usbutils"))
    if shutil.which("lspci"):
        for line in (_run(["lspci"]) or "").splitlines():
            rows.append(("PCI", line.split(" ", 1)[-1]))  # after the slot id
    else:
        rows.append(("PCI", "lspci not found  ->  sudo apt install pciutils"))
    return rows or _SAMPLE_USB


# --------------------------------------------------------------------------- #
# Sample data (used only when NOT on Linux, so the UI works while developing)
# --------------------------------------------------------------------------- #

_SAMPLE_SYSTEM = [
    ("Hostname", "frankenserver"),
    ("OS", "Ubuntu 24.04.1 LTS"),
    ("Kernel", "6.8.0-45-generic"),
    ("CPU", "Intel Core i5-5250U  (4 cores)"),
    ("Memory", "3.2 GiB / 8.0 GiB used"),
    ("Uptime", "4 days, 11:23"),
    ("Load avg", "0.08  0.03  0.01"),
]

_SAMPLE_STORAGE = [
    ("sda", "465.8G  disk  Samsung 850 EVO"),
    ("  sda1", "512M  part  -> /boot/efi"),
    ("  sda2", "465.3G  part  -> /"),
    ("sdb", "28.9G  disk  (USB)  SanDisk Cruzer  -> /media/usb"),
]

_SAMPLE_NETWORK = [
    ("eth0", "up    192.168.4.28/24"),
    ("wlan0", "down  (no IPv4)  Wi-Fi"),
    ("lo", "up    127.0.0.1/8"),
]

_SAMPLE_USB = [
    ("USB", "SanDisk Cruzer Blade 32GB"),
    ("USB", "Logitech Unifying Receiver"),
    ("PCI", "Network controller: Broadcom BCM4360 Wi-Fi"),
    ("PCI", "VGA compatible controller: Intel HD Graphics 6000"),
]

"""Data layer for ooei_tui.

Every function returns a list of (label, value) rows — one row per line on a
detail screen. `value` may contain Rich markup (the usage bars use it). On Linux
it reads the real hardware; anywhere else (developing on a Mac) it returns
clearly-labelled sample data so the UI still runs. `LIVE` says which one.
"""

from __future__ import annotations

import os
import platform
import socket
import subprocess
import time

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
# Usage bars  —  a filled "█" bar that shades green -> orange -> red as it fills
# --------------------------------------------------------------------------- #

def _bar(fraction: float, width: int = 18) -> str:
    fraction = max(0.0, min(1.0, fraction))
    filled = round(fraction * width)
    pct = round(fraction * 100)
    if fraction >= 0.90:
        color = "#f85149"      # red — nearly full
    elif fraction >= 0.70:
        color = "#e3742f"      # orange — getting there
    else:
        color = "#2ea043"      # green — healthy
    return f"[{color}]{'█' * filled}[/][#d0d0d0]{'█' * (width - filled)}[/]  {pct:>3}%"


def _human(num_bytes: float) -> str:
    """Bytes -> short human string like 92G, 512M."""
    num = float(num_bytes)
    for unit in ("B", "K", "M", "G", "T"):
        if num < 1024 or unit == "T":
            return f"{num:.0f}{unit}" if unit in ("B", "K") else f"{num:.1f}{unit}"
        num /= 1024
    return f"{num:.1f}T"


# --------------------------------------------------------------------------- #
# System Info  —  hostname, OS, CPU (with usage bar), memory bar, uptime, load
# --------------------------------------------------------------------------- #

def get_system_overview() -> list[tuple[str, str]]:
    if not LIVE:
        return _SAMPLE_SYSTEM
    return [
        ("Hostname", socket.gethostname()),
        ("OS", _os_pretty_name()),
        ("Kernel", platform.release()),
        ("CPU", _cpu_model()),
        ("Uptime", _uptime()),
        ("Load avg", _loadavg()),
    ]


def _os_pretty_name() -> str:
    for line in (_read("/etc/os-release") or "").splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip().strip('"')
    return platform.platform()


def _cpu_model() -> str:
    model, cores = "?", 0
    for line in (_read("/proc/cpuinfo") or "").splitlines():
        if line.startswith("model name"):
            model = line.split(":", 1)[1].strip()
        elif line.startswith("processor"):
            cores += 1
    return f"{model}  ({cores} cores)" if cores else model


def _cpu_usage() -> float | None:
    """Busy fraction over a short sample of /proc/stat (adds ~0.3s — that's the
    delay the loading spinner covers)."""
    def sample() -> tuple[int, int]:
        fields = [int(x) for x in (_read("/proc/stat") or "").splitlines()[0].split()[1:]]
        idle = fields[3] + (fields[4] if len(fields) > 4 else 0)  # idle + iowait
        return idle, sum(fields)

    try:
        idle1, total1 = sample()
        time.sleep(0.3)
        idle2, total2 = sample()
    except (IndexError, ValueError):
        return None
    dtotal = total2 - total1
    return 1 - (idle2 - idle1) / dtotal if dtotal > 0 else None


def _mem() -> tuple[float, str]:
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
    frac = used / total if total else 0.0
    return frac, f"{gib(used):.1f}/{gib(total):.1f} GiB"


def _uptime() -> str:
    try:
        secs = int(float((_read("/proc/uptime") or "").split()[0]))
    except (ValueError, IndexError):
        return "?"
    days, rem = divmod(secs, 86400)
    hours, mins = rem // 3600, (rem % 3600) // 60
    return f"{days} days, {hours:02d}:{mins:02d}" if days else f"{hours:02d}:{mins:02d}"


def _loadavg() -> str:
    parts = (_read("/proc/loadavg") or "").split()
    return "  ".join(parts[:3]) if len(parts) >= 3 else "?"


# --------------------------------------------------------------------------- #
# Storage  —  one usage bar per real (non-pseudo) filesystem
# --------------------------------------------------------------------------- #

def get_usage() -> list[tuple[str, str]]:
    """CPU + memory + per-filesystem usage bars (the Disk Usage screen)."""
    if not LIVE:
        return _SAMPLE_USAGE
    rows: list[tuple[str, str]] = []
    cpu = _cpu_usage()
    if cpu is not None:
        rows.append(("CPU usage", _bar(cpu)))
    frac, detail = _mem()
    rows.append(("Memory", f"{_bar(frac)}  {detail}"))
    rows.extend(_filesystems())
    return rows or _SAMPLE_USAGE


def _filesystems() -> list[tuple[str, str]]:
    out = _run(
        ["df", "-B1", "-x", "tmpfs", "-x", "devtmpfs", "-x", "squashfs",
         "-x", "overlay", "-x", "efivarfs"]
    )
    if not out:
        return []
    rows: list[tuple[str, str]] = []
    for line in out.splitlines()[1:]:            # skip the header row
        parts = line.split()
        if len(parts) < 6:
            continue
        try:
            size, used = int(parts[1]), int(parts[2])
        except ValueError:
            continue
        if size <= 0:
            continue
        mount = parts[5]
        rows.append((mount, f"{_bar(used / size)}  {_human(used)}/{_human(size)}"))
    return rows


# --------------------------------------------------------------------------- #
# Dashboard  —  a compact overview pulling from everything else
# --------------------------------------------------------------------------- #

def get_dashboard() -> list[tuple[str, str]]:
    if not LIVE:
        return _SAMPLE_DASHBOARD
    rows = [
        ("Host", socket.gethostname()),
        ("OS", _os_pretty_name()),
        ("Uptime", _uptime()),
    ]
    cpu = _cpu_usage()
    if cpu is not None:
        rows.append(("CPU", _bar(cpu)))
    frac, detail = _mem()
    rows.append(("Memory", f"{_bar(frac)}  {detail}"))
    root = _root_usage()
    if root:
        rows.append(("Disk /", root))
    battery = get_battery()
    if battery is not None:
        pct, status = battery
        rows.append(("Battery", f"{battery_bar(pct)}  {status}"))
    ip = _primary_ip()
    if ip:
        rows.append(("IP", ip))
    return rows


def _root_usage() -> str | None:
    try:
        stat = os.statvfs("/")
    except OSError:
        return None
    total = stat.f_blocks * stat.f_frsize
    used = total - stat.f_bfree * stat.f_frsize
    if total <= 0:
        return None
    return f"{_bar(used / total)}  {_human(used)}/{_human(total)}"


def _primary_ip() -> str | None:
    import json
    out = _run(["ip", "-j", "addr"])
    if not out:
        return None
    try:
        ifaces = json.loads(out)
    except json.JSONDecodeError:
        return None
    for iface in ifaces:
        if iface.get("ifname") == "lo":
            continue
        for addr in iface.get("addr_info", []):
            if addr.get("family") == "inet":
                return f"{addr['local']}  ({iface.get('ifname')})"
    return None


# --------------------------------------------------------------------------- #
# Battery  —  read from /sys/class/power_supply (None if the machine has none)
# --------------------------------------------------------------------------- #

def get_battery() -> tuple[int, str] | None:
    """Return (percent, status) for the first battery, or None if there isn't one."""
    if not LIVE:
        return (87, "Discharging")  # sample so the Power screen shows a battery in dev
    base = "/sys/class/power_supply"
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return None
    for name in names:
        folder = os.path.join(base, name)
        kind = _read(os.path.join(folder, "type"))
        if not kind or kind.strip() != "Battery":
            continue
        cap = _read(os.path.join(folder, "capacity"))
        if not cap:
            continue
        try:
            pct = max(0, min(100, int(cap.strip())))
        except ValueError:
            continue
        status = _read(os.path.join(folder, "status"))
        return pct, (status.strip() if status else "Unknown")
    return None


def battery_bar(pct: int) -> str:
    """Like _bar, but colored for a battery: green when full, red when low."""
    frac = max(0.0, min(1.0, pct / 100))
    filled = round(frac * 18)
    if frac <= 0.15:
        color = "#f85149"
    elif frac <= 0.40:
        color = "#e3742f"
    else:
        color = "#2ea043"
    return f"[{color}]{'█' * filled}[/][#d0d0d0]{'█' * (18 - filled)}[/]  {pct}%"


# --------------------------------------------------------------------------- #
# Network  —  interfaces, IPs, wireless card
# --------------------------------------------------------------------------- #

def get_network() -> list[tuple[str, str]]:
    if not LIVE:
        return _SAMPLE_NETWORK
    import json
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
# Sample data (used only when NOT on Linux, so the UI works while developing)
# --------------------------------------------------------------------------- #

_SAMPLE_SYSTEM = [
    ("Hostname", "frankenserver"),
    ("OS", "Ubuntu 26.04 LTS"),
    ("Kernel", "7.0.0-14-generic"),
    ("CPU", "Intel Core i5-5257U  (4 cores)"),
    ("Uptime", "1 days, 03:42"),
    ("Load avg", "0.07  0.06  0.01"),
]

_SAMPLE_USAGE = [
    ("CPU usage", _bar(0.12)),
    ("Memory", f"{_bar(0.62)}  4.9/8.0 GiB"),
    ("/", f"{_bar(0.40)}  92G/230G"),
    ("/boot", f"{_bar(0.28)}  560M/2G"),
    ("/boot/efi", f"{_bar(0.05)}  50M/1G"),
]

_SAMPLE_DASHBOARD = [
    ("Host", "frankenserver"),
    ("OS", "Ubuntu 26.04 LTS"),
    ("Uptime", "1 days, 03:42"),
    ("CPU", _bar(0.12)),
    ("Memory", f"{_bar(0.62)}  4.9/8.0 GiB"),
    ("Disk /", f"{_bar(0.40)}  92G/230G"),
    ("Battery", f"{battery_bar(87)}  Discharging"),
    ("IP", "192.168.4.28  (wlp3s0)"),
]

_SAMPLE_NETWORK = [
    ("lo", "up    127.0.0.1/8"),
    ("wlp3s0", "up    192.168.4.28/22  Wi-Fi"),
]

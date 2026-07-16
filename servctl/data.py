"""Data layer for servctl.

Right now these return *sample* data so we can build and style the whole UI on
any machine (your Mac included). When we deploy to the Ubuntu server, each
function gets swapped for the real command shown in its TODO. Keeping this
separate from the UI (app.py) is the trick that lets us design the look now and
wire in real hardware later without touching the screens.

Each function returns a list of (label, value) pairs — one row per line.
"""

from __future__ import annotations


def get_system_overview() -> list[tuple[str, str]]:
    # TODO(server): hostnamectl, /proc/cpuinfo, free -h, uptime, /etc/os-release
    return [
        ("Hostname", "ubuntu-server"),
        ("OS", "Ubuntu 24.04.1 LTS"),
        ("Kernel", "6.8.0-45-generic"),
        ("CPU", "Intel Core i5-5250U  (4 cores)"),
        ("Memory", "3.2 GiB / 8.0 GiB used"),
        ("Uptime", "4 days, 11:23"),
        ("Load avg", "0.08  0.03  0.01"),
    ]


def get_storage() -> list[tuple[str, str]]:
    # TODO(server): lsblk, df -h, blkid  (USB drives show up here too)
    return [
        ("sda", "465.8G  SSD  Samsung 850 EVO"),
        ("  sda1", "512M   /boot/efi"),
        ("  sda2", "465.3G  /   (61% used)"),
        ("sdb  (USB)", "28.9G  SanDisk Cruzer  ->  /media/usb"),
    ]


def get_network() -> list[tuple[str, str]]:
    # TODO(server): ip addr, ip link, iw dev, /sys/class/net
    return [
        ("eth0", "UP    192.168.4.28/24   (1000 Mbps)"),
        ("wlan0", "DOWN  Broadcom BCM4360 802.11ac"),
        ("lo", "UP    127.0.0.1/8"),
        ("Gateway", "192.168.4.1"),
    ]


def get_usb() -> list[tuple[str, str]]:
    # TODO(server): lsusb, lspci  (the Wi-Fi chip shows up under PCI)
    return [
        ("USB", "SanDisk Cruzer Blade 32GB"),
        ("USB", "Logitech Unifying Receiver"),
        ("PCI", "Broadcom BCM4360 Wi-Fi"),
        ("PCI", "Intel HD Graphics 6000"),
    ]

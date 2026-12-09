"""Detects every network connection (Ethernet, Wi-Fi, phone hotspot, USB / Bluetooth
tethering, mobile broadband), checks which ones actually reach the internet, and
binds sockets to a chosen connection so traffic can be spread across all of them."""

import ipaddress
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import psutil

IS_WIN = sys.platform.startswith("win")
IS_LINUX = sys.platform.startswith("linux")
SO_BINDTODEVICE = 25

ETHERNET = "Ethernet"
WIFI = "Wi-Fi"
HOTSPOT = "Mobile Hotspot"
USB = "USB Tethering"
BLUETOOTH = "Bluetooth Tethering"
WWAN = "Mobile Broadband"
OTHER = "Other"

VIRTUAL_HINTS = (
    "virtualbox", "vmware", "hyper-v", "vethernet", "loopback", "pseudo-interface",
    "tap-windows", "wintun", "npcap", "teredo", "isatap", "docker", "vbox", "wan miniport",
    "kernel debug", "wi-fi direct", "microsoft wi-fi direct", "zerotier", "tailscale",
)
USB_TETHER_HINTS = ("remote ndis", "rndis", "android", "apple mobile device", "iphone", "usb ethernet/rndis", "ncm")
PHONE_SSID_HINTS = (
    "iphone", "ipad", "android", "galaxy", "redmi", "xiaomi", "poco", "oneplus", "pixel", "realme",
    "vivo", "oppo", "moto", "nokia", "huawei", "honor", "infinix", "tecno", "nothing", "iqoo",
    "hotspot", "jiofi", "mifi", "'s phone",
)
HOTSPOT_GATEWAYS = ("192.168.43.1", "172.20.10.1", "192.168.42.129", "192.168.49.1")

_NO_WINDOW = 0x08000000 if IS_WIN else 0


def _run(cmd, timeout=8):
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=timeout, creationflags=_NO_WINDOW)
        return out.stdout.decode("utf-8", "replace")
    except Exception:
        return ""


def _can_bind_device():
    if not IS_LINUX:
        return False
    s = socket.socket()
    try:
        s.setsockopt(socket.SOL_SOCKET, SO_BINDTODEVICE, b"lo\0")
        return True
    except OSError:
        return False
    finally:
        s.close()


CAN_BIND_DEVICE = _can_bind_device()


@dataclass
class Link:
    key: str
    name: str
    description: str = ""
    kind: str = OTHER
    ipv4: str = ""
    gateway: str = ""
    ssid: str = ""
    mac: str = ""
    link_speed: int = 0          # Mbps reported by the adapter
    up: bool = False
    has_route: bool = False
    online: bool = False
    latency: float | None = None
    ipv6: tuple = ()             # global IPv6 addresses (torrent peers can use these)
    color: str = ""               # user-chosen colour (filled in by the manager)
    limited: str = ""             # why the user's data limit stopped it, if it did

    @property
    def usable(self):
        return bool(self.up and self.ipv4 and self.has_route and self.online)

    @property
    def status(self):
        if not self.up or not self.ipv4:
            return "Disconnected"
        if not self.has_route:
            return "No gateway"
        if not self.online:
            return "No internet"
        return "Online"


def bind_socket(sock, link):
    """Force a socket out through one specific connection."""
    if CAN_BIND_DEVICE:
        try:
            sock.setsockopt(socket.SOL_SOCKET, SO_BINDTODEVICE, link.key.encode() + b"\0")
        except OSError:
            pass
    sock.bind((link.ipv4, 0))


def socket_options(link):
    opts = [(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)]
    if CAN_BIND_DEVICE:
        opts.append((socket.SOL_SOCKET, SO_BINDTODEVICE, link.key.encode() + b"\0"))
    return opts


def _is_real_ipv4(ip):
    try:
        a = ipaddress.IPv4Address(ip)
    except ValueError:
        return False
    return not (a.is_link_local or a.is_loopback or a.is_unspecified)


def _looks_virtual(text):
    t = text.lower()
    return any(h in t for h in VIRTUAL_HINTS)


def _classify(name, desc, media, ssid, gateway):
    t = f"{name} {desc}".lower()
    m = (media or "").lower()
    if any(h in t for h in USB_TETHER_HINTS):
        return USB
    if "bluetooth" in t or "bluetooth" in m or name.startswith("bnep"):
        return BLUETOOTH
    if "wireless wan" in m or "mobile broadband" in t or "wwan" in t or name.startswith("ww"):
        return WWAN
    if "802.11" in m or "wi-fi" in t or "wifi" in t or "wireless" in t or "wlan" in t or name.startswith("wl"):
        s = (ssid or "").lower()
        if gateway in HOTSPOT_GATEWAYS or any(h in s for h in PHONE_SSID_HINTS):
            return HOTSPOT
        return WIFI
    return ETHERNET


# ---------------------------------------------------------------- Windows
_WIN_PS = r"""
$ErrorActionPreference='SilentlyContinue'
$a=@(Get-NetAdapter -IncludeHidden:$false | Select-Object Name,InterfaceDescription,Status,PhysicalMediaType,ifIndex,MacAddress,@{n='Speed';e={[int64]$_.Speed}})
$r=@(Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' | Select-Object ifIndex,NextHop,RouteMetric)
[pscustomobject]@{a=$a;r=$r} | ConvertTo-Json -Depth 4 -Compress
"""


def _win_ssids():
    out = _run(["netsh", "wlan", "show", "interfaces"])
    res, cur = {}, None
    for line in out.splitlines():
        m = re.match(r"^\s*([^:]+?)\s*:\s*(.*)$", line)
        if not m:
            continue
        k, v = m.group(1).strip().lower(), m.group(2).strip()
        if k == "name":
            cur = v
        elif k == "ssid" and cur:
            res[cur] = v
    return res


def _scan_windows():
    raw = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", _WIN_PS], timeout=15)
    try:
        data = json.loads(raw)
    except Exception:
        return None
    adapters = data.get("a") or []
    routes = data.get("r") or []
    if isinstance(adapters, dict):
        adapters = [adapters]
    if isinstance(routes, dict):
        routes = [routes]
    gw = {}
    for r in routes:
        idx = r.get("ifIndex")
        if idx not in gw or (r.get("RouteMetric") or 0) < gw[idx][1]:
            gw[idx] = (r.get("NextHop") or "", r.get("RouteMetric") or 0)
    ssids = _win_ssids()
    addrs = psutil.net_if_addrs()
    links = []
    for a in adapters:
        name = a.get("Name") or ""
        desc = a.get("InterfaceDescription") or ""
        if _looks_virtual(desc) or _looks_virtual(name):
            continue
        ip = next((x.address for x in addrs.get(name, []) if x.family == socket.AF_INET and _is_real_ipv4(x.address)), "")
        g = gw.get(a.get("ifIndex"), ("", 0))[0]
        ssid = ssids.get(name, "")
        lk = Link(
            key=name, name=name, description=desc,
            kind=_classify(name, desc, a.get("PhysicalMediaType"), ssid, g),
            ipv4=ip, gateway=g if g and g != "0.0.0.0" else "", ssid=ssid,
            mac=(a.get("MacAddress") or "").replace("-", ":"),
            link_speed=int((a.get("Speed") or 0) / 1_000_000),
            up=str(a.get("Status")).lower() == "up",
        )
        lk.has_route = bool(lk.gateway)
        links.append(lk)
    return links


# ---------------------------------------------------------------- Linux
def _linux_gateways():
    gws = {}
    try:
        with open("/proc/net/route") as f:
            next(f)
            for line in f:
                p = line.split()
                if len(p) > 2 and p[1] == "00000000":
                    gws[p[0]] = socket.inet_ntoa(int(p[2], 16).to_bytes(4, "little"))
    except Exception:
        pass
    return gws


def _linux_ssid(dev):
    out = _run(["iwgetid", "-r", dev], timeout=3).strip()
    if out:
        return out
    out = _run(["nmcli", "-t", "-g", "GENERAL.CONNECTION", "device", "show", dev], timeout=3).strip()
    return out


def _scan_linux():
    stats = psutil.net_if_stats()
    addrs = psutil.net_if_addrs()
    gws = _linux_gateways()
    links = []
    for name, st in stats.items():
        if name == "lo" or os.path.exists(f"/sys/devices/virtual/net/{name}"):
            continue
        driver = ""
        try:
            driver = os.path.basename(os.readlink(f"/sys/class/net/{name}/device/driver"))
        except OSError:
            pass
        wireless = os.path.exists(f"/sys/class/net/{name}/wireless") or os.path.exists(f"/sys/class/net/{name}/phy80211")
        ip = next((x.address for x in addrs.get(name, []) if x.family == socket.AF_INET and _is_real_ipv4(x.address)), "")
        mac = next((x.address for x in addrs.get(name, []) if x.family == psutil.AF_LINK), "")
        g = gws.get(name, "")
        ssid = _linux_ssid(name) if wireless and ip else ""
        if driver in ("rndis_host", "cdc_ether", "cdc_ncm", "ipheth"):
            kind = USB
        elif driver in ("qmi_wwan", "cdc_mbim") or name.startswith("ww"):
            kind = WWAN
        elif wireless:
            kind = _classify(name, "wireless", "802.11", ssid, g)
        else:
            kind = _classify(name, driver, "", ssid, g)
        links.append(Link(key=name, name=name, description=driver or name, kind=kind, ipv4=ip,
                          gateway=g, ssid=ssid, mac=mac, link_speed=st.speed, up=st.isup, has_route=bool(g)))
    return links


def _scan_fallback():
    stats = psutil.net_if_stats()
    addrs = psutil.net_if_addrs()
    links = []
    for name, st in stats.items():
        if _looks_virtual(name):
            continue
        ip = next((x.address for x in addrs.get(name, []) if x.family == socket.AF_INET and _is_real_ipv4(x.address)), "")
        if not ip:
            continue
        links.append(Link(key=name, name=name, kind=_classify(name, "", "", "", ""), ipv4=ip,
                          link_speed=st.speed, up=st.isup, has_route=True))
    return links


def probe(link, timeout=2.5):
    """TCP-connect through the given connection to check real internet access."""
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53), ("9.9.9.9", 443)):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            bind_socket(s, link)
            t = time.perf_counter()
            s.connect((host, port))
            return True, (time.perf_counter() - t) * 1000
        except OSError:
            continue
        finally:
            s.close()
    return False, None


def _ipv6_of(addrs, name):
    out = []
    for x in addrs.get(name, []):
        if x.family == socket.AF_INET6:
            a = x.address.split("%")[0]
            try:
                ip = ipaddress.IPv6Address(a)
            except ValueError:
                continue
            if not (ip.is_link_local or ip.is_loopback):
                out.append(a)
    return tuple(out)


def scan():
    links = None
    if IS_WIN:
        links = _scan_windows()
    elif IS_LINUX:
        links = _scan_linux()
    if links is None:
        links = _scan_fallback()
    addrs = psutil.net_if_addrs()
    for l in links:
        l.ipv6 = _ipv6_of(addrs, l.key)
    candidates = [l for l in links if l.up and l.ipv4 and l.has_route]
    if candidates:
        with ThreadPoolExecutor(max_workers=len(candidates)) as ex:
            for l, (ok, lat) in zip(candidates, ex.map(probe, candidates)):
                l.online, l.latency = ok, lat
    order = {ETHERNET: 0, WIFI: 1, HOTSPOT: 2, USB: 3, WWAN: 4, BLUETOOTH: 5, OTHER: 6}
    links.sort(key=lambda l: (not l.usable, not l.up, order.get(l.kind, 9), l.name))
    return links


class LinkMonitor:
    """Re-scans connections in the background so new links are picked up live."""

    def __init__(self, interval=6.0):
        self.interval = interval
        self._links = []
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self.version = 0
        self.ready = threading.Event()
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        last_sig = None
        while True:
            try:
                links = scan()
                sig = [(l.key, l.ipv4, l.status, l.kind, l.ssid) for l in links]
                with self._lock:
                    old = {l.key: l.latency for l in self._links}
                    self._links = links
                    if sig != last_sig or any(old.get(l.key) != l.latency for l in links):
                        self.version += 1
                    last_sig = sig
            except Exception:
                pass
            self.ready.set()
            self._wake.wait(self.interval)
            self._wake.clear()

    def rescan(self):
        self._wake.set()

    def links(self):
        with self._lock:
            return list(self._links)


class NicMeter:
    """Live per-adapter receive/send rate from the OS counters."""

    def __init__(self):
        self._last = psutil.net_io_counters(pernic=True)
        self._t = time.monotonic()
        self.rates = {}

    def sample(self):
        now = psutil.net_io_counters(pernic=True)
        t = time.monotonic()
        dt = max(t - self._t, 1e-3)
        rates = {}
        for k, c in now.items():
            p = self._last.get(k)
            if p:
                rates[k] = (max(0, c.bytes_recv - p.bytes_recv) / dt, max(0, c.bytes_sent - p.bytes_sent) / dt)
        self._last, self._t, self.rates = now, t, rates
        return rates

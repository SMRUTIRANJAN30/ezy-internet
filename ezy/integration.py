"""Desktop integration: open magnet links / .torrent files with Ezy Internet, and find the
browser-extension folder. Registration is per user only (no admin rights needed)."""

import os
import subprocess
import sys

IS_WIN = sys.platform.startswith("win")
FROZEN = getattr(sys, "frozen", False)


def app_dir():
    if FROZEN:
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def app_command():
    """Command line that starts Ezy Internet (without the %1 argument)."""
    if FROZEN:
        return f'"{sys.executable}"'
    py = sys.executable
    if IS_WIN:
        w = os.path.join(os.path.dirname(py), "pythonw.exe")
        py = w if os.path.exists(w) else py
    return f'"{py}" "{os.path.join(app_dir(), "main.py")}"'


def extension_dir():
    for d in (os.path.join(app_dir(), "browser_extension"),
              os.path.join(app_dir(), "_internal", "browser_extension")):
        if os.path.isdir(d):
            return d
    return os.path.join(app_dir(), "browser_extension")


def _icon_path():
    if FROZEN and IS_WIN:
        return sys.executable + ",0"
    return os.path.join(app_dir(), "assets", "ezy.ico" if IS_WIN else "ezy.png")


def register_handlers():
    """Make Ezy Internet open magnet: links and .torrent files. Returns a message for the user."""
    if IS_WIN:
        return _register_windows()
    return _register_linux()


def _register_windows():
    import winreg
    cmd = app_command() + ' "%1"'
    root = winreg.HKEY_CURRENT_USER

    def put(path, value=None, **named):
        k = winreg.CreateKey(root, "Software\\Classes\\" + path)
        if value is not None:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, value)
        for n, v in named.items():
            winreg.SetValueEx(k, n.replace("_", " "), 0, winreg.REG_SZ, v)
        winreg.CloseKey(k)

    put("magnet", "URL:Magnet link", URL_Protocol="")
    put("magnet\\DefaultIcon", _icon_path())
    put("magnet\\shell\\open\\command", cmd)
    put("EzyInternet.torrent", "Torrent file")
    put("EzyInternet.torrent\\DefaultIcon", _icon_path())
    put("EzyInternet.torrent\\shell\\open\\command", cmd)
    put(".torrent", "EzyInternet.torrent", Content_Type="application/x-bittorrent")
    put(".torrent\\OpenWithProgids")
    k = winreg.CreateKey(root, "Software\\Classes\\.torrent\\OpenWithProgids")
    winreg.SetValueEx(k, "EzyInternet.torrent", 0, winreg.REG_NONE, b"")
    winreg.CloseKey(k)
    try:   # tell Explorer that file associations changed
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    except Exception:
        pass
    if magnet_locked_by_windows():
        open_default_apps()
        return ("Almost done. Windows protects the choice of magnet-link app, so it must be confirmed by you: in the "
                "Default apps window that just opened, search for “MAGNET” and choose Ezy Internet.")
    return ("Done. Magnet links now open in Ezy Internet. If .torrent files still open in another app, "
            "right-click one > Open with > Choose another app > Ezy Internet > Always.")


def _register_linux():
    apps = os.path.expanduser("~/.local/share/applications")
    os.makedirs(apps, exist_ok=True)
    exec_cmd = app_command().replace('"', "") if not FROZEN else sys.executable
    with open(os.path.join(apps, "ezyinternet.desktop"), "w") as f:
        f.write("[Desktop Entry]\nName=Ezy Internet\nComment=Multi-connection download manager\n"
                f"Exec={exec_cmd} %u\nIcon={_icon_path()}\nType=Application\nCategories=Network;FileTransfer;\n"
                "MimeType=x-scheme-handler/magnet;application/x-bittorrent;\n")
    for mime in ("x-scheme-handler/magnet", "application/x-bittorrent"):
        try:
            subprocess.run(["xdg-mime", "default", "ezyinternet.desktop", mime], timeout=10, check=False)
        except Exception:
            pass
    try:
        subprocess.run(["update-desktop-database", apps], timeout=10, check=False)
    except Exception:
        pass
    return "Done. Magnet links and .torrent files now open in Ezy Internet."


def handlers_registered():
    if IS_WIN:
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Software\\Classes\\magnet\\shell\\open\\command")
            v = winreg.QueryValueEx(k, "")[0]
            winreg.CloseKey(k)
            return app_command() in v
        except OSError:
            return False
    return os.path.exists(os.path.expanduser("~/.local/share/applications/ezyinternet.desktop"))


# ---------------------------------------------------------------- Windows: keep Wi-Fi on next to other links
# Windows' "Minimize the number of simultaneous connections" rule (on by default) disconnects Wi-Fi as soon as a
# wired-looking link (Ethernet, phone USB tethering) has internet. Ezy cannot use a link Windows has switched off.
WCM_KEY = r"SOFTWARE\Policies\Microsoft\Windows\WcmSvc\GroupPolicy"


def wifi_policy():
    """fMinimizeConnections value, or None when not set (Windows then minimizes connections)."""
    if not sys.platform.startswith("win"):
        return 0
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, WCM_KEY) as k:
            return int(winreg.QueryValueEx(k, "fMinimizeConnections")[0])
    except OSError:
        return None


def wifi_dropped_by_windows(links):
    """True when a Wi-Fi adapter is off while another link has internet and Windows' rule is active."""
    from . import netinfo
    if not sys.platform.startswith("win") or wifi_policy() == 0:
        return False
    wifi_off = [l for l in links if l.kind == netinfo.WIFI and not l.usable]
    others_on = [l for l in links if l.kind != netinfo.WIFI and l.usable]
    return bool(wifi_off and others_on)


def last_wifi_profile():
    """Name of the Wi-Fi profile this PC connected to most recently (from the WLAN event log)."""
    ps = ("Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-WLAN-AutoConfig/Operational';Id=8001} "
          "-MaxEvents 1 | ForEach-Object { ([xml]$_.ToXml()).Event.EventData.Data | "
          "Where-Object Name -eq 'ProfileName' | ForEach-Object '#text' }")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=15,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
        return out.splitlines()[-1].strip() if out else ""
    except Exception:
        return ""


def _elevated(cmd):
    """Run one cmd.exe line as administrator (Windows shows its permission prompt). True if it ran."""
    arg = cmd.replace("'", "''")
    ps = f"try {{ $p = Start-Process cmd.exe -Verb RunAs -Wait -PassThru -WindowStyle Hidden -ArgumentList '/c {arg}'; exit $p.ExitCode }} catch {{ exit 1223 }}"
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=180,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.returncode == 0


def keep_wifi_connected():
    """Turn the rule off (asks for admin permission) and reconnect Wi-Fi. Returns a message for the user."""
    profile = last_wifi_profile()
    ok = _elevated(f'reg add "HKLM\\{WCM_KEY}" /v fMinimizeConnections /t REG_DWORD /d 0 /f '
                   '& gpupdate /target:computer /force')
    if not ok or wifi_policy() != 0:
        return False, "Not changed: administrator permission was not given."
    if profile:
        subprocess.run(["netsh", "wlan", "connect", f"name={profile}"], capture_output=True, timeout=20,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return True, (f"Done. Windows will now keep Wi-Fi connected together with your other connections. "
                      f"Reconnecting to “{profile}”… it joins the download automatically in a few seconds.")
    return True, ("Done. Windows will now keep Wi-Fi connected together with your other connections. "
                  "Click your Wi-Fi network in the Windows taskbar to connect it again.")


def restore_wifi_rule():
    """Undo: give the decision back to Windows' default."""
    ok = _elevated(f'reg delete "HKLM\\{WCM_KEY}" /v fMinimizeConnections /f & gpupdate /target:computer /force')
    return ok, ("Windows' default rule is back." if ok else "Not changed: administrator permission was not given.")


# ---------------------------------------------------------------- which app opens magnet links now?
KNOWN_APPS = {"btweb": "BitTorrent Web", "bittorrent": "BitTorrent", "utorrent": "µTorrent", "utweb": "µTorrent Web",
              "qbittorrent": "qBittorrent", "transmission-qt": "Transmission", "deluge": "Deluge", "tixati": "Tixati",
              "biglybt": "BiglyBT", "vuze": "Vuze", "idman": "Internet Download Manager", "fdm": "Free Download Manager"}


def _reg_default(hive, path):
    import winreg
    try:
        with winreg.OpenKey(hive, path) as k:
            return winreg.QueryValueEx(k, "")[0]
    except OSError:
        return ""


def _user_choice():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations"
                                                      r"\UrlAssociations\magnet\UserChoice") as k:
            return winreg.QueryValueEx(k, "ProgId")[0]
    except OSError:
        return ""


def magnet_owner():
    """(is_ours, app name) for whatever opens magnet: links now. Name is '' when nothing is registered."""
    if not IS_WIN:
        try:
            out = subprocess.run(["xdg-mime", "query", "default", "x-scheme-handler/magnet"], capture_output=True,
                                 text=True, timeout=5).stdout.strip()
        except Exception:
            out = ""
        return out == "ezyinternet.desktop", out.replace(".desktop", "")
    import winreg
    pid = _user_choice()
    cmd = (_reg_default(winreg.HKEY_CLASSES_ROOT, pid + r"\shell\open\command") if pid and pid.lower() != "magnet"
           else _reg_default(winreg.HKEY_CLASSES_ROOT, r"magnet\shell\open\command"))
    if not cmd:
        return False, ""
    if app_command() in cmd:
        return True, "Ezy Internet"
    import re
    m = re.search(r'([^\\/"]+)\.exe', cmd, re.I)      # works with and without quotes around the path
    exe = m.group(1) if m else cmd.split()[0]
    return False, KNOWN_APPS.get(exe.lower(), exe)


def magnet_locked_by_windows():
    """Windows 10/11 keeps a protected 'UserChoice' for magnet links that apps cannot change themselves."""
    return IS_WIN and bool(_user_choice()) and _user_choice().lower() not in ("magnet", "ezyinternet.magnet")


def open_default_apps():
    if IS_WIN:
        os.startfile("ms-settings:defaultapps")

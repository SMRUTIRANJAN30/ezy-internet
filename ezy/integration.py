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

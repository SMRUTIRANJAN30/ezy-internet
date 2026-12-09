"""Auto-update.

The app reads a small JSON "manifest" from the address in Settings > Updates, for example
a file on GitHub (raw) or any web server:

  {"version": "1.3.0", "notes": "What changed",
   "windows": {"url": "https://.../EzyInternet-Setup-1.3.0.exe", "sha256": "..."},
   "linux":   {"url": "https://.../EzyInternet-1.3.0-x86_64.AppImage", "sha256": "..."}}

tools/make_update_manifest.py writes this file for a new release. Downloads must use HTTPS
(plain http only for 127.0.0.1 testing) and are refused unless their SHA-256 matches the manifest.
This protects against broken or swapped files on the download server; it is NOT a replacement for
code signing (see SECURITY_REVIEW.md)."""

import hashlib
import os
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlparse

import requests

from . import APP_VERSION

PLATFORM = "windows" if sys.platform.startswith("win") else "linux"


def parse_version(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:4]) or (0,)


def is_newer(remote, local=APP_VERSION):
    return parse_version(remote) > parse_version(local)


def _safe_url(u):
    p = urlparse(u or "")
    return p.scheme == "https" or (p.scheme == "http" and p.hostname in ("127.0.0.1", "localhost"))


def check(manifest_url, timeout=10):
    """Returns (info dict or None, message)."""
    if not manifest_url:
        return None, "No update address is set."
    if not _safe_url(manifest_url):
        return None, "The update address must start with https://"
    r = requests.get(manifest_url, timeout=timeout, headers={"User-Agent": f"EzyInternet/{APP_VERSION}"})
    r.raise_for_status()
    m = r.json()
    ver = str(m.get("version", ""))
    pkg = m.get(PLATFORM) or {}
    if not ver or not pkg.get("url") or not re.fullmatch(r"[0-9a-fA-F]{64}", pkg.get("sha256", "")):
        return None, "The update file is incomplete (needs version, url and sha256)."
    if not _safe_url(pkg["url"]):
        return None, "The update download must use https://"
    if not is_newer(ver):
        return None, f"You have the latest version ({APP_VERSION})."
    return {"version": ver, "notes": m.get("notes", ""), "url": pkg["url"], "sha256": pkg["sha256"].lower()}, \
        f"Version {ver} is available."


def download(info, progress=None, folder=None):
    """Download the update and check its SHA-256. Returns the file path; raises on any mismatch."""
    folder = folder or tempfile.mkdtemp(prefix="ezy-update-")
    name = os.path.basename(urlparse(info["url"]).path) or "EzyInternet-update"
    path = os.path.join(folder, name)
    h = hashlib.sha256()
    with requests.get(info["url"], stream=True, timeout=(10, 60)) as r:
        r.raise_for_status()
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        with open(path, "wb") as f:
            for chunk in r.iter_content(256 * 1024):
                f.write(chunk)
                h.update(chunk)
                got += len(chunk)
                if progress and total:
                    progress(got / total)
    if h.hexdigest() != info["sha256"]:
        os.remove(path)
        raise ValueError("The downloaded update does not match its checksum, so it was deleted and NOT installed.")
    return path


def install(path):
    """Start the installer (Windows) or show the new AppImage (Linux). The caller then quits the app."""
    if PLATFORM == "windows":
        subprocess.Popen([path, "/SILENT", "/CLOSEAPPLICATIONS", "/RESTARTAPPLICATIONS"])
    else:
        os.chmod(path, 0o755)
        subprocess.Popen(["xdg-open", os.path.dirname(path)])

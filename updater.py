"""
Update system: website (clipcutstudio.co/cloakbrowser) se naya
installer download kar ke usi par install karta hai.

  1. version.json check: {"version", "file", "sha256", "size", "notes"}
  2. Nayi version ho to installer %TEMP% me download, size + SHA-256 check
  3. App khud band hoti hai, installer chup chaap chalta hai aur app dobara kholta hai

Installer sirf CloakBrowser.exe badalta hai. Profiles, logins, cookies aur VPN
key data folder me hain, installer unhein haath nahi lagata.
"""

import hashlib
import json
import os
import re
import sys
import tempfile
import urllib.request
from pathlib import Path

from i18n import lang, tr

APP_VERSION = "1.5.0"   # kai VPN: WireGuard, OpenVPN, VPN Gate, Tor

UPDATE_BASE = "https://clipcutstudio.co/cloakbrowser/"


def _open(name: str):
    h = {"User-Agent": f"CloakBrowser/{APP_VERSION}", "Cache-Control": "no-cache"}
    return urllib.request.urlopen(urllib.request.Request(UPDATE_BASE + name, headers=h),
                                  timeout=30)


def _newer(a: str, b: str) -> bool:
    def t(v):
        return [int(x) for x in re.findall(r"\d+", v or "0")]
    return t(a) > t(b)


def check_for_update():
    """Nayi version ki maloomat (dict), ya None agar yehi latest hai."""
    with _open("version.json") as r:
        info = json.loads(r.read().decode("utf-8"))
    return info if _newer(info.get("version", ""), APP_VERSION) else None


def notes(info: dict) -> str:
    """Naya kya hai, app ki zaban me."""
    return (info.get("notes_en") if lang() == "en" else "") or info.get("notes", "")


def download_update(info: dict, progress=None, cancelled=None):
    """Installer download + check. Path wapas, cancel ho to None."""
    name = info["file"]
    if not re.fullmatch(r"[A-Za-z0-9._-]+\.exe", name):
        raise RuntimeError(tr("version.json me file ka naam ghalat hai."))
    d = Path(tempfile.gettempdir()) / "CloakBrowser-Update"
    d.mkdir(parents=True, exist_ok=True)
    dest, part = d / name, d / (name + ".part")
    total, got, sha = int(info["size"]), 0, hashlib.sha256()
    with _open(name) as r, open(part, "wb") as f:
        while chunk := r.read(256 * 1024):
            if cancelled and cancelled():
                break
            f.write(chunk)
            sha.update(chunk)
            got += len(chunk)
            if progress:
                progress(min(100, int(got * 100 / total)))
    if cancelled and cancelled():
        part.unlink(missing_ok=True)
        return None
    if got != total or sha.hexdigest() != info["sha256"].lower():
        part.unlink(missing_ok=True)
        raise RuntimeError(tr("Download adhoora ya kharab aaya. Dobara koshish karein."))
    os.replace(part, dest)
    return str(dest)


def start_installer(setup: str) -> None:
    """Installer chalao. Wo app ke band hone ka intezar karta hai, phir exe badal kar
    app dobara kholta hai. Is ke foran baad app band karni hai."""
    if not getattr(sys, "frozen", False):
        raise RuntimeError(tr("Update sirf installed app (exe) me chalta hai."))
    import ctypes
    app = Path(sys.executable).resolve().parent
    args = "/SILENT /NORESTART /RELAUNCH=1"
    if not (app / "unins000.exe").exists():
        # bina installer wali copy (exe ke sath 'data' folder): isi jagah update,
        # taake us ka data wahin rahe
        args += f' /CURRENTUSER /DIR="{app}"'
    # PyInstaller ke variables nayi app ko purane temp folder par na bhej dein
    for k in list(os.environ):
        if k.startswith("_PYI_") or k == "_MEIPASS2":
            os.environ.pop(k)
    os.environ["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    sh = ctypes.windll.shell32.ShellExecuteW
    sh.restype = ctypes.c_void_p
    rc = sh(None, "open", setup, args, str(Path(setup).parent), 1) or 0
    if rc <= 32:
        raise RuntimeError(tr("Installer nahi chala (code {0}).", rc))

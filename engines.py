"""
Zaroori programs khud download/install karna:

  wireproxy WireGuard ke liye              (github.com/pufferffish/wireproxy, ISC; exe me pehle se)
  sing-box  OpenVPN aur VPN Gate ke liye   (github.com/SagerNet/sing-box, GPL-3.0)
  tor       Tor locations ke liye          (torproject.org, BSD)
  ego lite  browser jis me profiles khulti hain (lite.ego.app)

Pehli dafa zaroorat par download hote hain, data/bin/ me rehte hain. In
ka SHA-256 yahan likha hai; ek byte bhi alag ho to file istemal nahi hoti. ego lite ka
installer badalta rehta hai, is liye us par company ka Windows signature check hota hai.
"""

import hashlib
import os
import shutil
import subprocess
import tarfile
import tempfile
import threading
import urllib.request
import zipfile
from pathlib import Path

from profiles import DATA_DIR
from i18n import tr

BIN = DATA_DIR / "bin"

_SB = "sing-box-1.14.10-windows-amd64"
_TOR = "16.0.4/tor-expert-bundle-windows-x86_64-16.0.4.tar.gz"
ENGINES = {
    "wireproxy": {
        "title": "wireproxy", "dir": "wireproxy-1.1.3", "exe": "wireproxy.exe",
        "urls": ["https://github.com/pufferffish/wireproxy/releases/download/v1.1.3/"
                 "wireproxy_windows_amd64.tar.gz"],
        "sha256": "bce041ea9fe0f8a3351301dcbe29cdf6a523bb25cf9c62f17ebb5699a8051d0f",
        "files": {"wireproxy.exe": "wireproxy.exe"}},
    "singbox": {
        "title": "sing-box", "dir": "sing-box-1.14.10", "exe": "sing-box.exe",
        "urls": [f"https://github.com/SagerNet/sing-box/releases/download/v1.14.10/{_SB}.zip"],
        "sha256": "d7511909646e200c4e37ca518755d9c111d890eb41db7314e88c92c5f8005a77",
        "files": {f"{_SB}/sing-box.exe": "sing-box.exe",
                  f"{_SB}/libcronet.dll": "libcronet.dll", f"{_SB}/LICENSE": "LICENSE"}},
    "tor": {
        "title": "Tor", "dir": "tor-16.0.4", "exe": "tor.exe",
        "urls": [f"https://dist.torproject.org/torbrowser/{_TOR}",
                 f"https://archive.torproject.org/tor-package-archive/torbrowser/{_TOR}"],
        "sha256": "a604c095282582fb7a466a47c945715f0ea148cbe8bbfe71a070970c702dbbd9",
        "files": {"tor/tor.exe": "tor.exe", "data/geoip": "geoip",
                  "data/geoip6": "geoip6", "docs/tor.txt": "LICENSE"}},
}
EGO_URL = "https://cdn.ego.app/setup/windows/x64/egoliteSetup.exe"
EGO_SIGNER = "O=CITRO LABS PTE. LIMITED"

status = ""             # GUI yahan se "Tor download ho raha hai: 40%" dikhati hai
_locks = {n: threading.Lock() for n in ENGINES}


class Cancelled(Exception):
    pass


def _download(url: str, dest: Path, progress=None, cancelled=None) -> str:
    """File lao, SHA-256 wapas. Internet beech me ruke to 3 dafa koshish."""
    for left in (2, 1, 0):
        try:
            return _fetch(url, dest, progress, cancelled)
        except OSError:
            if not left:
                raise


def _fetch(url: str, dest: Path, progress, cancelled) -> str:
    sha, got = hashlib.sha256(), 0
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        while chunk := r.read(256 * 1024):
            if cancelled and cancelled():
                raise Cancelled()
            f.write(chunk)
            sha.update(chunk)
            got += len(chunk)
            if progress and total:
                progress(min(100, got * 100 // total))
        if total and got != total:
            raise OSError(tr("download adhoora raha"))
    return sha.hexdigest()


def path_of(name: str) -> Path:
    e = ENGINES[name]
    return BIN / e["dir"] / e["exe"]


def ensure(name: str) -> Path:
    """Program mojood na ho to download + check + nikaalo. exe ka path wapas."""
    global status
    exe, e = path_of(name), ENGINES[name]
    if exe.is_file():
        return exe
    with _locks[name]:
        if exe.is_file():
            return exe
        BIN.mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix="dl_", dir=BIN))
        try:
            pkg, err = tmp / "pkg", None

            def show(p):
                global status
                status = tr("{0} pehli dafa download ho raha hai: {1}%", e['title'], p)

            for url in e["urls"]:
                show(0)
                try:
                    if _download(url, pkg, show) == e["sha256"]:
                        err = None
                        break
                    err = tr("file asli nahi nikli (SHA-256 alag hai)")
                except OSError as x:
                    err = str(x)
            if err:
                raise RuntimeError(tr("{0} download nahi hua: {1}\nInternet check kar "
                                      "ke dobara koshish karein.", e['title'], err))
            out = tmp / "out"
            out.mkdir()
            if zipfile.is_zipfile(pkg):
                with zipfile.ZipFile(pkg) as z:
                    for src, dst in e["files"].items():
                        with z.open(src) as a, open(out / dst, "wb") as b:
                            shutil.copyfileobj(a, b)
            else:
                with tarfile.open(pkg) as t:
                    for src, dst in e["files"].items():
                        with t.extractfile(src) as a, open(out / dst, "wb") as b:
                            shutil.copyfileobj(a, b)
            shutil.rmtree(exe.parent, ignore_errors=True)
            os.replace(out, exe.parent)
        finally:
            status = ""
            shutil.rmtree(tmp, ignore_errors=True)
    return exe


# ---- ego lite ------------------------------------------------------------------
def _signed_by(path: Path, who: str) -> bool:
    ps = ("$s=Get-AuthenticodeSignature -LiteralPath $env:CB_FILE;"
          "\"$($s.Status)|$($s.SignerCertificate.Subject)\"")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                       env=dict(os.environ, CB_FILE=str(path)), capture_output=True,
                       text=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
    st, _, subject = r.stdout.strip().partition("|")
    return st == "Valid" and who in subject


def download_ego(progress=None, cancelled=None) -> str:
    """ego lite ka asal installer lao aur us ka signature check karo."""
    d = Path(tempfile.gettempdir()) / "CloakBrowser-Setup"
    d.mkdir(parents=True, exist_ok=True)
    dest = d / "egoliteSetup.exe"
    _download(EGO_URL, dest, progress, cancelled)
    if not _signed_by(dest, EGO_SIGNER):
        dest.unlink(missing_ok=True)
        raise RuntimeError(tr("ego lite ke installer par asli company ka signature nahi "
                              "mila, is liye nahi chalaya."))
    return str(dest)

"""
Profile store aur per-profile fingerprint generator.

Har profile ki fingerprint values EK dafa random generate ho kar profiles.json
me SAVE hoti hain. Jab bhi wo profile launch ho, wahi consistent fingerprint
use hota hai (aaj kuch, kal kuch -> ye ban ka reason banta hai, isliye pin karte hain).
Do profiles ki values kabhi match na karein isliye har profile ka apna random set.
"""

import json
import os
import random
import sys
import uuid
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Optional


def _dir_writable(d: Path) -> bool:
    try:
        d.mkdir(parents=True, exist_ok=True)
        t = d / ".wtest"
        t.write_text("x", encoding="utf-8")
        t.unlink()
        return True
    except Exception:
        return False


def _app_dir() -> Path:
    """Data folder ki base location:
       - dev: project root
       - portable exe (writable folder me): exe ke bagal 'data'
       - installed exe (Program Files, non-writable): %LOCALAPPDATA%\\CloakBrowser
    """
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        # agar exe ke bagal likha ja sakta hai -> portable mode
        if (exe_dir / "data").exists() or _dir_writable(exe_dir):
            return exe_dir
        # warna installed -> LocalAppData (writable)
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(exe_dir)
        return Path(base) / "CloakBrowser"
    return Path(__file__).resolve().parent


# ---- App data locations (portable: exe ke sath wale folder me) --------------
APP_DIR = _app_dir()
DATA_DIR = APP_DIR / "data"
PROFILES_DIR = DATA_DIR / "profiles"          # har profile ka isolated browser data
PROFILES_JSON = DATA_DIR / "profiles.json"    # metadata + saved fingerprints

DATA_DIR.mkdir(parents=True, exist_ok=True)
PROFILES_DIR.mkdir(parents=True, exist_ok=True)


# ---- Fingerprint pools ------------------------------------------------------
# Realistic combos; OS ke hisaab se screen sizes match karte hain.
# Naye profiles hamesha Windows: browser asal me Windows par chalta hai, Mac/Linux
# batane par fonts waghera se farq pakda ja sakta hai. (Dialog se ab bhi badal sakte hain.)
_OS_CHOICES = ["windows"]

_SCREENS = [
    (1920, 1080), (1536, 864), (1366, 768), (1440, 900),
    (1600, 900), (2560, 1440), (1280, 720), (1680, 1050),
]

# Sirf English variants — proxy chahe kisi bhi mulk ka ho, browser ki
# language hamesha English rahegi (FB English me khulega). Timezone/geo
# proxy ke hisaab se match hota rahega (geoip=True) — sirf language English.
_LOCALES = [
    "en-US", "en-GB", "en-CA", "en-AU",
]

# Proxy type labels (sirf pehchan ke liye — connection ip:port se hota hai)
PROXY_TYPES = ["ISP", "IPv4", "IPv6", "Mobile", "Residential", "None"]


def parse_proxy(raw: str) -> tuple[str, str, str]:
    """
    Kisi bhi common proxy format ko (server, user, pass) me todta hai.
    Supported:
        ip:port
        ip:port:user:pass
        user:pass@ip:port
        http://ip:port            socks5://ip:port
        http://user:pass@ip:port
        http://ip:port:user:pass
    Return: ("scheme://ip:port", user, pass). Galat/khali -> ("", "", "").
    """
    s = (raw or "").strip()
    if not s:
        return "", "", ""

    scheme = "http"
    if "://" in s:
        scheme, s = s.split("://", 1)
        scheme = scheme.lower().strip() or "http"

    user = pw = ""

    # user:pass@ip:port
    if "@" in s:
        creds, hostport = s.rsplit("@", 1)
        if ":" in creds:
            user, pw = creds.split(":", 1)
        else:
            user = creds
        host_parts = hostport.split(":")
    else:
        host_parts = s.split(":")

    # ip:port:user:pass  (ya sirf ip:port)
    if not user and len(host_parts) >= 4:
        ip, port, user, pw = host_parts[0], host_parts[1], host_parts[2], ":".join(host_parts[3:])
    elif len(host_parts) >= 2:
        ip, port = host_parts[0], host_parts[1]
    else:
        return "", "", ""  # port nahi -> invalid

    ip = ip.strip()
    port = port.strip()
    if not ip or not port.isdigit():
        return "", "", ""

    return f"{scheme}://{ip}:{port}", user.strip(), pw.strip()


@dataclass
class Profile:
    id: str
    name: str
    # ---- Proxy ----
    proxy_server: str = ""      # e.g. "http://ip:port"  ya  "socks5://ip:port"
    proxy_user: str = ""
    proxy_pass: str = ""
    proxy_type: str = "ISP"     # IPv4 / ISP / Mobile / Residential (sirf label)
    # ---- Surfshark VPN location (on ho to upar wali proxy ki jagah ye lagti hai) ----
    vpn_mode: str = "off"       # off / auto / manual
    vpn_location: str = ""      # vpn.py: Location.key
    # ---- Custom location (khali = proxy/VPN IP se auto) ----
    custom_lat: str = ""        # e.g. "40.7128"
    custom_lon: str = ""        # e.g. "-74.0060"
    custom_tz: str = ""         # e.g. "America/New_York"
    # ---- IP fraud score (aakhri check ka result) ----
    fraud_score: int = -1       # 0-100, -1 = check nahi hua
    fraud_ip: str = ""
    fraud_info: str = ""        # e.g. "VPN · M247 · Germany"
    # ---- Fingerprint (ek dafa generate, phir pinned) ----
    device: str = "desktop"        # desktop / android / iphone
    os: str = "windows"
    locale: str = "en-US"          # hamesha English (proxy location se independent)
    screen_w: int = 1920
    screen_h: int = 1080
    # WebRTC leak block (proxy ke bawajood real IP na jaye)
    block_webrtc: bool = True
    # Human jaisa mouse/typing movement (legacy, ab use nahi)
    humanize: bool = True
    # ---- Chromium fingerprint (pinned per profile) ----
    user_agent: str = ""
    timezone: str = ""
    webgl_vendor: str = ""
    webgl_renderer: str = ""
    hw_concurrency: int = 8
    device_memory: int = 8

    @property
    def data_dir(self) -> str:
        d = PROFILES_DIR / self.id
        d.mkdir(parents=True, exist_ok=True)
        return str(d)

    def custom_geo(self):
        """(lat, lon) agar sahi custom values di gayi hon, warna None."""
        try:
            lat, lon = float(self.custom_lat), float(self.custom_lon)
        except (TypeError, ValueError):
            return None
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return lat, lon
        return None

    @property
    def uses_vpn(self) -> bool:
        return self.vpn_mode in ("auto", "manual") and bool(self.vpn_location)

    def proxy_dict(self) -> Optional[dict]:
        if not self.proxy_server.strip():
            return None
        p = {"server": self.proxy_server.strip()}
        if self.proxy_user.strip():
            p["username"] = self.proxy_user.strip()
        if self.proxy_pass.strip():
            p["password"] = self.proxy_pass.strip()
        return p


def new_fingerprint() -> dict:
    """Ek fresh random (par realistic) fingerprint set (OS/locale/screen + Chromium)."""
    import chromium_fp
    w, h = random.choice(_SCREENS)
    os_name = random.choice(_OS_CHOICES)
    locale = random.choice(_LOCALES)
    fp = {"os": os_name, "locale": locale, "screen_w": w, "screen_h": h}
    fp.update(chromium_fp.generate(os_name, locale))
    return fp


def apply_device_fp(p: Profile) -> None:
    """Profile ke device (desktop/android/iphone) ke hisaab se naya fingerprint
    generate kar ke set karo (device change / naya profile par)."""
    import chromium_fp
    fp = chromium_fp.generate(p.os, p.locale, getattr(p, "device", "desktop"))
    p.user_agent = fp["user_agent"]
    p.timezone = fp["timezone"]
    p.webgl_vendor = fp["webgl_vendor"]
    p.webgl_renderer = fp["webgl_renderer"]
    p.hw_concurrency = fp["hw_concurrency"]
    p.device_memory = fp["device_memory"]
    if "screen_w" in fp:      # mobile screen chhoti hoti hai
        p.screen_w = fp["screen_w"]
        p.screen_h = fp["screen_h"]


def ensure_chromium_fp(p: Profile) -> bool:
    """Purani profile me Chromium fingerprint fields na hon to ek dafa generate.
    Return True agar kuch change hua (save karna hoga)."""
    if p.user_agent and p.webgl_renderer:
        return False
    apply_device_fp(p)
    return True


def make_profile(name: str) -> Profile:
    fp = new_fingerprint()
    return Profile(
        id=uuid.uuid4().hex[:12],
        name=name.strip() or "Profile",
        **fp,
    )


# ---- Persistence ------------------------------------------------------------
def load_profiles() -> list[Profile]:
    if not PROFILES_JSON.exists():
        return []
    try:
        raw = json.loads(PROFILES_JSON.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    out = []
    changed = False
    for item in raw:
        # sirf known fields lein (agar json purana ho)
        known = {k: item.get(k) for k in Profile.__dataclass_fields__ if k in item}
        try:
            p = Profile(**known)
        except TypeError:
            continue
        if ensure_chromium_fp(p):      # purani profile -> Chromium fp de do
            changed = True
        out.append(p)
    if changed:
        try:
            save_profiles(out)
        except Exception:
            pass
    return out


def save_profiles(profiles: list[Profile]) -> None:
    data = [asdict(p) for p in profiles]
    PROFILES_JSON.write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
    )

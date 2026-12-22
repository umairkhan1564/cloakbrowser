"""
IP fraud score: profile ki proxy / VPN location ka exit IP kitna "risky"
dikhta hai (FB jaisi sites yahi dekhti hain).

- Saari requests ussi proxy/tunnel ke andar se jati hain -> aap ka asal IP in
  services ko nahi jata.
- Score: proxycheck.io ka risk (0-100). Woh na mile to ip-api.com ke
  proxy/hosting flags se andaza.
- Ek IP ka result 12 ghante cache (data/ip_scores.json) — free limits bachane ke liye.
"""

import json
import threading
import time

from profiles import DATA_DIR
from i18n import tr

CACHE_FILE = DATA_DIR / "ip_scores.json"
CACHE_TTL = 12 * 3600
_lock = threading.Lock()


def _load_cache() -> dict:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_cache(c: dict) -> None:
    try:
        CACHE_FILE.write_text(json.dumps(c, indent=1), encoding="utf-8")
    except Exception:
        pass


def rating(risk) -> str:
    if risk is None:
        return "?"
    if risk <= 33:
        return "Low"
    if risk <= 66:
        return "Medium"
    return "High"


def badge(res: dict) -> str:
    """Chhota text: '✅ 12/100 Low' / '⚠ 50/100' / '❌ 80/100 High'."""
    r = res.get("risk")
    if r is None:
        return tr("❔ score nahi mila")
    icon = {"Low": "✅", "Medium": "⚠", "High": "❌"}[rating(r)]
    return f"{icon} {r}/100 {rating(r)}"


def _lookup(session, timeout=8) -> dict:
    """session ki proxy ke through: exit IP + reputation."""
    ip = session.get("https://api64.ipify.org?format=json", timeout=timeout).json()["ip"]

    with _lock:
        cache = _load_cache()
        hit = cache.get(ip)
    if hit and time.time() - hit.get("ts", 0) < CACHE_TTL:
        return hit

    res = {"ip": ip, "risk": None, "type": "", "isp": "", "country": "",
           "city": "", "proxy": None, "hosting": None, "mobile": None,
           "source": "", "ts": time.time()}

    # 1) ip-api: ISP / proxy / hosting / mobile flags
    try:
        d = session.get(
            f"http://ip-api.com/json/{ip}?fields=status,country,city,isp,org,"
            "proxy,hosting,mobile", timeout=timeout).json()
        if d.get("status") == "success":
            res.update(isp=d.get("isp") or d.get("org") or "",
                       country=d.get("country", ""), city=d.get("city", ""),
                       proxy=d.get("proxy"), hosting=d.get("hosting"),
                       mobile=d.get("mobile"))
    except Exception:
        pass

    # 2) proxycheck.io: risk score 0-100 (free, bina key ~100 checks/din)
    try:
        d = session.get(f"https://proxycheck.io/v2/{ip}?vpn=1&asn=1&risk=1",
                        timeout=timeout).json()
        info = d.get(ip) or {}
        if "risk" in info:
            res["risk"] = int(info["risk"])
            res["type"] = info.get("type", "") or ""
            res["source"] = "proxycheck.io"
            if not res["isp"]:
                res["isp"] = info.get("provider", "")
            if info.get("proxy") == "yes":
                res["proxy"] = True
    except Exception:
        pass

    # 3) fallback andaza
    if res["risk"] is None and res["source"] == "" and res["proxy"] is not None:
        r = 10
        if res["hosting"]:
            r += 35
        if res["proxy"]:
            r += 45
        if res["mobile"]:
            r = max(0, r - 20)
        res["risk"] = min(r, 100)
        res["source"] = "ip-api (andaza)"

    if res["risk"] is not None:
        with _lock:
            cache = _load_cache()
            cache[ip] = res
            _save_cache(cache)
    return res


def _session(proxy_url: str):
    import requests
    s = requests.Session()
    s.trust_env = False
    s.proxies = {"http": proxy_url, "https": proxy_url}
    s.headers["User-Agent"] = "Mozilla/5.0"
    return s


def check_vpn(location_key: str) -> dict:
    """VPN location ka tunnel khol kar uske exit IP ka score."""
    import vpn
    last = None
    for _ in range(3):   # pehla server handshake na kare to tunnel restart
        t = vpn.acquire(location_key)
        try:
            sess = _session(t.check_url)
            for _ in range(2):      # pehli request par WireGuard handshake hota hai
                try:
                    return _lookup(sess)
                except Exception as e:  # noqa: BLE001
                    last = e
            vpn.mark_bad(t)
        finally:
            vpn.release(location_key)
    raise RuntimeError(tr("Tunnel se connect nahi hua: {0}", last))


def check_proxy(server: str, user: str = "", pw: str = "") -> dict:
    """http:// ya socks5:// proxy ke exit IP ka score."""
    server = server.strip()
    if "://" not in server:
        server = "http://" + server
    sch, rest = server.split("://", 1)
    if sch == "socks5":
        sch = "socks5h"      # DNS bhi proxy se
    auth = f"{user}:{pw}@" if user else ""
    return _lookup(_session(f"{sch}://{auth}{rest}"))


def summary(res: dict) -> str:
    parts = [badge(res), res.get("ip", "")]
    loc = ", ".join(x for x in (res.get("city"), res.get("country")) if x)
    if loc:
        parts.append(loc)
    if res.get("isp"):
        parts.append(res["isp"])
    kind = []
    if res.get("type"):
        kind.append(res["type"])
    if res.get("hosting"):
        kind.append("datacenter")
    if res.get("mobile"):
        kind.append("mobile")
    if res.get("proxy") and not res.get("type"):
        kind.append("proxy/VPN detected")
    if kind:
        parts.append(" / ".join(kind))
    return "  ·  ".join(p for p in parts if p)

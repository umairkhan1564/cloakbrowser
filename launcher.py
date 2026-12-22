"""
CloakBrowser engine — ego lite (Chromium) with per-profile
fingerprint injection. Nstbrowser/BitBrowser jaisa: Chrome UI + Google search +
per-profile proxy + isolated login + spoofed fingerprint.

Public API (GUI isi ko use karta hai): launch_profile, stop_profile, running_ids,
is_running, is_engine_installed, close_all.
"""

import glob
import os
import subprocess
import sys
import threading
import traceback
from pathlib import Path

import chromium_fp
import ego_engine
from profiles import DATA_DIR, Profile
from i18n import tr

# FB pe seedha khulne ke liye
START_URL = "https://www.facebook.com/"


# ---- engine: ego lite (alag se install hota hai) ---------------------------
EGO_SITE = "https://lite.ego.app/"


def is_engine_installed() -> bool:
    return bool(chromium_fp.ego_path())


def _clean_profile_locks(data_dir: str) -> None:
    """Force-kill ke baad Chromium ke Singleton lock files hatao warna naya
    instance foran band ho jata hai."""
    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket",
                 "lockfile", "parent.lock"):
        p = os.path.join(data_dir, name)
        try:
            if os.path.exists(p):
                os.remove(p)
        except OSError:
            pass


# ---- running-state (GUI Stop / sync ke liye) ------------------------------
_stop_events: dict[str, threading.Event] = {}
_lock = threading.Lock()


def is_running(pid: str) -> bool:
    with _lock:
        return pid in _stop_events


def running_ids() -> set[str]:
    with _lock:
        return set(_stop_events.keys())


def stop_profile(pid: str) -> None:
    with _lock:
        ev = _stop_events.get(pid)
    if ev:
        ev.set()


def close_all(wait: float = 15.0, tick=None) -> None:
    """App band hote waqt: sab khuli profiles poori band karo, koi ego tray me na rahe."""
    import time
    ids = running_ids()
    for pid in ids:
        stop_profile(pid)
    end = time.time() + wait
    while running_ids() and time.time() < end:
        if tick:
            tick()
        time.sleep(0.05)
    for pid in ids:
        ego_engine.ensure_closed(str(DATA_DIR / "profiles" / pid), wait=0)


# ---- auto-geo: proxy ki location se timezone/geo match karo -----------------
_geo_cache: dict = {}


def _proxy_geo(profile: Profile):
    """Proxy ke exit-IP se {timezone, lat, lon} nikalo (per-proxy cached).
    Isse browser ka timezone/geo proxy country se match ho jata hai (FB safety)."""
    pd = profile.proxy_dict()
    if not pd:
        return None
    server = pd["server"]
    user = pd.get("username", ""); pw = pd.get("password", "")
    if user and "://" in server:
        sch, rest = server.split("://", 1)
        purl = f"{sch}://{user}:{pw}@{rest}"
    else:
        purl = server
    return _geo_via(server, purl)


def _geo_via(cache_key: str, purl: str, use_cache: bool = True):
    """purl (http proxy URL) ke through exit IP -> {timezone, lat, lon}."""
    if use_cache and cache_key in _geo_cache:
        return _geo_cache[cache_key]
    geo = None
    try:
        import urllib.request, json
        op = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": purl, "https": purl} if purl else {}))
        # 1) proxy ke through exit IP lo (IPv4/IPv6 dono)
        # (ipify kabhi kabhi band hota hai -> icanhazip backup)
        exit_ip = None
        for u in ("https://api64.ipify.org", "https://icanhazip.com"):
            try:
                ip = op.open(u, timeout=6).read().decode("utf-8", "ignore").strip()
                if ip and len(ip) <= 45 and all(c in "0123456789abcdefABCDEF.:" for c in ip):
                    exit_ip = ip
                    break
            except Exception:
                continue
        # exit IP na mila -> koi override nahi (real IP lookup NAHI karna = leak se bacho)
        if exit_ip:
            # 2) us EXACT exit IP ka geo direct lookup
            r = urllib.request.urlopen(
                f"http://ip-api.com/json/{exit_ip}?fields=status,timezone,lat,lon,city,country",
                timeout=5)
            d = json.loads(r.read().decode("utf-8", "ignore"))
            if d.get("status") == "success" and d.get("timezone"):
                geo = {"timezone": d["timezone"], "lat": d.get("lat"), "lon": d.get("lon"),
                       "place": ", ".join(x for x in (d.get("city"), d.get("country")) if x)}
    except Exception:
        geo = None
    if geo or use_cache:
        _geo_cache[cache_key] = geo
    return geo


_direct = {"t": 0.0, "geo": None}


def direct_geo(max_age: int = 600):
    """Bina VPN/proxy wali profile: is internet ke apne IP ki location.
    Sirf un profiles ke liye jin me VPN/proxy laga hi NAHI (warna asli IP ki
    location VPN/proxy wali profile me ja sakti hai)."""
    import time
    if _direct["geo"] and time.time() - _direct["t"] < max_age:
        return _direct["geo"]
    g = _geo_via("direct", "", use_cache=False)
    if g:
        _direct.update(t=time.time(), geo=g)
    return g


def _real_downloads(ctx, page):
    """Download PC ke apne Downloads folder me, asal naam ke saath. Playwright
    warna har file temp folder me bina naam/extension ke rakhta hai aur browser
    band hote hi mita deta hai."""
    s = ctx.new_cdp_session(page)
    s.send("Browser.setDownloadBehavior", {"behavior": "default"})
    return s        # session khuli rakho


# ---- launch ---------------------------------------------------------------
def launch_profile_blocking(profile: Profile, on_close=None, on_open=None):
    from playwright.sync_api import sync_playwright
    if not is_engine_installed():
        raise RuntimeError(tr("ego lite install nahi hai. Yahan se install karein: {0}", EGO_SITE))

    stop_event = threading.Event()
    with _lock:
        _stop_events[profile.id] = stop_event

    ego_engine.prepare(profile.data_dir, DATA_DIR / "backup_before_ego")
    _clean_profile_locks(profile.data_dir)
    opts = chromium_fp.launch_options(profile, profile.data_dir)

    # ---- SOCKS5 relay: authed SOCKS5 ko local no-auth SOCKS5 se serve karo
    # (Chromium SOCKS5-auth support nahi karta; HTTP form IPv6 sites pe slow).
    relay = None
    vpn_key = None
    geo = None
    pd = None if profile.uses_vpn else profile.proxy_dict()
    if profile.uses_vpn:
        # ---- VPN: is location ka apna local tunnel (vpn.py) ----
        # Tunnel fail ho to yahin error -> browser BINA proxy kabhi nahi khulega.
        import vpn
        vpn_key = profile.vpn_location
        # Ek hostname ke peeche kai servers hote hain; koi server jawab na de to
        # tunnel restart (naya DNS -> naya server), 3 dafa.
        for _attempt in range(3):
            try:
                tun = vpn.acquire(vpn_key)
            except Exception as e:
                vpn_key = None       # liya hi nahi -> chhorna bhi nahi
                raise RuntimeError(f"VPN: {e}") from None
            for _ in range(2):   # pehli request par WireGuard handshake hota hai
                geo = _geo_via(f"vpn:{vpn_key}", f"http://127.0.0.1:{tun.http_port}",
                               use_cache=False)
                if geo:
                    break
            if geo:
                break
            vpn.mark_bad(tun)
            vpn.release(vpn_key)
        if geo:
            opts["proxy"] = {"server": f"socks5://127.0.0.1:{tun.socks_port}"}
        else:
            label = vpn.location_label(vpn_key)
            vpn_key = None   # upar release ho chuka
            raise RuntimeError(
                tr("VPN: {0} connect hua lekin us se internet nahi chala (server se "
                   "jawab ruk gaya).", label))
    elif pd:
        try:
            from proxy_relay import Socks5Relay
            hp = pd["server"].split("://", 1)[-1]
            host, port = hp.rsplit(":", 1)
            relay = Socks5Relay(host, int(port), pd.get("username", ""),
                                pd.get("password", ""))
            lport = relay.start()
            if lport:
                opts["proxy"] = {"server": f"socks5://127.0.0.1:{lport}"}
            else:
                relay = None
        except Exception:
            relay = None

    # AUTO-GEO: proxy laga ho to timezone + geolocation proxy country se match
    if not profile.uses_vpn:
        geo = _proxy_geo(profile) if pd else direct_geo()
        if not pd and not geo:
            # IP ki location na mili -> PC ka apna timezone (andaze wala nahi)
            opts.pop("timezone_id", None)
    if geo:
        opts["timezone_id"] = geo["timezone"]
        if geo.get("lat") is not None and geo.get("lon") is not None:
            opts["geolocation"] = {"latitude": geo["lat"], "longitude": geo["lon"],
                                   "accuracy": 100}
            opts["permissions"] = ["geolocation"]
    # CUSTOM: user ki di hui latitude/longitude/timezone auto-geo se upar
    cg = profile.custom_geo()
    if cg:
        opts["geolocation"] = {"latitude": cg[0], "longitude": cg[1], "accuracy": 10}
        opts["permissions"] = ["geolocation"]
    if (profile.custom_tz or "").strip():
        opts["timezone_id"] = profile.custom_tz.strip()
    # Local SOCKS5 (VPN tunnel / relay) Playwright ko "proxy" me do to wo
    # --host-resolver-rules flag lagata hai -> browser me "unsupported
    # command-line flag" ki peeli patti. Khud --proxy-server do: Chrome SOCKS5
    # pe DNS waise bhi proxy (remote) se hi resolve karta hai.
    px = opts.get("proxy") or {}
    if (px.get("server", "").startswith("socks5://127.0.0.1:")
            and not px.get("username")):
        opts.pop("proxy")
        opts["args"] = list(opts["args"]) + [f"--proxy-server={px['server']}"]
    try:
        if stop_event.is_set():      # connect hote hote Stop/app band -> browser na kholo
            return
        with sync_playwright() as pw:
            # UA ka Chrome version + client hints asli engine se match karo
            ua_meta = None
            try:
                info = chromium_fp.engine_info(pw, opts["executable_path"])
                ua = chromium_fp.effective_user_agent(profile, info)
                if ua:
                    opts["user_agent"] = ua
                ua_meta = chromium_fp.ua_metadata(profile, info)
            except Exception:
                ua_meta = None
            # transient "Target closed" par ek dafa retry
            ctx = None
            for attempt in range(2):
                try:
                    ctx = pw.chromium.launch_persistent_context(**opts)
                    break
                except Exception:
                    if attempt == 1:
                        raise
                    _clean_profile_locks(profile.data_dir)
                    import time as _t; _t.sleep(1.5)
            # per-profile fingerprint har naye document par inject
            try:
                ctx.add_init_script(chromium_fp.init_script(profile))
            except Exception:
                pass
            # client hints (Sec-CH-UA + navigator.userAgentData) har tab par
            if ua_meta:
                _ua = opts.get("user_agent", profile.user_agent)
                for _pg in ctx.pages:
                    chromium_fp.apply_ua_override(ctx, _pg, profile, _ua, ua_meta)
                try:
                    ctx.on("page", lambda _pg: chromium_fp.apply_ua_override(
                        ctx, _pg, profile, _ua, ua_meta))
                except Exception:
                    pass

            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            if on_open:
                on_open(profile)
            try:
                _dl = _real_downloads(ctx, page)  # noqa: F841
            except Exception:
                _log_error("download folder set nahi hua\n" + traceback.format_exc())
            try:
                page.goto(START_URL, wait_until="domcontentloaded", timeout=60000)
            except Exception:
                pass

            # ZAROORI: Playwright (sync) browser ke events (tab band, naya tab,
            # browser close) sirf tab process karta hai jab us ka koi call chal
            # raha ho. Isliye wait bhi Playwright se karte hain (threading wait se
            # close kabhi pata nahi chalta tha aur naye tabs ka setup nahi hota tha).
            from playwright.sync_api import TimeoutError as _PWTimeout
            tray = ego_engine.TrayWatch(profile.data_dir)
            while True:
                if stop_event.is_set():
                    try:
                        ctx.close()
                    except Exception:
                        pass
                    break
                try:
                    ctx.wait_for_event("close", timeout=500)
                    break                      # browser band ho gaya
                except _PWTimeout:
                    pass
                except Exception:
                    break                      # browser/connection khatam
                try:
                    pages = ctx.pages
                    if not pages or all(p.is_closed() for p in pages):
                        break                  # saare tabs band
                except Exception:
                    break
                try:
                    if tray.gone():
                        break                  # X dabaya: ego tray me chhup gaya
                except Exception:
                    pass
            # window band hone par bhi ego tray me chalta rehta hai aur profile ko
            # pakre rakhta hai -> hamesha poora band karo (cookies save ho kar)
            try:
                ctx.close()
            except Exception:
                pass
            ego_engine.ensure_closed(profile.data_dir)
    finally:
        if vpn_key:
            try:
                import vpn
                vpn.release(vpn_key)
            except Exception:
                pass
        if relay:
            try:
                relay.stop()
            except Exception:
                pass
        with _lock:
            _stop_events.pop(profile.id, None)
        if on_close:
            on_close(profile)


def _log_error(msg: str) -> None:
    try:
        with open(os.path.join(str(DATA_DIR), "launch_errors.log"), "a", encoding="utf-8") as f:
            import datetime
            f.write(f"\n--- {datetime.datetime.now()} ---\n{msg}\n")
    except Exception:
        pass


def launch_profile(profile: Profile, on_start=None, on_close=None, on_error=None):
    """Non-blocking: naya thread bana kar profile launch karta hai."""
    def _run():
        try:
            # on_start tab jab browser waqai khul jaye: pehle bulane se GUI samajhta
            # tha khul gaya, aur VPN fail ka message kabhi nahi dikhta tha
            launch_profile_blocking(profile, on_close=on_close, on_open=on_start)
        except Exception as e:  # noqa: BLE001
            with _lock:   # setup (e.g. VPN tunnel) fail -> "Running" me atka na rahe
                _stop_events.pop(profile.id, None)
            _log_error(f"{e}\n{traceback.format_exc()}")
            if on_error:
                on_error(profile, f"{e}\n{traceback.format_exc()}")

    t = threading.Thread(target=_run, name=f"cloak-{profile.id}", daemon=True)
    t.start()
    return t

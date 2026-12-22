"""
Chromium (patchright) per-profile fingerprint — UA, platform, timezone, WebGL
vendor/renderer, canvas noise, hardware. Nstbrowser/BitBrowser jaisa JS/CDP-level
spoofing. Har profile ke pinned values profiles.json me save hote hain.
"""

import random
import re
import threading

_CHROME_VERSIONS = ["126.0.0.0", "127.0.0.0", "128.0.0.0", "129.0.0.0",
                    "130.0.0.0", "131.0.0.0", "132.0.0.0"]

# ---- UA templates per OS ({ver} per-profile varies) ----
_UA = {
    "windows": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
               "(KHTML, like Gecko) Chrome/{ver} Safari/537.36",
    "macos":   "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
               "(KHTML, like Gecko) Chrome/{ver} Safari/537.36",
    "linux":   "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
               "(KHTML, like Gecko) Chrome/{ver} Safari/537.36",
}
_PLATFORM = {"windows": "Win32", "macos": "MacIntel", "linux": "Linux x86_64"}

# ---- realistic WebGL vendor/renderer pools per OS ----
_WEBGL = {
    "windows": [
        ("Google Inc. (NVIDIA)", "ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 (0x00002503) Direct3D11 vs_5_0 ps_5_0, D3D11)"),
        ("Google Inc. (NVIDIA)", "ANGLE (NVIDIA, NVIDIA GeForce GTX 1650 Direct3D11 vs_5_0 ps_5_0, D3D11)"),
        ("Google Inc. (Intel)",  "ANGLE (Intel, Intel(R) UHD Graphics 630 Direct3D11 vs_5_0 ps_5_0, D3D11)"),
        ("Google Inc. (Intel)",  "ANGLE (Intel, Intel(R) Iris(R) Xe Graphics Direct3D11 vs_5_0 ps_5_0, D3D11)"),
        ("Google Inc. (AMD)",    "ANGLE (AMD, AMD Radeon RX 580 Direct3D11 vs_5_0 ps_5_0, D3D11)"),
    ],
    "macos": [
        ("Google Inc. (Apple)", "ANGLE (Apple, ANGLE Metal Renderer: Apple M1, Unspecified Version)"),
        ("Google Inc. (Apple)", "ANGLE (Apple, ANGLE Metal Renderer: Apple M2, Unspecified Version)"),
        ("Google Inc. (Intel)", "ANGLE (Intel, Intel(R) Iris(TM) Plus Graphics OpenGL Engine, OpenGL 4.1)"),
    ],
    "linux": [
        ("Google Inc. (NVIDIA)", "ANGLE (NVIDIA, NVIDIA GeForce GTX 1060 6GB/PCIe/SSE2, OpenGL 4.5.0)"),
        ("Google Inc. (Intel)",  "ANGLE (Intel, Mesa Intel(R) UHD Graphics 620 (KBL GT2), OpenGL 4.6)"),
        ("Google Inc. (AMD)",    "ANGLE (AMD, AMD Radeon RX 6600 (navi23, LLVM 15.0.7), OpenGL 4.6)"),
    ],
}

_TZ_BY_LOCALE = {
    "en-US": "America/New_York", "en-CA": "America/Toronto",
    "en-GB": "Europe/London", "en-AU": "Australia/Sydney",
}
_HW = [4, 6, 8, 12, 16]
_MEM = [4, 8, 8, 16]

# ---- MOBILE emulation data ----
_ANDROID_MODELS = ["Pixel 8", "Pixel 7", "SM-S918B", "SM-A546B", "SM-S911B",
                   "M2101K6G", "Pixel 6a", "SM-G991B"]
_MOBILE_UA = {
    "android": "Mozilla/5.0 (Linux; Android 14; {model}) AppleWebKit/537.36 "
               "(KHTML, like Gecko) Chrome/{ver} Mobile Safari/537.36",
    "iphone":  "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) "
               "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 "
               "Mobile/15E148 Safari/604.1",
}
_MOBILE_SCREEN = {
    "android": [(360, 800), (393, 852), (412, 915), (384, 854), (360, 780)],
    "iphone":  [(390, 844), (393, 852), (430, 932), (375, 812), (428, 926)],
}
_MOBILE_WEBGL = {
    "android": [
        ("Qualcomm", "Adreno (TM) 740"),
        ("Qualcomm", "Adreno (TM) 730"),
        ("ARM", "Mali-G715-Immortalis MC11"),
        ("ARM", "Mali-G78 MP20"),
        ("Qualcomm", "Adreno (TM) 660"),
    ],
    "iphone": [("Apple Inc.", "Apple GPU"), ("Apple GPU", "Apple GPU")],
}
_MOBILE_PLATFORM = {"android": "Linux armv8l", "iphone": "iPhone"}

MOBILE_DEVICES = ("android", "iphone")


def is_mobile_device(device: str) -> bool:
    return (device or "desktop").lower() in MOBILE_DEVICES


def _generate_mobile(device: str, locale: str) -> dict:
    ver = random.choice(_CHROME_VERSIONS)
    w, h = random.choice(_MOBILE_SCREEN[device])
    vendor, renderer = random.choice(_MOBILE_WEBGL[device])
    if device == "android":
        ua = _MOBILE_UA["android"].format(model=random.choice(_ANDROID_MODELS), ver=ver)
    else:
        ua = _MOBILE_UA["iphone"]
    return {
        "user_agent": ua,
        "timezone": _TZ_BY_LOCALE.get(locale, "America/New_York"),
        "webgl_vendor": vendor,
        "webgl_renderer": renderer,
        "hw_concurrency": random.choice([4, 6, 8]),
        "device_memory": random.choice([4, 6, 8]),
        "screen_w": w,
        "screen_h": h,
    }


def generate(os_name: str, locale: str, device: str = "desktop") -> dict:
    """Ek fresh Chromium fingerprint set (pinned banane ke liye).
    device=android/iphone -> mobile fingerprint. UA version + WebGL device-id
    per profile alag -> do profiles match na karein."""
    if is_mobile_device(device):
        return _generate_mobile(device.lower(), locale)
    ver = random.choice(_CHROME_VERSIONS)
    vendor, renderer = random.choice(_WEBGL.get(os_name, _WEBGL["windows"]))
    # same-GPU collision se bachne ke liye seed-derived device-id suffix jodo
    dev_id = f" (0x0000{random.randint(0x1000, 0xFFFF):04X})"
    if "0x0000" not in renderer:
        # renderer ke andar Direct3D/OpenGL se pehle device-id daal do
        for marker in (" Direct3D11", " OpenGL", ","):
            if marker in renderer:
                renderer = renderer.replace(marker, dev_id + marker, 1)
                break
        else:
            renderer = renderer + dev_id
    return {
        "user_agent": _UA.get(os_name, _UA["windows"]).format(ver=ver),
        "timezone": _TZ_BY_LOCALE.get(locale, "America/New_York"),
        "webgl_vendor": vendor,
        "webgl_renderer": renderer,
        "hw_concurrency": random.choice(_HW),
        "device_memory": random.choice(_MEM),
    }


def platform_for(os_name: str) -> str:
    return _PLATFORM.get(os_name, "Win32")


def platform_for_profile(profile) -> str:
    dev = getattr(profile, "device", "desktop")
    if is_mobile_device(dev):
        return _MOBILE_PLATFORM.get(dev.lower(), "Linux armv8l")
    return platform_for(profile.os)


# ---- Asli engine (Chrome/Chromium) ka version + brands ----------------------
# UA me jo Chrome version likha ho wo engine se match hona chahiye, warna sites
# (JS features / client hints se) farq pakad leti hain.
_engine_cache: dict = {}
_engine_lock = threading.Lock()


def engine_info(pw, exe: str) -> dict:
    """{'full': '158.0.8127.107', 'major': '158', 'brands': [...], 'platformVersion': ..}
    Ek dafa headless launch kar ke nikalta hai (per exe cached)."""
    with _engine_lock:
        if exe in _engine_cache:
            return _engine_cache[exe]
        info = {}
        b = None
        try:
            b = pw.chromium.launch(
                executable_path=exe, headless=True, args=["--skip-onboarding"])
            pg = b.new_page()
            # userAgentData sirf secure (https) page par milta hai -> local fake https page
            pg.route("https://fp.local/**", lambda r: r.fulfill(
                body="<html></html>", content_type="text/html"))
            pg.goto("https://fp.local/")
            d = pg.evaluate("""navigator.userAgentData
                ? navigator.userAgentData.getHighEntropyValues(
                    ['fullVersionList','platformVersion']).then(v => v)
                : null""")
            full = b.version
            info = {"full": full, "major": full.split(".")[0]}
            if d:
                info["brands"] = [x for x in d.get("brands", [])]
                info["fullVersionList"] = [x for x in d.get("fullVersionList", [])]
                info["platformVersion"] = d.get("platformVersion", "10.0.0")
        except Exception:
            info = {}
        finally:
            try:
                if b:
                    b.close()
            except Exception:
                pass
        _engine_cache[exe] = info
        return info


def effective_user_agent(profile, info: dict) -> str:
    """Profile ka pinned UA, bas Chrome version engine wala (reduced: MAJOR.0.0.0)."""
    ua = profile.user_agent or ""
    major = info.get("major")
    if major and "Chrome/" in ua and "iPhone" not in ua:
        ua = re.sub(r"Chrome/\d+(\.\d+)*", f"Chrome/{major}.0.0.0", ua)
    return ua


_PLAT_NAME = {"windows": "Windows", "macos": "macOS", "linux": "Linux"}
_PLAT_VER = {"macos": ["14.6.1", "15.1.0", "15.3.2"], "linux": ["6.8.0", "6.5.0"]}


def ua_metadata(profile, info: dict):
    """CDP Network.setUserAgentOverride ka userAgentMetadata (client hints +
    navigator.userAgentData). iPhone ke liye None (Safari me ye hota hi nahi)."""
    dev = (getattr(profile, "device", "desktop") or "desktop").lower()
    if dev == "iphone" or not info.get("brands"):
        return None
    seed = int(profile.id[:8], 16) if profile.id else 0
    mobile = dev == "android"
    if mobile:
        platform, pver, arch, bitness = "Android", "14.0.0", "", ""
        m = re.search(r"Android [\d.]+; ([^)]+)\)", profile.user_agent or "")
        model = m.group(1) if m else ""
    else:
        platform = _PLAT_NAME.get(profile.os, "Windows")
        if profile.os == "windows":
            pver = info.get("platformVersion", "10.0.0")   # host jaisa (fonts match)
        else:
            opts = _PLAT_VER.get(profile.os, ["6.8.0"])
            pver = opts[seed % len(opts)]
        arch = "arm" if "Apple M" in (profile.webgl_renderer or "") else "x86"
        bitness, model = "64", ""
    return {
        "brands": info["brands"],
        "fullVersionList": info.get("fullVersionList", info["brands"]),
        "fullVersion": info.get("full", ""),
        "platform": platform,
        "platformVersion": pver,
        "architecture": arch,
        "model": model,
        "mobile": mobile,
        "bitness": bitness,
        "wow64": False,
    }


def set_webrtc_pref(user_data_dir, policy: str) -> None:
    """Default/Preferences me webrtc.ip_handling_policy likho (browser band
    hone par hi; Chrome start par isay parhta hai)."""
    import json
    from pathlib import Path
    f = Path(user_data_dir) / "Default" / "Preferences"
    try:
        data = {}
        if f.is_file():
            data = json.loads(f.read_text(encoding="utf-8") or "{}")
        w = data.setdefault("webrtc", {})
        want = {"ip_handling_policy": policy,
                "multiple_routes_enabled": False,
                "nonproxied_udp_enabled": policy != "disable_non_proxied_udp"}
        if all(w.get(k) == v for k, v in want.items()):
            return
        w.update(want)
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
        tmp.replace(f)
    except Exception:
        pass


def apply_ua_override(ctx, page, profile, ua: str, meta) -> None:
    """Page par UA + client hints (Sec-CH-UA headers + userAgentData) set karo."""
    if not meta:
        return
    try:
        cdp = ctx.new_cdp_session(page)
        cdp.send("Network.setUserAgentOverride", {
            "userAgent": ua,
            # sirf list do; q-values Chrome khud lagata hai ("en-US,en;q=0.9").
            # Pehle ";q=0.9" khud diya tha -> header "en;q=0.9;q=0.9" (ghalat) banta.
            "acceptLanguage": f"{profile.locale},{profile.locale.split('-')[0]}",
            "platform": platform_for_profile(profile),
            "userAgentMetadata": meta,
        })
    except Exception:
        pass


def init_script(profile) -> str:
    """Comprehensive stealth + per-profile fingerprint (main-world addInitScript)."""
    seed = int(profile.id[:8], 16) if profile.id else 12345
    langs = [profile.locale, profile.locale.split("-")[0]]
    mobile = is_mobile_device(getattr(profile, "device", "desktop"))
    max_touch = 5 if mobile else 0
    return f"""
(() => {{
  const HW = {profile.hw_concurrency};
  const DM = {profile.device_memory};
  const PLATFORM = {platform_for_profile(profile)!r};
  const V = {profile.webgl_vendor!r};
  const R = {profile.webgl_renderer!r};
  const LANGS = {langs!r};
  const MAXTOUCH = {max_touch};
  const SCREEN = {"null" if mobile else f"[{int(profile.screen_w)}, {int(profile.screen_h)}]"};
  const def = (o,k,v) => {{ try {{ Object.defineProperty(o,k,{{get:()=>v,configurable:true}}); }} catch(e){{}} }};

  // ---- stealth: automation traces chupao ----
  def(navigator,'webdriver',false);
  def(navigator,'maxTouchPoints',MAXTOUCH);
  if (!window.chrome) window.chrome = {{}};
  if (!window.chrome.runtime) window.chrome.runtime = {{}};
  try {{
    const origQuery = window.navigator.permissions.query;
    window.navigator.permissions.query = (p) =>
      p && p.name === 'notifications'
        ? Promise.resolve({{ state: Notification.permission }})
        : origQuery(p);
  }} catch(e){{}}

  // iPhone (Safari) me navigator.userAgentData hota hi nahi
  if ({str(getattr(profile, "device", "") == "iphone").lower()}) {{
    try {{ Object.defineProperty(Navigator.prototype,'userAgentData',{{get:()=>undefined,configurable:true}}); }} catch(e){{}}
  }}

  // ---- navigator basics ----
  def(navigator,'hardwareConcurrency',HW);
  def(navigator,'deviceMemory',DM);
  def(navigator,'platform',PLATFORM);
  def(navigator,'languages',LANGS);

  // ---- Screen (desktop): page window ke size par chalta hai, lekin screen
  // ki values profile wali (har launch par same). Taskbar ~40px.
  if (SCREEN) {{
    const SP = Screen.prototype;
    def(SP,'width',SCREEN[0]); def(SP,'height',SCREEN[1]);
    def(SP,'availWidth',SCREEN[0]); def(SP,'availHeight',SCREEN[1]-40);
    def(SP,'availLeft',0); def(SP,'availTop',0);
    def(SP,'colorDepth',24); def(SP,'pixelDepth',24);
  }}

  // ---- WebGL vendor/renderer (UNMASKED_VENDOR=37445, RENDERER=37446) ----
  for (const proto of [self.WebGLRenderingContext && WebGLRenderingContext.prototype,
                       self.WebGL2RenderingContext && WebGL2RenderingContext.prototype]) {{
    if (!proto) continue;
    const gp = proto.getParameter;
    proto.getParameter = function(p) {{
      if (p === 37445) return V;
      if (p === 37446) return R;
      return gp.call(this, p);
    }};
  }}

  // ---- Canvas noise: per-profile, DETERMINISTIC (same drawing -> har dafa same
  // hash; do profiles -> alag hash). Original canvas ko nahi chhedte, copy par noise.
  const SEED = {seed} >>> 0;
  const mkrng = (k) => {{ let s = (SEED ^ k) >>> 0; return () => {{ s = (s*1664525 + 1013904223) >>> 0; return (s >>> 24) & 0xff; }}; }};
  const noiseData = (d, w, h) => {{
    const rnd = mkrng(w * 7919 + h);
    const n = Math.max(6, Math.min(24, ((w*h)/5000)|0));
    for (let k=0; k<n; k++) {{
      const i = ((((rnd()<<16)|(rnd()<<8)|rnd()) % (w*h)) * 4);
      if (d[i+3] === 0) continue;            // transparent pixel ko na chhedo
      d[i]   = (d[i]   + (rnd() & 3) + 1) & 255;
      d[i+1] = (d[i+1] + (rnd() & 3) + 1) & 255;
      d[i+2] = (d[i+2] + (rnd() & 3) + 1) & 255;
    }}
  }};
  const gid = CanvasRenderingContext2D.prototype.getImageData;
  const noisyCopy = (canvas) => {{
    try {{
      const w = canvas.width, h = canvas.height;
      if (!w || !h) return canvas;
      const c = document.createElement('canvas'); c.width = w; c.height = h;
      const cx = c.getContext('2d');
      cx.drawImage(canvas, 0, 0);
      const img = gid.call(cx, 0, 0, w, h);
      noiseData(img.data, w, h);
      cx.putImageData(img, 0, 0);
      return c;
    }} catch(e) {{ return canvas; }}
  }};
  const toDataURL = HTMLCanvasElement.prototype.toDataURL;
  HTMLCanvasElement.prototype.toDataURL = function(...a) {{ return toDataURL.apply(noisyCopy(this), a); }};
  const toBlob = HTMLCanvasElement.prototype.toBlob;
  HTMLCanvasElement.prototype.toBlob = function(...a) {{ return toBlob.apply(noisyCopy(this), a); }};
  CanvasRenderingContext2D.prototype.getImageData = function(...a) {{
    const img = gid.apply(this, a);
    try {{ noiseData(img.data, img.width, img.height); }} catch(e) {{}}
    return img;
  }};

  // ---- Audio fingerprint noise (per-profile, deterministic, sunai nahi deta) ----
  try {{
    const done = new WeakSet();
    const gcd = AudioBuffer.prototype.getChannelData;
    AudioBuffer.prototype.getChannelData = function(...a) {{
      const data = gcd.apply(this, a);
      if (!done.has(data)) {{
        done.add(data);
        const rnd = mkrng(data.length + 31 * (a[0]|0));
        for (let i = 0; i < data.length; i += 100) {{
          data[i] += (rnd() - 128) * 1e-9;
        }}
      }}
      return data;
    }};
    const gff = AnalyserNode.prototype.getFloatFrequencyData;
    AnalyserNode.prototype.getFloatFrequencyData = function(arr) {{
      gff.call(this, arr);
      const rnd = mkrng(arr.length);
      for (let i = 0; i < arr.length; i += 10) arr[i] += (rnd() - 128) * 1e-5;
    }};
  }} catch(e) {{}}
}})();
"""


def ego_path() -> str:
    """Installed ego lite (ego.exe) ka path, na mile to ""."""
    import os
    for base in ("%ProgramFiles%", "%ProgramFiles(x86)%", "%LOCALAPPDATA%"):
        p = os.path.join(os.path.expandvars(base), "Citro Labs", "ego lite",
                         "Application", "ego.exe")
        if os.path.exists(p):
            return p
    return ""


def _work_area():
    """Asal monitor ka kaam wala hissa (taskbar ke baghair), Chrome ke units (DIP) me.
    Na mile to None."""
    try:
        import ctypes
        from ctypes import wintypes
        r = wintypes.RECT()
        if not ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):
            return None
        try:
            dpi = ctypes.windll.user32.GetDpiForSystem() or 96
        except Exception:
            dpi = 96
        k = 96.0 / dpi
        return (int(r.left * k), int(r.top * k),
                int((r.right - r.left) * k), int((r.bottom - r.top) * k))
    except Exception:
        return None


def launch_options(profile, user_data_dir: str) -> dict:
    """launch_persistent_context ke liye options."""
    opts = dict(
        user_data_dir=user_data_dir,
        executable_path=ego_path(),
        chromium_sandbox=True,
        headless=False,
        user_agent=profile.user_agent,
        locale=profile.locale,
        timezone_id=profile.timezone,
        args=[
            "--disable-blink-features=AutomationControlled",
            # ego naye data folder par tab ki jagah apna welcome page kholta hai,
            # us se Playwright atak jata hai -> ego ka apna skip switch
            "--skip-onboarding",
            "--no-first-run",
            "--no-default-browser-check",
            # search-engine choice screen skip -> Google auto-default (address bar search chale)
            "--disable-search-engine-choice-screen",
            # QUIC/HTTP3 (UDP) HTTP-proxy se nahi guzarta -> pages stuck. TCP force karo.
            "--disable-quic",
            "--disable-features=Translate",
            f"--lang={profile.locale}",
        ],
    )
    # ---- Mobile emulation (Android/iPhone) ----
    if is_mobile_device(getattr(profile, "device", "desktop")):
        opts["viewport"] = {"width": profile.screen_w, "height": profile.screen_h}
        opts["is_mobile"] = True
        opts["has_touch"] = True
        opts["device_scale_factor"] = 3
        opts["screen"] = {"width": profile.screen_w, "height": profile.screen_h}
        opts["args"].append("--touch-events=enabled")
    else:
        # Desktop: page hamesha poori window bhare (fixed viewport se page window
        # se bara ho kar kat jata tha). Window = profile screen, lekin monitor se
        # bari nahi; screen ki values init_script deta hai.
        opts["no_viewport"] = True
        wa = _work_area()
        if wa:
            x, y, mw, mh = wa
            w, h = min(profile.screen_w, mw), min(profile.screen_h - 40, mh)
            opts["args"] += [f"--window-position={x},{y}", f"--window-size={w},{h}"]
        else:
            opts["args"].append("--start-maximized")
    proxy = profile.proxy_dict()
    if proxy:
        opts["proxy"] = proxy
    if profile.block_webrtc:
        # WebRTC IP leak kam karo (policy)
        # proxy/VPN ho to "default_public_interface_only" kafi NAHI: STUN (UDP)
        # proxy ke bahar se jata hai aur asli IP leak hota hai. Non-proxied UDP
        # band karo -> WebRTC sirf proxy wala IP dekhta hai.
        if proxy or getattr(profile, "uses_vpn", False):
            pol = "disable_non_proxied_udp"
        else:
            pol = "default_public_interface_only"
        opts["args"].append(f"--force-webrtc-ip-handling-policy={pol}")
        # naye Chrome me ye flag kaafi nahi -> profile pref bhi set karo
        set_webrtc_pref(user_data_dir, pol)
    return opts

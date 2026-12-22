# PyInstaller spec — single-file CloakBrowser.exe (Chromium engine via Playwright)
# Browser engine: PC par install kiya hua ego lite (exe me bundle NAHI).
# Playwright ka DRIVER (node) bundle hota hai.

from PyInstaller.utils.hooks import collect_all

import os
datas, binaries, hiddenimports = [("assets", "assets")], [], []
# WireGuard tunnel helper (bin/wireproxy.exe) exe ke andar bundle
if os.path.isfile(os.path.join("bin", "wireproxy.exe")):
    binaries += [(os.path.join("bin", "wireproxy.exe"), "bin")]
# timezone list (custom timezone validation ke liye)
try:
    from PyInstaller.utils.hooks import collect_data_files
    datas += collect_data_files("tzdata")
    hiddenimports += ["tzdata"]
except Exception:
    pass
for pkg in ["playwright"]:
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h
# local modules jo lazy import hote hain (safe side)
hiddenimports += ["proxy_relay", "chromium_fp", "updater", "profiles", "launcher", "vpn", "i18n", "vpn_window", "openvpn", "engines", "ipcheck", "ego_engine", "requests", "socks"]

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="CloakBrowser",
    debug=False,
    strip=False,
    upx=False,
    console=False,          # windowed (no console)
    disable_windowed_traceback=False,
    icon="assets/icon.ico",
)

"""Entry point."""
import os
import sys

# Frozen exe fix: playwright browser %LOCALAPPDATA%\ms-playwright me hota hai
# (bundled temp _MEI dir me nahi). Env var FORCE set — PyInstaller ise "0" kar
# deta hai jo galat hai. Playwright import/driver se PEHLE.
os.environ["PLAYWRIGHT_BROWSERS_PATH"] = os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "ms-playwright")


def _selftest():
    """Hidden: GUI ke baghair ek AARZI profile ego me khol kar 3 second baad band
    karo, natija data/selftest.log me. Asli profiles ko haath nahi lagta."""
    import shutil
    import threading
    import profiles as P
    import launcher
    ev = []
    p = P.make_profile("selftest")
    launcher.START_URL = "https://example.com/"

    def opened(_):
        ev.append("opened")
        threading.Timer(3, lambda: launcher.stop_profile(p.id)).start()

    launcher.launch_profile(p, on_start=opened, on_close=lambda _: ev.append("closed"),
                            on_error=lambda _, m: ev.append("ERROR " + m)).join(60)
    shutil.rmtree(P.PROFILES_DIR / p.id, ignore_errors=True)
    (P.DATA_DIR / "selftest.log").write_text(
        f"frozen={getattr(sys, 'frozen', False)} {ev}", encoding="utf-8")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _selftest()
    else:
        from gui import main
        main()

"""
ego lite ke process: chhupi (tray wali) browser ko pakarna aur poora band karna,
aur purani (Google Chrome wali) profile ko pehli dafa ego ke liye tayyar karna.

ego lite ki apni aadat: window ka X dabane par wo band nahi hota, window chhupa
kar system tray me chalta rehta hai (is ki koi setting nahi). Tabs zinda rehte
hain, is liye Playwright ko lagta hai browser khula hai. Yahan Windows se poochte
hain ke window waqai dikh rahi hai ya nahi.
"""

import ctypes
import fnmatch
import os
import shutil
import time
from ctypes import wintypes
from pathlib import Path

from i18n import tr

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_u32 = ctypes.WinDLL("user32", use_last_error=True)
_nt = ctypes.WinDLL("ntdll")
_k32.OpenProcess.restype = wintypes.HANDLE
_k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
_k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
_k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
_nt.NtQueryInformationProcess.argtypes = [
    wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG,
    ctypes.POINTER(wintypes.ULONG)]
_u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_u32.IsWindowVisible.argtypes = [wintypes.HWND]
_ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
_u32.EnumWindows.argtypes = [_ENUM, wintypes.LPARAM]


class _PE(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t),
                ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                ("ppid", wintypes.DWORD), ("pri", ctypes.c_long),
                ("flags", wintypes.DWORD), ("exe", ctypes.c_wchar * 260)]


_k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PE)]
_k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PE)]


class _USTR(ctypes.Structure):
    _fields_ = [("Length", wintypes.USHORT), ("Max", wintypes.USHORT),
                ("Buffer", ctypes.c_void_p)]


def _cmdline(pid: int) -> str:
    h = _k32.OpenProcess(0x1000, False, pid)      # QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        n = wintypes.ULONG(0)
        _nt.NtQueryInformationProcess(h, 60, None, 0, ctypes.byref(n))
        if not n.value:
            return ""
        buf = ctypes.create_string_buffer(n.value)
        if _nt.NtQueryInformationProcess(h, 60, buf, n, ctypes.byref(n)) != 0:
            return ""
        u = _USTR.from_buffer(buf)
        return ctypes.wstring_at(u.Buffer, u.Length // 2) if u.Buffer else ""
    finally:
        _k32.CloseHandle(h)


def _ego_pids() -> list[int]:
    snap = _k32.CreateToolhelp32Snapshot(2, 0)
    out, e = [], _PE()
    e.dwSize = ctypes.sizeof(_PE)
    ok = _k32.Process32FirstW(snap, ctypes.byref(e))
    while ok:
        if e.exe.lower() == "ego.exe":
            out.append(e.pid)
        ok = _k32.Process32NextW(snap, ctypes.byref(e))
    _k32.CloseHandle(snap)
    return out


def processes(data_dir: str) -> tuple[int, list[int]]:
    """Sirf ISI profile folder wale ego processes: (main pid ya 0, saare pids).
    User ka apna ego lite ya doosri profiles kabhi is me nahi aatin."""
    want = os.path.normcase(os.path.abspath(data_dir))
    main, allp = 0, []
    for pid in _ego_pids():
        c = os.path.normcase(_cmdline(pid)).replace('"', "")
        i = c.find("--user-data-dir=" + want)
        if i < 0:
            continue
        after = c[i + len("--user-data-dir=" + want):][:1]
        if after not in ("", " ", "\\"):
            continue
        allp.append(pid)
        if "--type=" not in c:
            main = pid
    return main, allp


def has_window(pid: int) -> bool:
    """Process ki koi window screen/taskbar par hai? (minimize bhi = haan)"""
    found = []

    def cb(h, _):
        p = wintypes.DWORD()
        _u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and _u32.IsWindowVisible(h):
            found.append(h)
            return False
        return True

    _u32.EnumWindows(_ENUM(cb), 0)
    return bool(found)


class TrayWatch:
    """gone() True tab hota hai jab window ek dafa nazar aa chuki ho aur ab
    lagataar 3 dafa (~1.5 sec) koi window na ho, yani user ne X daba diya."""

    def __init__(self, data_dir: str):
        self.data_dir, self.pid, self.seen, self.miss = data_dir, 0, False, 0

    def gone(self) -> bool:
        if not self.pid:
            self.pid = processes(self.data_dir)[0]
            if not self.pid:
                return False
        if has_window(self.pid):
            self.seen, self.miss = True, 0
            return False
        self.miss += 1
        return self.seen and self.miss >= 3


def ensure_closed(data_dir: str, wait: float = 8.0) -> bool:
    """Browser band karne ke baad: khud band hone ka waqt do, phir bhi koi process
    bacha ho to khatam karo. True = zabardasti karni pari."""
    end = time.time() + wait
    while True:
        left = processes(data_dir)[1]
        if not left:
            return False
        if time.time() >= end:
            break
        time.sleep(0.25)
    for pid in left:
        h = _k32.OpenProcess(0x0001, False, pid)      # TERMINATE
        if h:
            _k32.TerminateProcess(h, 1)
            _k32.CloseHandle(h)
    time.sleep(0.5)
    return True


def _locked(data_dir: str) -> bool:
    """Browser apni lockfile ko pakar kar rakhta hai: khula ho to parhi nahi jati."""
    try:
        with open(os.path.join(data_dir, "lockfile"), "rb"):
            return False
    except FileNotFoundError:
        return False
    except OSError:
        return True


# Cache browser khud dobara bana leta hai; login/cookies/history is me nahi hote.
_CACHES = (
    "Cache", "Code Cache", "GPUCache", "Dawn*Cache", "GrShaderCache", "ShaderCache",
    "GraphiteDawnCache", "GPUPersistentCache", "component_crx_cache",
    "extensions_crx_cache", "Crashpad", "BrowserMetrics*", "lockfile", "Singleton*",
    "Safe Browsing*", "optimization_guide*", "OptGuide*", "OptimizationGuide*")
_MARK = ".ego_ready"


def prepare(data_dir: str, backup_root) -> None:
    """Har launch se pehle. Reh gaya chhupa ego band karo; aur Chrome wali purani
    profile ho to pehli dafa us ka backup le kar cache saaf karo (Chrome ki version
    alag hai). Login, cookies, history, passwords wahin ke wahin rehte hain."""
    d = Path(data_dir)
    main, allp = processes(data_dir)
    if allp and not (main and has_window(main)):
        ensure_closed(data_dir, wait=0)
    if _locked(data_dir):
        raise RuntimeError(tr("Ye profile pehle se kisi browser window me khuli hai. Wo "
                              "window band karein, phir Play dabayein."))
    mark = d / _MARK
    if mark.exists():
        return
    if (d / "Default").is_dir():
        dst = Path(backup_root) / d.name
        if not dst.exists():
            tmp = dst.with_name(d.name + ".copying")   # adhoora backup asli na samjha jaye
            shutil.rmtree(tmp, ignore_errors=True)
            shutil.copytree(d, tmp, ignore=shutil.ignore_patterns(*_CACHES))
            tmp.rename(dst)
        for base in (d, d / "Default"):
            for x in list(base.iterdir()):
                if any(fnmatch.fnmatch(x.name, p) for p in _CACHES):
                    if x.is_dir():
                        shutil.rmtree(x, ignore_errors=True)
                    else:
                        try:
                            x.unlink()
                        except OSError:
                            pass
    d.mkdir(parents=True, exist_ok=True)
    mark.write_text("1", encoding="utf-8")

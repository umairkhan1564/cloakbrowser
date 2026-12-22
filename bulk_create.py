"""
Bulk profile generator — proxies.txt se ek sath (e.g. 50) profiles banata hai,
har ek ka apna random fingerprint + wahi line ka proxy.

proxies.txt format (ek proxy per line), koi bhi:
    http://ip:port
    socks5://ip:port
    ip:port:user:pass          (http maan liya jayega)
    http://ip:port:user:pass

Chalao:
    python bulk_create.py proxies.txt
    python bulk_create.py            # bina proxy 50 blank profiles
    python bulk_create.py --vpn 20   # 20 profiles, har ek ko AUTO VPN location
"""

import sys

import profiles as P
from profiles import make_profile


def parse_proxy_line(line: str):
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    scheme = "http"
    if "://" in line:
        scheme, line = line.split("://", 1)
    parts = line.split(":")
    if len(parts) == 2:
        ip, port = parts
        return f"{scheme}://{ip}:{port}", "", ""
    if len(parts) == 4:
        ip, port, user, pw = parts
        return f"{scheme}://{ip}:{port}", user, pw
    return None


def main():
    existing = P.load_profiles()
    added = 0

    if len(sys.argv) > 1 and sys.argv[1] == "--vpn":
        import vpn as S
        if not S.list_locations(free=False):
            print(f"Pehle app me 🌐 VPN button se VPN add karein")
            return
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 10
        for _ in range(n):
            prof = make_profile(f"FB {len(existing) + 1}")
            prof.vpn_mode = S.MODE_AUTO
            prof.vpn_location = S.pick_auto(existing) or ""
            existing.append(prof)
            added += 1
            print(f"  {prof.name}: {S.location_label(prof.vpn_location)}")
    elif len(sys.argv) > 1:
        path = sys.argv[1]
        with open(path, encoding="utf-8") as f:
            lines = [ln for ln in f if ln.strip()]
        for i, ln in enumerate(lines, 1):
            parsed = parse_proxy_line(ln)
            if not parsed:
                print(f"  skip (bad line): {ln.strip()}")
                continue
            server, user, pw = parsed
            prof = make_profile(f"FB {len(existing) + added + 1}")
            prof.proxy_server, prof.proxy_user, prof.proxy_pass = server, user, pw
            existing.append(prof)
            added += 1
    else:
        n = 50
        for _ in range(n):
            existing.append(make_profile(f"FB {len(existing) + 1}"))
            added += 1

    P.save_profiles(existing)
    print(f"Done. {added} profiles add hue. Total ab: {len(existing)}.")
    print("Ab `python main.py` chalao, proxy edit dialog se add/verify kar sakte ho.")


if __name__ == "__main__":
    main()

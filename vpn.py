"""
Har profile ka apna VPN: kai VPN ek sath, har profile alag location par.

VPN ki Windows app poore PC ko ek hi location deti hai. Yahan har location ka ek
chhota tunnel 127.0.0.1 par proxy deta hai aur sirf wahi profile us se guzarti hai:

  WireGuard (.conf)  -> wireproxy    Surfshark, NordVPN, Proton, Mullvad, apna server...
  OpenVPN   (.ovpn)  -> sing-box     ExpressVPN, PIA, CyberGhost...
  VPN Gate           -> sing-box     free, public servers (vpngate.net)
  Tor                -> tor          free, open source

Files:
  data/surfshark/*.conf        Surfshark (key: _wg_key.json)
  data/vpn/<vpn>/*.conf|.ovpn  baqi VPN (naam, login: _vpn.json)

Profile me location ki "key" save hoti hai: Surfshark = file ka naam (purani
profiles waisi hi chalti hain), baqi = "<vpn>/<file>", "vpngate/jp", "tor/de".

Ek location ko kai profiles ek waqt me chalayen to wo ek hi tunnel share karti hain.
Tunnel na bane to browser khulta hi nahi, asli IP kabhi istemal nahi hota.
"""

import atexit
import base64
import csv
import io
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

import engines
import openvpn
from profiles import APP_DIR, DATA_DIR
from i18n import tr

SURFSHARK_DIR = DATA_DIR / "surfshark"
SURFSHARK_DIR.mkdir(parents=True, exist_ok=True)
VPN_DIR = DATA_DIR / "vpn"

SURFSHARK, GATE, TOR = "surfshark", "vpngate", "tor"
FREE = (GATE, TOR)

MODE_OFF, MODE_AUTO, MODE_MANUAL = "off", "auto", "manual"

# Surfshark server codes -> mulk ka naam (jo na mile wo code hi dikhega)
COUNTRIES = {
    "us": "United States", "uk": "United Kingdom", "gb": "United Kingdom",
    "ca": "Canada", "au": "Australia", "nz": "New Zealand", "de": "Germany",
    "nl": "Netherlands", "fr": "France", "es": "Spain", "it": "Italy",
    "pt": "Portugal", "ie": "Ireland", "be": "Belgium", "ch": "Switzerland",
    "at": "Austria", "se": "Sweden", "no": "Norway", "dk": "Denmark",
    "fi": "Finland", "pl": "Poland", "cz": "Czechia", "ro": "Romania",
    "hu": "Hungary", "gr": "Greece", "tr": "Turkey", "ua": "Ukraine",
    "jp": "Japan", "kr": "South Korea", "sg": "Singapore", "hk": "Hong Kong",
    "tw": "Taiwan", "in": "India", "pk": "Pakistan", "ae": "UAE",
    "sa": "Saudi Arabia", "il": "Israel", "za": "South Africa", "eg": "Egypt",
    "br": "Brazil", "mx": "Mexico", "ar": "Argentina", "cl": "Chile",
    "co": "Colombia", "my": "Malaysia", "th": "Thailand", "id": "Indonesia",
    "ph": "Philippines", "vn": "Vietnam",
    "al": "Albania", "dz": "Algeria", "ad": "Andorra", "am": "Armenia",
    "az": "Azerbaijan", "bs": "Bahamas", "bd": "Bangladesh", "bz": "Belize",
    "bt": "Bhutan", "bo": "Bolivia", "ba": "Bosnia", "bn": "Brunei",
    "bg": "Bulgaria", "kh": "Cambodia", "cr": "Costa Rica", "hr": "Croatia",
    "cy": "Cyprus", "ec": "Ecuador", "ee": "Estonia", "ge": "Georgia",
    "gh": "Ghana", "gl": "Greenland", "is": "Iceland", "im": "Isle of Man",
    "kz": "Kazakhstan", "la": "Laos", "lv": "Latvia", "li": "Liechtenstein",
    "lt": "Lithuania", "lu": "Luxembourg", "mo": "Macau", "mt": "Malta",
    "md": "Moldova", "mc": "Monaco", "mn": "Mongolia", "me": "Montenegro",
    "ma": "Morocco", "mm": "Myanmar", "np": "Nepal", "ng": "Nigeria",
    "mk": "North Macedonia", "pa": "Panama", "py": "Paraguay", "pe": "Peru",
    "pr": "Puerto Rico", "rs": "Serbia", "sk": "Slovakia", "si": "Slovenia",
    "lk": "Sri Lanka", "uy": "Uruguay", "uz": "Uzbekistan", "ve": "Venezuela",
    "ru": "Russia", "by": "Belarus", "iq": "Iraq", "ir": "Iran",
    "cn": "China", "ke": "Kenya", "tn": "Tunisia", "jo": "Jordan", "kw": "Kuwait",
    "qa": "Qatar", "om": "Oman", "bh": "Bahrain",
}

# Shehron ke poore naam: search "new york" / "frankfurt" se bhi chale
CITIES = {
    "ad-leu": "Andorra la Vella", "ae-dub": "Dubai", "al-tia": "Tirana",
    "am-evn": "Yerevan", "ar-bua": "Buenos Aires", "at-vie": "Vienna", "au-adl": "Adelaide",
    "au-bne": "Brisbane", "au-mel": "Melbourne", "au-per": "Perth", "au-syd": "Sydney",
    "az-bak": "Baku", "ba-sjj": "Sarajevo", "bd-dac": "Dhaka", "be-anr": "Antwerp",
    "be-bru": "Brussels", "bg-sof": "Sofia", "bn-bwn": "Bandar Seri Begawan",
    "bo-sre": "Sucre", "br-sao": "Sao Paulo", "bs-nas": "Nassau", "bt-pbh": "Thimphu",
    "bz-blp": "Belmopan", "ca-mon": "Montreal", "ca-tor": "Toronto", "ca-van": "Vancouver",
    "ch-zur": "Zurich", "cl-san": "Santiago", "co-bog": "Bogota", "cr-sjn": "San Jose",
    "cz-prg": "Prague", "de-ber": "Berlin", "de-fra": "Frankfurt", "dk-cph": "Copenhagen",
    "dz-alg": "Algiers", "ec-uio": "Quito", "ee-tll": "Tallinn", "eg-cai": "Cairo",
    "es-bcn": "Barcelona", "es-mad": "Madrid", "es-vlc": "Valencia", "fi-hel": "Helsinki",
    "fr-bod": "Bordeaux", "fr-mrs": "Marseille", "fr-par": "Paris", "ge-tbs": "Tbilisi",
    "gh-acc": "Accra", "gl-goh": "Nuuk", "gr-ath": "Athens", "hk-hkg": "Hong Kong",
    "hr-zag": "Zagreb", "hu-bud": "Budapest", "id-jak": "Jakarta", "ie-dub": "Dublin",
    "il-tlv": "Tel Aviv", "im-iom": "Isle of Man", "in-del": "Delhi", "in-mum": "Mumbai",
    "is-rkv": "Reykjavik", "it-mil": "Milan", "it-rom": "Rome", "jp-tok": "Tokyo",
    "kh-pnh": "Phnom Penh", "kr-seo": "Seoul", "kz-ura": "Oral", "la-vte": "Vientiane",
    "li-qvu": "Vaduz", "lk-cmb": "Colombo", "lt-vno": "Vilnius", "lu-ste": "Steinsel",
    "lv-rig": "Riga", "ma-rab": "Rabat", "mc-mcm": "Monte Carlo", "md-chi": "Chisinau",
    "me-tgd": "Podgorica", "mk-skp": "Skopje", "mm-nyt": "Naypyidaw",
    "mn-uln": "Ulaanbaatar", "mo-mfm": "Macau", "mt-mla": "Malta", "mx-qro": "Queretaro",
    "my-kul": "Kuala Lumpur", "ng-lag": "Lagos", "nl-ams": "Amsterdam", "no-osl": "Oslo",
    "np-ktm": "Kathmandu", "nz-akl": "Auckland", "pa-pac": "Panama City", "pe-lim": "Lima",
    "ph-mnl": "Manila", "pk-khi": "Karachi", "pl-gdn": "Gdansk", "pl-waw": "Warsaw",
    "pr-sju": "San Juan", "pt-lis": "Lisbon", "pt-opo": "Porto", "py-asu": "Asuncion",
    "ro-buc": "Bucharest", "rs-beg": "Belgrade", "sa-ruh": "Riyadh", "se-sto": "Stockholm",
    "sg-sng": "Singapore", "si-lju": "Ljubljana", "sk-bts": "Bratislava",
    "th-bkk": "Bangkok", "tr-ist": "Istanbul", "tw-tai": "Taipei", "ua-iev": "Kyiv",
    "uk-edi": "Edinburgh", "uk-gla": "Glasgow", "uk-lon": "London", "uk-man": "Manchester",
    "us-ash": "Ashburn", "us-atl": "Atlanta", "us-bdn": "Bend", "us-bna": "Nashville",
    "us-bos": "Boston", "us-buf": "Buffalo", "us-chi": "Chicago", "us-clt": "Charlotte",
    "us-dal": "Dallas", "us-den": "Denver", "us-dtw": "Detroit", "us-kan": "Kansas City",
    "us-las": "Las Vegas", "us-lax": "Los Angeles", "us-ltm": "Latham", "us-mia": "Miami",
    "us-nyc": "New York", "us-oma": "Omaha", "us-phx": "Phoenix", "us-sea": "Seattle",
    "us-sfo": "San Francisco", "us-sjc": "San Jose", "us-slc": "Salt Lake City",
    "uy-mvd": "Montevideo", "uz-tas": "Tashkent", "ve-car": "Caracas",
    "vn-hcm": "Ho Chi Minh City", "za-jnb": "Johannesburg",
}

# log jo aam taur par likhte hain -> COUNTRIES wala naam
_ALIASES = {"usa": "united states", "america": "united states", "england": "united kingdom",
            "britain": "united kingdom", "emirates": "uae",
            "holland": "netherlands", "korea": "south korea"}


def search_locations(text: str, locs=None) -> list:
    """Har lafz country/shehar/code me kahin bhi mile. Pehle wo jin me lafz
    shuru se milta hai ("us" -> United States, phir Australia)."""
    words = (text or "").lower().replace("-", " ").replace(",", " ").split()
    hits = []
    for l in (list_locations() if locs is None else locs):
        hay = f"{l.label} {l.code} {l.vpn}".lower().replace("-", " ").replace("·", " ")
        extra = " ".join(k for k, v in _ALIASES.items() if v in hay)
        parts = f"{hay} {extra}".split()
        if all(any(w in p for p in parts) for w in words):
            hits.append((not all(any(p.startswith(w) for p in parts) for w in words), l.provider in FREE, l.label, l.key, l))
    return [h[-1] for h in sorted(hits, key=lambda h: h[:-1])]


# lowercase -> wireproxy ka asal key naam (case safe rakhne ke liye)
_IFACE_KEYS = {"privatekey": "PrivateKey", "address": "Address", "dns": "DNS",
               "mtu": "MTU", "listenport": "ListenPort"}
_PEER_KEYS = {"publickey": "PublicKey", "presharedkey": "PreSharedKey",
              "endpoint": "Endpoint", "allowedips": "AllowedIPs",
              "persistentkeepalive": "PersistentKeepalive"}


@dataclass
class Location:
    key: str        # profile me yehi save hota hai (upar docstring dekhein)
    code: str       # e.g. "us-nyc"
    label: str      # e.g. "United States - New York"
    path: Path | None
    provider: str = SURFSHARK     # folder ka naam / "vpngate" / "tor"
    vpn: str = "Surfshark"        # dikhane wala naam

    @property
    def title(self) -> str:
        return f"{self.vpn} · {self.label}"


# ---- config files ------------------------------------------------------------
def _parse_conf(path: Path) -> dict:
    """WireGuard .conf -> {"interface": {...}, "peer": {...}} (keys lowercase)."""
    out = {"interface": {}, "peer": {}}
    sect = None
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            sect = line[1:-1].strip().lower()
            if sect == "peer" and out["peer"]:
                break                       # sirf pehla [Peer]
            continue
        if "=" in line and sect in out:
            k, v = line.split("=", 1)
            out[sect][k.strip().lower()] = v.strip()
    return out


def _code_from(path: Path, conf: dict) -> str:
    host = conf["peer"].get("endpoint", "").rsplit(":", 1)[0]
    first = (host or path.stem).split(".")[0].lower()
    return first or path.stem.lower()


# file ke naam me aane wale faltu lafz ("my_expressvpn_usa_-_new_york_udp")
_NOISE = {"my", "wg", "udp", "tcp", "vpn", "free", "config", "conf", "ovpn", "openvpn",
          "wireguard", "prod", "com", "net", "nordvpn", "expressvpn", "protonvpn", "proton",
          "mullvad", "windscribe", "surfshark", "pia", "cyberghost", "strong", "aes", "128",
          "256", "gcm", "cbc", "default"}
_NAME2CC = {v.lower(): k for k, v in COUNTRIES.items() if k != "gb"}
_NAME2CC.update({a: _NAME2CC[n] for a, n in _ALIASES.items() if n in _NAME2CC})


def guess_country(name: str) -> str:
    """File/server ke naam se mulk ka code, pata na chale to ""."""
    words = [w for w in re.split(r"[^a-z0-9]+", name.lower()) if w and w not in _NOISE]
    text = f" {' '.join(words)} "
    for n in sorted(_NAME2CC, key=len, reverse=True):
        if f" {n} " in text:
            return _NAME2CC[n]
    for city_code, city in CITIES.items():
        if f" {city.lower()} " in text:
            return city_code.split("-")[0]
    m = re.fullmatch(r"([a-z]{2})\d*", words[0]) if words else None
    return m[1] if m and m[1] in COUNTRIES else ""


_loc_cache: dict = {}           # path -> (mtime, Location): sainkron files har dafa na parho


def _file_location(f: Path, pid: str, vpn: str):
    try:
        mt = f.stat().st_mtime_ns
        hit = _loc_cache.get(f)
        if hit and hit[0] == mt and (hit[1] is None or hit[1].vpn == vpn):
            return hit[1]
        if f.suffix.lower() == ".ovpn":
            conf = None
            rem = openvpn.parse(f.read_text(encoding="utf-8", errors="ignore"))["remotes"]
            host = rem[0][0] if rem else ""
        else:
            conf = _parse_conf(f)
            host = conf["peer"].get("endpoint", "")
    except OSError:
        return None
    loc = None
    if host and pid == SURFSHARK:
        code = _code_from(f, conf)
        cc, _, city = code.partition("-")
        country = COUNTRIES.get(cc, cc.upper())
        name = CITIES.get(code, city)
        label = f"{country} - {name}" if name and name != country else country
        loc = Location(f.stem, code, label, f, pid, vpn)
    elif host:
        cc = guess_country(f.stem) or guess_country(host.rsplit(":", 1)[0])
        label = f"{COUNTRIES[cc]} - {f.stem}" if cc else f.stem
        loc = Location(f"{pid}/{f.name}", cc or f.suffix[1:].lower(), label, f, pid, vpn)
    _loc_cache[f] = (mt, loc)
    return loc


def _files(d: Path) -> list:
    return sorted(f for f in d.glob("*") if f.suffix.lower() in (".conf", ".ovpn"))


def list_locations(free: bool = True) -> list[Location]:
    locs = []
    for pid, info in providers().items():
        for f in _files(provider_dir(pid)):
            loc = _file_location(f, pid, info["name"])
            if loc:
                locs.append(loc)
    if free:
        locs += [_gate_location(cc) for cc in gate_countries()]
        locs += [_tor_location(cc) for cc in TOR_COUNTRIES]
    return locs


def get_location(key: str):
    if not key:
        return None
    pid, slash, name = key.partition("/")
    if not slash:
        return _file_location(SURFSHARK_DIR / f"{Path(key).name}.conf", SURFSHARK, "Surfshark")
    if pid == GATE:
        return _gate_location(name)
    if pid == TOR:
        return _tor_location(name) if name in TOR_COUNTRIES else None
    info = providers().get(pid)
    return _file_location(provider_dir(pid) / Path(name).name, pid, info["name"]) if info else None


# ---- VPN list (Surfshark + jo user ne add kiye) ---------------------------------
def provider_dir(pid: str) -> Path:
    return SURFSHARK_DIR if pid == SURFSHARK else VPN_DIR / pid


def _info(pid: str) -> dict:
    try:
        d = json.loads((VPN_DIR / pid / "_vpn.json").read_text(encoding="utf-8"))
    except Exception:
        d = {}
    return {"name": d.get("name") or pid, "user": d.get("user", ""),
            "password": d.get("password", ""), "private_key": d.get("private_key", "")}


def providers() -> dict:
    out = {SURFSHARK: {"name": "Surfshark", "user": "", "password": "", "private_key": ""}}
    if VPN_DIR.is_dir():
        for d in sorted(VPN_DIR.iterdir()):
            if d.is_dir():
                out[d.name] = _info(d.name)
    return out


def _save_info(pid: str, info: dict) -> None:
    p = VPN_DIR / pid / "_vpn.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def set_login(pid: str, user: str, password: str) -> None:
    _save_info(pid, dict(_info(pid), user=user.strip(), password=password))


def set_provider_key(pid: str, priv: str) -> None:
    _check_key(priv)
    _save_info(pid, dict(_info(pid), private_key=priv.strip()))


def provider_status(pid: str) -> dict:
    """{"count", "kinds": "WireGuard/OpenVPN", "need": "" | "key" | "login"}"""
    kinds, need, n = set(), "", 0
    info = _info(pid)
    for f in _files(provider_dir(pid)):
        n += 1
        if f.suffix.lower() == ".ovpn":
            kinds.add("OpenVPN")
            if not need and not info["user"] and openvpn.needs_login(
                    openvpn.parse(f.read_text(encoding="utf-8", errors="ignore"))):
                need = "login"
        else:
            kinds.add("WireGuard")
            if not need and not _wg_key_for(pid, info, _parse_conf(f)):
                need = "key"
    return {"count": n, "kinds": " + ".join(sorted(kinds)), "need": need}


_HOSTS = (("surfshark", "Surfshark"), ("nordvpn", "NordVPN"), ("proton", "Proton VPN"),
          ("mullvad", "Mullvad"), ("windscribe", "Windscribe"), ("whiskergalaxy", "Windscribe"),
          ("expressvpn", "ExpressVPN"), ("expressnetw", "ExpressVPN"),
          ("privateinternetaccess", "Private Internet Access"), ("cyberghost", "CyberGhost"),
          ("ivpn", "IVPN"), ("airvpn", "AirVPN"), ("airservers", "AirVPN"),
          ("torguard", "TorGuard"), ("purevpn", "PureVPN"), ("ipvanish", "IPVanish"),
          ("hide.me", "hide.me"), ("privado", "PrivadoVPN"), ("vyprvpn", "VyprVPN"))


def read_vpn_files(paths) -> tuple[list, list]:
    """.conf / .ovpn / .zip -> ([(naam, text)], [masle]). .ovpn jin alag files
    (ca.crt waghera) ka naam leti hai wo bhi isi me jor di jati hain."""
    raw, good, bad = [], [], []
    for p in map(Path, paths):
        try:
            if p.suffix.lower() == ".zip":
                with zipfile.ZipFile(p) as z:
                    side = {Path(i.filename).name: i for i in z.infolist()
                            if not i.is_dir() and i.file_size < 512 * 1024}
                    for n, i in side.items():
                        if n.lower().endswith((".conf", ".ovpn")):
                            raw.append((n, z.read(i), lambda x, s={k: z.read(v) for k, v in side.items()
                                        if not k.lower().endswith((".conf", ".ovpn"))}: s.get(x)))
            else:
                def near(x, d=p.parent):
                    f = d / x
                    return f.read_bytes() if f.is_file() and f.stat().st_size < 512 * 1024 else None
                raw.append((p.name, p.read_bytes(), near))
        except (OSError, zipfile.BadZipFile, RuntimeError) as e:
            bad.append(f"{p.name}: {e}")
    for name, data, near in raw:
        text = data.decode("utf-8", "ignore").lstrip("\ufeff")
        name = re.sub(r"[^\w .()+@#-]", "_", name).strip(" .")
        if name.lower().endswith(".ovpn"):
            conf = openvpn.parse(text)
            if not conf["remotes"]:
                bad.append(tr("{0}: is me server (remote) nahi likha", name))
                continue
            for opt in ("ca", "cert", "key", "tls-auth", "tls-crypt", "tls-crypt-v2"):
                arg = conf["opts"].get(opt)
                side = near(Path(arg[0]).name) if arg and opt not in conf["inline"] else None
                if side:
                    text += f"\n<{opt}>\n{side.decode('utf-8', 'ignore').strip()}\n</{opt}>\n"
            miss = openvpn.missing_files(openvpn.parse(text))
            if miss:
                bad.append(tr("{0}: ye file sath nahi hai: {1}", name, ', '.join(miss)))
                continue
        elif "[interface]" not in text.lower() or "endpoint" not in text.lower():
            bad.append(tr("{0}: ye WireGuard ki file nahi lagti", name))
            continue
        good.append((name, text))
    return good, bad


def guess_provider(files) -> str:
    blob = " ".join(
        ln.lower() for _, t in files[:5] for ln in t.splitlines()
        if ln.strip().lower().startswith(("remote ", "endpoint", "# key for", "#")))
    names = " ".join(n for n, _ in files).lower()
    return next((name for text in (names, blob) for h, name in _HOSTS if h in text), "")


def add_vpn(name: str, files) -> str:
    """Files ko is naam ke VPN me rakho (pehle se ho to usi me jama). pid wapas."""
    name = " ".join(name.split()) or tr("Mera VPN")
    if name.lower() == "surfshark" and all(n.lower().endswith(".conf") for n, _ in files):
        pid = SURFSHARK
    else:
        pid = next((k for k, v in providers().items()
                    if k != SURFSHARK and v["name"].lower() == name.lower()), "")
        if not pid:
            base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "vpn"
            if base in (SURFSHARK, *FREE):
                base += "-vpn"
            pid, i = base, 2
            while (VPN_DIR / pid).exists():
                pid, i = f"{base}-{i}", i + 1
    d = provider_dir(pid)
    d.mkdir(parents=True, exist_ok=True)
    if pid != SURFSHARK and not (d / "_vpn.json").exists():
        _save_info(pid, {"name": name})
    for fn, text in files:
        (d / fn).write_text(text, encoding="utf-8")
    return pid


def remove_vpn(pid: str) -> None:
    if pid in (SURFSHARK, *FREE) or pid not in providers():
        raise ValueError(tr("Ye VPN hataya nahi ja sakta."))
    shutil.rmtree(VPN_DIR / pid)


# ---- Free: VPN Gate ---------------------------------------------------------------
GATE_API = "https://www.vpngate.net/api/iphone/"
_GATE_FILE = VPN_DIR / "_vpngate.json"      # {"countries": {cc: naam}, "last": {cc: ip}}
_gate_rows = {"t": 0.0, "rows": []}
_gate_lock = threading.Lock()


def _gate_state() -> dict:
    try:
        d = json.loads(_GATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        d = {}
    return {"countries": d.get("countries") or {"jp": "Japan", "kr": "South Korea"},
            "last": d.get("last") or {}}


def _gate_save(**kw) -> None:
    with _gate_lock:
        VPN_DIR.mkdir(parents=True, exist_ok=True)
        tmp = _GATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(_gate_state(), **kw), indent=1), encoding="utf-8")
        os.replace(tmp, _GATE_FILE)


def gate_countries() -> dict:
    return _gate_state()["countries"]


def _gate_location(cc: str):
    if not re.fullmatch(r"[a-z]{2}", cc or ""):
        return None
    name = COUNTRIES.get(cc) or gate_countries().get(cc) or cc.upper()
    return Location(f"{GATE}/{cc}", cc, name, None, GATE, "VPN Gate (free)")


def gate_refresh(max_age: float = 600) -> list:
    """Chalu free servers ki taza list [(cc, ip, score, ovpn text)]."""
    if _gate_rows["rows"] and time.time() - _gate_rows["t"] < max_age:
        return _gate_rows["rows"]
    req = urllib.request.Request(GATE_API, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=25) as r:
        text = r.read(20 * 2**20).decode("utf-8", "ignore")
    rows, names = [], {}
    for c in csv.reader(io.StringIO(text)):
        if len(c) < 15 or c[0].startswith(("*", "#")) or not re.fullmatch("[A-Z]{2}", c[6]):
            continue
        try:
            cfg = base64.b64decode(c[14]).decode("utf-8", "ignore")
            rows.append((c[6].lower(), c[1], int(c[2] or 0), cfg))
        except ValueError:
            continue
        names[c[6].lower()] = COUNTRIES.get(c[6].lower(), c[5])
    if rows:
        _gate_rows.update(t=time.time(), rows=rows)
        _gate_save(countries=dict(sorted(names.items(), key=lambda x: x[1])))
    return rows


# ---- Free: Tor --------------------------------------------------------------------
TOR_COUNTRIES = ("us", "de", "nl", "fr", "uk", "ca", "ch", "se", "at", "ro", "pl", "fi", "no")


def _tor_location(cc: str) -> Location:
    return Location(f"{TOR}/{cc}", cc, COUNTRIES[cc], None, TOR, "Tor (free)")


# ---- WireGuard key (har PC / team member ki apni) ------------------------------
# Ek hi key do PCs par ek server se judi ho to server sirf aakhri wale ko jawab
# deta hai -> dusre ka VPN atak jata hai. Is liye har PC apni key rakhta hai:
# data/surfshark/_wg_key.json. Config files me PrivateKey ho ya na ho, tunnel
# hamesha is file wali key use karta hai (agar mojood ho).
KEY_FILE = SURFSHARK_DIR / "_wg_key.json"

_P = 2 ** 255 - 19


def _x25519_base(k: bytes) -> bytes:
    """Curve25519 public key (RFC 7748 ladder), pure python."""
    k = bytearray(k)
    k[0] &= 248; k[31] &= 127; k[31] |= 64
    n = int.from_bytes(k, "little")
    x1, x2, z2, x3, z3, swap = 9, 1, 0, 9, 1, 0
    for t in reversed(range(255)):
        bit = (n >> t) & 1
        swap ^= bit
        if swap:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = bit
        a, b = (x2 + z2) % _P, (x2 - z2) % _P
        aa, bb = a * a % _P, b * b % _P
        e = (aa - bb) % _P
        c, d = (x3 + z3) % _P, (x3 - z3) % _P
        da, cb = d * a % _P, c * b % _P
        x3 = (da + cb) ** 2 % _P
        z3 = x1 * (da - cb) ** 2 % _P
        x2 = aa * bb % _P
        z2 = e * (aa + 121665 * e) % _P
    if swap:
        x2, z2 = x3, z3
    return (x2 * pow(z2, _P - 2, _P) % _P).to_bytes(32, "little")


def _check_key(priv: str) -> bytes:
    priv = (priv or "").strip()
    try:
        raw = base64.b64decode(priv, validate=True)
    except Exception:
        raw = b""
    if len(raw) != 32:
        raise ValueError(tr("Ye WireGuard private key nahi lagti (44 characters, '=' "
                            "par khatam hoti hai)."))
    return raw


def public_key_of(priv: str) -> str:
    return base64.b64encode(_x25519_base(_check_key(priv))).decode()


def key_info():
    """(name, public_key) ya None — kabhi private key wapas nahi deta."""
    try:
        d = json.loads(KEY_FILE.read_text(encoding="utf-8"))
        priv = d.get("private_key", "")
        _check_key(priv)
        return d.get("name", ""), d.get("public_key") or public_key_of(priv)
    except Exception:
        return None


def _private_key():
    try:
        priv = json.loads(KEY_FILE.read_text(encoding="utf-8")).get("private_key", "")
        _check_key(priv)
        return priv.strip()
    except Exception:
        return None


def set_private_key(priv: str, name: str = "") -> str:
    """Nayi key save karo + saari .conf files me laga do. Public key wapas."""
    priv = priv.strip()
    pub = public_key_of(priv)            # ghalat key -> ValueError
    tmp = KEY_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"private_key": priv, "public_key": pub,
                               "name": name.strip()}, indent=1), encoding="utf-8")
    os.replace(tmp, KEY_FILE)
    for f in SURFSHARK_DIR.glob("*.conf"):
        try:
            lines = f.read_text(encoding="utf-8", errors="ignore").splitlines()
            out, done = [], False
            for ln in lines:
                if ln.strip().lower().startswith("privatekey"):
                    if not done:
                        out.append(f"PrivateKey = {priv}")
                        done = True
                    continue
                out.append(ln)
                if ln.strip().lower() == "[interface]" and not done:
                    out.append(f"PrivateKey = {priv}")
                    done = True
            f.write_text("\n".join(out) + "\n", encoding="utf-8")
        except OSError:
            pass
    return pub


def _wg_key_for(pid: str, info: dict, conf: dict):
    """Is file ke liye kaunsi private key: Surfshark me PC ki apni key pehle."""
    own = conf["interface"].get("privatekey", "")
    if pid == SURFSHARK:
        return _private_key() or own
    try:
        _check_key(own)          # khali ya "<insert key here>" -> VPN ki alag key
        return own
    except ValueError:
        return info["private_key"]


def location_label(key: str) -> str:
    loc = get_location(key)
    return loc.title if loc else f"{key} (file missing)"


def pick_auto(profiles, exclude_id: str = "", avoid: str = ""):
    """Auto: woh location chuno jo sab se kam profiles use kar rahe hon
    (barabar hon to random). avoid = ye location na chuno (agar aur hon).
    Koi config na ho to None."""
    # Free (VPN Gate / Tor) khud se kabhi nahi: un ka IP badalta rehta hai.
    # Jin VPN ki key/login lagi ho wo pehle.
    locs = list_locations(free=False)
    need = {pid: provider_status(pid)["need"] for pid in {l.provider for l in locs}}
    locs = [l for l in locs if not need[l.provider]] or locs
    if avoid and len(locs) > 1:
        locs = [l for l in locs if l.key != avoid]
    if not locs:
        return None
    used: dict[str, int] = {}
    for p in profiles:
        if p.id != exclude_id and getattr(p, "vpn_mode", MODE_OFF) != MODE_OFF:
            used[p.vpn_location] = used.get(p.vpn_location, 0) + 1
    low = min(used.get(l.key, 0) for l in locs)
    return random.choice([l for l in locs if used.get(l.key, 0) == low]).key


def ensure_location(profile, profiles) -> bool:
    """Launch se pehle: Auto profile ki location ki file na mile to nayi chuno.
    Return True agar profile change hua (save karna hoga)."""
    if getattr(profile, "vpn_mode", MODE_OFF) != MODE_AUTO:
        return False
    if profile.vpn_location and get_location(profile.vpn_location):
        return False
    new = pick_auto(profiles, exclude_id=profile.id)
    if new and new != profile.vpn_location:
        profile.vpn_location = new
        return True
    return False


# ---- wireproxy binary --------------------------------------------------------
def _stable_copy(src: Path) -> Path:
    """Exe ke andar wala wireproxy har run pe naye _MEIxxxx temp folder me
    nikalta hai, is liye Windows Firewall har dafa naya program samajh kar
    'Allow access' poochta hai. Isay ek fixed jagah (data/bin) copy kar ke wahan
    se chalao: ek dafa Allow karne ke baad dobara nahi poochega."""
    dst = DATA_DIR / "bin" / src.name
    try:
        if not dst.is_file() or dst.stat().st_size != src.stat().st_size:
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_suffix(".tmp")
            shutil.copyfile(src, tmp)
            os.replace(tmp, dst)
        return dst
    except OSError:
        # copy na ho saki (file chal rahi / locked) -> jo mojood hai wo chalao
        return dst if dst.is_file() else src


def wireproxy_path():
    names = ["wireproxy.exe", "wireproxy"]
    base = getattr(sys, "_MEIPASS", None)
    if base:
        for n in names:
            p = Path(base) / "bin" / n
            if p.is_file():
                return _stable_copy(p)
    for d in [APP_DIR / "bin", APP_DIR, DATA_DIR / "bin"]:
        for n in names:
            p = d / n
            if p.is_file():
                return p
    return None


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _port_open(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


_bad_ips: dict = {}          # jawab na dene wale server IPs -> kab fail hue


def _endpoint_ips(host: str) -> list:
    """Hostname ke saare IPv4 (random order; 10 min me fail hue wale aakhir me)."""
    try:
        ips = list({ai[4][0] for ai in socket.getaddrinfo(host, None, socket.AF_INET)})
    except OSError:
        return []
    random.shuffle(ips)
    now = time.time()
    return sorted(ips, key=lambda ip: now - _bad_ips.get(ip, 0) < 600)


# ---- tunnels (ek location = ek process, ref-counted) -------------------------
class Tunnel:
    def __init__(self, loc: Location):
        self.loc = loc
        self.socks_port = 0
        self.http_port = 0
        self.proc = None
        self.refs = 0
        self._cfg = None
        self._log = None
        self.endpoint_ip = None
        self.cancelled = False

    @property
    def check_url(self) -> str:
        """requests ke liye proxy (Tor ka HTTP port sirf https deta hai)."""
        return (f"socks5h://127.0.0.1:{self.socks_port}" if self.loc.provider == TOR
                else f"http://127.0.0.1:{self.http_port}")

    def start(self):
        if self.loc.provider == TOR:
            self._start_tor()
        elif self.loc.provider == GATE:
            self._start_gate()
        elif self.loc.path.suffix.lower() == ".ovpn":
            self._start_ovpn()
        else:
            self._start_wg()

    # ---- OpenVPN (sing-box) ----
    def _start_ovpn(self):
        info = _info(self.loc.provider)
        conf = openvpn.parse(self.loc.path.read_text(encoding="utf-8", errors="ignore"))
        if openvpn.needs_login(conf) and not info["user"]:
            raise RuntimeError(tr("{0} ka username/password nahi laga. Upar 🌐 VPN "
                                  "button dabayein, VPN chunein aur 🔑 Key / Login "
                                  "dabayein.", self.loc.vpn))
        servers = []
        for host, port, proto in conf["remotes"]:
            servers += [(ip, port, proto) for ip in _endpoint_ips(host)[:2]]
        if not servers:
            raise RuntimeError(tr("{0}: server ka pata nahi mila (DNS).", self.loc.title))
        if "remote-random" in conf["opts"]:
            random.shuffle(servers)
        last = ""
        for srv in servers[:4]:
            last = self._race([(conf, srv, info["user"], info["password"])], 20)
            if not last or "password" in last:
                break
        if last:
            raise RuntimeError(tr("{0} connect nahi hua: {1}", self.loc.title, last))

    def _start_gate(self):
        try:
            rows = gate_refresh()
        except OSError as e:
            raise RuntimeError(tr("VPN Gate ki server list nahi mili: {0}", e)) from None
        prev = _gate_state()["last"].get(self.loc.code)
        now = time.time()
        # pichli dafa wala server pehle, taake IP jitna ho sake wahi rahe
        rows = sorted((r for r in rows if r[0] == self.loc.code),
                      key=lambda r: (now - _bad_ips.get(r[1], 0) < 600, r[1] != prev, -r[2]))
        cands = []
        for _cc, ip, _s, text in rows:
            conf = openvpn.parse(text)
            if conf["remotes"]:
                cands.append((conf, (ip, *conf["remotes"][0][1:]), "vpn", "vpn"))
        if prev and cands and cands[0][1][0] == prev:
            groups = [cands[:1]] + [cands[i:i + 4] for i in range(1, 13, 4)]
        else:
            groups = [cands[i:i + 4] for i in range(0, 12, 4)]
        for g in filter(None, groups):
            if not self._race(g, 12):
                _gate_save(last=dict(_gate_state()["last"], **{self.loc.code: self.endpoint_ip}))
                return
        raise RuntimeError(tr("{0}: is waqt koi free server nahi chal raha. Dusra mulk "
                              "chunein ya thori dair baad koshish karein.", self.loc.title))

    def _race(self, cands, wait: float) -> str:
        """Sab servers ek sath azmao, jo pehle chale wo rakho. "" = chal gaya, warna wajah."""
        exe = engines.ensure("singbox")
        runs, why = [], tr("server ne jawab nahi diya")
        try:
            for conf, srv, user, pw in cands:
                port = _free_port()
                cfg = openvpn.singbox_config(conf, port, user, pw, [srv])
                r = Tunnel(self.loc)
                r.socks_port = r.http_port = port
                r.endpoint_ip = srv[0]
                r._run([str(exe), "run", "-c"], json.dumps(cfg), ".json")
                runs.append(r)
            ok, end = [], time.time() + wait

            def probe(r):
                while time.time() < end and not ok and not self.cancelled and r.alive():
                    if _online(f"http://127.0.0.1:{r.http_port}"):
                        ok.append(r)
                        return
                    time.sleep(0.3)

            ts = [threading.Thread(target=probe, args=(r,), daemon=True) for r in runs]
            for t in ts:
                t.start()
            while time.time() < end and not ok and any(t.is_alive() for t in ts):
                if self.cancelled:
                    raise RuntimeError(tr("band kar diya gaya"))
                if len(runs) == 1 and "authentication failed" in runs[0]._raw_log():
                    return tr("username ya password ghalat hai")
                time.sleep(0.1)
            if not ok:
                if len(runs) == 1:
                    log = runs[0]._raw_log()
                    if "authentication failed" in log:
                        return tr("username ya password ghalat hai")
                    m = re.search(r"FATAL.*?\] ?(.+)", re.sub(r"\x1b\[[0-9;]*m", "", log))
                    why = m[1][:300] if m else why
                for r in runs:
                    _bad_ips[r.endpoint_ip] = time.time()
                return why
            best = ok[0]
            for k in ("proc", "_cfg", "_log", "socks_port", "http_port", "endpoint_ip"):
                setattr(self, k, getattr(best, k))
            runs.remove(best)
            return ""
        finally:
            for r in runs:
                r.stop()

    # ---- Tor ----
    def _start_tor(self):
        exe = engines.ensure("tor")
        cc = {"uk": "gb"}.get(self.loc.code, self.loc.code)
        base = DATA_DIR / "tor"
        d = base / cc
        if not (d / "cached-microdesc-consensus").exists():
            # dusre mulk ki pehle se aayi hui server list -> pehli dafa bhi jaldi
            d.mkdir(parents=True, exist_ok=True)
            old = sorted(base.glob("*/cached-microdesc-consensus"),
                         key=lambda f: f.stat().st_mtime)
            for f in (old[-1].parent.glob("cached-*") if old else []):
                try:
                    shutil.copy2(f, d / f.name)
                except OSError:
                    pass
        self.socks_port, self.http_port = _free_port(), _free_port()
        rc = "\n".join([
            f"SocksPort 127.0.0.1:{self.socks_port}",
            f"HTTPTunnelPort 127.0.0.1:{self.http_port}",
            f'DataDirectory "{d.as_posix()}"',
            f'GeoIPFile "{(exe.parent / "geoip").as_posix()}"',
            f'GeoIPv6File "{(exe.parent / "geoip6").as_posix()}"',
            f"ExitNodes {{{cc}}}", "StrictNodes 1", "ClientOnly 1",
            f"__OwningControllerProcess {os.getpid()}", ""])
        self._run([str(exe), "-f"], rc, ".torrc")
        end, url = time.time() + 120, f"http://127.0.0.1:{self.http_port}"
        while time.time() < end and self.alive() and not self.cancelled:
            if "Bootstrapped 100%" in self._raw_log() and _online(url, 15):
                return
            time.sleep(0.5)
        pct = re.findall(r"Bootstrapped (\d+)%", self._raw_log())
        self.stop()
        raise RuntimeError(tr("{0} connect nahi hua ({1}% tak pohncha). Dobara koshish "
                              "karein, dusri dafa jaldi hota hai.", self.loc.title, pct[-1] if pct else 0))

    # ---- WireGuard (wireproxy) ----
    def _start_wg(self, timeout: float = 12.0):
        conf = _parse_conf(self.loc.path)
        iface, peer = conf["interface"], conf["peer"]
        priv = _wg_key_for(self.loc.provider, _info(self.loc.provider), conf)
        if not priv:
            raise RuntimeError(
                tr("{0} ki key nahi lagi. Upar 🌐 VPN button dabayein, {1} chunein aur 🔑 "
                   "Key / Login se private key paste karein.", self.loc.vpn, self.loc.vpn))
        iface["privatekey"] = priv
        # wireproxy DNS me sirf IP leta hai (kuch VPN domain bhi likhte hain)
        dns = [x.strip() for x in iface.get("dns", "").split(",")
               if re.fullmatch(r"[\d.]+|[0-9a-fA-F:]*:[0-9a-fA-F:]+", x.strip())]
        iface.pop("dns", None)
        if dns:
            iface["dns"] = ", ".join(dns)
        if not peer.get("publickey"):
            raise RuntimeError(tr("{0} me [Peer] PublicKey nahi hai.", self.loc.path.name))

        # Ek hostname ke peeche kai servers (DNS round-robin). Kuch server hamari
        # key ka jawab nahi dete -> handshake ka intezar karo, na aaye to agla
        # server (IP) try karo. Windows DNS cache har dafa wahi IP deta tha, is
        # liye pehle retry bhi usi kharab server par atakta tha.
        host, _, port = peer.get("endpoint", "").rpartition(":")
        ips = _endpoint_ips(host) if host else []
        tries = ips[:4] or [None]
        last = ""
        for ip in tries:
            ep = f"{ip}:{port}" if ip else peer.get("endpoint", "")
            try:
                if self._spawn(iface, dict(peer, endpoint=ep), timeout):
                    self.endpoint_ip = ip
                    return
                last = tr("server ne jawab nahi diya (handshake nahi hua)")
            except RuntimeError as e:
                last = str(e)
            if ip:
                _bad_ips[ip] = time.time()
            self.stop()
        raise RuntimeError(tr("{0} connect nahi hua: {1}", self.loc.title, last))

    def _spawn(self, iface: dict, peer: dict, timeout: float) -> bool:
        """wireproxy chalao; True = ports khule + handshake hua."""
        exe = wireproxy_path() or engines.ensure("wireproxy")
        self.socks_port, self.http_port = _free_port(), _free_port()
        lines = ["[Interface]"]
        lines += [f"{_IFACE_KEYS[k]} = {v}" for k, v in iface.items() if k in _IFACE_KEYS]
        if "dns" not in iface:
            lines.append("DNS = 1.1.1.1")
        lines.append("[Peer]")
        lines += [f"{_PEER_KEYS[k]} = {v}" for k, v in peer.items() if k in _PEER_KEYS]
        if "allowedips" not in peer:
            lines.append("AllowedIPs = 0.0.0.0/0")
        if "persistentkeepalive" not in peer:
            lines.append("PersistentKeepalive = 25")
        lines += ["[Socks5]", f"BindAddress = 127.0.0.1:{self.socks_port}",
                  "[http]", f"BindAddress = 127.0.0.1:{self.http_port}"]

        self._run([str(exe), "-c"], "\n".join(lines) + "\n", ".conf")
        end = time.time() + timeout
        ports = False
        while time.time() < end:
            if self.proc.poll() is not None:
                err = self._read_log()
                raise RuntimeError(tr("tunnel start nahi hua:\n{0}", err[-800:]))
            if not ports:
                ports = _port_open(self.socks_port) and _port_open(self.http_port)
            if ports:
                break
            time.sleep(0.2)
        if not ports:
            raise RuntimeError("tunnel timeout")
        # handshake (PersistentKeepalive ki wajah se start par hi hota hai)
        hs_end = time.time() + 6
        while time.time() < hs_end:
            if "Received handshake response" in self._raw_log():
                return True
            time.sleep(0.25)
        return False

    def _run(self, cmd: list, config: str, suffix: str):
        """config ko temp file me likh kar program chalao."""
        if self.cancelled:
            raise RuntimeError(tr("band kar diya gaya"))
        fd, self._cfg = tempfile.mkstemp(prefix="wp_", suffix=suffix)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(config)
        # log file me (PIPE nahi: program bahut log likhte hain, pipe bhar kar atak jata)
        lfd, self._log = tempfile.mkstemp(prefix="wp_", suffix=".log")
        os.close(lfd)
        with open(self._log, "wb") as logf:
            self.proc = subprocess.Popen(
                [*cmd, self._cfg], stdin=subprocess.DEVNULL, stdout=logf,
                stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        _tie_to_app(self.proc)

    def _raw_log(self) -> str:
        try:
            return Path(self._log).read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return ""

    def _read_log(self) -> str:
        try:
            lines = Path(self._log).read_text(encoding="utf-8", errors="ignore").splitlines()
            return "\n".join(l for l in lines if "DEBUG" not in l)
        except Exception:
            return ""

    def _drop_cfg(self):
        # config me private key / password hai -> program ne parh li, ab disk par na chhoro
        if self._cfg:
            try:
                os.remove(self._cfg)
            except OSError:
                pass
            self._cfg = None

    def _cleanup_cfg(self):
        self._drop_cfg()
        if self._log:
            try:
                os.remove(self._log)
            except OSError:
                pass
            self._log = None

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
                self.proc.wait(3)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        self.proc = None
        self._cleanup_cfg()

    def alive(self) -> bool:
        return bool(self.proc and self.proc.poll() is None)


_job = None


def _tie_to_app(proc) -> None:
    """App crash ho ya Task Manager se band ho to VPN program bhi band ho jaye."""
    global _job
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes as w
    k = ctypes.WinDLL("kernel32")
    k.CreateJobObjectW.restype = w.HANDLE
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    if not _job:
        # JOBOBJECT_EXTENDED_LIMIT_INFORMATION (x64: 144 bytes), LimitFlags offset 16
        info = ctypes.create_string_buffer(144)
        info[16:20] = (0x2000).to_bytes(4, "little")       # KILL_ON_JOB_CLOSE
        _job = k.CreateJobObjectW(None, None)
        k.SetInformationJobObject(_job, 9, info, 144)
    k.AssignProcessToJobObject(_job, int(proc._handle))


def _sweep_temp() -> None:
    """Purani crash se bachi hui temp files (un me VPN key hoti hai) mitao."""
    for f in Path(tempfile.gettempdir()).glob("wp_*"):
        try:
            if f.suffix in (".conf", ".json", ".torrc", ".log") \
                    and time.time() - f.stat().st_mtime > 600:
                f.unlink()
        except OSError:
            pass                    # abhi istemal me hai


_sweep_temp()

_tunnels: dict[str, Tunnel] = {}
_starting: set = set()
_klocks: dict[str, threading.Lock] = {}
_tlock = threading.Lock()


def _online(proxy: str, timeout: float = 5) -> bool:
    """Is proxy se waqai internet chal raha hai?"""
    op = urllib.request.build_opener(urllib.request.ProxyHandler({"https": proxy}))
    try:
        with op.open("https://www.gstatic.com/generate_204", timeout=timeout) as r:
            return r.status == 204
    except Exception:
        return False


def acquire(key: str) -> Tunnel:
    """Location ka tunnel lo (na chal raha ho to start). release() zaroor karna."""
    loc = get_location(key)
    if not loc:
        raise RuntimeError(tr("VPN location '{0}' ki file nahi mili. Profile edit kar "
                              "ke dusri location chunein, ya 🌐 VPN me wo VPN dobara add "
                              "karein.", key))
    with _tlock:
        lock = _klocks.setdefault(key, threading.Lock())
    # har location ka apna taala: ek slow VPN baqi profiles ko na roke
    with lock:
        with _tlock:
            old = _tunnels.get(key)
            if old and old.alive():
                old.refs += 1
                return old
            _tunnels.pop(key, None)
            t = Tunnel(loc)
            _starting.add(t)
        try:
            if old:
                old.stop()
            t.start()
            t._drop_cfg()
            with _tlock:
                if t.cancelled:
                    raise RuntimeError(tr("band kar diya gaya"))
                t.refs = (old.refs if old else 0) + 1
                _tunnels[key] = t
        except BaseException:
            t.stop()
            raise
        finally:
            with _tlock:
                _starting.discard(t)
        return t


def mark_bad(t) -> None:
    """Tunnel bana lekin internet na chala -> agli dafa ye server na lo."""
    ip = getattr(t, "endpoint_ip", None)
    if ip:
        _bad_ips[ip] = time.time()


def release(key: str) -> None:
    with _tlock:
        t = _tunnels.get(key)
        if not t:
            return
        t.refs -= 1
        if t.refs <= 0:
            t.stop()
            _tunnels.pop(key, None)


def stop_all() -> None:
    with _tlock:
        for t in _starting:
            t.cancelled = True
            t.stop()
        for t in _tunnels.values():
            t.stop()
        _tunnels.clear()
    end = time.time() + 2            # jo abhi jur rahe the un ke program bhi band hon
    while _starting and time.time() < end:
        time.sleep(0.05)


atexit.register(stop_all)   # app band -> VPN processes bhi band

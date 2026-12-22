"""
.ovpn file -> sing-box config.

OpenVPN ka apna Windows client poore PC ka internet badal deta hai. sing-box wahi
OpenVPN server apne andar (userspace) chalata hai aur sirf 127.0.0.1 par ek proxy
deta hai, is liye har profile ka alag OpenVPN server ho sakta hai aur Windows me
koi adapter ya admin ijazat nahi chahiye.
"""

import re

from i18n import tr

_INLINE = ("ca", "cert", "key", "tls-auth", "tls-crypt", "tls-crypt-v2",
           "auth-user-pass", "secret", "peer-fingerprint")


def parse(text: str) -> dict:
    """{"opts": {naam: [args, ...]}, "remotes": [(host, port, proto)], "inline": {...}}"""
    opts, remotes, inline = {}, [], {}
    block, buf = None, []
    for raw in text.lstrip("\ufeff").splitlines():
        line = raw.strip()
        if block:
            if line.lower() == f"</{block}>":
                inline[block] = [b for b in buf if b]
                block = None
            else:
                buf.append(line)
            continue
        m = re.fullmatch(r"<([a-z0-9-]+)>", line.lower())
        if m:
            block, buf = m[1], []
            continue
        if not line or line[0] in "#;":
            continue
        parts = [a or b or c for a, b, c in
                 re.findall(r'"([^"]*)"|\'([^\']*)\'|(\S+)', re.split(r"\s[#;]", line)[0])]
        if not parts:
            continue
        name = parts[0].lstrip("-").lower()
        if name == "remote" and len(parts) > 1:
            remotes.append(parts[1:])
        else:
            opts[name] = parts[1:]
    proto = (opts.get("proto") or ["udp"])[0]
    port = (opts.get("port") or opts.get("rport") or ["1194"])[0]
    out = []
    for r in remotes:
        p = r[2] if len(r) > 2 else proto
        out.append((r[0], int(r[1]) if len(r) > 1 and r[1].isdigit() else int(port),
                    "tcp" if p.lower().startswith("tcp") else "udp"))
    return {"opts": opts, "remotes": out, "inline": inline}


def missing_files(conf: dict) -> list:
    """Wo files jo .ovpn ke andar nahi, sirf un ka naam likha hai ("ca ca.crt")."""
    return [conf["opts"][n][0] for n in _INLINE
            if n not in conf["inline"] and n != "auth-user-pass" and conf["opts"].get(n)]


def needs_login(conf: dict) -> bool:
    return "auth-user-pass" in conf["opts"] and not conf["inline"].get("auth-user-pass")


def _pem(lines: list) -> list:
    """Sirf BEGIN...END wale tukre (upar likhi "Certificate: ..." tafseel hatao)."""
    out, on = [], False
    for ln in lines:
        on = on or ln.startswith("-----BEGIN")
        if on:
            out.append(ln)
        if ln.startswith("-----END"):
            on = False
    return out


def singbox_config(conf: dict, port: int, user: str = "", pw: str = "",
                   servers: list | None = None) -> dict:
    """servers = [(ip, port, proto)] (pehle se resolve kiye hue)."""
    o, inl = conf["opts"], conf["inline"]

    def arg(name, i=0, default=""):
        a = o.get(name) or []
        return a[i] if len(a) > i else default

    if arg("dev", 0, "tun").lower().startswith("tap") or arg("dev-type").lower() == "tap":
        raise RuntimeError(tr("Ye .ovpn file 'tap' qism ki hai, sirf 'tun' chalti hai."))
    miss = missing_files(conf)
    if miss:
        raise RuntimeError(tr("Ye files .ovpn ke sath nahi hain: ") + ", ".join(miss))
    tls = {"certificate": _pem(inl.get("ca", []))}
    if inl.get("cert") and inl.get("key"):
        tls["client_certificate"] = _pem(inl["cert"])
        tls["client_key"] = _pem(inl["key"])
    if inl.get("peer-fingerprint"):
        tls["peer_fingerprint"] = inl["peer-fingerprint"]
    if arg("verify-x509-name"):
        tls["server_name"] = arg("verify-x509-name")
        tls["server_name_type"] = arg("verify-x509-name", 1, "subject")
    if arg("remote-cert-tls"):
        tls["remote_certificate_tls"] = arg("remote-cert-tls")
    if arg("ns-cert-type"):
        tls["ns_certificate_type"] = arg("ns-cert-type")
    if arg("tls-version-min") in ("1.0", "1.1", "1.2", "1.3"):
        tls["version_min"] = arg("tls-version-min")
    if arg("tls-cert-profile"):
        tls["certificate_profile"] = arg("tls-cert-profile")
    direction = {"0": "server", "1": "client"}.get(arg("key-direction") or arg("tls-auth", 1))
    for n in ("tls-auth", "tls-crypt", "tls-crypt-v2"):
        if inl.get(n):
            tls["control_wrap"] = {"type": n.replace("-", "_"),
                                   "key": [x for x in inl[n] if x[0] not in "#;"]}
            if n == "tls-auth" and direction:
                tls["control_wrap"]["direction"] = direction

    ep = {"type": "openvpn-client", "tag": "vpn", "system": False, "mode": "tls",
          "servers": [{"server": h, "server_port": p, "network": pr}
                      for h, p, pr in (servers or conf["remotes"])],
          "tls": tls}
    if "remote-random" in o:
        ep["remote_random"] = True
    login = inl.get("auth-user-pass") or []
    user, pw = user or (login[0] if login else ""), pw or (login[1] if len(login) > 1 else "")
    if user:
        ep["username"], ep["password"] = user, pw
    # "cipher" TLS mode me sirf purane servers ka fallback hai
    dc = arg("data-ciphers") or arg("ncp-ciphers")
    if dc:
        ep["data_ciphers"] = [c.lstrip("?").upper() for c in dc.split(":")
                              if c.upper() != "DEFAULT"]
    elif arg("cipher"):
        std = ["AES-256-GCM", "AES-128-GCM", "CHACHA20-POLY1305"]
        ep["data_ciphers"] = std + ([arg("cipher").upper()]
                                    if arg("cipher").upper() not in std else [])
    fb = arg("data-ciphers-fallback") or arg("cipher")
    if fb:
        ep["data_ciphers_fallback"] = fb.upper()
    if arg("auth"):
        ep["auth"] = arg("auth").upper()
    for n, k in (("fragment", "fragment"), ("mssfix", "mss_fix"), ("tun-mtu", "mtu")):
        if arg(n).isdigit() and int(arg(n)):
            ep[k] = int(arg(n))
    if "comp-lzo" in o:
        ep["compression_lzo"] = arg("comp-lzo", 0, "adaptive")
        ep["allow_compression"] = "asym"
    if "compress" in o:
        ep["compression"] = arg("compress", 0, "stub")
        ep["allow_compression"] = "asym"

    return {
        "log": {"level": "info", "timestamp": False},
        # DNS bhi VPN ke andar se: asli internet se koi sawal nahi jata
        "dns": {"servers": [{"type": "tcp", "tag": "dns", "server": "1.1.1.1",
                             "detour": "vpn"}],
                "strategy": "ipv4_only"},
        "endpoints": [ep],
        "inbounds": [{"type": "mixed", "tag": "in", "listen": "127.0.0.1",
                      "listen_port": port}],
        "route": {"rules": [{"action": "resolve", "strategy": "ipv4_only"}],
                  "final": "vpn", "default_domain_resolver": "dns"},
    }

# CloakBrowser

Windows app that keeps every account in its own browser profile: separate logins and cookies, and a **different VPN or proxy for each profile, all running at the same time**.

![Profile list](docs/main.png)

**Download:** [latest installer on GitHub](https://github.com/umairkhan1564/cloakbrowser/releases/latest) or <https://clipcutstudio.co/cloakbrowser/> (Windows 10/11, 64-bit)

The interface is in English and Roman Urdu; pick one at the top right of the window.

## What it does

- **Separate profiles.** Each one has its own logins, cookies, history, screen size and browser settings, saved on your PC.
- **A VPN per profile.** A normal VPN app moves the whole PC to one country. Here each profile gets its own tunnel, so one can be in Germany while another is in Japan. No admin rights or network adapter needed.
- **No fallback to your real IP.** If the VPN does not connect, the browser does not open.
- **Matching time and place.** Timezone and location follow the profile's IP, or a latitude and longitude you enter.
- **HTTP and SOCKS5 proxies**, including SOCKS5 with a password.
- **IP risk check** for a location before you use it.

## VPNs

![VPN window](docs/vpn.png)

| Type | Works with | How to add |
|---|---|---|
| WireGuard (`.conf`) | Any VPN that lets you download WireGuard files, or your own server | 🌐 VPN → ➕ |
| OpenVPN (`.ovpn`) | Any VPN that lets you download OpenVPN files (`tun` type) | 🌐 VPN → ➕, then enter the VPN's manual-setup username and password |
| VPN Gate | Free public servers from [vpngate.net](https://www.vpngate.net/) | Already in the location list |
| Tor | Free, 13 exit countries | Already in the location list |

Add as many VPNs as you like. You can select many files, or one ZIP, at once.

VPN Gate servers are run by volunteers, who can see which sites you connect to. VPN Gate and Tor addresses change often and many sites block them, so use a paid VPN or your own server for accounts that matter.

## What gets installed

The app downloads what it needs the first time it needs it:

| Program | Used for | Check before it runs |
|---|---|---|
| [ego lite](https://lite.ego.app/) | The browser profiles open in | Windows signature of its maker; asks you first |
| [wireproxy](https://github.com/pufferffish/wireproxy) (ISC) | WireGuard | SHA-256 (already inside the release build) |
| [sing-box](https://github.com/SagerNet/sing-box) (GPL-3.0) | OpenVPN, VPN Gate | SHA-256 |
| [Tor](https://www.torproject.org/) (BSD) | Tor | SHA-256 |

These are separate programs with their own licenses.

## Run from source

Needs Windows and Python 3.11 or newer.

```powershell
pip install -r requirements.txt
python main.py
```

Build the exe with `pip install pyinstaller`, then `python -m PyInstaller --noconfirm build.spec`. Build an installer with [Inno Setup 6](https://jrsoftware.org/isinfo.php): `ISCC installer.iss`.

The ⬆ Update button checks `UPDATE_BASE` in `updater.py`. Change it if you publish your own version.

## Where your data is

Everything is in a `data` folder next to the app, or in `%LOCALAPPDATA%\CloakBrowser\data` when the app is installed in Program Files. VPN keys, VPN passwords and proxy passwords are saved there as plain text, so do not share that folder.

The app contacts these services: `ipify.org` and `icanhazip.com` (your IP), `ip-api.com` and `proxycheck.io` (location and risk of an IP), `vpngate.net` (server list), `gstatic.com` (is a tunnel online) and `clipcutstudio.co` (updates). It has no analytics.

## Code

| File | Job |
|---|---|
| `gui.py`, `vpn_window.py` | Windows |
| `i18n.py` | Interface languages: English and Roman Urdu |
| `profiles.py`, `chromium_fp.py` | Profiles and their browser settings |
| `launcher.py`, `ego_engine.py` | Opening and closing the browser |
| `vpn.py` | VPN list, locations and tunnels |
| `openvpn.py` | Turns an `.ovpn` file into a sing-box config |
| `engines.py` | Downloads and checks the helper programs |
| `proxy_relay.py`, `ipcheck.py` | Password proxies, IP risk check |

## Use it responsibly

Follow the law and the rules of the sites you use. Do not use it for fraud, spam or fake engagement.

CloakBrowser is not affiliated with any VPN, browser or website named here.

## License

[MIT](LICENSE)

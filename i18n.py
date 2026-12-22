"""
App ki zaban: Roman Urdu (code me likhi hui) ya English (neeche ki list).

    tr("{0} connect nahi hua: {1}", naam, wajah)

Naya jumla likhte waqt us ka tarjuma EN me bhi daalein (tests/test_i18n.py yaad dilata hai).
"""

import json

import profiles as P

LANGS = {"en": "English", "ur": "Roman Urdu"}
FILE = P.DATA_DIR / "settings.json"
_lang = ""


def _read() -> dict:
    try:
        d = json.loads(FILE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def lang() -> str:
    """Pehli dafa: purane users (jin ki profiles hain) Roman Urdu par, naya PC English par."""
    global _lang
    if not _lang:
        saved = _read().get("lang")
        if saved in LANGS:
            _lang = saved
        else:
            set_lang("ur" if P.PROFILES_JSON.exists() else "en")
    return _lang


def set_lang(code: str) -> None:
    global _lang
    _lang = code if code in LANGS else "en"
    try:
        FILE.write_text(json.dumps({**_read(), "lang": _lang}, indent=1), encoding="utf-8")
    except OSError:
        pass            # likha na ja sake to bhi app isi zaban me chale


def tr(text: str, *args) -> str:
    if lang() == "en":
        text = EN.get(text, text)
    return text.format(*args) if args else text


EN = {
    "🔍 Country ya shehar likhein…":
        "🔍 Type a country or city…",
    "Koi location nahi mili":
        "No location found",
    "New FB Account":
        "New profile",
    "Off — VPN ke baghair":
        "Off: no VPN",
    "🎲 Auto — app khud location chune":
        "🎲 Auto: the app picks a location",
    "⚠ {0} (file missing)":
        "⚠ {0} (file missing)",
    "Dusri auto location":
        "Another auto location",
    "VPN add karein / key ya login lagayein":
        "Add a VPN / enter its key or login",
    "Is location/proxy ka exit IP check karo (risk 0-100)":
        "Check the exit IP of this location or proxy (risk 0-100)",
    "(pichla check) {0}  ·  {1}":
        "(last check) {0}  ·  {1}",
    "khali = IP se auto   (ya '40.7128, -74.0060' paste)":
        "empty = from the IP   (or paste '40.7128, -74.0060')",
    "khali = IP se auto   (e.g. -74.0060)":
        "empty = from the IP   (e.g. -74.0060)",
    "khali = IP se auto":
        "empty = from the IP",
    "Tip: location proxy/VPN wale shehar ke qareeb rakhein — door ho to site ko shak "
    "hota hai.":
        "Tip: keep the location close to the city of your proxy or VPN. If they are "
        "far apart, sites may get suspicious.",
    "Site ko dikhega":
        "Sites will see",
    "poora paste karein: ip:port:user:pass  (ya user:pass@ip:port / socks5://…)":
        "paste it all: ip:port:user:pass  (or user:pass@ip:port / socks5://…)",
    "Ek line me sab paste karo — user:pass khud alag ho jayenge.":
        "Paste everything in one line. The user and password are split automatically.",
    "🎲 Naya random fingerprint":
        "🎲 New random fingerprint",
    "WebRTC leak block (real IP chupao)":
        "Block WebRTC leaks (hide the real IP)",
    "📍 Exact: {0}, {1}":
        "📍 Exact: {0}, {1}",
    "📍 {0} (VPN ke IP se)":
        "📍 {0} (from the VPN's IP)",
    "📍 Proxy ke IP wali location":
        "📍 The location of the proxy's IP",
    "⏳ aap ke internet ki location dekh raha hoon…":
        "⏳ Finding the location of your internet connection…",
    "📍 {0} (aap ke apne internet se)":
        "📍 {0} (from your own internet)",
    "Aap ke internet ki location nahi mili — latitude/longitude khud dalein.":
        "Your internet location could not be found. Enter the latitude and longitude "
        "yourself.",
    "Auto ke liye pehle koi VPN add karein: 🌐 dabayein.":
        "Auto needs a VPN first: press 🌐 to add one.",
    "Auto location: {0}  (save par pin ho jayegi)":
        "Auto location: {0}  (fixed when you save)",
    "⚠ Free server kisi aur ka PC hota hai: IP badal sakta hai aur wo dekh sakta hai "
    "ke aap kaunsi site kholte hain. Ahem account par paid VPN lagayein.":
        "⚠ A free server is someone else's PC: the IP can change, and its owner can "
        "see which sites you open. Use a paid VPN for important accounts.",
    "⚠ Tor slow hai, IP badalta rehta hai aur Facebook jaisi sites aksar rokti ya code "
    "maangti hain. Ahem account par paid VPN lagayein.":
        "⚠ Tor is slow, its IP keeps changing, and sites like Facebook often block it "
        "or ask for a code. Use a paid VPN for important accounts.",
    "VPN on hai, proxy fields band hain.":
        "The VPN is on, so the proxy fields are off.",
    "{0} VPN ki {1} locations + free VPN Gate aur Tor. Naya VPN: 🌐":
        "{0} VPN(s) with {1} locations + free VPN Gate and Tor. Add a VPN: 🌐",
    "Pehle VPN location ya proxy select/paste karein.":
        "First choose a VPN location or paste a proxy.",
    "⏳ IP check ho raha hai…":
        "⏳ Checking the IP…",
    "Check nahi hua: {0}":
        "Check failed: {0}",
    "\nHigh risk — 🎲 se dusri location try karein.":
        "\nHigh risk: press 🎲 or choose another location.",
    "Latitude (-90 se 90) aur Longitude (-180 se 180) dono number hone chahiye — ya "
    "dono khali chhor dein (auto).":
        "Latitude (-90 to 90) and longitude (-180 to 180) must both be numbers, or "
        "leave both empty (auto).",
    "Timezone galat hai. Is tarah likhein: America/New_York — ya khali chhor dein.":
        "That timezone is not valid. Write it like America/New_York, or leave it empty.",
    "Auto location ke liye pehle koi VPN add karein (🌐 button).":
        "Add a VPN first to use Auto location (🌐 button).",
    "📍 {0} (apna internet)":
        "📍 {0} (own internet)",
    "Profiles ego lite browser me khulti hain, wo is PC par nahi hai.\n\nAbhi install "
    "kar doon? (free, taqreeban 20 MB, asal website lite.ego.app se)":
        "Profiles open in the ego lite browser, which is not on this PC.\n\nInstall it "
        "now? (free, about 20 MB, from the official site lite.ego.app)",
    "ego lite download ho raha hai…":
        "Downloading ego lite…",
    "ego lite install nahi hua:\n{0}\n\nYahan se khud install karein: {1}":
        "ego lite was not installed:\n{0}\n\nInstall it yourself from here: {1}",
    "ego lite install ho raha hai, us ki window me aage barhein…":
        "ego lite is being installed. Continue in its window…",
    "ego lite abhi install nahi hua. Install mukammal kar ke dobara Play dabayein.":
        "ego lite is not installed yet. Finish the installation, then press Play again.",
    "Download nahi hua:\n{0}":
        "The download failed:\n{0}",
    "{0} — browsers band ho rahe hain…":
        "{0}: closing the browsers…",
    "Changes save ho gaye. Proxy/fingerprint agli baar browser launch par lagenge "
    "(abhi khula browser purani setting par hai).":
        "Changes saved. The new proxy and fingerprint apply the next time you open "
        "this browser (an open browser keeps the old settings).",
    "Pehle browser band (Stop) karein.":
        "Stop the browser first.",
    "'{0}' delete karein?\nIska login/cookies data bhi mit jayega (wapas nahi aayega).":
        "Delete '{0}'?\nIts logins and cookies are deleted too and cannot be recovered.",
    "Pehle profiles select karein (☑ Select All, ya Ctrl/Shift + click).":
        "Select profiles first (☑ Select All, or Ctrl/Shift + click).",
    "Selected profiles chal rahe hain — pehle Stop karein.":
        "The selected profiles are running. Stop them first.",
    "\n\n{0} chalte hue profiles chhor diye jayenge.":
        "\n\n{0} running profile(s) will be skipped.",
    "{0} profiles delete karein?\nInka login/cookies data bhi mit jayega (wapas nahi "
    "aayega).{1}":
        "Delete {0} profile(s)?\nTheir logins and cookies are deleted too and cannot "
        "be recovered.{1}",
    "⬆ Update v{0} aa gaya":
        "⬆ Update v{0} is ready",
    "Update check nahi ho saka:\n{0}":
        "Could not check for updates:\n{0}",
    "Aap latest version (v{0}) par hain ✅":
        "You have the latest version (v{0}) ✅",
    "Nayi version v{0} aa gayi hai.\n\n{1}\n\nAap ki profiles, logins aur VPN waise hi "
    "rahenge.":
        "Version v{0} is available.\n\n{1}\n\nYour profiles, logins and VPNs stay as "
        "they are.",
    "\n\n⚠ {0} khuli profiles band ho jayengi.":
        "\n\n⚠ {0} open profile(s) will be closed.",
    "\n\nAbhi update karein?":
        "\n\nUpdate now?",
    "Update download ho raha hai…":
        "Downloading the update…",
    "Update shuru nahi hua:\n{0}":
        "The update did not start:\n{0}",
    "'{0}' ka VPN connect nahi hua, is liye browser nahi khola (bina VPN ke asli IP "
    "dikh jata).\n\n":
        "The VPN of '{0}' did not connect, so the browser was not opened (without the "
        "VPN your real IP would show).\n\n",
    "\n\nAksar wajah: internet par VPN block hai ya server busy hai. Thori der baad "
    "try karein, ya profile me dusri location chunein.":
        "\n\nUsual reason: your internet blocks VPNs, or the server is busy. Try again "
        "in a while, or choose another location in the profile.",
    "Launch fail:\n\n{0}":
        "Launch failed:\n\n{0}",
    "<b>WireGuard file (.conf) — tez, pehle ye dekhein</b><br>Surfshark, NordVPN, "
    "Proton VPN (free account bhi), Mullvad, Windscribe, IVPN, AirVPN, TorGuard, ya "
    "aap ka apna server.<br><br><b>OpenVPN file (.ovpn)</b><br>ExpressVPN, Private "
    "Internet Access, CyberGhost, aur taqreeban har dusra paid VPN.<br><br><b>File "
    "kahan se milegi:</b> apne VPN ki website par login karein → <i>Manual setup / "
    "Manual configuration</i> (kahin <i>Downloads</i> ya <i>Router</i>) → WireGuard ya "
    "OpenVPN chunein → mulk chun kar file download karein. Kai mulkon ki files ya "
    "poori ZIP ek sath add ho sakti hai.<br><br>OpenVPN ka username/password aksar aap "
    "ke account wala nahi hota: usi page par <i>service credentials</i> ke naam se "
    "likha hota hai.<br><br><b>VPN Gate</b> aur <b>Tor</b> free hain, kuch add nahi "
    "karna: profile me location search karte waqt seedha nazar aate hain.":
        "<b>WireGuard file (.conf): fast, look for this first</b><br>Surfshark, "
        "NordVPN, Proton VPN (free account too), Mullvad, Windscribe, IVPN, AirVPN, "
        "TorGuard, or your own server.<br><br><b>OpenVPN file (.ovpn)</b><br>"
        "ExpressVPN, Private Internet Access, CyberGhost, and almost every other paid "
        "VPN.<br><br><b>Where to get the file:</b> sign in on your VPN's website → "
        "<i>Manual setup / Manual configuration</i> (sometimes <i>Downloads</i> or "
        "<i>Router</i>) → choose WireGuard or OpenVPN → choose a country and download "
        "the file. You can add files for many countries, or a whole ZIP, at once.<br>"
        "<br>The OpenVPN username and password are often not the ones of your account: "
        "the same page lists them as <i>service credentials</i>.<br><br><b>VPN "
        "Gate</b> and <b>Tor</b> are free and need no files: they appear when you "
        "search for a location in a profile.",
    "Jitne chahein VPN add karein. Har profile alag VPN aur alag mulk par chal sakti "
    "hai, sab ek sath.":
        "Add as many VPNs as you like. Each profile can use a different VPN and "
        "country, all at the same time.",
    "Qism":
        "Type",
    "Haalat":
        "State",
    "➕ VPN add karein":
        "➕ Add VPN",
    "🗑 Hatao":
        "🗑 Remove",
    "❔ Kaunse VPN chalte hain":
        "❔ Which VPNs work",
    "✅ Tayyar":
        "✅ Ready",
    "🔑 Key lagani hai":
        "🔑 Needs a key",
    "🔑 Username/password lagana hai":
        "🔑 Needs a username and password",
    "Koi file nahi":
        "No files",
    "✅ Tayyar (IP badalta rehta hai)":
        "✅ Ready (the IP keeps changing)",
    "✅ Tayyar (slow, kai sites rokti hain)":
        "✅ Ready (slow, many sites block it)",
    "VPN ki files chunein":
        "Choose your VPN's files",
    "VPN files (*.conf *.ovpn *.zip)":
        "VPN files (*.conf *.ovpn *.zip)",
    "Ye files add nahi huin:\n\n":
        "These files were not added:\n\n",
    "\n… aur {0}":
        "\n… and {0} more",
    "{0} location mili. Is VPN ka naam:":
        "{0} location(s) found. Name of this VPN:",
    "Mera VPN":
        "My VPN",
    "✅ {0}: {1} location add ho gayi. Profile me 🔍 Location search se chunein.":
        "✅ {0}: {1} location(s) added. Pick one in a profile with 🔍 Location search.",
    "VPN ki website par <i>Manual setup</i> wale page se username aur password "
    "(service credentials) yahan likhein.":
        "Enter the username and password (service credentials) from the <i>Manual "
        "setup</i> page of your VPN's website.",
    "Key files me pehle se hai, khali chhor dein":
        "The files already contain a key, leave this empty",
    "44 characters, '=' par khatam":
        "44 characters, ends with '='",
    "\n\n⚠ {0} profiles is par hain: {1}. Un me dusri location chunni hogi.":
        "\n\n⚠ {0} profile(s) use it: {1}. You will have to choose another location "
        "for them.",
    "'{0}' ki files aur login hata dein?":
        "Remove the files and login of '{0}'?",
    "Is VPN me koi location nahi. Pehle files add karein.":
        "This VPN has no locations. Add files first.",
    "⏳ {0} test ho raha hai… (pehli dafa program download hota hai)":
        "⏳ Testing {0}… (the first time, a program is downloaded)",
    "✅ {0} chal raha hai: {1} → IP {2} ({3}). {4}":
        "✅ {0} works: {1} → IP {2} ({3}). {4}",
    "Kaunse VPN chalte hain":
        "Which VPNs work",
    "Abhi lagi hui key: <b>{0}</b> — public key <code>{1}…</code>":
        "Current key: <b>{0}</b>, public key <code>{1}…</code>",
    "<b style='color:#c0392b'>Abhi koi key nahi lagi — VPN profiles nahi chalengi.</b>":
        "<b style='color:#c0392b'>No key yet. Surfshark profiles will not open.</b>",
    "<br><br><b>Har PC / team member ki apni key honi chahiye</b> (ek key do PCs par "
    "ho to VPN atakta hai).<br><br>Nayi key kaise banayein:<br>1. my.surfshark.com → "
    "VPN → Manual setup → Desktop or mobile → WireGuard<br>2. <i>I don't have a key "
    "pair</i> → naam dein (jaise PC2 / Ali) → Generate<br>3. <b>Private key</b> copy "
    "kar ke neeche paste karein.":
        "<br><br><b>Each PC or team member needs its own key</b> (the VPN stalls when "
        "two PCs share one).<br><br>How to make a new key:<br>1. my.surfshark.com → "
        "VPN → Manual setup → Desktop or mobile → WireGuard<br>2. <i>I don't have a "
        "key pair</i> → give it a name (like PC2 / Ali) → Generate<br>3. Copy the "
        "<b>Private key</b> and paste it below.",
    "jaise PC2, Ali, Office":
        "like PC2, Ali, Office",
    "Private key (44 characters, '=' par khatam)":
        "Private key (44 characters, ends with '=')",
    "Naam:":
        "Name:",
    "Key lag gayi ✅\n\nPublic key (dashboard wali se milayein):\n{0}\n\nAbhi chal rahi "
    "VPN profiles purani key par rahengi; unhein band kar ke dobara chalayein.":
        "Key saved ✅\n\nPublic key (compare it with the one in your dashboard):\n{0}\n"
        "\nVPN profiles that are open now keep the old key. Close them and open them "
        "again.",
    "{0}: is me server (remote) nahi likha":
        "{0}: this file has no server (remote) in it",
    "{0}: ye file sath nahi hai: {1}":
        "{0}: this file is missing: {1}",
    "{0}: ye WireGuard ki file nahi lagti":
        "{0}: this does not look like a WireGuard file",
    "Ye VPN hataya nahi ja sakta.":
        "This VPN cannot be removed.",
    "Ye WireGuard private key nahi lagti (44 characters, '=' par khatam hoti hai).":
        "This does not look like a WireGuard private key (44 characters, ends with "
        "'=').",
    "{0} ka username/password nahi laga. Upar 🌐 VPN button dabayein, VPN chunein aur 🔑 "
    "Key / Login dabayein.":
        "{0} has no username/password yet. Press the 🌐 VPN button at the top, choose "
        "the VPN and press 🔑 Key / Login.",
    "{0}: server ka pata nahi mila (DNS).":
        "{0}: the server's address was not found (DNS).",
    "{0} connect nahi hua: {1}":
        "{0} did not connect: {1}",
    "VPN Gate ki server list nahi mili: {0}":
        "Could not get the VPN Gate server list: {0}",
    "{0}: is waqt koi free server nahi chal raha. Dusra mulk chunein ya thori dair "
    "baad koshish karein.":
        "{0}: no free server is working right now. Choose another country or try again "
        "later.",
    "server ne jawab nahi diya":
        "the server did not answer",
    "band kar diya gaya":
        "stopped",
    "username ya password ghalat hai":
        "wrong username or password",
    "{0} connect nahi hua ({1}% tak pohncha). Dobara koshish karein, dusri dafa jaldi "
    "hota hai.":
        "{0} did not connect (reached {1}%). Try again, the second time is usually "
        "faster.",
    "{0} ki key nahi lagi. Upar 🌐 VPN button dabayein, {1} chunein aur 🔑 Key / Login "
    "se private key paste karein.":
        "{0} has no key yet. Press the 🌐 VPN button at the top, choose {1}, press 🔑 "
        "Key / Login and paste the private key.",
    "{0} me [Peer] PublicKey nahi hai.":
        "{0} has no [Peer] PublicKey.",
    "server ne jawab nahi diya (handshake nahi hua)":
        "the server did not answer (no handshake)",
    "tunnel start nahi hua:\n{0}":
        "the tunnel did not start:\n{0}",
    "VPN location '{0}' ki file nahi mili. Profile edit kar ke dusri location chunein, "
    "ya 🌐 VPN me wo VPN dobara add karein.":
        "The file of VPN location '{0}' was not found. Edit the profile and choose "
        "another location, or add that VPN again in 🌐 VPN.",
    "Ye .ovpn file 'tap' qism ki hai, sirf 'tun' chalti hai.":
        "This .ovpn file is of type 'tap'. Only 'tun' works.",
    "Ye files .ovpn ke sath nahi hain: ":
        "These files are missing next to the .ovpn: ",
    "download adhoora raha":
        "the download was incomplete",
    "{0} pehli dafa download ho raha hai: {1}%":
        "Downloading {0} for the first time: {1}%",
    "file asli nahi nikli (SHA-256 alag hai)":
        "the file is not genuine (different SHA-256)",
    "{0} download nahi hua: {1}\nInternet check kar ke dobara koshish karein.":
        "{0} could not be downloaded: {1}\nCheck your internet and try again.",
    "ego lite ke installer par asli company ka signature nahi mila, is liye nahi "
    "chalaya.":
        "The ego lite installer is not signed by its maker, so it was not run.",
    "ego lite install nahi hai. Yahan se install karein: {0}":
        "ego lite is not installed. Install it from here: {0}",
    "VPN: {0} connect hua lekin us se internet nahi chala (server se jawab ruk gaya).":
        "VPN: {0} did connect, but no internet came through it (the server stopped "
        "answering).",
    "Ye profile pehle se kisi browser window me khuli hai. Wo window band karein, phir "
    "Play dabayein.":
        "This profile is already open in a browser window. Close that window, then "
        "press Play.",
    "❔ score nahi mila":
        "❔ no score",
    "Tunnel se connect nahi hua: {0}":
        "Could not connect through the tunnel: {0}",
    "version.json me file ka naam ghalat hai.":
        "version.json contains a wrong file name.",
    "Download adhoora ya kharab aaya. Dobara koshish karein.":
        "The download was incomplete or damaged. Try again.",
    "Update sirf installed app (exe) me chalta hai.":
        "Updates only work in the installed app (exe).",
    "Installer nahi chala (code {0}).":
        "The installer did not run (code {0}).",
    "(naam nahi)":
        "(no name)",
}

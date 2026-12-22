"""
Colorful PySide6 GUI — BitBrowser-style: per-row Play/Stop, status badge,
proxy, OS/screen. Add/Edit/Delete, per-profile fingerprint + proxy.
"""

import sys
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QObject, Signal, QTimer, QStringListModel
from PySide6.QtGui import QIcon, QColor
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTableWidget, QTableWidgetItem, QPushButton, QLabel, QDialog,
    QFormLayout, QLineEdit, QComboBox, QCheckBox, QDialogButtonBox,
    QMessageBox, QHeaderView, QAbstractItemView, QProgressDialog, QCompleter,
)

import profiles as P
from profiles import Profile, make_profile, new_fingerprint, PROXY_TYPES, parse_proxy
from launcher import (
    launch_profile, stop_profile, running_ids,
    is_engine_installed, direct_geo, close_all, EGO_SITE,
)
import updater
import engines
import vpn as S
from i18n import LANGS, lang, set_lang, tr
from vpn_window import VpnDialog

APP_TITLE = "CloakBrowser"

COMMON_TZ = [
    "", "America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles",
    "America/Phoenix", "America/Toronto", "America/Vancouver", "Europe/London",
    "Europe/Dublin", "Europe/Paris", "Europe/Berlin", "Europe/Amsterdam",
    "Europe/Madrid", "Europe/Rome", "Europe/Stockholm", "Europe/Warsaw",
    "Asia/Dubai", "Asia/Karachi", "Asia/Singapore", "Asia/Tokyo",
    "Australia/Sydney", "Australia/Melbourne", "Pacific/Auckland",
]


def valid_timezone(tz: str) -> bool:
    tz = (tz or "").strip()
    if not tz:
        return True
    try:
        import zoneinfo
        return tz in zoneinfo.available_timezones()
    except Exception:
        import re
        return bool(re.fullmatch(r"[A-Za-z_]+(/[A-Za-z_\-]+)+", tz))

OS_EMOJI = {"windows": "🪟", "macos": "🍎", "linux": "🐧"}


def resource_path(rel: str) -> str:
    """Bundled asset ka path (dev + PyInstaller dono me kaam kare)."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        p = Path(base) / rel
        if p.exists():
            return str(p)
    return str(Path(__file__).resolve().parent / rel)


# ---- Colorful theme --------------------------------------------------------
QSS = """
QMainWindow, QWidget { background: #f5f3ff; color: #1e1b2e;
    font-family: 'Segoe UI', Arial; font-size: 13px; }

/* Toolbar buttons */
QPushButton#tool {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 #8b5cf6, stop:1 #6d28d9);
    color: white; border: none; border-radius: 8px;
    padding: 8px 16px; font-weight: 600; }
QPushButton#tool:hover { background: #7c3aed; }
QPushButton#tool:pressed { background: #5b21b6; }

QLabel#title { font-size: 18px; font-weight: 700; color: #5b21b6; }
QLabel#count { color: #6d28d9; font-weight: 600; }

/* Table */
QTableWidget {
    background: white; border: 1px solid #e9e5fb; border-radius: 12px;
    gridline-color: transparent; selection-background-color: #f3f0ff;
    alternate-background-color: #fbfaff; outline: none; }
QTableWidget::item { padding: 8px; border-bottom: 1px solid #f1eefc;
    color: #4b4563; }
QTableWidget::item:selected { color: #1e1b2e; background: #f3f0ff; }
QHeaderView::section {
    background: white; color: #8b80b0; font-weight: 700; font-size: 11px;
    text-transform: uppercase; border: none; border-bottom: 2px solid #ede9fe;
    padding: 12px 8px; }
QTableCornerButton::section { background: white; border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #d8cff0; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #b9a9e8; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }

/* Row action buttons */
QPushButton#play {
    background: #dcfce7; color: #15803d; border: 1px solid #86efac;
    border-radius: 15px; font-weight: 700; }
QPushButton#play:hover { background: #bbf7d0; }
QPushButton#stop {
    background: #fee2e2; color: #b91c1c; border: 1px solid #fca5a5;
    border-radius: 15px; font-weight: 700; }
QPushButton#stop:hover { background: #fecaca; }
QPushButton#mini {
    background: #f3f0ff; color: #6d28d9; border: 1px solid #ddd6fe;
    border-radius: 13px; }
QPushButton#mini:hover { background: #ede9fe; }

/* Dialog */
QDialog { background: #faf9ff; }
QLineEdit, QComboBox {
    background: white; border: 1px solid #ddd6fe; border-radius: 6px;
    padding: 6px; }
QLineEdit:focus, QComboBox:focus { border: 1px solid #8b5cf6; }
QDialogButtonBox QPushButton {
    background: #7c3aed; color: white; border-radius: 6px;
    padding: 6px 18px; font-weight: 600; }
QDialogButtonBox QPushButton:hover { background: #6d28d9; }
"""


class Bridge(QObject):
    started = Signal(str)
    closed = Signal(str)
    errored = Signal(str, str)
    progress = Signal(int)


class _FraudBridge(QObject):
    done = Signal(int, object, object, str)   # seq, target, result, error


class _GeoBridge(QObject):
    done = Signal(object)


class LocationBox(QComboBox):
    """Location search box: country, shehar ya code likho, list khud chhoti hoti
    jati hai. Baqi dialog ke liye aam QComboBox hi hai."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.NoInsert)
        self.setMaxVisibleItems(14)
        self._model = QStringListModel(self)
        comp = QCompleter(self._model, self)
        comp.setCompletionMode(QCompleter.UnfilteredPopupCompletion)
        comp.setMaxVisibleItems(12)
        comp.activated[str].connect(self._choose)
        self.setCompleter(comp)
        edit = self.lineEdit()
        edit.setPlaceholderText(tr("🔍 Country ya shehar likhein…"))
        edit.setClearButtonEnabled(True)
        edit.textEdited.connect(self._search)

    def find_location(self, key: str) -> int:
        """findData() Python tuple ko barabar nahi maanta, is liye khud dhoondo."""
        return next((i for i in range(self.count())
                     if self.itemData(i) == (S.MODE_MANUAL, key)), -1)

    def matches(self, text: str) -> list[str]:
        t = text.strip().lower()
        if not t:
            return [self.itemText(i) for i in range(self.count())]
        by_key = {}
        fixed = []
        for i in range(self.count()):
            mode, key = self.itemData(i)
            if mode == S.MODE_MANUAL:
                by_key[key] = self.itemText(i)
            elif t in self.itemText(i).lower():
                fixed.append(self.itemText(i))
        return fixed + [by_key[l.key] for l in S.search_locations(t) if l.key in by_key]

    def _search(self, text):
        hits = self.matches(text)
        self._model.setStringList(hits or [tr("Koi location nahi mili")])
        self.completer().complete()

    def _choose(self, text):
        i = self.findText(text, Qt.MatchExactly)
        if i >= 0:
            self.setCurrentIndex(i)
        self.setEditText(self.itemText(self.currentIndex()))

    # Editable combo me focus aur keys pehle isi widget ko milte hain (line edit ko nahi)
    def focusInEvent(self, ev):
        super().focusInEvent(ev)
        if ev.reason() != Qt.PopupFocusReason:
            QTimer.singleShot(0, self.lineEdit().selectAll)   # likhte hi purana hat jaye

    def focusOutEvent(self, ev):
        super().focusOutEvent(ev)
        if ev.reason() not in (Qt.PopupFocusReason, Qt.ActiveWindowFocusReason):
            self._choose(self.currentText())   # adhoora likha -> pehle wali location

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter):
            # Enter = pehla natija chuno (dialog Save na ho jaye)
            if self.currentText() != self.itemText(self.currentIndex()):
                hits = self.matches(self.currentText())
                self._choose(hits[0] if hits else "")
            self.completer().popup().hide()
            ev.accept()
            return
        super().keyPressEvent(ev)

    def wheelEvent(self, ev):
        ev.ignore()       # scroll se galti se location na badle


class ProfileDialog(QDialog):
    def __init__(self, parent=None, profile: Profile | None = None):
        super().__init__(parent)
        self.setWindowTitle("Profile" if profile else "New Profile")
        self.setMinimumWidth(430)
        self.profile = profile or make_profile(tr("New FB Account"))

        form = QFormLayout(self)
        form.setSpacing(10)

        self.name = QLineEdit(self.profile.name)
        form.addRow("Name", self.name)

        # ---- VPN location (Off / Auto / Manual) ----
        self._all = list(getattr(parent, "profiles", []) or [])
        self._auto_loc = (self.profile.vpn_location
                          if self.profile.vpn_mode == S.MODE_AUTO else "")
        self.vpn = LocationBox()
        self.vpn.addItem(tr("Off — VPN ke baghair"), (S.MODE_OFF, ""))
        self.vpn.addItem(tr("🎲 Auto — app khud location chune"), (S.MODE_AUTO, ""))
        for loc in S.list_locations():
            self.vpn.addItem(self._loc_text(loc), (S.MODE_MANUAL, loc.key))
        mode = self.profile.vpn_mode
        if mode == S.MODE_AUTO:
            self.vpn.setCurrentIndex(1)
        elif mode == S.MODE_MANUAL and self.profile.vpn_location:
            i = self.vpn.find_location(self.profile.vpn_location)
            if i < 0:   # file hata di gayi -> phir bhi dikhao
                self.vpn.addItem(tr("⚠ {0} (file missing)", self.profile.vpn_location),
                                 (S.MODE_MANUAL, self.profile.vpn_location))
                i = self.vpn.count() - 1
            self.vpn.setCurrentIndex(i)
        form.addRow("🔍 Location search", self.vpn)

        vrow = QHBoxLayout()
        self.vpn_info = QLabel()
        self.vpn_info.setWordWrap(True)
        self.vpn_info.setStyleSheet("color:#9488b8; font-size:11px;")
        vrow.addWidget(self.vpn_info, 1)
        self.vpn_reroll = QPushButton("🎲")
        self.vpn_reroll.setObjectName("mini")
        self.vpn_reroll.setFixedSize(30, 26)
        self.vpn_reroll.setToolTip(tr("Dusri auto location"))
        self.vpn_reroll.clicked.connect(self._reroll_vpn)
        vrow.addWidget(self.vpn_reroll)
        more = QPushButton("🌐")
        more.setObjectName("mini")
        more.setFixedSize(30, 26)
        more.setToolTip(tr("VPN add karein / key ya login lagayein"))
        more.clicked.connect(self._open_vpn)
        vrow.addWidget(more)
        form.addRow("", vrow)

        # ---- IP fraud score (location / proxy ka exit IP kitna risky hai) ----
        frow = QHBoxLayout()
        self.fraud_btn = QPushButton("🛡 Fraud score check")
        self.fraud_btn.setObjectName("mini")
        self.fraud_btn.setFixedHeight(26)
        self.fraud_btn.setToolTip(tr("Is location/proxy ka exit IP check karo (risk "
                                     "0-100)"))
        self.fraud_btn.clicked.connect(self._check_fraud)
        frow.addWidget(self.fraud_btn)
        self.fraud_lbl = QLabel()
        self.fraud_lbl.setWordWrap(True)
        self.fraud_lbl.setStyleSheet("font-size:11px;")
        frow.addWidget(self.fraud_lbl, 1)
        form.addRow("IP score", frow)
        self._fraud = None            # (selection, result) — save par profile me
        self._fraud_seq = 0
        self._fraud_sig = _FraudBridge()
        self._fraud_sig.done.connect(self._fraud_done)
        self._fraud_timer = QTimer(self)
        self._fraud_timer.setSingleShot(True)
        self._fraud_timer.timeout.connect(self._check_fraud)
        if self.profile.fraud_score >= 0:
            self._show_fraud_text(
                self.profile.fraud_score,
                tr("(pichla check) {0}  ·  {1}", self.profile.fraud_ip, self.profile.fraud_info))
        self.vpn.currentIndexChanged.connect(self._vpn_changed)
        self.vpn.currentIndexChanged.connect(self._schedule_fraud)

        # ---- Custom location (apni marzi ki latitude/longitude/timezone) ----
        self.lat = QLineEdit(self.profile.custom_lat)
        self.lat.setPlaceholderText(tr("khali = IP se auto   (ya '40.7128, -74.0060' "
                                       "paste)"))
        self.lat.textChanged.connect(self._split_coords)
        form.addRow("Latitude", self.lat)
        self.lon = QLineEdit(self.profile.custom_lon)
        self.lon.setPlaceholderText(tr("khali = IP se auto   (e.g. -74.0060)"))
        form.addRow("Longitude", self.lon)
        self.tz = QComboBox()
        self.tz.setEditable(True)
        self.tz.addItems(COMMON_TZ)
        self.tz.setCurrentText(self.profile.custom_tz)
        self.tz.lineEdit().setPlaceholderText(tr("khali = IP se auto"))
        form.addRow("Timezone", self.tz)
        ghint = QLabel(tr("Tip: location proxy/VPN wale shehar ke qareeb rakhein — door "
                          "ho to site ko shak hota hai."))
        ghint.setWordWrap(True)
        ghint.setStyleSheet("color:#9488b8; font-size:11px;")
        form.addRow("", ghint)
        self.geo_lbl = QLabel()
        self.geo_lbl.setWordWrap(True)
        self.geo_lbl.setStyleSheet("color:#15803d; font-size:11px; font-weight:600;")
        form.addRow(tr("Site ko dikhega"), self.geo_lbl)

        self.proxy_server = QLineEdit(self.profile.proxy_server)
        self.proxy_server.setPlaceholderText(
            tr("poora paste karein: ip:port:user:pass  (ya user:pass@ip:port / "
               "socks5://…)")
        )
        form.addRow("Proxy (paste all)", self.proxy_server)
        hint = QLabel(tr("Ek line me sab paste karo — user:pass khud alag ho jayenge."))
        hint.setStyleSheet("color:#9488b8; font-size:11px;")
        form.addRow("", hint)

        self.proxy_type = QComboBox()
        self.proxy_type.addItems(PROXY_TYPES)
        if self.profile.proxy_type in PROXY_TYPES:
            self.proxy_type.setCurrentText(self.profile.proxy_type)
        form.addRow("Proxy type", self.proxy_type)

        self.proxy_user = QLineEdit(self.profile.proxy_user)
        form.addRow("Proxy user", self.proxy_user)

        self.proxy_pass = QLineEdit(self.profile.proxy_pass)
        self.proxy_pass.setEchoMode(QLineEdit.Password)
        form.addRow("Proxy pass", self.proxy_pass)

        self.device = QComboBox()
        self.device.addItems(["desktop", "android", "iphone"])
        self.device.setCurrentText(getattr(self.profile, "device", "desktop"))
        form.addRow("Device", self.device)

        self.os = QComboBox()
        self.os.addItems(["windows", "macos", "linux"])
        self.os.setCurrentText(self.profile.os)
        form.addRow("OS (desktop only)", self.os)

        self.locale = QComboBox()
        self.locale.setEditable(True)
        self.locale.addItems(["en-US", "en-GB", "en-CA", "en-AU"])  # English only
        self.locale.setCurrentText(self.profile.locale)
        form.addRow("Locale (English)", self.locale)

        self.screen = QComboBox()
        self._screens = [
            (1920, 1080), (1536, 864), (1366, 768), (1440, 900),
            (1600, 900), (2560, 1440), (1280, 720), (1680, 1050),
        ]
        for w, h in self._screens:
            self.screen.addItem(f"{w} x {h}", (w, h))
        cur = (self.profile.screen_w, self.profile.screen_h)
        if cur in self._screens:
            self.screen.setCurrentIndex(self._screens.index(cur))
        form.addRow("Screen", self.screen)

        reroll = QPushButton(tr("🎲 Naya random fingerprint"))
        reroll.setObjectName("tool")
        reroll.clicked.connect(self._reroll)
        form.addRow("", reroll)

        self.block_webrtc = QCheckBox(tr("WebRTC leak block (real IP chupao)"))
        self.block_webrtc.setChecked(self.profile.block_webrtc)
        form.addRow("", self.block_webrtc)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self._direct = None
        self._geo_sig = _GeoBridge()
        self._geo_sig.done.connect(self._direct_done)
        self.vpn.currentIndexChanged.connect(self._show_geo)
        for w in (self.lat, self.lon, self.proxy_server):
            w.textChanged.connect(self._show_geo)
        self._vpn_changed()
        self._show_geo()
        sig = self._geo_sig
        threading.Thread(target=lambda: sig.done.emit(direct_geo() or False),
                         daemon=True).start()
        self._gate_sig = _GeoBridge()
        self._gate_sig.done.connect(self._add_new_locations)
        gsig = self._gate_sig

        def gate():
            try:
                S.gate_refresh(3600)
                gsig.done.emit(True)
            except Exception:  # noqa: BLE001
                pass            # list na mile to purani wali theek hai
        threading.Thread(target=gate, daemon=True).start()

    # ---- location ----
    def _split_coords(self, text):
        """Google Maps se 'lat, lon' ek saath paste ho to dono khano me baant do."""
        parts = text.replace(",", " ").split()
        if len(parts) == 2:
            try:
                float(parts[0]), float(parts[1])
            except ValueError:
                return
            self.lon.setText(parts[1])
            self.lat.setText(parts[0])

    def _direct_done(self, geo):
        self._direct = geo
        self._show_geo()

    def _show_geo(self, *_):
        lat, lon = self.lat.text().strip(), self.lon.text().strip()
        mode, key = self.vpn.currentData()
        if lat and lon:
            msg = tr("📍 Exact: {0}, {1}", lat, lon)
        elif mode == S.MODE_AUTO:
            msg = tr("📍 {0} (VPN ke IP se)", S.location_label(self._auto_loc))
        elif mode == S.MODE_MANUAL:
            msg = tr("📍 {0} (VPN ke IP se)", S.location_label(key))
        elif self.proxy_server.text().strip():
            msg = tr("📍 Proxy ke IP wali location")
        elif self._direct is None:
            msg = tr("⏳ aap ke internet ki location dekh raha hoon…")
        elif self._direct:
            msg = tr("📍 {0} (aap ke apne internet se)", self._direct.get('place') or self._direct['timezone'])
        else:
            msg = tr("Aap ke internet ki location nahi mili — latitude/longitude khud "
                     "dalein.")
        self.geo_lbl.setText(msg)

    # ---- VPN helpers ----
    def _vpn_changed(self, *_):
        mode, _key = self.vpn.currentData()
        on = mode != S.MODE_OFF
        for w in (self.proxy_server, self.proxy_type, self.proxy_user, self.proxy_pass):
            w.setEnabled(not on)
        self.vpn_reroll.setVisible(mode == S.MODE_AUTO)
        loc = S.get_location(_key)
        n = len(S.list_locations(free=False))
        if mode == S.MODE_AUTO and n == 0:
            msg = tr("Auto ke liye pehle koi VPN add karein: 🌐 dabayein.")
        elif mode == S.MODE_AUTO:
            if not (self._auto_loc and S.get_location(self._auto_loc)):
                self._auto_loc = S.pick_auto(self._all, exclude_id=self.profile.id) or ""
            msg = tr("Auto location: {0}  (save par pin ho jayegi)", S.location_label(self._auto_loc))
        elif loc and loc.provider == S.GATE:
            msg = (tr("⚠ Free server kisi aur ka PC hota hai: IP badal sakta hai aur wo "
                      "dekh sakta hai ke aap kaunsi site kholte hain. Ahem account par "
                      "paid VPN lagayein."))
        elif loc and loc.provider == S.TOR:
            msg = (tr("⚠ Tor slow hai, IP badalta rehta hai aur Facebook jaisi sites "
                      "aksar rokti ya code maangti hain. Ahem account par paid VPN "
                      "lagayein."))
        elif mode == S.MODE_MANUAL:
            msg = tr("VPN on hai, proxy fields band hain.")
        else:
            msg = (tr("{0} VPN ki {1} locations + free VPN Gate aur Tor. Naya VPN: 🌐", len({x.provider for x in S.list_locations(free=False)}), n))
        self.vpn_info.setText(msg)

    def _reroll_vpn(self):
        self._auto_loc = S.pick_auto(self._all, exclude_id=self.profile.id,
                                     avoid=self._auto_loc) or ""
        self._vpn_changed()
        self._show_geo()
        self._schedule_fraud()

    # ---- IP fraud score ----
    def _fraud_target(self):
        """Abhi jo select hai: ("vpn", key) / ("proxy", server, user, pass) / None."""
        mode, key = self.vpn.currentData()
        if mode == S.MODE_AUTO:
            if not (self._auto_loc and S.get_location(self._auto_loc)):
                self._auto_loc = S.pick_auto(self._all, exclude_id=self.profile.id) or ""
            return ("vpn", self._auto_loc) if self._auto_loc else None
        if mode == S.MODE_MANUAL:
            return ("vpn", key) if S.get_location(key) else None
        server, u, pw = parse_proxy(self.proxy_server.text())
        if not server:
            return None
        return ("proxy", server, u or self.proxy_user.text().strip(),
                pw or self.proxy_pass.text().strip())

    def _schedule_fraud(self, *_):
        """Location badli -> thori der baad khud check (list scroll par har item nahi)."""
        self._fraud = None
        mode, _k = self.vpn.currentData()
        if mode == S.MODE_OFF:
            self.fraud_lbl.setText("")
            self._fraud_timer.stop()
            return
        self.fraud_lbl.setStyleSheet("font-size:11px; color:#9488b8;")
        self.fraud_lbl.setText("…")
        self._fraud_timer.start(1200)

    def _check_fraud(self):
        target = self._fraud_target()
        if not target:
            self.fraud_lbl.setStyleSheet("font-size:11px; color:#9488b8;")
            self.fraud_lbl.setText(tr("Pehle VPN location ya proxy select/paste karein."))
            return
        self._fraud_seq += 1
        seq = self._fraud_seq
        self.fraud_btn.setEnabled(False)
        self.fraud_lbl.setStyleSheet("font-size:11px; color:#9488b8;")
        self.fraud_lbl.setText(tr("⏳ IP check ho raha hai…"))
        sig = self._fraud_sig

        def work():
            import ipcheck
            try:
                if target[0] == "vpn":
                    res = ipcheck.check_vpn(target[1])
                else:
                    res = ipcheck.check_proxy(*target[1:])
                sig.done.emit(seq, target, res, "")
            except Exception as e:  # noqa: BLE001
                sig.done.emit(seq, target, None, str(e))

        threading.Thread(target=work, daemon=True).start()

    def _show_fraud_text(self, risk, text):
        color = "#9488b8"
        if risk is not None and risk >= 0:
            color = "#15803d" if risk <= 33 else ("#b45309" if risk <= 66 else "#b91c1c")
        self.fraud_lbl.setStyleSheet(f"font-size:11px; color:{color}; font-weight:600;")
        self.fraud_lbl.setText(text)

    def _fraud_done(self, seq, target, res, err):
        if seq != self._fraud_seq:      # purana result (selection badal chuki)
            return
        self.fraud_btn.setEnabled(True)
        if err or not res:
            self._show_fraud_text(None, tr("Check nahi hua: {0}", err[:160]))
            return
        import ipcheck
        self._fraud = (target, res)
        text = ipcheck.summary(res)
        if (res.get("risk") or 0) > 66 and target[0] == "vpn":
            text += tr("\nHigh risk — 🎲 se dusri location try karein.")
        self._show_fraud_text(res.get("risk"), text)

    @staticmethod
    def _loc_text(loc) -> str:
        return f"{'🆓' if loc.provider in S.FREE else '🌍'} {loc.title}  ({loc.code})"

    def _add_new_locations(self, *_):
        """VPN window me add hui (ya VPN Gate ki taza) locations list me jor do."""
        have = {self.vpn.itemData(i)[1] for i in range(self.vpn.count())}
        for loc in S.list_locations():
            if loc.key not in have:
                self.vpn.addItem(self._loc_text(loc), (S.MODE_MANUAL, loc.key))

    def _open_vpn(self):
        VpnDialog(self.parent() or self).exec()
        self._add_new_locations()
        self._vpn_changed()

    def accept(self):
        lat, lon = self.lat.text().strip(), self.lon.text().strip()
        if lat or lon:
            try:
                ok = -90 <= float(lat) <= 90 and -180 <= float(lon) <= 180
            except ValueError:
                ok = False
            if not ok:
                QMessageBox.warning(
                    self, APP_TITLE,
                    tr("Latitude (-90 se 90) aur Longitude (-180 se 180) dono number "
                       "hone chahiye — ya dono khali chhor dein (auto)."))
                return
        if not valid_timezone(self.tz.currentText()):
            QMessageBox.warning(
                self, APP_TITLE,
                tr("Timezone galat hai. Is tarah likhein: America/New_York — ya khali "
                   "chhor dein."))
            return
        mode, _key = self.vpn.currentData()
        if mode == S.MODE_AUTO and not S.list_locations(free=False):
            QMessageBox.warning(self, APP_TITLE,
                                tr("Auto location ke liye pehle koi VPN add karein (🌐 "
                                   "button)."))
            return
        super().accept()

    def _reroll(self):
        fp = new_fingerprint()
        self.os.setCurrentText(fp["os"])
        self.locale.setCurrentText(fp["locale"])
        pair = (fp["screen_w"], fp["screen_h"])
        if pair in self._screens:
            self.screen.setCurrentIndex(self._screens.index(pair))

    def result_profile(self) -> Profile:
        p = self.profile
        p.name = self.name.text().strip() or "Profile"
        # Proxy field me poora string paste ho sakta hai -> auto split
        raw = self.proxy_server.text().strip()
        server, u, pw = parse_proxy(raw)
        if server:
            p.proxy_server = server
            # paste me creds hon to wahi, warna alag user/pass fields
            p.proxy_user = u or self.proxy_user.text().strip()
            p.proxy_pass = pw or self.proxy_pass.text().strip()
        else:
            # invalid/khali -> jaisa hai waisa rakho (ya khali)
            p.proxy_server = raw
            p.proxy_user = self.proxy_user.text().strip()
            p.proxy_pass = self.proxy_pass.text().strip()
        p.proxy_type = self.proxy_type.currentText()
        # Custom location
        p.custom_lat = self.lat.text().strip()
        p.custom_lon = self.lon.text().strip()
        p.custom_tz = self.tz.currentText().strip()
        # VPN
        mode, key = self.vpn.currentData()
        if mode == S.MODE_AUTO:
            if not (self._auto_loc and S.get_location(self._auto_loc)):
                self._auto_loc = S.pick_auto(self._all, exclude_id=p.id) or ""
            p.vpn_mode = S.MODE_AUTO if self._auto_loc else S.MODE_OFF
            p.vpn_location = self._auto_loc
        elif mode == S.MODE_MANUAL:
            p.vpn_mode, p.vpn_location = S.MODE_MANUAL, key
        else:
            p.vpn_mode, p.vpn_location = S.MODE_OFF, ""
        old_device = getattr(p, "device", "desktop")
        new_device = self.device.currentText()
        p.device = new_device
        p.os = self.os.currentText()
        p.locale = self.locale.currentText().strip() or "en-US"
        w, h = self.screen.currentData()
        p.screen_w, p.screen_h = w, h
        p.block_webrtc = self.block_webrtc.isChecked()
        # Device badla -> uske hisaab se naya fingerprint (mobile UA/screen/webgl)
        if new_device != old_device:
            P.apply_device_fp(p)
        # IP fraud score: check usi location/proxy ka hua ho to save
        if self._fraud and self._fraud[0] == self._fraud_target():
            res = self._fraud[1]
            if res.get("risk") is not None:
                p.fraud_score = int(res["risk"])
                p.fraud_ip = res.get("ip", "")
                p.fraud_info = " · ".join(x for x in (
                    res.get("type"), res.get("isp"), res.get("country")) if x)
        elif self._fraud_target() is None:
            p.fraud_score, p.fraud_ip, p.fraud_info = -1, "", ""
        return p


class MainWindow(QMainWindow):
    COLS = ["Profile", "Actions", "Status", "VPN / Proxy", "Type", "OS", "Screen"]

    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(980, 600)
        icon = resource_path("assets/icon.png")
        if Path(icon).exists():
            self.setWindowIcon(QIcon(icon))
        self.profiles: list[Profile] = P.load_profiles()
        self.running: set[str] = set()
        self._ever_started: set[str] = set()
        self._busy_text = ""
        self._connecting: set[str] = set()   # launch hua, browser abhi nahi khula

        self.bridge = Bridge()
        self.bridge.started.connect(self._on_started)
        self.bridge.closed.connect(self._on_closed)
        self.bridge.errored.connect(self._on_errored)
        self._direct_place = ""
        self._update_info = None
        self._build_ui()

        self._geo_sig = _GeoBridge()
        self._geo_sig.done.connect(self._direct_done)
        self.refresh()
        sig = self._geo_sig
        threading.Thread(target=lambda: sig.done.emit(direct_geo()), daemon=True).start()
        self._upd_sig = _GeoBridge()
        self._upd_sig.done.connect(self._update_found)
        threading.Thread(target=self._quiet_update_check, daemon=True).start()

        # Har second launcher ki asal running-state se UI sync karo — is se
        # browser window band karne par status foran Idle ho jata hai (cross-thread
        # signal repaint par depend nahi karte).
        self.sync_timer = QTimer(self)
        self.sync_timer.setInterval(1000)
        self.sync_timer.timeout.connect(self._sync_running)
        self.sync_timer.start()
        QTimer.singleShot(500, self._first_run)      # naya PC: ego lite khud install karwao

    def _build_ui(self):
        """Header, buttons aur table. Zaban badalne par dobara banta hai."""
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        # ---- Header row ----
        head = QHBoxLayout()
        title = QLabel("🛡  CloakBrowser")
        title.setObjectName("title")
        head.addWidget(title)
        ver = QLabel(f"v{updater.APP_VERSION}")
        ver.setStyleSheet("color:#9488b8; font-size:11px; padding-top:6px;")
        head.addWidget(ver)
        head.addStretch(1)
        self.count_lbl = QLabel()
        self.count_lbl.setObjectName("count")
        head.addWidget(self.count_lbl)
        self.lang_box = QComboBox()
        self.lang_box.setToolTip("Language / Zaban")
        for code, name in LANGS.items():
            self.lang_box.addItem(name, code)
        self.lang_box.setCurrentIndex(self.lang_box.findData(lang()))
        self.lang_box.activated.connect(self._lang_chosen)
        head.addWidget(self.lang_box)
        root.addLayout(head)

        # ---- Toolbar ----
        bar = QHBoxLayout()
        for text, slot in [
            ("➕ Add Profile", self.add_profile),
            ("✏️ Edit", self.edit_profile),
            ("☑ Select All", self.select_all),
            ("🗑 Delete Selected", self.delete_profile),
            ("🚀 Launch All Idle", self.launch_all),
            ("⏹ Stop All", self.stop_all),
            ("🌐 VPN", self.open_vpn),
            ("⬆ Update", self.check_update),
        ]:
            b = QPushButton(text)
            b.setObjectName("tool")
            b.clicked.connect(slot)
            bar.addWidget(b)
            if slot == self.check_update:
                self.update_btn = b
        bar.addStretch(1)
        root.addLayout(bar)

        # ---- Table ----
        self.table = QTableWidget(0, len(self.COLS))
        self.table.setHorizontalHeaderLabels(self.COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)  # Ctrl/Shift se kai
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setDefaultSectionSize(58)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.Fixed)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.setColumnWidth(1, 150)   # Actions
        self.table.setColumnWidth(2, 90)    # Status
        self.table.setColumnWidth(4, 90)    # Type
        self.table.setColumnWidth(5, 90)    # OS
        self.table.setColumnWidth(6, 100)   # Screen
        root.addWidget(self.table)

    def _count_text(self) -> str:
        n = len(self.profiles)
        return f"{n} profile" + ("" if n == 1 else "s")

    def _lang_chosen(self, index):
        code = self.lang_box.itemData(index)
        if code != lang():
            set_lang(code)
            QTimer.singleShot(0, self._relabel)   # box apne hi signal ke andar delete na ho

    def _relabel(self):
        self._build_ui()
        self.refresh()
        self._update_found(self._update_info)

    def _direct_done(self, geo):
        self._direct_place = (geo or {}).get("place", "")
        self.refresh()

    def _sync_running(self):
        if engines.status or self._busy_text:
            self._busy_text = engines.status
            self.count_lbl.setText(engines.status or self._count_text())
        actual = running_ids()
        if actual != self.running:
            self.running = actual
            self.refresh()

    # ---- build a per-row Actions widget (Play/Stop + Edit + Delete) ----
    def _actions_widget(self, prof: Profile) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(6)

        running = prof.id in self.running
        toggle = QPushButton("■" if running else "▶")
        toggle.setObjectName("stop" if running else "play")
        toggle.setFixedSize(30, 30)
        toggle.setToolTip("Stop" if running else "Play")
        toggle.clicked.connect(lambda _=False, p=prof: self._toggle(p))
        lay.addWidget(toggle)

        edit = QPushButton("✏️")
        edit.setObjectName("mini")
        edit.setFixedSize(26, 26)
        edit.setToolTip("Edit")
        edit.clicked.connect(lambda _=False, p=prof: self._edit(p))
        lay.addWidget(edit)

        dele = QPushButton("🗑")
        dele.setObjectName("mini")
        dele.setFixedSize(26, 26)
        dele.setToolTip("Delete")
        dele.clicked.connect(lambda _=False, p=prof: self._delete(p))
        lay.addWidget(dele)
        lay.addStretch(1)
        return w

    def _name_cell(self, prof: Profile) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 6, 6, 6)
        lay.setSpacing(1)
        running = prof.id in self.running
        dot = "● " if running else ""
        top = QLabel(f"{dot}{prof.name}")
        color = "#15803d" if running else "#1e1b2e"
        top.setStyleSheet(f"font-size:14px; font-weight:600; color:{color};")
        sub = QLabel(f"{prof.id}")
        sub.setStyleSheet("color:#b0a7cc; font-size:10px; letter-spacing:0.3px;")
        lay.addWidget(top)
        lay.addWidget(sub)
        return w

    def refresh(self):
        self.table.setRowCount(0)
        for prof in self.profiles:
            r = self.table.rowCount()
            self.table.insertRow(r)
            # Profile (name + id widget)
            self.table.setCellWidget(r, 0, self._name_cell(prof))
            self.table.setItem(r, 0, QTableWidgetItem(prof.name))  # keep for selection/id
            self.table.item(r, 0).setData(Qt.UserRole, prof.id)
            # Actions
            self.table.setCellWidget(r, 1, self._actions_widget(prof))
            # Status
            running = prof.id in self.running
            if running and prof.id in self._connecting:
                st = QTableWidgetItem("🟡 Connecting…")
                st.setForeground(QColor("#b45309"))
            else:
                st = QTableWidgetItem("🟢 Running" if running else "⚪ Idle")
                st.setForeground(QColor("#15803d") if running else QColor("#9488b8"))
            self.table.setItem(r, 2, st)
            # Proxy
            if prof.uses_vpn:
                tag = "🎲" if prof.vpn_mode == S.MODE_AUTO else "🛡"
                proxy = f"{tag} {S.location_label(prof.vpn_location)}"
            else:
                proxy = prof.proxy_server or (
                    "—" if prof.custom_geo() or not self._direct_place
                    else tr("📍 {0} (apna internet)", self._direct_place))
            cg = prof.custom_geo()
            if cg:
                proxy += f"   📍 {cg[0]:g}, {cg[1]:g}"
            fs = getattr(prof, "fraud_score", -1)
            if fs is not None and fs >= 0:
                proxy += f"   {'✅' if fs <= 33 else ('⚠' if fs <= 66 else '❌')} risk {fs}"
            pitem = QTableWidgetItem(proxy)
            if fs is not None and fs >= 0:
                pitem.setToolTip(f"IP {prof.fraud_ip}  ·  {prof.fraud_info}")
            self.table.setItem(r, 3, pitem)
            # Type (colored badge)
            has_proxy = bool(prof.proxy_server.strip())
            ptype = "VPN" if prof.uses_vpn else (prof.proxy_type if has_proxy else "None")
            ti = QTableWidgetItem(ptype)
            colors = {"ISP": "#15803d", "Mobile": "#7c3aed", "Residential": "#2563eb",
                      "IPv4": "#b45309", "IPv6": "#0891b2", "None": "#9488b8",
                      "VPN": "#db2777"}
            ti.setForeground(QColor(colors.get(ptype, "#4b4563")))
            ti.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(r, 4, ti)
            # OS / Device
            dev = getattr(prof, "device", "desktop")
            os_label = f"📱 {dev}" if dev in ("android", "iphone") else prof.os
            self.table.setItem(r, 5, QTableWidgetItem(os_label))
            # Screen
            self.table.setItem(r, 6, QTableWidgetItem(f"{prof.screen_w}x{prof.screen_h}"))
        self.count_lbl.setText(self._count_text())

    # ---- selection helpers ----
    def _selected(self) -> Profile | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 0)
        pid = item.data(Qt.UserRole) if item else None
        return next((p for p in self.profiles if p.id == pid), None)

    def _selected_all(self) -> list[Profile]:
        ids = set()
        for idx in self.table.selectionModel().selectedRows():
            item = self.table.item(idx.row(), 0)
            if item:
                ids.add(item.data(Qt.UserRole))
        return [p for p in self.profiles if p.id in ids]

    def select_all(self):
        if len(self._selected_all()) == len(self.profiles):
            self.table.clearSelection()     # dobara dabane par sab unselect
        else:
            self.table.selectAll()

    def _remove_profiles(self, profs: list[Profile]) -> None:
        """Profiles + unka browser data (login/cookies) folder delete."""
        import shutil
        for p in profs:
            if p in self.profiles:
                self.profiles.remove(p)
            shutil.rmtree(P.PROFILES_DIR / p.id, ignore_errors=True)
        self._persist()
        self.refresh()

    def _persist(self):
        P.save_profiles(self.profiles)

    # ---- engine ensure ----
    def ensure_engine(self) -> bool:
        """ego lite na ho to yahin se download + install."""
        if is_engine_installed():
            return True
        if QMessageBox.question(
                self, APP_TITLE,
                tr("Profiles ego lite browser me khulti hain, wo is PC par nahi hai.\n\n"
                   "Abhi install kar doon? (free, taqreeban 20 MB, asal website "
                   "lite.ego.app se)"),
        ) != QMessageBox.Yes:
            return False
        path = self._with_progress(tr("ego lite download ho raha hai…"), engines.download_ego)
        if not path:
            return False
        try:
            import os
            os.startfile(path)              # ego ka apna installer (Windows ijazat poochega)
        except OSError as e:
            QMessageBox.warning(self, APP_TITLE, tr("ego lite install nahi hua:\n{0}\n\n"
                                                    "Yahan se khud install karein: {1}", e, EGO_SITE))
            return False
        import time

        def wait(progress, cancelled):
            end = time.time() + 600
            while time.time() < end and not cancelled():
                if is_engine_installed():
                    time.sleep(3)           # aakhri files bhi likhi jayen
                    return True
                time.sleep(0.5)
        if self._with_progress(tr("ego lite install ho raha hai, us ki window me aage "
                                  "barhein…"), wait,
                               busy=True):
            return True
        QMessageBox.information(self, APP_TITLE,
                                tr("ego lite abhi install nahi hua. Install mukammal "
                                   "kar ke dobara Play dabayein."))
        return False

    def _first_run(self):
        if not is_engine_installed():
            self.ensure_engine()

    def _with_progress(self, text, fn, busy=False):
        """fn(progress, cancelled) alag thread me, sath progress bar. Cancel/ghalti -> None."""
        dlg = QProgressDialog(text, "Cancel", 0, 0 if busy else 100, self)
        dlg.setWindowTitle(APP_TITLE)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.setMinimumDuration(0)
        dlg.setValue(0)
        state = {"pct": 0}

        def work():
            try:
                state["out"] = fn(lambda p: state.update(pct=p), lambda: state.get("stop"))
            except engines.Cancelled:
                pass
            except Exception as e:  # noqa: BLE001
                state["err"] = str(e)

        t = threading.Thread(target=work, daemon=True)
        t.start()
        while t.is_alive():
            if not busy:
                dlg.setValue(state["pct"])
            QApplication.processEvents()
            if dlg.wasCanceled():
                state["stop"] = True
            t.join(0.05)
        dlg.close()
        if state.get("err"):
            QMessageBox.critical(self, APP_TITLE, tr("Download nahi hua:\n{0}", state['err']))
            return None
        return None if state.get("stop") else state.get("out")

    def _prepare_vpn(self, profs) -> bool:
        """Launch se pehle: auto profiles ki missing location badlo."""
        vpn = [p for p in profs if p.vpn_mode != S.MODE_OFF]
        if not vpn:
            return True
        changed = False
        for p in vpn:
            changed |= S.ensure_location(p, self.profiles)
        if changed:
            self._persist()
            self.refresh()
        return True

    def closeEvent(self, e):
        if running_ids():        # khuli browsers poori band karo (tray me na rahein)
            self.setWindowTitle(tr("{0} — browsers band ho rahe hain…", APP_TITLE))
            self.setEnabled(False)
            close_all(tick=QApplication.processEvents)
        try:
            S.stop_all()      # wireproxy tunnels band karo
        except Exception:
            pass
        super().closeEvent(e)

    # ---- row actions ----
    def _toggle(self, prof: Profile):
        if prof.id in self.running:
            stop_profile(prof.id)
        else:
            if not self.ensure_engine() or not self._prepare_vpn([prof]):
                return
            self.running.add(prof.id)   # foran Running dikhao (GUI thread)
            self._ever_started.discard(prof.id)
            self._connecting.add(prof.id)
            self.refresh()
            launch_profile(
                prof,
                on_start=lambda p: self.bridge.started.emit(p.id),
                on_close=lambda p: self.bridge.closed.emit(p.id),
                on_error=lambda p, msg: self.bridge.errored.emit(p.id, msg),
            )

    def _edit(self, prof: Profile):
        dlg = ProfileDialog(self, prof)
        if dlg.exec() == QDialog.Accepted:
            dlg.result_profile()   # <-- dialog ke changes (rename/proxy/fp) apply karo
            self._persist()
            self.refresh()
            if prof.id in self.running:
                QMessageBox.information(
                    self, APP_TITLE,
                    tr("Changes save ho gaye. Proxy/fingerprint agli baar browser "
                       "launch par lagenge (abhi khula browser purani setting par hai)."),
                )

    def _delete(self, prof: Profile):
        if prof.id in self.running:
            QMessageBox.warning(self, APP_TITLE, tr("Pehle browser band (Stop) karein."))
            return
        if QMessageBox.question(
            self, APP_TITLE,
            tr("'{0}' delete karein?\nIska login/cookies data bhi mit jayega (wapas "
               "nahi aayega).", prof.name)
        ) == QMessageBox.Yes:
            self._remove_profiles([prof])

    # ---- toolbar actions ----
    def add_profile(self):
        dlg = ProfileDialog(self)
        if dlg.exec() == QDialog.Accepted:
            self.profiles.append(dlg.result_profile())
            self._persist()
            self.refresh()

    def edit_profile(self):
        prof = self._selected()
        if prof:
            self._edit(prof)

    def delete_profile(self):
        sel = self._selected_all()
        if not sel:
            QMessageBox.information(
                self, APP_TITLE,
                tr("Pehle profiles select karein (☑ Select All, ya Ctrl/Shift + click)."))
            return
        running = [p for p in sel if p.id in self.running]
        sel = [p for p in sel if p.id not in self.running]
        if not sel:
            QMessageBox.warning(self, APP_TITLE, tr("Selected profiles chal rahe hain — "
                                                    "pehle Stop karein."))
            return
        extra = (tr("\n\n{0} chalte hue profiles chhor diye jayenge.", len(running))
                 if running else "")
        if QMessageBox.question(
            self, APP_TITLE,
            tr("{0} profiles delete karein?\nInka login/cookies data bhi mit jayega "
               "(wapas nahi aayega).{1}", len(sel), extra)
        ) == QMessageBox.Yes:
            self._remove_profiles(sel)

    def launch_all(self):
        idle = [p for p in self.profiles if p.id not in self.running]
        if not idle:
            return
        if not self.ensure_engine() or not self._prepare_vpn(idle):
            return
        for p in idle:
            self.running.add(p.id)   # foran Running
            self._ever_started.discard(p.id)
            self._connecting.add(p.id)
        self.refresh()
        for p in idle:
            launch_profile(
                p,
                on_start=lambda x: self.bridge.started.emit(x.id),
                on_close=lambda x: self.bridge.closed.emit(x.id),
                on_error=lambda x, msg: self.bridge.errored.emit(x.id, msg),
            )

    def stop_all(self):
        for pid in list(self.running):
            stop_profile(pid)

    # ---- VPN window ----
    def open_vpn(self):
        VpnDialog(self).exec()
        self.refresh()

    # ---- Update ----
    def _quiet_update_check(self):
        try:
            self._upd_sig.done.emit(updater.check_for_update())
        except Exception:  # noqa: BLE001
            pass            # internet/website na mile to khamosh

    def _update_found(self, info):
        """App khulte hi chupke se check: nayi version ho to button par likh do."""
        self._update_info = info
        if info:
            self.update_btn.setText(tr("⬆ Update v{0} aa gaya", info['version']))
            self.update_btn.setStyleSheet("background:#16a34a; color:white; font-weight:700;")

    def check_update(self):
        try:
            info = updater.check_for_update()
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, APP_TITLE, tr("Update check nahi ho saka:\n{0}", e))
            return
        if not info:
            QMessageBox.information(
                self, APP_TITLE, tr("Aap latest version (v{0}) par hain ✅", updater.APP_VERSION))
            return
        busy = len(running_ids())
        ask = QMessageBox.question(
            self, APP_TITLE,
            tr("Nayi version v{0} aa gayi hai.\n\n{1}\n\nAap ki profiles, logins aur "
               "VPN waise hi rahenge.", info['version'], updater.notes(info))
            + (tr("\n\n⚠ {0} khuli profiles band ho jayengi.", busy) if busy else "")
            + tr("\n\nAbhi update karein?"))
        if ask != QMessageBox.Yes:
            return

        path = self._with_progress(
            tr("Update download ho raha hai…"),
            lambda progress, cancelled: updater.download_update(info, progress, cancelled))
        if not path:
            return                      # cancel ya ghalti (wajah dikha di)
        try:
            updater.start_installer(path)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, APP_TITLE, tr("Update shuru nahi hua:\n{0}", e))
            return
        self.close()                    # browsers poore band, phir installer aage barhta hai

    # ---- bridge slots ----
    def _on_started(self, pid: str):
        self._ever_started.add(pid)
        self._connecting.discard(pid)
        self.running.add(pid)
        self.refresh()

    def _on_closed(self, pid: str):
        self.running.discard(pid)
        self._connecting.discard(pid)
        self.refresh()

    def _on_errored(self, pid: str, msg: str):
        self.running.discard(pid)
        self._connecting.discard(pid)
        self.refresh()
        # Agar is launch me browser khul chuka tha, to ye error asal me
        # normal close/crash hai — scary dialog na dikhao.
        if pid in self._ever_started:
            return
        first = msg.split("\n", 1)[0]
        if first.startswith("VPN: "):
            prof = next((p for p in self.profiles if p.id == pid), None)
            name = prof.name if prof else pid
            text = msg[5:].split("\nTraceback", 1)[0].strip()[:600]
            QMessageBox.warning(
                self, APP_TITLE,
                tr("'{0}' ka VPN connect nahi hua, is liye browser nahi khola (bina VPN "
                   "ke asli IP dikh jata).\n\n", name) + text
                + (tr("\n\nAksar wajah: internet par VPN block hai ya server busy hai. "
                      "Thori der baad try karein, ya profile me dusri location chunein.")
                   if "connect" in text and "password" not in text else ""))
            return
        QMessageBox.critical(self, APP_TITLE, tr("Launch fail:\n\n{0}", msg[:1500]))


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    icon = resource_path("assets/icon.png")
    if Path(icon).exists():
        app.setWindowIcon(QIcon(icon))
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

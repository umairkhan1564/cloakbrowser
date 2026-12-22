"""🌐 VPN window: saare VPN ek jagah. Add, key/login, test, hatana."""

import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)

import vpn as V
from i18n import tr

TITLE = "VPN"

GUIDE = (
    "<b>WireGuard file (.conf) — tez, pehle ye dekhein</b><br>"
    "Surfshark, NordVPN, Proton VPN (free account bhi), Mullvad, Windscribe, IVPN, AirVPN, "
    "TorGuard, ya aap ka apna server.<br><br>"
    "<b>OpenVPN file (.ovpn)</b><br>"
    "ExpressVPN, Private Internet Access, CyberGhost, aur taqreeban har dusra paid VPN.<br><br>"
    "<b>File kahan se milegi:</b> apne VPN ki website par login karein → "
    "<i>Manual setup / Manual configuration</i> (kahin <i>Downloads</i> ya <i>Router</i>) → "
    "WireGuard ya OpenVPN chunein → mulk chun kar file download karein. Kai mulkon ki files "
    "ya poori ZIP ek sath add ho sakti hai.<br><br>"
    "OpenVPN ka username/password aksar aap ke account wala nahi hota: usi page par "
    "<i>service credentials</i> ke naam se likha hota hai.<br><br>"
    "<b>VPN Gate</b> aur <b>Tor</b> free hain, kuch add nahi karna: profile me location "
    "search karte waqt seedha nazar aate hain."
)


class _Sig(QObject):
    done = Signal(str, str)         # vpn ka naam, natija


class VpnDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(TITLE)
        self.resize(720, 460)
        lay = QVBoxLayout(self)
        top = QLabel(tr("Jitne chahein VPN add karein. Har profile alag VPN aur alag "
                        "mulk par chal sakti hai, sab ek sath."))
        top.setWordWrap(True)
        lay.addWidget(top)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["VPN", tr("Qism"), "Locations", tr("Haalat")])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(40)
        self.table.setShowGrid(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._sel_changed)
        self.table.doubleClicked.connect(lambda *_: self.key_login())
        lay.addWidget(self.table, 1)

        row = QHBoxLayout()
        self.btns = {}
        for name, text, slot in (("add", tr("➕ VPN add karein"), self.add),
                                 ("key", "🔑 Key / Login", self.key_login),
                                 ("test", "🧪 Test", self.test),
                                 ("del", tr("🗑 Hatao"), self.remove),
                                 ("help", tr("❔ Kaunse VPN chalte hain"), self.help)):
            b = QPushButton(text)
            b.setObjectName("tool")
            b.setAutoDefault(False)
            b.clicked.connect(slot)
            row.addWidget(b)
            self.btns[name] = b
        row.addStretch(1)
        lay.addLayout(row)
        self.msg = QLabel()
        self.msg.setWordWrap(True)
        self.msg.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.msg)

        self._testing = False
        self._sig = _Sig()
        self._sig.done.connect(self._tested)
        self.refresh()

    # ---- list ----
    def refresh(self, select: str = V.SURFSHARK):
        rows = []
        for pid, info in V.providers().items():
            st = V.provider_status(pid)
            state = {"": tr("✅ Tayyar"), "key": tr("🔑 Key lagani hai"),
                     "login": tr("🔑 Username/password lagana hai")}[st["need"]]
            if not st["count"]:
                state = tr("Koi file nahi")
            rows.append((pid, info["name"], st["kinds"] or "WireGuard", st["count"], state))
        rows.append((V.GATE, "VPN Gate", "Free, public servers", len(V.gate_countries()),
                     tr("✅ Tayyar (IP badalta rehta hai)")))
        rows.append((V.TOR, "Tor", "Free, open source", len(V.TOR_COUNTRIES),
                     tr("✅ Tayyar (slow, kai sites rokti hain)")))
        self.table.setRowCount(0)
        for pid, *cells in rows:
            r = self.table.rowCount()
            self.table.insertRow(r)
            for c, v in enumerate(cells):
                it = QTableWidgetItem(str(v))
                it.setData(Qt.UserRole, pid)
                it.setToolTip(str(v))
                self.table.setItem(r, c, it)
            if pid == select:
                self.table.selectRow(r)

    def current(self) -> str:
        it = self.table.item(self.table.currentRow(), 0)
        return it.data(Qt.UserRole) if it else ""

    def _name(self, pid) -> str:
        return {V.GATE: "VPN Gate", V.TOR: "Tor"}.get(pid) or V.providers()[pid]["name"]

    def _sel_changed(self):
        pid = self.current()
        self.btns["key"].setEnabled(bool(pid) and pid not in V.FREE)
        self.btns["del"].setEnabled(bool(pid) and pid not in (V.SURFSHARK, *V.FREE))
        self.btns["test"].setEnabled(bool(pid) and not self._testing)

    # ---- add ----
    def add(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, tr("VPN ki files chunein"), "", tr("VPN files (*.conf *.ovpn *.zip)"))
        if paths:
            self.add_files(paths)

    def add_files(self, paths, name: str | None = None):
        files, bad = V.read_vpn_files(paths)
        if bad:
            QMessageBox.warning(self, TITLE, tr("Ye files add nahi huin:\n\n") + "\n".join(bad[:12])
                                + (tr("\n… aur {0}", len(bad) - 12) if len(bad) > 12 else ""))
        if not files:
            return
        if name is None:
            name, ok = QInputDialog.getText(
                self, TITLE, tr("{0} location mili. Is VPN ka naam:", len(files)),
                text=V.guess_provider(files) or tr("Mera VPN"))
            if not ok:
                return
        pid = V.add_vpn(name, files)
        self.refresh(pid)
        self.msg.setText(tr("✅ {0}: {1} location add ho gayi. Profile me 🔍 Location "
                            "search se chunein.", self._name(pid), len(files)))
        if V.provider_status(pid)["need"]:
            self.key_login()

    # ---- key / login ----
    def key_login(self):
        pid = self.current()
        if not pid or pid in V.FREE:
            return
        if pid == V.SURFSHARK:
            surfshark_key(self)
        else:
            self._login_form(pid)
        self.refresh(pid)

    def _login_form(self, pid):
        info, st = V.providers()[pid], V.provider_status(pid)
        dlg = QDialog(self)
        dlg.setWindowTitle(info["name"])
        dlg.setMinimumWidth(460)
        form = QFormLayout(dlg)
        user = pw = key = None
        if "OpenVPN" in st["kinds"]:
            tip = QLabel(tr("VPN ki website par <i>Manual setup</i> wale page se "
                            "username aur password (service credentials) yahan likhein."))
            tip.setWordWrap(True)
            form.addRow(tip)
            user = QLineEdit(info["user"])
            pw = QLineEdit(info["password"])
            pw.setEchoMode(QLineEdit.Password)
            form.addRow("Username:", user)
            form.addRow("Password:", pw)
        if "WireGuard" in st["kinds"]:
            key = QLineEdit()
            key.setEchoMode(QLineEdit.Password)
            key.setPlaceholderText(tr("Key files me pehle se hai, khali chhor dein")
                                   if st["need"] != "key" else
                                   tr("44 characters, '=' par khatam"))
            form.addRow("Private key:", key)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        form.addRow(bb)
        bb.rejected.connect(dlg.reject)

        def save():
            try:
                if key is not None and key.text().strip():
                    V.set_provider_key(pid, key.text())
            except ValueError as e:
                QMessageBox.warning(dlg, TITLE, str(e))
                return
            if user is not None:
                V.set_login(pid, user.text(), pw.text())
            dlg.accept()
        bb.accepted.connect(save)
        dlg.exec()

    # ---- remove ----
    def remove(self):
        pid = self.current()
        if not pid or pid in (V.SURFSHARK, *V.FREE):
            return
        used = [p.name for p in getattr(self.parent(), "profiles", [])
                if p.uses_vpn and p.vpn_location.startswith(pid + "/")]
        extra = (tr("\n\n⚠ {0} profiles is par hain: {1}. Un me dusri location chunni "
                    "hogi.", len(used), ', '.join(used[:5])) if used else "")
        if QMessageBox.question(self, TITLE, tr("'{0}' ki files aur login hata dein?", self._name(pid))
                                + extra) == QMessageBox.Yes:
            V.remove_vpn(pid)
            self.refresh()

    # ---- test ----
    def test(self):
        pid = self.current()
        if self._testing or not pid:
            return
        if pid == V.GATE:
            keys = [f"{V.GATE}/jp"]
        elif pid == V.TOR:
            keys = [f"{V.TOR}/de"]
        else:
            keys = [l.key for l in V.list_locations(free=False) if l.provider == pid]
        if not keys:
            self.msg.setText(tr("Is VPN me koi location nahi. Pehle files add karein."))
            return
        self._testing = True
        self._sel_changed()
        name, sig = self._name(pid), self._sig
        self.msg.setText(tr("⏳ {0} test ho raha hai… (pehli dafa program download hota "
                            "hai)", name))

        def work():
            try:
                import ipcheck
                r = ipcheck.check_vpn(keys[0])
                where = ", ".join(x for x in (r.get("city"), r.get("country")) if x)
                sig.done.emit(name, tr("✅ {0} chal raha hai: {1} → IP {2} ({3}). {4}", name, V.get_location(keys[0]).label, r['ip'], where or '?', ipcheck.badge(r)))
            except Exception as e:  # noqa: BLE001
                sig.done.emit(name, f"❌ {name}: {str(e)[:400]}")

        threading.Thread(target=work, daemon=True).start()

    def _tested(self, _name, text):
        self._testing = False
        self.msg.setText(text)
        self._sel_changed()

    def help(self):
        box = QMessageBox(self)
        box.setWindowTitle(tr("Kaunse VPN chalte hain"))
        box.setTextFormat(Qt.RichText)
        box.setText(tr(GUIDE))
        box.exec()


# ---- Surfshark key (har PC ki apni) ----------------------------------------------
def surfshark_key(parent=None):
    info = V.key_info()
    dlg = QDialog(parent)
    dlg.setWindowTitle("Surfshark Key")
    dlg.setMinimumWidth(560)
    lay = QVBoxLayout(dlg)
    now = (tr("Abhi lagi hui key: <b>{0}</b> — public key <code>{1}…</code>", info[0] or tr("(naam nahi)"), info[1][:12]) if info else
           tr("<b style='color:#c0392b'>Abhi koi key nahi lagi — VPN profiles nahi "
              "chalengi.</b>"))
    help_ = QLabel(
        now + tr("<br><br><b>Har PC / team member ki apni key honi chahiye</b> (ek key "
                 "do PCs par ho to VPN atakta hai).<br><br>Nayi key kaise banayein:<br>"
                 "1. my.surfshark.com → VPN → Manual setup → Desktop or mobile → "
                 "WireGuard<br>2. <i>I don't have a key pair</i> → naam dein (jaise PC2 "
                 "/ Ali) → Generate<br>3. <b>Private key</b> copy kar ke neeche paste "
                 "karein."))
    help_.setWordWrap(True)
    help_.setTextFormat(Qt.RichText)
    lay.addWidget(help_)
    form = QFormLayout()
    name = QLineEdit(info[0] if info else "")
    name.setPlaceholderText(tr("jaise PC2, Ali, Office"))
    key = QLineEdit()
    key.setEchoMode(QLineEdit.Password)
    key.setPlaceholderText(tr("Private key (44 characters, '=' par khatam)"))
    form.addRow(tr("Naam:"), name)
    form.addRow("Private key:", key)
    lay.addLayout(form)
    bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    lay.addWidget(bb)
    bb.rejected.connect(dlg.reject)

    def save():
        try:
            pub = V.set_private_key(key.text(), name.text())
        except ValueError as e:
            QMessageBox.warning(dlg, "Surfshark Key", str(e))
            return
        QMessageBox.information(
            dlg, "Surfshark Key",
            tr("Key lag gayi ✅\n\nPublic key (dashboard wali se milayein):\n{0}\n\nAbhi "
               "chal rahi VPN profiles purani key par rahengi; unhein band kar ke "
               "dobara chalayein.", pub))
        dlg.accept()
    bb.accepted.connect(save)
    dlg.exec()

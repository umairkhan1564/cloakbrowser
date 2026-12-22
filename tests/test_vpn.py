"""Bina internet ke tests:  python -m unittest discover tests"""
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import i18n  # noqa: E402
import openvpn  # noqa: E402
import vpn  # noqa: E402

OVPN = """client
dev tun
proto udp
remote de.example.com 1194
remote de2.example.com 443 tcp
auth-user-pass
cipher AES-256-CBC
auth SHA512
key-direction 1
verify-x509-name "Server Name" name-prefix
comp-lzo no
<ca>
Certificate:
    Data: kuch bhi
-----BEGIN CERTIFICATE-----
AAAA
-----END CERTIFICATE-----
</ca>
<tls-auth>
# comment
-----BEGIN OpenVPN Static key V1-----
00
-----END OpenVPN Static key V1-----
</tls-auth>
"""
WG = "[Interface]\nPrivateKey = {}\nAddress = 10.0.0.2/32\n[Peer]\nPublicKey = x\nEndpoint = 192.0.2.1:51820\n"


i18n._lang = "ur"      # asli settings.json na chhuo


class OpenVpn(unittest.TestCase):
    def test_config(self):
        c = openvpn.parse(OVPN)
        self.assertEqual(c["remotes"], [("de.example.com", 1194, "udp"),
                                        ("de2.example.com", 443, "tcp")])
        self.assertTrue(openvpn.needs_login(c))
        cfg = openvpn.singbox_config(c, 1080, "u", "p", [("192.0.2.1", 1194, "udp")])
        ep = cfg["endpoints"][0]
        self.assertEqual(ep["tls"]["certificate"][0], "-----BEGIN CERTIFICATE-----")
        self.assertEqual(ep["tls"]["control_wrap"]["direction"], "client")
        self.assertEqual(ep["tls"]["control_wrap"]["key"][0][:5], "-----")
        self.assertEqual((ep["tls"]["server_name"], ep["tls"]["server_name_type"]),
                         ("Server Name", "name-prefix"))
        self.assertIn("AES-256-CBC", ep["data_ciphers"])
        self.assertEqual((ep["username"], ep["password"]), ("u", "p"))
        # sab kuch tunnel se: koi "direct" rasta nahi
        self.assertEqual(cfg["route"]["final"], "vpn")
        self.assertNotIn("outbounds", cfg)
        self.assertEqual(cfg["inbounds"][0]["listen"], "127.0.0.1")

    def test_tap_refused(self):
        with self.assertRaises(RuntimeError):
            openvpn.singbox_config(openvpn.parse("dev tap\nremote a.b 1"), 1)


class Import(unittest.TestCase):
    def test_country(self):
        for name, cc in (("my_expressvpn_usa_-_new_york_udp", "us"), ("wg-NL-FREE-12", "nl"),
                         ("se-sto-wg-001", "se"), ("us9591.nordvpn.com", "us"),
                         ("uk-london", "uk"), ("mera server", ""), ("Windscribe-Toronto", "ca")):
            self.assertEqual(vpn.guess_country(name), cc, name)

    def test_zip_and_side_files(self):
        with tempfile.TemporaryDirectory() as d:
            z = Path(d) / "a.zip"
            with zipfile.ZipFile(z, "w") as f:
                f.writestr("../../bahar.conf", WG.format("k"))
                f.writestr("x/de.ovpn", "dev tun\nremote a.example 1194\nca ca.crt\n")
                f.writestr("x/ca.crt", "-----BEGIN CERTIFICATE-----\nAA\n-----END CERTIFICATE-----")
                f.writestr("x/adhoori.ovpn", "dev tun\nremote a.example 1194\nca nahi.crt\n")
                f.writestr("notes.conf", "hello")
            good, bad = vpn.read_vpn_files([z])
        self.assertEqual([n for n, _ in good], ["bahar.conf", "de.ovpn"])
        self.assertEqual(len(bad), 2)
        self.assertFalse(openvpn.missing_files(openvpn.parse(good[1][1])))

    def test_wrong_keys(self):
        self.assertIsNone(vpn.get_location("tor/xx"))
        self.assertIsNone(vpn.get_location("nahi-hai/a.conf"))
        self.assertIsNone(vpn.get_location("vpngate/../x"))


if __name__ == "__main__":
    unittest.main()

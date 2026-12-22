"""Har jumla English me bhi ho:  python -m unittest discover tests"""
import ast
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import i18n  # noqa: E402

i18n._lang = "ur"      # asli settings.json na chhuo

FILES = ["gui.py", "vpn_window.py", "vpn.py", "openvpn.py", "engines.py", "launcher.py",
         "ego_engine.py", "ipcheck.py", "updater.py", "proxy_relay.py"]
URDU = re.compile(r"\b(nahi|hai|hain|karein|dabayein|chunein|lagayein|dein|kar|ke|ki|ka|aur|"
                  r"pehle|wala|wali|abhi|raha|rahe|gaya|gayi|aap|mein|se|par|ho)\b")


def strings(name):
    """(line, text, tr() me hai?) — docstrings chhor kar."""
    tree = ast.parse((ROOT / name).read_text(encoding="utf-8"))
    skip, wrapped = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
            skip.add(id(n.value))
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "tr" and n.args:
            wrapped.add(id(n.args[0]))
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip:
            yield n.lineno, n.value, id(n) in wrapped


class Translations(unittest.TestCase):
    def test_every_text_has_english(self):
        for f in FILES:
            for line, text, wrapped in strings(f):
                if wrapped:
                    self.assertIn(text, i18n.EN, f"{f}:{line}")
                elif text not in i18n.EN and "\n    " not in text:      # QSS nahi
                    # andar ke log (sirf file me) aur technical text theek hain
                    if " " in text.strip() and URDU.search(text) and "download folder set" not in text:
                        self.fail(f"{f}:{line} tr() me nahi: {text[:80]}")

    def test_english_is_english(self):
        for ur, en in i18n.EN.items():
            self.assertEqual(sorted(re.findall(r"\{\d+\}", ur)), sorted(re.findall(r"\{\d+\}", en)), ur)
            self.assertIsNone(re.search(r"\b(nahi|hai|hain|karein|aur|dein|raha|gaya)\b", en), en)

    def test_switch(self):
        old, i18n._lang = i18n._lang, "en"
        try:
            self.assertEqual(i18n.tr("{0} connect nahi hua: {1}", "A", "b"), "A did not connect: b")
            i18n._lang = "ur"
            self.assertEqual(i18n.tr("{0} connect nahi hua: {1}", "A", "b"), "A connect nahi hua: b")
        finally:
            i18n._lang = old


if __name__ == "__main__":
    unittest.main()

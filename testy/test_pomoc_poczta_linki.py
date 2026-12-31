"""Pomoc Kita: linki w szkicu maila Poczty SF (wydanie po 0.25.79).

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. AGENT.md mówi, jak zachowują się linki w szkicu: zewnętrzne w nowej karcie, wewnętrzne SalesForge w aplikacji,
   a agent piszący szkic NIE dodaje `target` (SalesForge oznacza linki sam).
2. Akapit stoi w temacie, do którego odsyła `sf-kit pomoc poczta` („Start”), obok opisu poczty sprawy.
3. Tekst bez numerów spraw i commitów (AGENT.md jest publiczny).
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KORZEN = Path(__file__).resolve().parents[1]
AGENT = (KORZEN / "AGENT.md").read_text(encoding="utf-8")


def akapit() -> str:
    for blok in AGENT.split("\n\n"):
        if blok.startswith("**Linki w szkicu maila"):
            return blok
    return ""


class TestPomocLinkiWSzkicu(unittest.TestCase):
    def test_tresc(self):
        a = akapit()
        self.assertTrue(a, "brak akapitu „Linki w szkicu maila” w AGENT.md")
        for fraza in ("nowej karcie", "w aplikacji", "NIE dodawaj `target`", "`sf-kit poczta odpowiedz",
                      "oznacza linki sam"):
            self.assertIn(fraza, a)

    def test_w_temacie_start_obok_poczty(self):
        start = AGENT.index("### Start")
        koniec = AGENT.index("\n### ", start + 1)
        poz = AGENT.index("**Linki w szkicu maila")
        self.assertTrue(start < poz < koniec, "akapit poza tematem „Start”")
        self.assertLess(AGENT.index("**Poczta sprawy"), poz)

    def test_pomoc_poczta_odsyla_do_tematu(self):
        with tempfile.TemporaryDirectory() as dom:
            env = {**os.environ, "HOME": dom, "XDG_CONFIG_HOME": dom, "PYTHONDONTWRITEBYTECODE": "1"}
            r = subprocess.run([sys.executable, "-B", str(KORZEN / "sf-kit"), "pomoc", "poczta"], capture_output=True,
                               text=True, env=env, stdin=subprocess.DEVNULL, timeout=60)
            self.assertIn("- Start", r.stdout + r.stderr)
            t = subprocess.run([sys.executable, "-B", str(KORZEN / "sf-kit"), "pomoc", "Start"], capture_output=True,
                               text=True, env=env, stdin=subprocess.DEVNULL, timeout=60)
            self.assertIn("Linki w szkicu maila", t.stdout)

    def test_bez_numerow_spraw_i_commitow(self):
        a = akapit()
        self.assertIsNone(re.search(r"\b[A-Z]{2,}-\d+\b", a), "numer sprawy w publicznym AGENT.md")
        self.assertIsNone(re.search(r"\b[0-9a-f]{7,40}\b", a), "SHA commita w publicznym AGENT.md")


if __name__ == "__main__":
    unittest.main()

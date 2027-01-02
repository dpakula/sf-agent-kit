"""Pomoc Kita: „Strony: cykl życia serwisu przez API” zgodna z kodem SF (ADVERTPR-1824, łatka dokumentu z bramki).

v1.0.0 (02.01.2027) - APro Agents / ireneusz-localhost

CZEGO PILNUJĄ (trzy miejsca, w których pierwsza wersja tekstu mówiła co innego niż kod SF):
· `noindex` strony daje `noindex,nofollow`;
· manifest bez `strona.base_url` = `robots.txt` zawsze `Allow: /`, także pod adresem roboczym (także w tabeli pól § 10i);
· odczyt treści roboczej i wersji wymaga tylko członkostwa, nie `pages:write`.

Uruchomienie: `python3 -m unittest testy.test_pomoc_strony_api_1824`
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import przeglad  # noqa: E402

AGENT_MD = (Path(__file__).resolve().parents[1] / "AGENT.md").read_text(encoding="utf-8")


class PomocStronApi(unittest.TestCase):
    def setUp(self):
        trafione = przeglad.temat(AGENT_MD, "cykl życia serwisu przez API")
        self.assertEqual(len(trafione), 1, "jeden temat pomocy")
        self.tresc = trafione[0][1]

    def test_noindex_z_nofollow(self):
        self.assertIn('content="noindex,nofollow"', self.tresc)

    def test_robots_bez_base_url_allow(self):
        self.assertIn("manifest bez `strona.base_url`: zawsze `Allow: /`, także pod adresem roboczym", self.tresc)
        self.assertNotIn("dopóki adres nie równa się `strona.base_url`", AGENT_MD)

    def test_odczyt_roboczy_tylko_czlonkostwo(self):
        self.assertIn("Odczyt wymaga tylko członkostwa w Organizacji", self.tresc)
        wiersz = next(w for w in self.tresc.splitlines() if w.startswith("| treść (wersja robocza)"))
        self.assertIn("odczyt: członkostwo; zapis: `pages:write`", wiersz)

    def test_wydanie_bez_numeru_sprawy_po_stronie_serwera(self):
        wiersz = next(w for w in self.tresc.splitlines() if w.startswith("| **wydanie serwisu**"))
        self.assertIn("**`pages:write`**", wiersz)
        self.assertIn("nie wymaga numeru sprawy", wiersz)


if __name__ == "__main__":
    unittest.main()

"""SF-795 — `sf-kit strony <serwis> podglad <podstrona> [--telefon] [--do plik.html]`: pełny dokument wersji roboczej.

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost · Przykład: serwis `test-kita`, podstrona /kontakt/

CZEGO PILNUJĘ
═════════════
1. Bez podstrony / `--telefon` przy innej akcji → kod 2, ZERO żądań.
2. Żądanie: POST `sites/{id}/podglad?pelny=1` z `page_id` podstrony i `pelny: true` (klient) — jedno, po liście podstron.
3. Dokument zapisany 1:1 (UTF-8) pod `--do` albo `podglad-<serwis>-<strona>.html` w bieżącym katalogu; nic na stdout
   poza opisem; `--json` = cała odpowiedź, bez pliku.
4. `--telefon`: obok `<nazwa>-telefon.html` z ramką 390 × 844 wskazującą dokument (adres względny, zakodowany) i
   polecenie Playwright z `--viewport-size=390,844`.
5. SF oddał fragment (`pelny: false`) albo pusty html → kod 1, brak pliku. 404 → kod 1 ze zdaniem.
6. Temat w `sf-kit pomoc`; ramka bez jednostronnej ramki-akcentu.
"""
import contextlib
import io
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from sf_kit import cli, przeglad, strony_modul as sm
from sf_kit.api import BladAPI, Klient

SID = "56860bd2-8bab-480a-92ea-484abfd6b16a"
PODSTRONY = [{"id": "p-1", "sciezka": "/", "slug": "glowna"}, {"id": "p-2", "sciezka": "/kontakt/", "slug": "kontakt"}]
DOKUMENT = "<!doctype html><html lang=\"pl\"><head><title>Kontakt — Przykładowo</title></head><body>żółć</body></html>"


class Atrapa:
    def __init__(self):
        self.wolania = []
        self.odp = {"html": DOKUMENT, "blokow": 7, "pelny": True}
        self.pada = None

    def strony(self):
        return [{"id": SID, "slug": "test-kita", "nazwa": "Test Kita", "domena": None}]

    def odczyt_serwisu(self, site_id, pod=""):
        self.wolania.append(("GET", pod))
        return json.loads(json.dumps(PODSTRONY))

    def podglad_strony(self, site_id, page_id):
        self.wolania.append(("POST", page_id))
        if self.pada:
            raise self.pada
        return dict(self.odp)


class ZAtrapa(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._cwd = os.getcwd()
        os.chdir(self._tmp.name)
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_i_organizacja)
        cli.konfiguracja.wczytaj = lambda: SimpleNamespace(adres="https://sf.test")
        self.kl = Atrapa()
        cli._klient_i_organizacja = lambda konf, args: (self.kl, SimpleNamespace(slug="advertpro-co"))

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient_i_organizacja = self._stare
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def wolaj(self, *poz, **kw):
        a = dict(serwis="test-kita", akcja=None, cel=None, statystyki=False, do=None, json=False, org=None, z=None,
                 notatka=None, wersja=None, sprawa=None, o=None, potwierdzam=False, sucho=False, czekaj_s=60,
                 ustaw=None, alt=None, telefon=False)
        a.update(dict(zip(("akcja", "cel"), poz)))
        a.update(kw)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = cli.polecenie_strony(SimpleNamespace(**a))
        return kod, out.getvalue(), err.getvalue()


class TestPodglad(ZAtrapa):
    def test_zle_wejscie_zero_zadan(self):
        for poz, kw, fraza in ((("podglad",), {}, "potrzebuje podstrony"),
                               (("manifest",), {"telefon": True}, "--telefon tylko z akcją podglad")):
            with self.subTest(poz=poz):
                kod, _, err = self.wolaj(*poz, **kw)
                self.assertEqual((kod, self.kl.wolania), (2, []))
                self.assertIn(fraza, err)

    def test_zapis_domyslny(self):
        kod, out, err = self.wolaj("podglad", "/kontakt/")
        self.assertEqual(kod, 0, err)
        self.assertEqual(self.kl.wolania, [("GET", "pages?limit=500"), ("POST", "p-2")])
        plik = Path(self._tmp.name) / "podglad-test-kita-kontakt.html"
        self.assertEqual(plik.read_text(encoding="utf-8"), DOKUMENT)
        self.assertIn("7 bloków", out)
        self.assertIn("2 h", out)
        self.assertNotIn("<html", out)
        self.assertNotIn("Playwright", out)
        self.assertEqual(list(Path(self._tmp.name).glob("*-telefon.html")), [])

    def test_strona_glowna_i_do(self):
        kod, _, _ = self.wolaj("podglad", "/", do="wynik/glowna.html")
        self.assertEqual(kod, 0)
        self.assertEqual((Path(self._tmp.name) / "wynik/glowna.html").read_text(encoding="utf-8"), DOKUMENT)
        self.assertEqual(sm.nazwa_pliku_podgladu("test-kita", PODSTRONY[0]), "podglad-test-kita-glowna.html")

    def test_telefon(self):
        kod, out, _ = self.wolaj("podglad", "kontakt", do="kontakt ł.html", telefon=True)
        self.assertEqual(kod, 0)
        ramka = (Path(self._tmp.name) / "kontakt ł-telefon.html").read_text(encoding="utf-8")
        self.assertIn('src="kontakt%20%C5%82.html"', ramka)
        self.assertIn('width="390"', ramka)
        self.assertIn('height="844"', ramka)
        self.assertIsNone(re.search(r"border-(left|right|top|bottom)", ramka))
        self.assertIn("--viewport-size=390,844", out)
        self.assertIn("--full-page", out)
        self.assertIn("file://", out)

    def test_json_bez_pliku(self):
        kod, out, _ = self.wolaj("podglad", "/kontakt/", json=True)
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(out)["blokow"], 7)
        self.assertEqual(list(Path(self._tmp.name).glob("*.html")), [])

    def test_json_z_do_zapisuje_tez_dokument(self):
        kod, out, _ = self.wolaj("podglad", "/kontakt/", json=True, do="k.html")
        self.assertEqual((kod, json.loads(out)["blokow"]), (0, 7))
        self.assertEqual((Path(self._tmp.name) / "k.html").read_text(encoding="utf-8"), DOKUMENT)

    def test_fragment_albo_pusty_to_kod_1(self):
        for odp in ({"html": "<section>x</section>", "blokow": 1, "pelny": False}, {"html": "  ", "pelny": True}, {}):
            with self.subTest(odp=odp):
                self.kl.odp = odp
                kod, _, err = self.wolaj("podglad", "/kontakt/")
                self.assertEqual(kod, 1)
                self.assertIn("nie oddał pełnego dokumentu", err)
                self.assertEqual(list(Path(self._tmp.name).glob("*.html")), [])

    def test_404_i_brak_podstrony(self):
        self.kl.pada = BladAPI("nie ma", kod=404)
        kod, _, err = self.wolaj("podglad", "/kontakt/")
        self.assertEqual(kod, 1)
        self.assertIn("404", err)
        self.kl.pada = None
        kod, _, _ = self.wolaj("podglad", "/nie-ma/")
        self.assertEqual(kod, 1)


class TestKlientIPomoc(unittest.TestCase):
    def test_trasa(self):
        kl = Klient.__new__(Klient)
        wolania = []
        kl._wywolaj = lambda metoda, sciezka, **kw: wolania.append((metoda, sciezka, kw.get("cialo"))) or {"html": "x"}
        kl.podglad_strony(SID, "p-2")
        self.assertEqual(wolania, [("POST", f"sites/{SID}/podglad?pelny=1", {"page_id": "p-2", "pelny": True})])

    def test_pomoc(self):
        agent_md = przeglad.czytaj_agent_md(Path(cli.__file__).resolve().parents[1] / "AGENT.md")
        tresc = "\n".join(t for _, t in przeglad.temat(agent_md, "Podgląd wersji roboczej"))
        self.assertIn("--telefon", tresc)
        self.assertIn("390", tresc)


if __name__ == "__main__":
    unittest.main()

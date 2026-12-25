"""Przegląd tras pomocy Kita (ADVERTPR-1601, 25.12.2026): nieznana trasa SF, zgody-zaloz na trasie z PROD, § 10m.

v1.0.0 (25.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
═════════════
1. 404 z `{"detail": "Not Found"}` (FastAPI bez dopasowania) = `BrakTrasy` (kod 404, podklasa `BladAPI`) z komunikatem
   „ten serwer SF nie zna trasy”; 404 z innym `detail` (brak obiektu) = zwykły `BladAPI` jak dotąd.
2. `zgody-zaloz` bez `--z` → `POST /sites/{id}/zgody` (PROD), nie `…/zgody/konfiguracja`; z `--z` przy `BrakTrasy` →
   kod 1 z instrukcją ręcznego przeniesienia ustawień.
3. Pomoc § 10m („stan tras”) z tabelą tras, których PROD nie ma, i znacznikami stanu w § 10d, pomiarze zachowania,
   presji i `poczta konto --super-admin`.
"""
import contextlib
import io
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from sf_kit import cli, przeglad
from sf_kit.api import BladAPI, BrakTrasy, Klient


class TestBrakTrasy(unittest.TestCase):
    def test_not_found_to_brak_trasy(self):
        b = Klient._na_wyjatek(404, "GET", "organizacja/organizator", '{"detail":"Not Found"}', "org")
        self.assertIsInstance(b, BrakTrasy)
        self.assertIsInstance(b, BladAPI)
        self.assertEqual(b.kod, 404)
        self.assertIn("nie zna trasy", str(b))
        self.assertIn("sf-kit uwaga", str(b))
        self.assertIn("`sf-kit pomoc stan tras`", str(b), "mutant R6 bramki 0.25.26 (424923ce): odesłanie do tabeli")

    def test_inny_404_to_brak_obiektu(self):
        for tresc in ('{"detail":"Nie znaleziono"}', '{"detail":"Not found"}', "", "<html>"):
            with self.subTest(tresc=tresc):
                b = Klient._na_wyjatek(404, "GET", "tickets/x", tresc, "org")
                self.assertNotIsInstance(b, BrakTrasy)
                self.assertIn("nie ma takiego obiektu", str(b))


class AtrapaStron:
    def __init__(self, konfiguracja_pada=None):
        self.wolania = []
        self.konfiguracja_pada = konfiguracja_pada

    def strony(self):
        return [{"id": "s-cel", "nazwa": "Cel", "slug": "cel"}, {"id": "s-wzor", "nazwa": "Wzór", "slug": "wzor"}]

    def wlacz_zgody(self, site_id):
        self.wolania.append(("wlacz", site_id))
        return {"kompletna": True}

    def zaloz_konfiguracje_zgod(self, site_id, **kw):
        self.wolania.append(("konfiguracja", site_id, kw))
        if self.konfiguracja_pada:
            raise self.konfiguracja_pada
        return {}


class TestZgodyZaloz(unittest.TestCase):
    def wolaj(self, kl, **kw):
        a = dict(serwis="cel", z=None, z_narzedziami=False, json=False, org=None, tak=True)
        a.update(kw)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                mock.patch.object(cli, "_klient_i_organizacja", return_value=(kl, SimpleNamespace(slug="org"))), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = cli.polecenie_zgody_zaloz(SimpleNamespace(**a))
        return kod, out.getvalue(), err.getvalue()

    def test_bez_wzoru_trasa_z_prod(self):
        kl = AtrapaStron()
        kod, out, _ = self.wolaj(kl)
        self.assertEqual((kod, kl.wolania), (0, [("wlacz", "s-cel")]))
        self.assertIn("domyślna SF", out)

    def test_bez_tak_nic_nie_wola(self):
        kl = AtrapaStron()
        kod, out, _ = self.wolaj(kl, tak=False)
        self.assertEqual((kod, kl.wolania), (0, []))
        self.assertIn("zmiana na żywej stronie klienta — wymaga akceptu Damiana", out)

    def test_kopia_bez_trasy_mowi_co_zrobic(self):
        kl = AtrapaStron(konfiguracja_pada=BrakTrasy("x", kod=404))
        kod, _, err = self.wolaj(kl, z="wzor")
        self.assertEqual(kod, 1)
        self.assertEqual(kl.wolania[0][0], "konfiguracja")
        for fraza in ("Kopii konfiguracji zgód", "sf-kit zgody-zaloz cel (bez --z)", "zgody-narzedzia --z plik.json"):
            self.assertIn(fraza, err)


class TestKlient(unittest.TestCase):
    def test_wlacz_zgody(self):
        k = Klient.__new__(Klient)
        wolane = []
        k._wywolaj = lambda metoda, sciezka, **kw: wolane.append((metoda, sciezka)) or {}
        k.wlacz_zgody("s 1")
        self.assertEqual(wolane, [("POST", "sites/s%201/zgody")])


class TestPomoc(unittest.TestCase):
    def test_10m_i_znaczniki(self):
        md = przeglad.czytaj_agent_md(Path(cli.__file__).resolve().parent.parent / "AGENT.md")
        tekst = " ".join("\n".join(tr for _, tr in przeglad.temat(md, "stan tras")).split())
        for fraza in ("/organizacja/organizator", "/flota/statki*", "GET /flota/dziennik", "/zachowanie", "/czujki/*",
                      "POST /super-admin/poczta/konta", "GET /presja", "POST /sites/{id}/zgody/konfiguracja",
                      "**brak, także na gałęziach**", "ten serwer SF nie zna trasy"):
            self.assertIn(fraza, tekst, fraza)
        caly = " ".join(Path(cli.__file__).resolve().parent.parent.joinpath("AGENT.md").read_text().split())
        self.assertIn("**To zmiana na żywej stronie klienta: wymaga akceptu Damiana (wpis na sprawie).**", caly)
        for fraza in ("trasy `/organizacja/organizator*` nie są jeszcze na PROD", "`borys/sf670-pomiar-zachowanie`",
                      "trasy nie ma na PROD — działa droga zapasowa", "`borys/sf633-poczta-konto-dla-prod`"):
            self.assertIn(fraza, caly, fraza)


if __name__ == "__main__":
    unittest.main()

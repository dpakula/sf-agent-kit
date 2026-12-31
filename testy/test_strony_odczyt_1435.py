"""ADVERTPR-1435 etap A — `sf-kit strony …`: odczyt modułu Stron (projekt borysa 36af4dc1).

v1.0.0 (24.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
═════════════
1. Tylko GET pod `/sites/{id}/…` — trasy z PROD c5860555; etap A niczego nie zapisuje.
2. Serwis po slugu / domenie / id (dopasowanie `pomiar-stron`); podstrona po ścieżce (z i bez `/`), slugu, id.
3. Złe akcje / brak podstrony / `--statystyki` bez zgód → kod 2, ZERO żądań; brak trafienia → kod 1.
4. Czytelne wyjście: szkic nowszy niż opublikowana, co wejdzie do wydania (+ blokujące), aktualne wydanie,
   stan sieci; `capi_token` to stan, nie token; `--json` i `--do` oddają pełną odpowiedź.
5. 404 z SF → zdanie z Organizacją, kod 1.
"""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from sf_kit import cli, strony_modul as sm
from sf_kit.api import BladAPI, Klient

SID = "56860bd2-8bab-480a-92ea-484abfd6b16a"
SERWIS = {"id": SID, "slug": "przyklad-spa", "nazwa": "Przykład SPA", "domena": "https://przyklad-spa.test", "status": "aktywny",
          "tryb": "zarzadzany", "podsumowanie": {"liczba_stron": 12, "ostatnia_publikacja_at": "2026-12-14T11:40:00Z",
                                                 "w_sieci": True, "szablon": "przyklad-spa", "ui_tryb": "modal",
                                                 "consent_mode": "zaawansowany"},
          "moje_uprawnienia": {"czytanie": True, "redagowanie": True, "administrowanie": False}}
PODSTRONY = [
    {"id": "p-glowna", "slug": "glowna", "sciezka": "/", "tytul": "Przykład SPA", "jezyk": "pl", "status": "aktywna",
     "wersja_robocza_id": "w1", "wersja_opublikowana_id": "w1"},
    {"id": "p-blog", "slug": "blog", "sciezka": "/blog/", "tytul": "Blog", "jezyk": "pl", "status": "aktywna",
     "wersja_robocza_id": "w3", "wersja_opublikowana_id": "w2"},
]
ODP = {
    f"sites/{SID}": SERWIS,
    f"sites/{SID}/pages?limit=500": PODSTRONY,
    f"sites/{SID}/pages/p-blog/tresc": {"wersja_id": "w3", "opublikowana": False, "etag": "x",
                                         "bloki": [{"typ": "hero", "dane": {"tytul": "Detailing\nw Lublinie"}},
                                                   {"typ": "tekst", "dane": {"tresc": "Ceramika " * 30}}]},
    f"sites/{SID}/pages/p-blog/wersje": [{"id": "w3", "wersja": 3, "numer": 3, "autor": "arek", "notatka": "blog 1620",
                                           "utworzona_at": "2026-12-14T10:00:00Z", "opublikowana": False},
                                          {"id": "w2", "wersja": 2, "numer": 2, "autor": "arek", "notatka": None,
                                           "utworzona_at": "2026-12-10T10:00:00Z", "opublikowana": True,
                                           "opublikowana_at": "2026-12-10T12:00:00Z"}],
    f"sites/{SID}/publications": [{"id": "a1b2c3d4-0000", "status": "gotowa", "zakres": "serwis", "stron": 12,
                                    "zlecil": "arek", "zlecona_at": "2026-12-14T11:34:00Z", "aktualne": True,
                                    "wycofana_at": None, "blad": None}],
    f"sites/{SID}/stan-sieci": {"domena": "przyklad-spa.test", "adres": "https://przyklad-spa.test", "w_sieci": True,
                                 "kod_http": 200, "stron_w_sieci": 12, "ostatnia_zmiana": "2026-12-14",
                                 "sprawdzono_at": "2026-12-24T12:00:00Z"},
    f"sites/{SID}/wydanie/podglad": {"podsumowanie": {"wejdzie": 2, "bez_zmian": 10, "nowe": 1, "usuniete": 0,
                                                       "blokujace": 1, "sklad_znany": True},
                                      "strony": [{"page_id": "p-blog", "sciezka": "/blog/", "tytul": "Blog",
                                                  "stan": "zmieniona", "wejdzie": True, "blokow_przed": 4,
                                                  "blokow_po": 5, "blokow_zmienionych": 2},
                                                 {"page_id": "p-n", "sciezka": "/nowa/", "tytul": "N", "stan": "nowa",
                                                  "wejdzie": False, "blokuje_publikacje": True,
                                                  "powod": "brak meta description"},
                                                 {"page_id": "p-glowna", "sciezka": "/", "tytul": "G",
                                                  "stan": "bez_zmian", "wejdzie": False}]},
    f"sites/{SID}/manifest": {"wersja": 4, "git_sha": "abcdef1234567", "zaimportowany_at": "2026-12-08T09:00:00Z",
                               "typy_stron": [{"kod": "strona"}, {"kod": "wpis"}],
                               "typy_blokow": [{"kod": "hero"}, {"kod": "tekst"}]},
    f"sites/{SID}/zgody": {"skonfigurowany": True, "aktywna": True, "kompletna": True,
                            "consent_mode": {"tryb": "zaawansowany"}, "ui": {"tryb": "modal"},
                            "zmieniono_at": "2026-12-01T10:00:00Z", "moze_zmieniac": False},
    f"sites/{SID}/zgody/statystyki": {"dni": 30, "zgody": 120},
    f"sites/{SID}/analityka": {"skonfigurowany": True, "meta_pixel_id": "288448299048107", "ads": None,
                                "tryb_zgody": "za_zgoda", "capi_wlaczony": True, "capi_token": "jest_w_magazynie",
                                "pomiar_wlasny": True, "moze_zmieniac": False},
    f"sites/{SID}/nawigacja": {"menu": [{"etykieta": "Blog", "href": "/blog/"}]},
    # SF-793: odczyt zasobów (obrazów) — też tylko GET
    f"sites/{SID}/assets": {"razem": 0, "assets": []},
}


class AtrapaKlienta:
    def __init__(self, pada=None):
        self.wolania: list = []
        self.pada = pada

    def strony(self):
        self.wolania.append(("GET", "sites"))
        return [SERWIS, {"id": "inny", "slug": "auto", "nazwa": "Auto", "domena": "przyklad-auto.test"}]

    def odczyt_serwisu(self, site_id, podsciezka=""):
        klucz = f"sites/{site_id}" + (f"/{podsciezka}" if podsciezka else "")
        self.wolania.append(("GET", klucz))
        if self.pada and self.pada[0] in klucz:
            raise self.pada[1]
        return ODP[klucz]


class ZAtrapa(unittest.TestCase):
    def setUp(self):
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_i_organizacja)
        cli.konfiguracja.wczytaj = lambda: SimpleNamespace(adres="https://sf.test")
        self.kl = AtrapaKlienta()
        cli._klient_i_organizacja = lambda konf, args: (self.kl, SimpleNamespace(slug="przyklad-spa"))

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient_i_organizacja = self._stare

    def wolaj(self, *poz, **kw):
        a = dict(serwis=None, akcja=None, cel=None, statystyki=False, do=None, json=False, org=None)
        a.update(dict(zip(("serwis", "akcja", "cel"), poz)))
        a.update(kw)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = cli.polecenie_strony(SimpleNamespace(**a))
        return kod, out.getvalue(), err.getvalue()


class TestKlient(unittest.TestCase):
    def test_tylko_get_pod_sites(self):
        k = Klient.__new__(Klient)
        wolane = []
        k._wywolaj = lambda metoda, sciezka, **kw: wolane.append((metoda, sciezka, kw)) or {}
        k.odczyt_serwisu(SID)
        k.odczyt_serwisu(SID, "/pages/p 1/tresc")
        self.assertEqual(wolane[0], ("GET", f"sites/{SID}", {}))
        self.assertEqual(wolane[1][:2], ("GET", f"sites/{SID}/pages/p 1/tresc"))


class TestWidoki(ZAtrapa):
    def test_lista_serwisow(self):
        kod, out, _ = self.wolaj()
        self.assertEqual(kod, 0)
        self.assertIn("przyklad-spa", out)
        self.assertIn("przyklad-spa.test", out)
        self.assertIn("prawa: cr", out)
        self.assertIn("2 serw.", out)

    def test_karta_po_domenie(self):
        kod, out, _ = self.wolaj("przyklad-spa.test")
        self.assertEqual(kod, 0)
        self.assertIn("redagowanie tak, administrowanie nie", out)
        self.assertIn("sf-kit strony przyklad-spa podstrony", out)

    def test_podstrony_szkic_nowszy(self):
        kod, out, _ = self.wolaj("przyklad-spa", "podstrony")
        self.assertEqual(kod, 0)
        self.assertIn("SZKIC nowszy niż opublikowana", out)
        self.assertIn("2 podstron.", out)

    def test_tresc_po_sciezce_bez_ukosnika_i_jednoliniowo(self):
        for cel in ("/blog/", "blog", "/blog", "p-blog"):
            with self.subTest(cel=cel):
                kod, out, _ = self.wolaj("przyklad-spa", "tresc", cel)
                self.assertEqual(kod, 0)
                self.assertIn("wersja robocza, 2 bloków", out)
                self.assertIn("hero", out)
                self.assertIn("Detailing w Lublinie", out)             # nowa linia spłaszczona
                self.assertTrue(all(len(l) < 140 for l in out.splitlines()))

    def test_wersje(self):
        kod, out, _ = self.wolaj("przyklad-spa", "wersje", "/blog/")
        self.assertEqual(kod, 0)
        self.assertIn("v3", out)
        self.assertIn("OPUBLIKOWANA 2026-12-10 12:00", out)

    def test_publikacje_stan_wydanie(self):
        self.assertIn("AKTUALNE", self.wolaj("przyklad-spa", "publikacje")[1])
        self.assertIn("W SIECI · HTTP 200", self.wolaj("przyklad-spa", "stan")[1])
        kod, out, _ = self.wolaj("przyklad-spa", "wydanie")
        self.assertEqual(kod, 0)
        self.assertIn("2 stron (nowe 1, usunięte 0), bez zmian 10, BLOKUJĄCE 1", out)
        self.assertIn("ZMIENIONA  /blog/", out)
        self.assertIn("BLOKUJE: brak meta description", out)
        self.assertFalse([l for l in out.splitlines() if l.strip().startswith("bez zmian")],
                         "strony bez zmian nie zaśmiecają listy")
        self.assertIn("Wejdą tylko wersje ZATWIERDZONE", out)

    def test_manifest_zgody_analityka_nawigacja(self):
        self.assertIn("typy bloków: hero, tekst", self.wolaj("przyklad-spa", "manifest")[1])
        self.assertIn("okno modal", self.wolaj("przyklad-spa", "zgody")[1])
        out = self.wolaj("przyklad-spa", "analityka")[1]
        self.assertIn("token: jest_w_magazynie", out)
        self.assertIn("pomiar własny tak", out)
        self.assertIn('"etykieta": "Blog"', self.wolaj("przyklad-spa", "nawigacja")[1])
        self.assertIn('"zgody": 120', self.wolaj("przyklad-spa", "zgody", statystyki=True)[1])

    def test_json_i_do(self):
        kod, out, _ = self.wolaj("przyklad-spa", "tresc", "/blog/", json=True)
        self.assertEqual(json.loads(out)["bloki"][0]["typ"], "hero")
        with tempfile.TemporaryDirectory() as t:
            plik = Path(t) / "x" / "blog.json"
            kod, out, _ = self.wolaj("przyklad-spa", "tresc", "/blog/", do=str(plik))
            self.assertEqual(kod, 0)
            self.assertEqual(json.loads(plik.read_text())["wersja_id"], "w3")
            self.assertIn("Zapisane:", out)
            self.assertNotIn("hero", out, "--do bez --json nie drukuje treści na ekran")

    def test_tylko_get(self):
        for akcja in sm.AKCJE:
            self.wolaj("przyklad-spa", akcja, "/blog/")
        self.assertTrue(all(m == "GET" for m, _ in self.kl.wolania))


class TestOdmowy(ZAtrapa):
    def test_zle_wejscie_bez_zadan(self):
        for poz, kw in ((("przyklad-spa", "publikuj"), {}), (("przyklad-spa", "tresc"), {}),
                        (("przyklad-spa", "manifest"), {"statystyki": True})):
            with self.subTest(poz=poz):
                self.kl.wolania.clear()
                kod, _, err = self.wolaj(*poz, **kw)
                self.assertEqual(kod, 2)
                self.assertTrue(err.strip())
                self.assertEqual(self.kl.wolania, [])

    def test_brak_trafienia(self):
        self.assertEqual(self.wolaj("nie-ma")[0], 1)
        kod, _, err = self.wolaj("przyklad-spa", "tresc", "/nie-ma/")
        self.assertEqual(kod, 1)
        self.assertIn("Nie znalazłem podstrony", err)

    def test_dwuznaczny_serwis(self):
        stare = self.kl.strony
        self.kl.strony = lambda: [SERWIS, dict(SERWIS, id="drugi", slug="przyklad-spa-kopia")]
        try:
            kod, _, err = self.wolaj("przyklad-spa.test")
        finally:
            self.kl.strony = stare
        self.assertEqual(kod, 1)
        self.assertIn("pasuje do 2 serwisów", err)

    def test_404_z_organizacja(self):
        self.kl.pada = ("manifest", BladAPI("Not Found", kod=404))
        kod, _, err = self.wolaj("przyklad-spa", "manifest")
        self.assertEqual(kod, 1)
        self.assertIn("Organizacji przyklad-spa (404)", err)


if __name__ == "__main__":
    unittest.main()

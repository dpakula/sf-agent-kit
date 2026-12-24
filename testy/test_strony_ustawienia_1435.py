"""ADVERTPR-1435 etap C — `sf-kit strony …` ustawienia: zgody, analityka, nawigacja, manifest (GO Agaty 24.12, f83efe39).

v1.0.0 (24.12.2026) - APro Agents / ireneusz-localhost · Q1 b: `--sprawa` obowiązkowe, plik „przed”, jak cofnąć

CZEGO PILNUJĘ
═════════════
1. Bez `--sprawa` / bez `--z` (akcje z pliku) / brak pliku → kod 2, ZERO żądań.
2. `analityka` i `nawigacja` BEZ `--z` to dalej odczyt; z `--z` — zapis.
3. Rzeczy, które potwierdza tylko osoba (consent mode „zaawansowany”, analityka `tryb_zgody: zawsze`) → kod 2 bez zapisu.
4. Zapis: odczyt „przed” → plik „przed” (+ gotowy plik cofnięcia) → PUT/POST na właściwą trasę → odczyt po → wpis na
   sprawie (pola, kiedy działa, jak cofnąć). Nawigacja dokłada `manifest_id` bieżącej wersji; manifest-aktywuj w query.
5. `--sucho` → nic nie zapisane, nic na sprawie; 403/409 → kod 1, zdanie; wpis nieudany → kod 3.
6. Luki z mutantów seweryna (bramka 0.25.16, 0.25.17): C5 nawigacja bez `manifest_id` w odczycie → kod 2 bez zapisu;
   C8 plik „przed” niezapisywalny → kod 1 bez zapisu; C16 notatka `manifest-import` ucięta do 300 znaków.
"""
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from sf_kit import cli, strony_modul as sm
from sf_kit.api import BladAPI, Klient

SID = "56860bd2-8bab-480a-92ea-484abfd6b16a"
SERWIS = {"id": SID, "slug": "test-kita", "nazwa": "Test Kita e2e", "domena": None}
ODCZYT = {
    "zgody": {"skonfigurowany": True, "consent_mode": {"tryb": "podstawowy"},
              "ui": {"tryb": "pasek", "odmowa": "domyslna", "nieznane": 1},
              "konfiguracja": {"teksty": {"pl": {"wstep": "Stary"}}, "rejestr": True, "polityka": "/polityka",
                               "narzedzia": {"gtm": "GTM-OLD", "meta_piksele": ["1"]}}},
    "analityka": {"skonfigurowany": True, "meta_pixel_id": "111", "ads": None, "tryb_zgody": "za_zgoda",
                  "capi_wlaczony": False, "pomiar_wlasny": True, "capi_token": "brak_w_magazynie"},
    "nawigacja": {"manifest_id": "man-4", "wersja": 4, "nawigacja": {"menu": [{"etykieta": "Stare"}]}},
    "manifest": {"manifest_id": "man-4", "wersja": 4},
}


class Atrapa:
    def __init__(self):
        self.wolania: list = []
        self.wpisy: list = []
        self.pada = None
        self.wpis_pada = None

    def strony(self):
        return [SERWIS]

    def odczyt_serwisu(self, site_id, pod=""):
        self.wolania.append(("GET", pod))
        return json.loads(json.dumps(ODCZYT[pod]))

    def zapis_ustawien_serwisu(self, site_id, metoda, pod, *, cialo=None, zapytanie=None):
        self.wolania.append((metoda, pod, cialo, zapytanie))
        if self.pada:
            raise self.pada
        return {}

    def wpis(self, ticket_id, tresc, **kw):
        if self.wpis_pada:
            raise self.wpis_pada
        self.wpisy.append((ticket_id, tresc))


class ZAtrapa(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._cwd = os.getcwd()
        os.chdir(self._tmp.name)
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_i_organizacja, cli.asystent.znajdz_sprawe)
        cli.konfiguracja.wczytaj = lambda: SimpleNamespace(adres="https://sf.test")
        self.kl = Atrapa()
        cli._klient_i_organizacja = lambda konf, args: (self.kl, SimpleNamespace(slug="advertpro-co"))
        cli.asystent.znajdz_sprawe = lambda kl, nr: {"id": "t-9", "ticket_prefix": "ADVERTPR", "ticket_number": 9}

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient_i_organizacja, cli.asystent.znajdz_sprawe = self._stare
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def plik(self, dane) -> str:
        p = Path(self._tmp.name) / "zmiana.json"
        p.write_text(json.dumps(dane), encoding="utf-8")
        return str(p)

    def wolaj(self, *poz, **kw):
        a = dict(serwis="test-kita", akcja=None, cel=None, statystyki=False, do=None, json=False, org=None, z=None,
                 notatka=None, wersja=None, sprawa=None, o=None, potwierdzam=False, sucho=False, czekaj_s=60)
        a.update(dict(zip(("akcja", "cel"), poz)))
        a.update(kw)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = cli.polecenie_strony(SimpleNamespace(**a))
        return kod, out.getvalue(), err.getvalue()

    def zapisy(self):
        return [w for w in self.kl.wolania if w[0] in ("PUT", "POST")]


class TestWejscie(ZAtrapa):
    def test_bez_sprawy_bez_pliku_zero_zadan(self):
        for poz, kw, fraza in ((("zgody-ui",), {"z": "x.json"}, "--sprawa"),
                               (("zgody-teksty",), {"sprawa": "A-9"}, "--z plik.json"),
                               (("zgody-narzedzia",), {"sprawa": "A-9", "z": "nie-ma.json"}, "Nie ma pliku"),
                               (("manifest-import",), {}, "--sprawa")):
            with self.subTest(poz=poz):
                self.kl.wolania.clear()
                kod, _, err = self.wolaj(*poz, **kw)
                self.assertEqual(kod, 2)
                self.assertIn(fraza, err)
                self.assertEqual(self.kl.wolania, [])

    def test_analityka_i_nawigacja_bez_z_to_odczyt(self):
        kod, out, _ = self.wolaj("analityka")
        self.assertEqual((kod, self.zapisy()), (0, []))
        self.assertIn("Analityka:", out)

    def test_tylko_osoba(self):
        kod, _, err = self.wolaj("zgody-consent-mode", "zaawansowany", sprawa="A-9")
        self.assertEqual((kod, self.zapisy()), (2, []))
        self.assertIn("tylko OSOBA", err)
        kod, _, err = self.wolaj("analityka", sprawa="A-9", z=self.plik({"tryb_zgody": "zawsze"}))
        self.assertEqual((kod, self.zapisy()), (2, []))
        kod, _, err = self.wolaj("analityka", sprawa="A-9", z=self.plik({"nieznane": 1}))
        self.assertEqual((kod, self.zapisy()), (2, []))
        self.assertIn("pola spoza kontraktu", err)


class TestZapis(ZAtrapa):
    def test_analityka_przed_cofniecie_slad(self):
        kod, out, _ = self.wolaj("analityka", sprawa="A-9", z=self.plik({"meta_pixel_id": "222"}))
        self.assertEqual(kod, 0, out)
        self.assertEqual(self.zapisy(), [("PUT", "analityka", {"meta_pixel_id": "222"}, None)])
        przed = list(Path(self._tmp.name).glob("strony-test-kita-przed-analityka-*.json"))
        cofnij = list(Path(self._tmp.name).glob("strony-test-kita-cofnij-analityka-*.json"))
        self.assertEqual((len(przed), len(cofnij)), (1, 1))
        self.assertEqual(json.loads(cofnij[0].read_text())["meta_pixel_id"], "111")
        self.assertNotIn("capi_token", json.loads(cofnij[0].read_text()))
        tid, tresc = self.kl.wpisy[0]
        self.assertEqual(tid, "t-9")
        for fraza in ("`meta_pixel_id`", "Kiedy działa", "analityka --z", "przed-analityka"):
            self.assertIn(fraza, tresc)
        get_po = [i for i, w in enumerate(self.kl.wolania) if w == ("GET", "analityka")]
        self.assertEqual(len(get_po), 2, "odczyt przed i po zapisie")

    def test_nawigacja_dokleja_manifest_id(self):
        kod, _, _ = self.wolaj("nawigacja", sprawa="A-9", z=self.plik({"menu": [{"etykieta": "Nowe"}]}))
        self.assertEqual(kod, 0)
        metoda, pod, cialo, _ = self.zapisy()[0]
        self.assertEqual((metoda, pod, cialo["manifest_id"]), ("PUT", "nawigacja", "man-4"))
        self.assertEqual(cialo["nawigacja"], {"menu": [{"etykieta": "Nowe"}]})
        self.assertIn("manifest-aktywuj man-4", self.kl.wpisy[0][1])

    def test_zgody_ui_teksty_narzedzia_pliki_cofniecia(self):
        for akcja, dane, klucz, wartosc in (("zgody-ui", {"tryb": "modal"}, "tryb", "pasek"),
                                            ("zgody-teksty", {"teksty": {"pl": {"wstep": "Nowy"}}}, "teksty",
                                             {"pl": {"wstep": "Stary"}}),
                                            ("zgody-narzedzia", {"gtm": "GTM-NEW"}, "gtm", "GTM-OLD")):
            with self.subTest(akcja=akcja):
                kod, _, _ = self.wolaj(akcja, sprawa="A-9", z=self.plik(dane))
                self.assertEqual(kod, 0)
                self.assertEqual(self.zapisy()[-1][:3], ("PUT", sm.USTAWIENIA[akcja][1], dane))
                cofnij = sorted(Path(self._tmp.name).glob(f"strony-test-kita-cofnij-{akcja}-*.json"))[-1]
                self.assertEqual(json.loads(cofnij.read_text())[klucz], wartosc)
        ui = json.loads(sorted(Path(self._tmp.name).glob("strony-test-kita-cofnij-zgody-ui-*.json"))[-1].read_text())
        self.assertNotIn("nieznane", ui, "do pliku cofnięcia tylko pola, które zapis przyjmuje")

    def test_consent_mode_i_manifest(self):
        kod, _, _ = self.wolaj("zgody-consent-mode", "podstawowy", sprawa="A-9")
        self.assertEqual(kod, 0)
        self.assertEqual(self.zapisy()[-1], ("PUT", "zgody/consent-mode", {"tryb": "podstawowy"}, None))
        self.assertIn("zgody-consent-mode podstawowy", self.kl.wpisy[-1][1])
        self.wolaj("manifest-import", sprawa="A-9", notatka="menu z repo")
        self.assertEqual(self.zapisy()[-1], ("POST", "manifest/import", {"notatka": "menu z repo"}, None))
        self.wolaj("manifest-aktywuj", "man-3", sprawa="A-9")
        self.assertEqual(self.zapisy()[-1], ("POST", "manifest/aktywuj", None, {"manifest_id": "man-3"}))
        self.assertEqual(self.wolaj("manifest-aktywuj", sprawa="A-9")[0], 2)

    def test_sucho(self):
        kod, out, _ = self.wolaj("analityka", sprawa="A-9", z=self.plik({"pomiar_wlasny": False}), sucho=True)
        self.assertEqual((kod, self.zapisy(), self.kl.wpisy), (0, [], []))
        self.assertIn('"pomiar_wlasny": false', out)
        self.assertEqual(list(Path(self._tmp.name).glob("strony-*-przed-*.json")), [])

    def test_odmowy_sf(self):
        for blad, fraza in ((BladAPI("x", kod=403), "pages:admin"), (BladAPI("x", kod=409), "inna wersja manifestu")):
            with self.subTest(kod=blad.kod):
                self.kl.pada = blad
                kod, _, err = self.wolaj("nawigacja", sprawa="A-9", z=self.plik({"menu": []}))
                self.assertEqual(kod, 1)
                self.assertIn(fraza, err)
        self.assertEqual(self.kl.wpisy, [])

    def test_c5_nawigacja_bez_manifest_id_nie_zapisuje_na_slepo(self):
        bez = {"wersja": 4, "nawigacja": {"menu": []}}
        with mock.patch.dict(ODCZYT, {"nawigacja": bez}):
            kod, _, err = self.wolaj("nawigacja", sprawa="A-9", z=self.plik({"menu": [{"etykieta": "Nowe"}]}))
        self.assertEqual((kod, self.zapisy(), self.kl.wpisy), (2, [], []))
        self.assertIn("manifest_id", err)

    def test_c8_plik_przed_niezapisywalny_zero_zapisu(self):
        prawdziwy = Path.write_text

        def pada(sciezka, *a, **kw):
            if sciezka.name.startswith("strony-test-kita-przed-"):
                raise OSError(13, "Permission denied")
            return prawdziwy(sciezka, *a, **kw)

        with mock.patch.object(Path, "write_text", pada):
            kod, _, err = self.wolaj("zgody-ui", sprawa="A-9", z=self.plik({"tryb": "modal"}))
        self.assertEqual((kod, self.zapisy(), self.kl.wpisy), (1, [], []))
        self.assertIn("Nie zapisałem pliku „przed”", err)

    def test_c16_notatka_manifestu_najwyzej_300_znakow(self):
        kod, _, _ = self.wolaj("manifest-import", sprawa="A-9", notatka="x" * 450)
        self.assertEqual(kod, 0)
        self.assertEqual(len(self.zapisy()[-1][2]["notatka"]), 300)

    def test_wpis_nieudany_kod_3(self):
        self.kl.wpis_pada = BladAPI("403", kod=403)
        kod, out, err = self.wolaj("zgody-ui", sprawa="A-9", z=self.plik({"tryb": "modal"}))
        self.assertEqual(kod, 3, out + err)
        self.assertIn("zmiana JEST", err)


class TestPomoc(unittest.TestCase):
    def test_pomoc_opisuje_format_kazdej_akcji_z_pliku(self):
        """Agata 24.12 15:46: pomoc Kita do etapu C — każda akcja z `--z` ma w § 10i przykład pliku."""
        from sf_kit import przeglad
        md = przeglad.czytaj_agent_md(Path(cli.__file__).resolve().parent.parent / "AGENT.md")
        tekst = "\n".join(t for _, t in przeglad.temat(md, "Strony: serwisy"))
        self.assertIn("Format plików `--z` (etap C)", tekst)
        for akcja in sm.Z_PLIKU:
            self.assertIn(f"| `{akcja}` | `{{", tekst, akcja)
        for akcja in ("zgody-consent-mode", "manifest-import", "manifest-aktywuj"):
            self.assertIn(akcja, tekst)


class TestKlient(unittest.TestCase):
    def test_trasy_i_query(self):
        k = Klient.__new__(Klient)
        wolane = []
        k._wywolaj = lambda metoda, sciezka, **kw: wolane.append((metoda, sciezka, kw.get("cialo"))) or {}
        k.zapis_ustawien_serwisu(SID, "PUT", "zgody/ui", cialo={"tryb": "modal"})
        k.zapis_ustawien_serwisu(SID, "POST", "manifest/aktywuj", zapytanie={"manifest_id": "m 3"})
        self.assertEqual(wolane[0], ("PUT", f"sites/{SID}/zgody/ui", {"tryb": "modal"}))
        self.assertEqual(wolane[1], ("POST", f"sites/{SID}/manifest/aktywuj?manifest_id=m+3", {}))
        with self.assertRaises(ValueError):
            k.zapis_ustawien_serwisu(SID, "DELETE", "zgody")


if __name__ == "__main__":
    unittest.main()

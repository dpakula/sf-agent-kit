"""Kit: `sf-kit organizator` — organizator ruchu Organizacji (SF-674 etap 1).

v1.0.0 (16.12.2026) - APro Agents / borys-sf

CZEGO PILNUJĄ
· bez flag = GET reguły; z flagami = PUT tylko podanych pól (`-` czyści, przecinki → lista);
· reguła domyślna jest nazwana wprost („Organizacja nie ustawiła własnej”), wyłączona — ostrzeżenie;
· `--bez-opiekuna`: lista albo „0 … ✓”; `--sprawdz` = kod 3 przy niepustej;
· 404 = „ta wersja SF nie ma organizatora”, 403 = kto może zmieniać; złe argumenty = kod 2 bez zapytania.

Uruchomienie: `PYTHONPATH=testy python3 -m unittest testy.test_organizator_sf674 </dev/null`
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import organizator  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402
from test_pomiar_stron_sf608 import klient_z, uruchom  # noqa: E402

REGULA = {"wlaczona": True, "opiekun_email": None, "obserwujacy": [], "czas_odpowiedzi_h": 2.0, "tor": None,
          "opis_organizacji": None, "domyslna": True, "godziny_pracy": "pn–pt 08:00–17:00 Europe/Warsaw"}


class TestCialo(unittest.TestCase):
    def test_tylko_podane_pola(self):
        self.assertEqual(organizator.cialo(), {})
        self.assertEqual(organizator.cialo(opiekun="k@a.pl", obserwujacy="a@a.pl, b@a.pl", czas_h=4, wylacz=True),
                         {"opiekun_email": "k@a.pl", "obserwujacy": ["a@a.pl", "b@a.pl"], "czas_odpowiedzi_h": 4,
                          "wlaczona": False})

    def test_kreska_czysci(self):
        self.assertEqual(organizator.cialo(opiekun="-", tor="-", obserwujacy="-"),
                         {"opiekun_email": None, "tor": None, "obserwujacy": []})

    def test_zle(self):
        for k in ({"czas_h": 0}, {"wlacz": True, "wylacz": True}):
            with self.assertRaises(organizator.ZleWejscie):
                organizator.cialo(**k)


class TestPolecenie(unittest.TestCase):
    def test_odczyt_reguly_domyslnej(self):
        wyw: list = []
        kod, out, _ = uruchom(["organizator"], klient_z({"organizacja/organizator": REGULA}, wyw))
        self.assertEqual(kod, 0)
        self.assertEqual(wyw, [("GET", "organizacja/organizator")])
        self.assertIn("reguła domyślna (Organizacja nie ustawiła własnej)", out)
        self.assertIn("koordynator Organizacji", out)
        self.assertIn("do 2 h roboczych", out)

    def test_zapis_tylko_podanych_pol(self):
        wyw: list = []
        klient = klient_z({"organizacja/organizator": {**REGULA, "domyslna": False, "czas_odpowiedzi_h": 4.0}}, wyw)
        oryg = klient._wywolaj
        ciala = []
        klient._wywolaj = lambda m, s, *, cialo=None: ciala.append(cialo) or oryg(m, s, cialo=cialo)
        kod, out, _ = uruchom(["organizator", "--czas-h", "4", "--opiekun", "k@a.pl"], klient)
        self.assertEqual(kod, 0)
        self.assertEqual(wyw, [("PUT", "organizacja/organizator")])
        self.assertEqual(ciala, [{"opiekun_email": "k@a.pl", "czas_odpowiedzi_h": 4.0}])
        self.assertIn("Zapisano: czas_odpowiedzi_h, opiekun_email.", out)

    def test_wylaczona_ostrzega(self):
        kod, out, _ = uruchom(["organizator"], klient_z({"organizacja/organizator": {**REGULA, "wlaczona": False}}, []))
        self.assertIn("WYŁĄCZONA — nowe sprawy NIE dostają opiekuna", out)

    def test_bez_opiekuna_lista_i_sprawdz(self):
        d = {"liczba": 1, "sprawy": [{"id": "x", "numer": "FM-124", "tytul": "Test Jose", "zalozona_at": "2026-12-14T10:00",
                                      "zrodlo": "api"}]}
        kod, out, _ = uruchom(["organizator", "--bez-opiekuna"], klient_z({"bez-opiekuna": d}, []))
        self.assertEqual(kod, 0)
        self.assertIn("1 otwartych spraw bez opiekuna", out)
        self.assertIn("FM-124\t2026-12-14\tapi\tTest Jose", out)
        kod, _, _ = uruchom(["organizator", "--bez-opiekuna", "--sprawdz"], klient_z({"bez-opiekuna": d}, []))
        self.assertEqual(kod, 3)
        kod, out, _ = uruchom(["organizator", "--bez-opiekuna", "--sprawdz"],
                              klient_z({"bez-opiekuna": {"liczba": 0, "sprawy": []}}, []))
        self.assertEqual(kod, 0)
        self.assertIn("0 otwartych spraw bez opiekuna starszych niż doba. ✓", out)

    def test_json(self):
        kod, out, _ = uruchom(["organizator", "--json"], klient_z({"organizacja/organizator": REGULA}, []))
        self.assertEqual(json.loads(out)["czas_odpowiedzi_h"], 2.0)

    def test_bledy_sf(self):
        kod, _, err = uruchom(["organizator"], klient_z({"organizacja/organizator": BladAPI("x", kod=404)}, []))
        self.assertEqual(kod, 1)
        self.assertIn("nie ma jeszcze organizatora ruchu", err)
        kod, _, err = uruchom(["organizator", "--czas-h", "3"],
                              klient_z({"organizacja/organizator": BladAPI("x", kod=403)}, []))
        self.assertEqual(kod, 1)
        self.assertIn("właściciel, administrator albo koordynator", err)

    def test_zle_argumenty_bez_zapytania(self):
        wyw: list = []
        kod, _, err = uruchom(["organizator", "--czas-h", "0"], klient_z({}, wyw))
        self.assertEqual((kod, wyw), (2, []))


if __name__ == "__main__":
    unittest.main()

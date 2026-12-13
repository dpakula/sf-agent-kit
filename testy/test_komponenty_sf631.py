"""Kit: `sf-kit komponenty` — rejestr komponentów SF (SF-631 E1).

v1.0.0 (09.12.2026) - APro Agents / borys-sf

CZEGO PILNUJĄ
· jedno GET `super-admin/komponenty` z `rodzaj` (lista po przecinku) i `q`; bez filtrów — bez parametrów;
· wydruk: podsumowanie rejestrów, wiersz na komponent, stan inny niż `aktywny` w nawiasie;
· rejestr nieczytelny po stronie SF = UWAGA na stderr i kod 3; odmowa (403) = kod 1.
"""
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli  # noqa: E402
from sf_kit.api import BladAPI, Klient  # noqa: E402

ODP = {"rodzaje": {"modul": "Moduł backendu", "kanal": "Kanał komunikacji"},
       "rejestry": [{"rodzaj": "modul", "liczba": 2, "blad": None}, {"rodzaj": "kanal", "liczba": 1, "blad": None}],
       "komponenty": [{"rodzaj": "modul", "kod": "crm", "nazwa": "CRM", "stan": "domyslnie_wlaczony"},
                      {"rodzaj": "modul", "kod": "calendar", "nazwa": "calendar", "stan": "bez_rejestru"},
                      {"rodzaj": "kanal", "kod": "imap", "nazwa": "Poczta IMAP", "stan": "aktywny"}]}


def klient_z(odp, wywolania):
    k = Klient(baza="https://sf.test", klucz="x", organizacja="org")

    def _wywolaj(metoda, sciezka, *, cialo=None):
        wywolania.append((metoda, sciezka))
        if isinstance(odp, Exception):
            raise odp
        return odp
    k._wywolaj = _wywolaj
    return k


def uruchom(argv, klient):
    args = cli.zbuduj_parser().parse_args(["--org", "sf", *argv])
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
            mock.patch.object(cli, "_klient_i_organizacja", return_value=(klient, SimpleNamespace(slug="sf"))), \
            redirect_stdout(out), redirect_stderr(err):
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


class TestKomponenty(unittest.TestCase):
    def test_bez_filtrow_i_wydruk(self):
        w: list = []
        kod, out, _ = uruchom(["komponenty"], klient_z(ODP, w))
        self.assertEqual((kod, w), (0, [("GET", "super-admin/komponenty")]))
        self.assertIn("Moduł backendu 2, Kanał komunikacji 1", out)
        self.assertIn("[bez_rejestru]", out)
        self.assertNotIn("[aktywny]", out)

    def test_filtry_i_json(self):
        w: list = []
        kod, out, _ = uruchom(["komponenty", "--rodzaj", "modul, kanal", "--szukaj", "poczta", "--json"], klient_z(ODP, w))
        self.assertEqual(kod, 0)
        self.assertEqual(w, [("GET", "super-admin/komponenty?rodzaj=modul%2Ckanal&q=poczta")])
        self.assertEqual(json.loads(out)["rejestry"][0]["liczba"], 2)

    def test_blad_rejestru_i_odmowa(self):
        zly = dict(ODP, rejestry=ODP["rejestry"] + [{"rodzaj": "furtka", "liczba": 0, "blad": "RuntimeError: x"}])
        kod, _, err = uruchom(["komponenty"], klient_z(zly, []))
        self.assertEqual(kod, 3)
        self.assertIn("rejestr furtka nieczytelny", err)
        kod, _, err = uruchom(["komponenty"], klient_z(BladAPI("brak uprawnień", kod=403), []))
        self.assertEqual(kod, 1)


if __name__ == "__main__":
    unittest.main()

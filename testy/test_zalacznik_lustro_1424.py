"""ADVERTPR-1424 — `zalacznik` z nazwą i katalogiem docelowym + `sklep-lustro` (odczyt lustra sklepu).

v1.0.0 (01.12.2026) - APro Agents / borys-sf

CZEGO PILNUJĘ
═════════════
1. `zalacznik <id> <nazwa> --do katalog/` zapisuje DO katalogu pod nazwą (24.11: InvalidURL / IsADirectoryError).
   Katalog istniejący bez `/` też jest katalogiem; brak nazwy → `zalacznik-<id>`; `--do plik` wygrywa z nazwą.
2. Nazwa nie wychodzi poza wskazany katalog (`../../x` → `x`).
3. Zły identyfikator (spacja, druga wartość) → kod 1 i zdanie, ZERO żądań do SF.
4. `InvalidURL` z warstwy HTTP zamienia się w `BladAPI`, nie traceback.
5. `sklep-lustro`: licznik 24 h, filtr integracji po slugu/nazwie/id, zdarzenia i odrzuty z powodem;
   `integration_key` nie wychodzi nawet w --json; 404 z bramki admina dostaje podpowiedź.
"""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from sf_kit import cli
from sf_kit.api import BladAPI, Klient

ID = "e40bb07c-18d7-4738-bc5f-0167e5919d2a"


class AtrapaKlienta:
    def __init__(self, integracje=None, zdarzenia=None, pada=None):
        self.pobrane: list = []
        self._integracje = integracje or []
        self._zdarzenia = zdarzenia or {}
        self._pada = pada
        self.wolania_zdarzen: list = []

    def pobierz_zalacznik(self, attachment_id, cel, *, limit_bajtow):
        self.pobrane.append((attachment_id, Path(cel)))
        Path(cel).write_bytes(b"abc")
        return 3

    def integracje_sklepu(self):
        if self._pada:
            raise self._pada
        return self._integracje

    def zdarzenia_sklepu(self, integracja_id, *, limit=20, tylko_odrzuty=False):
        self.wolania_zdarzen.append((integracja_id, limit, tylko_odrzuty))
        lista = self._zdarzenia.get(integracja_id, [])
        return [z for z in lista if not tylko_odrzuty or z["outcome"] == "rejected"]


class ZAtrapa(unittest.TestCase):
    def setUp(self):
        self._stare = (cli.konfiguracja.wczytaj, cli._klient)
        cli.konfiguracja.wczytaj = lambda: {}
        self.klient = AtrapaKlienta()
        cli._klient = lambda konf, args: self.klient

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient = self._stare

    def wolaj(self, funkcja, **pola):
        wyj, bl = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(wyj), contextlib.redirect_stderr(bl):
            kod = funkcja(SimpleNamespace(**pola))
        return kod, wyj.getvalue(), bl.getvalue()


class TestCelZalacznika(unittest.TestCase):
    def test_katalog_z_ukosnikiem_i_nazwa(self):
        self.assertEqual(cli.cel_zalacznika("wynik/zal/", "E026.md", ID), Path("wynik/zal/E026.md"))

    def test_istniejacy_katalog_bez_ukosnika(self):
        with tempfile.TemporaryDirectory() as k:
            self.assertEqual(cli.cel_zalacznika(k, None, ID), Path(k) / f"zalacznik-{ID}")

    def test_plik_wygrywa_z_nazwa(self):
        self.assertEqual(cli.cel_zalacznika("wynik/a.md", "E026.md", ID), Path("wynik/a.md"))

    def test_bez_do_nazwa_w_biezacym(self):
        self.assertEqual(cli.cel_zalacznika(None, "E026.md", ID), Path("E026.md"))
        self.assertEqual(cli.cel_zalacznika(None, None, ID), Path(f"zalacznik-{ID}"))

    def test_nazwa_nie_wychodzi_poza_katalog(self):
        self.assertEqual(cli.cel_zalacznika("zal/", "../../.bashrc", ID), Path("zal/.bashrc"))
        self.assertEqual(cli.cel_zalacznika("zal/", "..", ID), Path(f"zal/zalacznik-{ID}"))


class TestPolecenieZalacznik(ZAtrapa):
    def test_zgloszenie_z_24_11_zapisuje_do_katalogu(self):
        with tempfile.TemporaryDirectory() as k:
            kod, wyj, _ = self.wolaj(cli.polecenie_zalacznik, id=ID, nazwa="E026.md", do=f"{k}/wynik/zal/")
            self.assertEqual(kod, 0)
            self.assertEqual(self.klient.pobrane, [(ID, Path(k) / "wynik/zal/E026.md")])
            self.assertTrue((Path(k) / "wynik/zal/E026.md").is_file())
            self.assertIn("E026.md", wyj)

    def test_zly_identyfikator_bez_zadania(self):
        for zly in ("e40bb07c E026.md", "E026.md", "", "e40bb07c-18d7"):
            kod, _, bl = self.wolaj(cli.polecenie_zalacznik, id=zly, nazwa=None, do=None)
            self.assertEqual(kod, 1, zly)
            self.assertIn("nie jest identyfikatorem", bl)
        self.assertEqual(self.klient.pobrane, [])

    def test_parser_przyjmuje_nazwe_jako_drugi_argument(self):
        args = cli.zbuduj_parser().parse_args(["zalacznik", ID, "E026.md", "--do", "wynik/zal/"])
        self.assertEqual((args.id, args.nazwa, args.do), (ID, "E026.md", "wynik/zal/"))


class TestInvalidUrl(unittest.TestCase):
    def test_invalid_url_to_blad_api(self):
        klient = Klient.__new__(Klient)
        klient.baza = "https://sf.example"
        klient._naglowki = lambda: {}
        with tempfile.TemporaryDirectory() as k, self.assertRaises(BladAPI) as kontekst:
            klient.pobierz_zalacznik("ab cd", Path(k) / "x", limit_bajtow=10)
        self.assertIn("nie jest identyfikatorem", str(kontekst.exception))


INTEGRACJE = [
    {"id": "11111111-1111-1111-1111-111111111111", "shop_slug": "cukiernia", "name": "Cukiernia Przykład",
     "platform": "apro", "integration_key": "TAJNE-KLUCZ", "is_active": True,
     "last_event_at": "2026-11-23T22:32:29Z", "licznik": {"okno_godzin": 24, "przyjete": 120, "odrzucone": 2}},
    {"id": "22222222-2222-2222-2222-222222222222", "shop_slug": "inny", "name": "Inny",
     "platform": "woo", "integration_key": "TAJNE-2", "is_active": False,
     "last_event_at": None, "licznik": {"okno_godzin": 24, "przyjete": 0, "odrzucone": 0}},
]
ZDARZENIA = {"11111111-1111-1111-1111-111111111111": [
    {"event_id": "e1", "event_type": "order.created", "outcome": "accepted", "reject_reason": None,
     "received_at": "2026-11-23T22:32:30Z"},
    {"event_id": "e0", "event_type": "order.updated", "outcome": "rejected", "reject_reason": "brak_zamowienia",
     "received_at": "2026-11-23T22:30:00Z"},
]}


def _args(**pola):
    baza = dict(integracja=None, zdarzenia=False, odrzuty=False, limit=20, json=False)
    baza.update(pola)
    return baza


class TestSklepLustro(ZAtrapa):
    def setUp(self):
        super().setUp()
        self.klient = AtrapaKlienta(integracje=INTEGRACJE, zdarzenia=ZDARZENIA)

    def test_lista_z_licznikiem_bez_klucza(self):
        kod, wyj, _ = self.wolaj(cli.polecenie_sklep_lustro, **_args())
        self.assertEqual(kod, 0)
        self.assertIn("przyjęte 120, odrzucone 2", wyj)
        self.assertIn("WYŁĄCZONA", wyj)
        self.assertNotIn("TAJNE", wyj)
        self.assertEqual(self.klient.wolania_zdarzen, [])

    def test_filtr_po_slugu_i_zdarzenia(self):
        kod, wyj, _ = self.wolaj(cli.polecenie_sklep_lustro, **_args(integracja="Cukiernia", zdarzenia=True, limit=5))
        self.assertEqual(kod, 0)
        self.assertNotIn("Inny", wyj)
        self.assertIn("order.created", wyj)
        self.assertEqual(self.klient.wolania_zdarzen, [("11111111-1111-1111-1111-111111111111", 5, False)])

    def test_odrzuty_z_powodem(self):
        kod, wyj, _ = self.wolaj(cli.polecenie_sklep_lustro, **_args(integracja="cukiernia", odrzuty=True))
        self.assertEqual(kod, 0)
        self.assertIn("brak_zamowienia", wyj)
        self.assertNotIn("order.created", wyj)

    def test_json_bez_integration_key(self):
        kod, wyj, _ = self.wolaj(cli.polecenie_sklep_lustro, **_args(json=True, zdarzenia=True))
        self.assertEqual(kod, 0)
        dane = json.loads(wyj)
        self.assertNotIn("TAJNE", wyj)
        self.assertEqual(len(dane[0]["zdarzenia"]), 2)

    def test_nieznana_integracja(self):
        kod, _, bl = self.wolaj(cli.polecenie_sklep_lustro, **_args(integracja="brak"))
        self.assertEqual(kod, 1)
        self.assertIn("Brak integracji", bl)

    def test_404_z_bramki_admina_ma_podpowiedz(self):
        self.klient = AtrapaKlienta(pada=BladAPI("nie znaleziono", kod=404))
        kod, _, bl = self.wolaj(cli.polecenie_sklep_lustro, **_args())
        self.assertEqual(kod, 1)
        self.assertIn("ownera albo admina", bl)


if __name__ == "__main__":
    unittest.main()

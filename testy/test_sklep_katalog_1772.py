"""ADVERTPR-1772 — `sf-kit sklep-lustro --katalog|--liczby|--produkt|--wariant`: katalog lustra sklepu, tylko odczyt.

v1.0.0 (24.12.2026) - APro Agents / ireneusz-localhost · GO Agaty (propozycja 1, wpis a0390285)

CZEGO PILNUJĘ
═════════════
1. Trasy: produkty = `GET shop/products/grouped`, warianty = `GET shop/products`, karty `shop/products/{id}` i
   `shop/products/variants/{id}`; `limit` przycięty do 1–200; tylko GET (żadnego zapisu).
2. `--liczby`: cztery zapytania `limit=1` (razem / aktywne × produkty / warianty) + warianty bez produktu, czas synchronizacji;
   zawsze zdanie o luce (opcje konfiguratora i daty importu — brak trasy w SF).
3. Stan `null` = „stan nieznany”, nie 0; `warstwa_grupujaca: false` = wprost „sklep nie przysyła produktów”.
4. Karty (także `--json`) bez `customer_id` / `customer_label`.
5. `--integracja`: UUID wprost (bez listy integracji, która jest owner/admin); slug przez listę; odmowa listy = kod 2.
6. Złe połączenia opcji → kod 2 bez zapytania; 404 → kod 1 ze zdaniem o Organizacji i module `shop`.
7. Stare `sklep-lustro` (integracje) działa bez nowych atrybutów (zgodność wstecz).
"""
import contextlib
import io
import json
import unittest
from types import SimpleNamespace

from sf_kit import cli, katalog_sklepu as ks
from sf_kit.api import BladAPI, Klient

UID_INT = "0b6f3c1e-1111-4a6a-9c55-2b8f1d2e3a4b"
WARIANT = {"id": "w-1", "external_id": "TORT-M", "name": "Tort czekoladowy", "variant_label": "M",
           "option_axes": [{"name": "smak", "value": "czekolada", "position": 1},
                           {"name": "rozmiar", "value": "M", "position": 0}],
           "sku": "TC-M", "ean": "5900000000001", "stock": None, "price": "129.00", "currency": "PLN",
           "is_active": True, "updated_at": "2026-12-20T10:00:00Z"}
PRODUKT = {"id": "p-1", "external_id": "TORT", "name": "Tort czekoladowy", "brand": "Cukiernia Przykład", "is_active": True,
           "updated_at": "2026-12-20T10:00:00Z", "liczba_wariantow": 3, "cena_min": "99.00", "cena_max": "159.00",
           "currency": "PLN", "stan_znany": "4", "stan_nieznanych_wariantow": 2}
ZAMOWIENIE = {"id": "z-1", "external_id": "A-77", "shop_slug": "szarlotka", "status_label": "opłacone", "total": "129.00",
              "currency": "PLN", "placed_at": "2026-12-21T09:00:00Z", "customer_id": "c-9",
              "customer_label": "Jan Kowalski", "items_count": 1}


class Atrapa:
    def __init__(self):
        self.wolania: list = []
        self.pada = None
        self.integracje_pada = None

    def integracje_sklepu(self):
        self.wolania.append(("integracje",))
        if self.integracje_pada:
            raise self.integracje_pada
        return [{"id": UID_INT, "shop_slug": "szarlotka", "name": "Cukiernia Przykład"}]

    def katalog_sklepu(self, **kw):
        self.wolania.append(("katalog", kw))
        if self.pada:
            raise self.pada
        warianty, aktywne = kw.get("warianty", False), kw.get("tylko_aktywne", False)
        razem = {(False, False): 802, (False, True): 790, (True, False): 2405, (True, True): 2300}[(warianty, aktywne)]
        if warianty:
            return {"razem": razem, "pozycje": [WARIANT], "zsynchronizowano": "2026-12-24T08:00:00Z"}
        return {"razem": razem, "pozycje": [PRODUKT], "warstwa_grupujaca": True, "wariantow_bez_kontenera": 5,
                "zsynchronizowano": "2026-12-24T08:00:00Z"}

    def produkt_sklepu(self, pid):
        self.wolania.append(("produkt", pid))
        if self.pada:
            raise self.pada
        return {**PRODUKT, "first_seen_at": "2026-08-17T20:00:00Z", "warianty": [WARIANT], "zamowienia": [ZAMOWIENIE]}

    def wariant_sklepu(self, wid):
        self.wolania.append(("wariant", wid))
        return {**WARIANT, "first_seen_at": "2026-08-05T20:00:00Z", "weight_kg": "1.2", "produkt": None,
                "zamowienia": [ZAMOWIENIE]}


def _args(**pola):
    baza = dict(integracja=None, zdarzenia=False, odrzuty=False, limit=20, json=False, katalog=False, warianty=False,
                liczby=False, produkt=None, wariant=None, szukaj=None, aktywne=False, offset=0)
    baza.update(pola)
    return SimpleNamespace(**baza)


class ZAtrapa(unittest.TestCase):
    def setUp(self):
        self._stare = (cli.konfiguracja.wczytaj, cli._klient)
        cli.konfiguracja.wczytaj = lambda: {}
        self.kl = Atrapa()
        cli._klient = lambda konf, args: self.kl

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient = self._stare

    def wolaj(self, **pola):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = cli.polecenie_sklep_lustro(_args(**pola))
        return kod, out.getvalue(), err.getvalue()

    def katalogi(self):
        return [w[1] for w in self.kl.wolania if w[0] == "katalog"]


class TestKatalog(ZAtrapa):
    def test_produkty_naglowek_stan_i_stronicowanie(self):
        kod, out, _ = self.wolaj(katalog=True, limit=1)
        self.assertEqual(kod, 0)
        self.assertEqual(self.katalogi(), [dict(warianty=False, szukaj=None, integracja_id=None, tylko_aktywne=False,
                                                limit=1, offset=0)])
        for fraza in ("802 produktów", "pokazane 1–1", "2026-12-24T08:00:00", "Wariantów bez produktu: 5",
                      "99.00–159.00 PLN", "stan 4 (+2 wariantów bez stanu)", "… dalej: --offset 1"):
            self.assertIn(fraza, out)

    def test_warianty_osie_i_stan_nieznany(self):
        kod, out, _ = self.wolaj(katalog=True, warianty=True, szukaj="TORT", aktywne=True)
        self.assertEqual(kod, 0)
        self.assertEqual(self.katalogi()[0]["warianty"], True)
        self.assertEqual((self.katalogi()[0]["szukaj"], self.katalogi()[0]["tylko_aktywne"]), ("TORT", True))
        self.assertIn("rozmiar: M, smak: czekolada", out, "osie w kolejności position")
        self.assertIn("stan nieznany", out)
        self.assertNotIn("stan 0", out)

    def test_bez_warstwy_grupujacej_mowi_wprost(self):
        linie = ks.linie_strony({"razem": 0, "pozycje": [], "warstwa_grupujaca": False, "wariantow_bez_kontenera": 40},
                                warianty=False, offset=0)
        self.assertIn("sklep nie przysyła produktów", "\n".join(linie))

    def test_liczby_cztery_zapytania_i_luka(self):
        kod, out, _ = self.wolaj(liczby=True)
        self.assertEqual(kod, 0)
        self.assertEqual(sorted((k["warianty"] if "warianty" in k else False, k.get("tylko_aktywne", False), k["limit"])
                                for k in self.katalogi()),
                         [(False, False, 1), (False, True, 1), (True, False, 1), (True, True, 1)])
        for fraza in ("produkty: 802 (aktywne 790)", "warianty: 2405 (aktywne 2300; bez produktu 5)",
                      "opcji konfiguratora i dat importów SF nie udostępnia (ADVERTPR-1772)"):
            self.assertIn(fraza, out)
        kod, out, _ = self.wolaj(liczby=True, json=True)
        self.assertEqual(json.loads(out)["warianty_aktywne"], 2300)

    def test_integracja_uuid_wprost_slug_przez_liste(self):
        self.wolaj(katalog=True, integracja=UID_INT)
        self.assertNotIn(("integracje",), self.kl.wolania, "UUID bez listy integracji (owner/admin)")
        self.assertEqual(self.katalogi()[-1]["integracja_id"], UID_INT)
        self.wolaj(katalog=True, integracja="szarlotka")
        self.assertEqual(self.katalogi()[-1]["integracja_id"], UID_INT)
        self.kl.integracje_pada = BladAPI("404", kod=404)
        n = len(self.katalogi())
        kod, _, err = self.wolaj(liczby=True, integracja="szarlotka")
        self.assertEqual((kod, len(self.katalogi())), (2, n))
        self.assertIn("owner/admin", err)

    def test_zle_polaczenia_bez_zapytania(self):
        for pola in (dict(katalog=True, liczby=True), dict(produkt="p-1", wariant="w-1"), dict(katalog=True, zdarzenia=True)):
            with self.subTest(pola=pola):
                self.kl.wolania.clear()
                kod, _, _ = self.wolaj(**pola)
                self.assertEqual((kod, self.kl.wolania), (2, []))

    def test_404(self):
        self.kl.pada = BladAPI("Nie znaleziono", kod=404)
        kod, _, err = self.wolaj(produkt="p-x")
        self.assertEqual(kod, 1)
        self.assertIn("modułu `shop`", err)
        kod, _, err = self.wolaj(katalog=True)
        self.assertEqual(kod, 1)


class TestLukiBramki02518(ZAtrapa):
    """Mutanty seweryna z bramki 0.25.18 (b3c21e18): N4, N17 i lista dozwolonych pól zamówienia."""

    def test_n4_produkt_bez_stanu_to_stan_nieznany(self):
        linia = ks.linia_produktu({**PRODUKT, "stan_znany": None, "stan_nieznanych_wariantow": 0})
        self.assertIn("stan nieznany", linia)
        self.assertNotIn("stan 0", linia)
        self.assertNotIn("stan None", linia)

    def test_n17_nieznana_integracja_kod_1_bez_katalogu(self):
        kod, _, err = self.wolaj(katalog=True, integracja="nie-ma-takiej")
        self.assertEqual((kod, self.katalogi()), (1, []))
        self.assertIn("Brak integracji „nie-ma-takiej”", err)

    def test_zamowienie_tylko_pola_dozwolone(self):
        z = {**ZAMOWIENIE, "customer_email": "jan@example.pl", "adres": "ul. Prosta 1"}
        karta = ks.bez_danych_klienta({"zamowienia": [z]})
        self.assertEqual(set(karta["zamowienia"][0]), set(ks.POLA_ZAMOWIENIA) & set(z))
        self.assertNotIn("customer_email", karta["zamowienia"][0])


class TestOdczytSzarlotki(unittest.TestCase):
    """Odczyt na żywo seweryna (sklep klienta, 24.12, 43bd6998): „stan 8.000”, „Akant - L — L”."""

    def test_stan_bez_zbednych_zer(self):
        self.assertIn("stan 8\t", ks.linia_wariantu({**WARIANT, "stock": "8.000"}) + "\t")
        self.assertIn("stan 2.5", ks.linia_wariantu({**WARIANT, "stock": "2.500"}))
        self.assertIn("stan 0", ks.linia_wariantu({**WARIANT, "stock": "0.000"}))
        self.assertIn("stan 368 ", ks.linia_produktu({**PRODUKT, "stan_znany": "368.000"}) + " ")
        self.assertIn("stan nieznany", ks.linia_produktu({**PRODUKT, "stan_znany": None}))
        self.assertIn("stan 120", ks.linia_wariantu({**WARIANT, "stock": "120"}), "całkowite bez kropki bez zmian")

    def test_etykieta_bez_dubla(self):
        linia = ks.linia_wariantu({**WARIANT, "name": "Akant - L", "variant_label": "L"})
        self.assertIn("Akant - L\t", linia)
        self.assertNotIn("— L", linia)
        self.assertIn("Tort czekoladowy — M", ks.linia_wariantu(WARIANT))

    def test_etykieta_tylko_jako_osobne_slowo(self):
        """Bramka 0.25.21 (69b01a04): „Koszulka 2XL” z etykietą „XL” to nie dubel."""
        self.assertIn("Koszulka 2XL — XL", ks.linia_wariantu({**WARIANT, "name": "Koszulka 2XL", "variant_label": "XL"}))
        for nazwa in ("Akant-L", "Akant (L", "Akant / L", "L"):
            with self.subTest(nazwa=nazwa):
                self.assertNotIn("— L", ks.linia_wariantu({**WARIANT, "name": nazwa, "variant_label": "L"}))


class TestKarty(ZAtrapa):
    def test_produkt_bez_danych_klienta(self):
        kod, out, _ = self.wolaj(produkt="p-1")
        self.assertEqual(kod, 0)
        for fraza in ("Produkt:", "Warianty (1):", "TC-M", "A-77", "opłacone", "129.00 PLN"):
            self.assertIn(fraza, out)
        self.assertNotIn("Kowalski", out)
        kod, out, _ = self.wolaj(produkt="p-1", json=True)
        z = json.loads(out)["zamowienia"][0]
        self.assertNotIn("customer_label", z)
        self.assertNotIn("customer_id", z)
        self.assertEqual(z["external_id"], "A-77")

    def test_wariant_bez_kontenera(self):
        kod, out, _ = self.wolaj(wariant="w-1")
        self.assertEqual(kod, 0)
        self.assertIn("sklep nie przysłał kontenera", out)
        self.assertIn("waga kg: 1.2", out)
        self.assertNotIn("Kowalski", out)


class TestZgodnoscWstecz(ZAtrapa):
    def test_stare_wywolanie_integracji(self):
        args = SimpleNamespace(integracja=None, zdarzenia=False, odrzuty=False, limit=20, json=False)
        self.kl.integracje_sklepu = lambda: []
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            kod = cli.polecenie_sklep_lustro(args)
        self.assertEqual(kod, 0)
        self.assertIn("nie ma integracji", out.getvalue())


class TestKlient(unittest.TestCase):
    def test_trasy_tylko_get(self):
        k = Klient.__new__(Klient)
        wolane = []
        k._wywolaj = lambda metoda, sciezka, **kw: wolane.append((metoda, sciezka)) or {}
        k.katalog_sklepu(limit=999, offset=-3)
        k.katalog_sklepu(warianty=True, szukaj="tort m", integracja_id=UID_INT, tylko_aktywne=True, limit=0)
        k.produkt_sklepu("p 1")
        k.wariant_sklepu("w/1")
        self.assertEqual(wolane, [
            ("GET", "shop/products/grouped?limit=200&offset=0"),
            ("GET", f"shop/products?limit=1&offset=0&szukaj=tort+m&integration_id={UID_INT}&tylko_aktywne=true"),
            ("GET", "shop/products/p%201"),
            ("GET", "shop/products/variants/w%2F1"),
        ])


class TestPomoc(unittest.TestCase):
    def test_parser_i_agent_md(self):
        from pathlib import Path
        tekst = (Path(cli.__file__).resolve().parent.parent / "AGENT.md").read_text(encoding="utf-8")
        self.assertEqual(tekst.count("### 10j."), 1)
        for fraza in ("--liczby", "--katalog", "--produkt", "customer_label", "ADVERTPR-1772"):
            self.assertIn(fraza, tekst[tekst.index("### 10j."):])


if __name__ == "__main__":
    unittest.main()

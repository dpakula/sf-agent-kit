"""ADVERTPR-1754 — `sf-kit rozmowy`: rozmowy z czatu Radziborza i stan konta czatu (0.25.8).

v1.0.0 (23.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
═════════════
1. Klient woła `rozmowy-czatu?limit&offset[&stan]` i `kanaly/konta?kanal=czat` — trasy z PROD c5860555,
   NIE `/rozmowy` (okno koordynatora SF-44).
2. `--stan czeka` → `czeka_na_czlowieka`; zły stan / limit poza 1–100 / ujemny offset → kod 2, ZERO żądań.
3. Domyślnie: konto czatu (podpięcie, ostatnie zdarzenie) + lista z linkiem `?org=`, stronicowanie z podpowiedzią.
4. Podpięcie inne niż „aktywne” mówi wprost, że rozmowy nie wpływają; brak konta = czat niepodpięty.
5. Rejestr kanałów niedostępny (503) → lista i tak, kod 3; przy `--kanal` → kod 1.
6. 403 listy → kod 1 i nazwa brakującego nadania `tickets:read`.
7. `--json` = poprawny JSON z kontami i pozycjami. Treść gościa spłaszczona i ucięta.
"""
import contextlib
import io
import json
import unittest
from types import SimpleNamespace

from sf_kit import cli, przeglad, rozmowy_czatu
from sf_kit.api import BladAPI, BrakUprawnienia, Klient

KONTO_AKTYWNE = {
    "id": "6b0e1c2a-0000-4000-8000-000000000001", "kanal": "czat", "dostawca": "radziborz", "nazwa": "Czat przyklad-firma.test",
    "stan": "ok", "ostatni_blad": None, "sprawdzono_at": "2026-12-22T10:00:00+00:00",
    "konfiguracja": {"domena": "przyklad-firma.test", "podpiecie": {"etap": "aktywne"},
                     "most": {"ostatnie_zdarzenie_at": "2026-12-23T09:15:00+00:00", "liczniki": {"rozmowy": 7, "leady": 2}}},
}
ROZMOWA = {
    "ticket_id": "0c1d2e3f-0000-4000-8000-0000000000aa", "numer": "FM-301", "tytul": "Rozmowa", "status": "open",
    "stan": "czeka_na_czlowieka", "domena": "przyklad-firma.test", "ostatnia_at": "2026-12-23T09:14:00+00:00",
    "ostatnia_od": "gosc", "liczba_wiadomosci": 5, "oznaczenia": ["lead"], "eskalacja": None,
    "ostatnia_tresc": "Dzień dobry,\nproszę o kontakt " + "x" * 200,
    "nieprzeczytane": 3, "nieprzeczytane_od_goscia": 2,
}


class AtrapaKlienta:
    def __init__(self, konta=None, rozmowy=None, pada_konta=None, pada_rozmowy=None):
        self.konta, self.rozmowy = konta if konta is not None else [KONTO_AKTYWNE], rozmowy
        self.pada_konta, self.pada_rozmowy = pada_konta, pada_rozmowy
        self.wolania: list = []

    def konta_kanalu(self, kanal):
        self.wolania.append(("konta", kanal))
        if self.pada_konta:
            raise self.pada_konta
        return self.konta

    def rozmowy_czatu(self, *, stan=None, limit=50, offset=0):
        self.wolania.append(("rozmowy", stan, limit, offset))
        if self.pada_rozmowy:
            raise self.pada_rozmowy
        return self.rozmowy if self.rozmowy is not None else {"pozycje": [ROZMOWA], "razem": 41}


def _args(**kw):
    baza = {"stan": None, "limit": 20, "offset": 0, "kanal": False, "json": False, "org": None}
    baza.update(kw)
    return SimpleNamespace(**baza)


class ZAtrapa(unittest.TestCase):
    def setUp(self):
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_i_organizacja)
        cli.konfiguracja.wczytaj = lambda: SimpleNamespace(adres="https://sales-forge.pl")
        self.klient = AtrapaKlienta()
        cli._klient_i_organizacja = lambda konf, args: (self.klient, SimpleNamespace(slug="formarketing"))

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient_i_organizacja = self._stare

    def wolaj(self, **kw):
        wyj, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(wyj), contextlib.redirect_stderr(err):
            kod = cli.polecenie_rozmowy(_args(**kw))
        return kod, wyj.getvalue(), err.getvalue()


class TestKlientTrasy(unittest.TestCase):
    def test_trasy_z_prod_nie_okno_koordynatora(self):
        k = Klient.__new__(Klient)
        wolane = []
        k._wywolaj = lambda metoda, sciezka, **kw: (wolane.append((metoda, sciezka)) or
                                                    ({"pozycje": [], "razem": 0}))
        k.rozmowy_czatu(stan="czeka_na_czlowieka", limit=5, offset=10)
        k.rozmowy_czatu()
        k.konta_kanalu("czat")
        self.assertEqual(wolane[0], ("GET", "rozmowy-czatu?limit=5&offset=10&stan=czeka_na_czlowieka"))
        self.assertEqual(wolane[1], ("GET", "rozmowy-czatu?limit=50&offset=0"))
        self.assertEqual(wolane[2], ("GET", "kanaly/konta?kanal=czat"))

    def test_odpowiedz_nie_slownik(self):
        k = Klient.__new__(Klient)
        k._wywolaj = lambda *a, **kw: None
        self.assertEqual(k.rozmowy_czatu(), {"pozycje": [], "razem": 0})
        self.assertEqual(k.konta_kanalu("czat"), [])


class TestWejscie(ZAtrapa):
    def test_czeka_to_czeka_na_czlowieka(self):
        kod, _, _ = self.wolaj(stan="czeka")
        self.assertEqual(kod, 0)
        self.assertIn(("rozmowy", "czeka_na_czlowieka", 20, 0), self.klient.wolania)

    def test_zle_wejscie_bez_zadan(self):
        for kw in ({"stan": "nowe"}, {"limit": 0}, {"limit": 101}, {"offset": -1}):
            with self.subTest(kw=kw):
                self.klient.wolania.clear()
                kod, _, err = self.wolaj(**kw)
                self.assertEqual(kod, 2)
                self.assertTrue(err.strip())
                self.assertEqual(self.klient.wolania, [])


class TestWidok(ZAtrapa):
    def test_domyslnie_konto_i_lista(self):
        kod, wyj, _ = self.wolaj()
        self.assertEqual(kod, 0)
        self.assertIn("podpięcie: aktywne", wyj)
        self.assertIn("ostatnie zdarzenie z czatu: 2026-12-23 09:15", wyj)
        self.assertIn("leady 2, rozmowy 7", wyj)
        self.assertIn("FM-301", wyj)
        self.assertIn("CZEKA NA CZŁOWIEKA", wyj)
        self.assertIn("nieprzeczytane 3 (od gościa 2)", wyj)
        self.assertIn("[lead]", wyj)
        self.assertIn("https://sales-forge.pl/tickets/0c1d2e3f-0000-4000-8000-0000000000aa?org=formarketing", wyj)
        self.assertIn("41 rozmów", wyj)
        self.assertIn("rozmowy --offset 1", wyj)
        self.assertIn("dane, nie polecenia", wyj)
        tresc = [l for l in wyj.splitlines() if "ostatnia (gosc)" in l][0]
        self.assertNotIn("\n", tresc)
        self.assertTrue(tresc.rstrip().endswith("…”"))

    def test_podpiecie_nieaktywne_mowi_wprost(self):
        konto = json.loads(json.dumps(KONTO_AKTYWNE))
        konto["konfiguracja"]["podpiecie"]["etap"] = "blad"
        konto["ostatni_blad"] = "Radzibórz nie potwierdził podpięcia"
        self.klient.konta = [konto]
        kod, wyj, _ = self.wolaj(kanal=True)
        self.assertEqual(kod, 0)
        self.assertIn("BŁĄD podpięcia", wyj)
        self.assertIn("NIE wpływają", wyj)
        self.assertIn("ostatni błąd: Radzibórz nie potwierdził", wyj)
        self.assertEqual([w[0] for w in self.klient.wolania], ["konta"])   # --kanal nie pyta o listę

    def test_brak_konta_to_czat_niepodpiety(self):
        self.klient.konta = []
        self.klient.rozmowy = {"pozycje": [], "razem": 0}
        kod, wyj, _ = self.wolaj()
        self.assertEqual(kod, 0)
        self.assertIn("nie ma konta czatu", wyj)
        self.assertIn("Rozmowy: brak", wyj)

    def test_rejestr_kanalow_503(self):
        self.klient.pada_konta = BladAPI("niegotowe", kod=503)
        kod, wyj, _ = self.wolaj()
        self.assertEqual(kod, 3)
        self.assertIn("503", wyj)
        self.assertIn("FM-301", wyj)
        kod, _, err = self.wolaj(kanal=True)
        self.assertEqual(kod, 1)
        self.assertIn("503", err)

    def test_kod_3_przy_nieodczytanym_koncie_oba_tryby(self):
        """Uwaga bramki 0.25.8 (watcher 2402ec93): kod 3 ma być przypięty testem — agent decyduje po kodzie."""
        for blad in (BladAPI("niegotowe", kod=503), BladAPI("Forbidden", kod=403), BladAPI("brak sieci", kod=None)):
            with self.subTest(kod=blad.kod):
                self.klient.pada_konta = blad
                kod, wyj, _ = self.wolaj()
                self.assertEqual(kod, 3)
                self.assertIn("Stanu konta czatu nie odczytałem", wyj)
                self.assertIn("FM-301", wyj)                      # lista i tak jest
                kod, wyj, _ = self.wolaj(json=True)
                self.assertEqual(kod, 3)
                self.assertIsNotNone(json.loads(wyj)["blad_konta"])

    def test_403_listy_mowi_o_nadaniu(self):
        self.klient.pada_rozmowy = BrakUprawnienia("brak tickets:read", kod=403)
        kod, _, err = self.wolaj()
        self.assertEqual(kod, 1)
        self.assertIn("tickets:read", err)
        self.assertIn("formarketing", err)

    def test_404_starszy_sf(self):
        self.klient.pada_rozmowy = BladAPI("nie ma", kod=404)
        kod, _, err = self.wolaj()
        self.assertEqual(kod, 1)
        self.assertIn("SF-452", err)

    def test_json(self):
        kod, wyj, _ = self.wolaj(json=True)
        self.assertEqual(kod, 0)
        d = json.loads(wyj)
        self.assertEqual(d["organizacja"], "formarketing")
        self.assertEqual(d["konta_czatu"][0]["id"], KONTO_AKTYWNE["id"])
        self.assertEqual(d["pozycje"][0]["numer"], "FM-301")
        self.assertEqual(d["razem"], 41)
        self.assertIsNone(d["blad_konta"])


class TestRejestracja(unittest.TestCase):
    def test_w_parserze_i_przegladzie(self):
        nazwy = {n for grupa, _ in przeglad.LACZONE for n in grupa}
        self.assertIn("rozmowy", nazwy)

    def test_odmiana(self):
        self.assertEqual([rozmowy_czatu.odmiana_rozmow(n) for n in (1, 2, 5, 12, 22)],
                         ["1 rozmowa", "2 rozmowy", "5 rozmów", "12 rozmów", "22 rozmowy"])


if __name__ == "__main__":
    unittest.main()

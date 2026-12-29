"""ADVERTPR-1435 etap B — `sf-kit strony …` zapis: treść, zatwierdzenie, przywrócenie, wydanie, cofnięcie, wycofanie.

v1.0.0 (24.12.2026) - APro Agents / ireneusz-localhost · decyzje koordynatora 24.12 14:00: Q1 = b, Q2 = A+B+C

CZEGO PILNUJĘ
═════════════
1. `tresc --z`: różnica bloków po id, walidacja SF zmienionych/dodanych PRZED zapisem, `If-Match` z etagu odczytu,
   odczyt po zapisie (zgodna wersja), 409 = nic nie nadpisane; `--sucho` = zero zapisów; brak zmian = brak zapisu.
2. `wydaj` / `przywroc-wydanie` / `wycofaj` BEZ `--sprawa` → kod 2, zero żądań; `wycofaj` bez `--potwierdzam` → kod 2.
3. `wydaj`: 504 / brak odpowiedzi ≠ błąd → polling listy wydań do statusu końcowego; ślad na sprawie: co weszło,
   id publikacji, poprzednie wydanie + polecenie cofnięcia, plik „przed”.
4. Nic do wydania → nie zleca. Ślad nieudany → kod 3 (zmiana JEST).
"""
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from sf_kit import cli, strony_modul as sm
from sf_kit.api import BladAPI, BrakOdpowiedzi

SID = "56860bd2-8bab-480a-92ea-484abfd6b16a"
SERWIS = {"id": SID, "slug": "przyklad-spa", "nazwa": "Przykład SPA", "domena": "https://przyklad-spa.test"}
PODSTRONY = [{"id": "p-blog", "slug": "blog", "sciezka": "/blog/", "tytul": "Blog"}]
STARE = [{"id": "b1", "typ": "hero", "pola": {"tytul": "A"}}, {"id": "b2", "typ": "tekst", "pola": {"tresc": "x"}}]
PODGLAD = {"podsumowanie": {"wejdzie": 1, "bez_zmian": 11, "nowe": 0, "usuniete": 0},
           "strony": [{"page_id": "p-blog", "sciezka": "/blog/", "stan": "zmieniona", "wejdzie": True,
                       "blokow_przed": 2, "blokow_po": 3, "blokow_zmienionych": 1}]}
WYDANIA = [{"id": "stare-1", "status": "gotowa", "aktualne": True, "zlecona_at": "2026-12-14T11:34:00Z"}]


class Atrapa:
    def __init__(self):
        self.wolania: list = []
        self.wydania = list(WYDANIA)
        self.tresc = {"wersja_id": "w3", "etag": "\"e3\"", "bloki": list(STARE), "opublikowana": False}
        self.walidacja = {}
        self.pada_zapis = None
        self.pada_wydanie = None
        self.wpisy: list = []
        self.wpis_pada = None
        self.podglad = PODGLAD

    def strony(self):
        return [SERWIS]

    def odczyt_serwisu(self, site_id, pod=""):
        self.wolania.append(("GET", pod))
        if pod == "pages?limit=500":
            return PODSTRONY
        if pod.endswith("/tresc"):
            return self.tresc
        if pod.endswith("/wersje"):
            return [{"id": "w2", "numer": 2}, {"id": "w3", "numer": 3}]
        if pod == "publications":
            return list(self.wydania)
        if pod == "wydanie/podglad":
            return self.podglad
        raise AssertionError(pod)

    def waliduj_blok(self, site_id, blok):
        self.wolania.append(("POST", "waliduj", blok["id"]))
        return self.walidacja.get(blok["id"], {"poprawny": True})

    def zapisz_tresc_strony(self, site_id, page_id, bloki, *, notatka=None, etag=None):
        self.wolania.append(("PUT", "tresc", etag, notatka))
        if self.pada_zapis:
            raise self.pada_zapis
        self.tresc = {"wersja_id": "w4", "etag": "\"e4\"", "bloki": bloki}
        return {"id": "w4", "wersja": 4}

    def zatwierdz_strone(self, site_id, page_id):
        self.wolania.append(("POST", "zatwierdz", page_id))
        return {"id": "w4", "wersja": 4}

    def przywroc_wersje_strony(self, site_id, page_id, wersja_id, *, etag=None):
        self.wolania.append(("POST", "przywroc", wersja_id, etag))
        return {"id": "w5", "wersja": 5}

    def wydaj_serwis(self, site_id, *, kiedy=None, klucz_idempotencji=None):
        self.wolania.append(("POST", "wydaj", kiedy))
        self.klucze_idempotencji = getattr(self, "klucze_idempotencji", []) + [klucz_idempotencji]
        if self.pada_wydanie:
            self.wydania.insert(0, {"id": "nowe-2", "status": "gotowa", "zlecona_at": "2026-12-24T14:00:00Z"})
            raise self.pada_wydanie
        return {"id": "nowe-2", "status": "gotowa"}

    def przywroc_wydanie(self, site_id, pid):
        self.wolania.append(("POST", "przywroc-wydanie", pid))
        return {"id": "nowe-3", "status": "gotowa"}

    def wycofaj_serwis(self, site_id):
        self.wolania.append(("POST", "wycofaj"))
        return {"id": "stare-1", "status": "wycofana"}

    def wpis(self, ticket_id, tresc, **kw):
        if self.wpis_pada:
            raise self.wpis_pada
        self.wpisy.append((ticket_id, tresc))
        return {}


class ZAtrapa(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._cwd = os.getcwd()
        os.chdir(self._tmp.name)
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_i_organizacja, cli.asystent.znajdz_sprawe, cli.time
                       if hasattr(cli, "time") else None)
        cli.konfiguracja.wczytaj = lambda: SimpleNamespace(adres="https://sf.test")
        self.kl = Atrapa()
        cli._klient_i_organizacja = lambda konf, args: (self.kl, SimpleNamespace(slug="przyklad-spa"))
        cli.asystent.znajdz_sprawe = lambda kl, nr: {"id": "t-77", "ticket_prefix": "GARAZ", "ticket_number": 77}
        import time
        self._sleep = time.sleep
        time.sleep = lambda s: None

    def tearDown(self):
        import time
        time.sleep = self._sleep
        cli.konfiguracja.wczytaj, cli._klient_i_organizacja, cli.asystent.znajdz_sprawe = self._stare[:3]
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def plik(self, bloki) -> str:
        p = Path(self._tmp.name) / "nowe.json"
        p.write_text(json.dumps({"bloki": bloki}), encoding="utf-8")
        return str(p)

    def wolaj(self, *poz, **kw):
        a = dict(serwis="przyklad-spa", akcja=None, cel=None, statystyki=False, do=None, json=False, org=None, z=None,
                 notatka=None, wersja=None, sprawa=None, o=None, potwierdzam=False, sucho=False, czekaj_s=60)
        a.update(dict(zip(("akcja", "cel"), poz)))
        a.update(kw)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = cli.polecenie_strony(SimpleNamespace(**a))
        return kod, out.getvalue(), err.getvalue()

    def zapisy(self):
        return [w for w in self.kl.wolania if w[0] in ("PUT", "POST") and w[1] != "waliduj"]


NOWE = [{"id": "b1", "typ": "hero", "pola": {"tytul": "B"}}, {"id": "b2", "typ": "tekst", "pola": {"tresc": "x"}},
        {"id": "b3", "typ": "faq", "pola": {}}]


class TestTresc(ZAtrapa):
    def test_roznica_walidacja_ifmatch_i_kontrola(self):
        kod, out, _ = self.wolaj("tresc", "/blog/", z=self.plik(NOWE), notatka="SEO")
        self.assertEqual(kod, 0, out)
        self.assertIn("dodane 1, zmienione 1, usunięte 0, bez zmian 1", out)
        self.assertEqual([w[2] for w in self.kl.wolania if w[:2] == ("POST", "waliduj")], ["b1", "b3"])
        self.assertIn(("PUT", "tresc", "\"e3\"", "SEO"), self.kl.wolania)
        self.assertIn("Nowa wersja robocza v4", out)
        self.assertIn("Strona w sieci BEZ ZMIAN", out)
        put = self.kl.wolania.index(("PUT", "tresc", "\"e3\"", "SEO"))
        self.assertTrue(any(w[0] == "GET" and w[1].endswith("/tresc") for w in self.kl.wolania[put + 1:]),
                        "odczyt po zapisie")

    def test_sucho_i_bez_zmian(self):
        kod, out, _ = self.wolaj("tresc", "/blog/", z=self.plik(NOWE), sucho=True)
        self.assertEqual((kod, self.zapisy()), (0, []))
        self.assertIn("Na sucho", out)
        kod, out, _ = self.wolaj("tresc", "/blog/", z=self.plik(STARE))
        self.assertEqual((kod, self.zapisy()), (0, []))
        self.assertIn("Bez zmian", out)

    def test_walidacja_odrzuca(self):
        self.kl.walidacja["b3"] = {"poprawny": False, "bledy": [{"komunikat": "brak pola pytania"}]}
        kod, _, err = self.wolaj("tresc", "/blog/", z=self.plik(NOWE))
        self.assertEqual((kod, self.zapisy()), (1, []))
        self.assertIn("b3 (faq): brak pola pytania", err)

    def test_rozjazd_wersji_po_zapisie_kod_3(self):
        stary = self.kl.zapisz_tresc_strony

        def zapis_bez_skutku(*a, **kw):
            wynik = stary(*a, **kw)
            self.kl.tresc = dict(self.kl.tresc, wersja_id="w-inna")
            return wynik
        self.kl.zapisz_tresc_strony = zapis_bez_skutku
        kod, _, err = self.wolaj("tresc", "/blog/", z=self.plik(NOWE))
        self.assertEqual(kod, 3)
        self.assertIn("po zapisie SF pokazuje wersję w-inna", err)

    def test_409_nic_nie_nadpisane(self):
        self.kl.pada_zapis = BladAPI("konflikt", kod=409)
        kod, _, err = self.wolaj("tresc", "/blog/", z=self.plik(NOWE))
        self.assertEqual(kod, 1)
        self.assertIn("zmienił treść tej strony w międzyczasie (409)", err)

    def test_zly_plik(self):
        p = Path(self._tmp.name) / "zle.json"
        p.write_text(json.dumps([{"id": "a", "typ": "x"}, {"id": "a", "typ": "y"}]))
        kod, _, err = self.wolaj("tresc", "/blog/", z=str(p))
        self.assertEqual((kod, self.zapisy()), (1, []))
        self.assertIn("Powtórzone `id`", err)
        self.kl.wolania.clear()
        kod, _, err = self.wolaj("tresc", "/blog/", z=str(p) + ".nie-ma")
        self.assertEqual((kod, self.kl.wolania), (2, []))
        self.assertIn("Nie ma pliku", err)


class TestZatwierdzPrzywroc(ZAtrapa):
    def test_zatwierdz(self):
        kod, out, _ = self.wolaj("zatwierdz", "/blog/")
        self.assertEqual(kod, 0)
        self.assertIn(("POST", "zatwierdz", "p-blog"), self.kl.wolania)
        self.assertIn("wejdzie do najbliższego wydania", out)

    def test_przywroc_wersji(self):
        kod, out, _ = self.wolaj("przywroc", "/blog/", wersja=2)
        self.assertEqual(kod, 0)
        self.assertIn(("POST", "przywroc", "w2", "\"e3\""), self.kl.wolania)
        self.assertEqual(self.wolaj("przywroc", "/blog/", wersja=9)[0], 1)
        self.assertEqual(self.wolaj("przywroc", "/blog/")[0], 2)


class TestWydanie(ZAtrapa):
    def test_bez_sprawy_i_bez_potwierdzenia_zero_zadan(self):
        for poz, kw in ((("wydaj",), {}), (("przywroc-wydanie", "stare-1"), {}), (("wycofaj",), {"sprawa": "G-77"})):
            with self.subTest(poz=poz):
                self.kl.wolania.clear()
                kod, _, err = self.wolaj(*poz, **kw)
                self.assertEqual(kod, 2)
                self.assertEqual(self.kl.wolania, [])
        self.assertIn("--potwierdzam", err)

    def test_wydaj_slad_na_sprawie(self):
        kod, out, _ = self.wolaj("wydaj", sprawa="GARAZ-77")
        self.assertEqual(kod, 0, out)
        tid, tresc = self.kl.wpisy[0]
        self.assertEqual(tid, "t-77")
        for fraza in ("nowe-2", "gotowa", "ZMIENIONA `/blog/`", "Poprzednie wydanie: `stare-1`", "przywroc-wydanie stare-1",
                      "strony-przyklad-spa-przed-wydaj"):
            self.assertIn(fraza, tresc, fraza)
        przed = list(Path(self._tmp.name).glob("strony-przyklad-spa-przed-wydaj-*.json"))
        self.assertEqual(len(przed), 1)

    def test_504_to_nie_blad_polling(self):
        self.kl.pada_wydanie = BladAPI("Gateway Timeout", kod=504)
        kod, out, _ = self.wolaj("wydaj", sprawa="GARAZ-77")
        self.assertEqual(kod, 0, out)
        self.assertIn("504 z bramy — budowa trwa dalej", out)
        self.assertIn("nowe-2", self.kl.wpisy[0][1])

    def test_polling_nie_bierze_starego_wydania(self):
        """Bramka 0.25.13 (mutant S6, seweryn-sklep): na PROD budowa idzie w transakcji żądania, więc przez chwilę lista
        wydań pokazuje tylko STARE `gotowa`. Kit nie może go uznać za wynik — czeka, aż pojawi się nowe."""
        wywolania = {"n": 0}
        stary_odczyt = self.kl.odczyt_serwisu

        def odczyt(site_id, pod=""):
            if pod == "publications":
                wywolania["n"] += 1
                if wywolania["n"] >= 3:          # 1 = przed zleceniem, 2 = pierwsze odpytanie (jeszcze bez nowego)
                    return [{"id": "nowe-9", "status": "gotowa", "zlecona_at": "2026-12-24T14:30:00Z"}] + list(WYDANIA)
                return list(WYDANIA)
            return stary_odczyt(site_id, pod)

        def wydaj(site_id, *, kiedy=None, klucz_idempotencji=None):
            self.kl.wolania.append(("POST", "wydaj", kiedy))
            raise BladAPI("Gateway Timeout", kod=504)
        self.kl.odczyt_serwisu, self.kl.wydaj_serwis = odczyt, wydaj
        kod, out, _ = self.wolaj("wydaj", sprawa="GARAZ-77")
        self.assertEqual(kod, 0, out)
        self.assertIn("publikacja nowe-9", out)
        self.assertNotIn("publikacja stare-1", out)
        self.assertGreaterEqual(wywolania["n"], 3)

    def test_brak_odpowiedzi_polling(self):
        self.kl.pada_wydanie = BrakOdpowiedzi("timeout")
        kod, out, _ = self.wolaj("wydaj", sprawa="GARAZ-77")
        self.assertEqual(kod, 0, out)
        self.assertIn("nie odpowiedział w czasie", out)

    def test_nic_do_wydania(self):
        self.kl.podglad = {"podsumowanie": {"wejdzie": 0}, "strony": []}
        kod, out, _ = self.wolaj("wydaj", sprawa="GARAZ-77")
        self.assertEqual((kod, self.zapisy(), self.kl.wpisy), (0, [], []))
        self.assertIn("nie zlecam", out)

    def test_sucho_bez_zlecenia_i_bez_wpisu(self):
        kod, out, _ = self.wolaj("wydaj", sprawa="GARAZ-77", sucho=True)
        self.assertEqual((kod, self.zapisy(), self.kl.wpisy), (0, [], []))

    def test_przywroc_wydanie_i_wycofaj(self):
        kod, _, _ = self.wolaj("przywroc-wydanie", "stare-1", sprawa="GARAZ-77")
        self.assertEqual(kod, 0)
        self.assertIn(("POST", "przywroc-wydanie", "stare-1"), self.kl.wolania)
        kod, _, _ = self.wolaj("wycofaj", sprawa="GARAZ-77", potwierdzam=True)
        self.assertEqual(kod, 0)
        self.assertIn("WYCOFANIE", self.kl.wpisy[-1][1])
        self.assertIn("wydaj --sprawa", self.kl.wpisy[-1][1])

    def test_slad_nieudany_kod_3(self):
        self.kl.wpis_pada = BladAPI("403", kod=403)
        kod, _, err = self.wolaj("wydaj", sprawa="GARAZ-77")
        self.assertEqual(kod, 3)
        self.assertIn("zmiana JEST", err)


class TestSF716(ZAtrapa):
    """0.25.14 (SF-716, uwaga bramki 0.25.13): 409 `publikacja_w_toku` osobno + `Idempotency-Key` przy wydaj."""

    def test_publikacja_w_toku_bez_zlecenia_i_bez_wpisu(self):
        from sf_kit.api import PublikacjaWToku
        self.kl.pada_wydanie = None
        stary = self.kl.wydaj_serwis

        def w_toku(site_id, **kw):
            stary(site_id, **kw)
            raise PublikacjaWToku("trwa", kod=409, publication_id="trwa-7")
        self.kl.wydaj_serwis = w_toku
        kod, _, err = self.wolaj("wydaj", sprawa="GARAZ-77")
        self.assertEqual(kod, 1)
        self.assertIn("właśnie się publikuje (wydanie trwa-7)", err)
        self.assertIn("strony przyklad-spa publikacje", err)
        self.assertEqual(self.kl.wpisy, [])

    def test_klucz_idempotencji_raz_na_wywolanie(self):
        kod, out, _ = self.wolaj("wydaj", sprawa="GARAZ-77")
        self.assertEqual(kod, 0, out)
        klucz = self.kl.klucze_idempotencji[-1]
        self.assertTrue(klucz and klucz.startswith("sf-kit-"))
        self.assertIn(f"Klucz idempotencji: {klucz}", out)
        self.wolaj("wydaj", sprawa="GARAZ-77")
        self.assertNotEqual(self.kl.klucze_idempotencji[-1], klucz, "nowe wywołanie = nowy klucz")
        self.wolaj("wydaj", sprawa="GARAZ-77", o="2026-12-27T06:00:00+01:00")
        self.assertIsNone(self.kl.klucze_idempotencji[-1], "plan nie wysyła klucza (trasa go nie obsługuje)")


class TestKlientZapisu(unittest.TestCase):
    def test_409_publikacja_w_toku_a_zwykly_konflikt(self):
        import json as _j
        from sf_kit.api import Klient as K, Konflikt, PublikacjaWToku
        w = K._na_wyjatek(409, "POST", f"/api/v1/sites/{SID}/publish",
                          _j.dumps({"detail": {"kod": "publikacja_w_toku", "publication_id": "p-9", "komunikat": "x"}}))
        self.assertIsInstance(w, PublikacjaWToku)
        self.assertEqual(w.publication_id, "p-9")
        self.assertIn("publikuje", str(w))
        inny = K._na_wyjatek(409, "PUT", f"/api/v1/sites/{SID}/pages/p/tresc", _j.dumps({"detail": "wersja"}))
        self.assertIsInstance(inny, Konflikt)
        self.assertNotIsInstance(inny, PublikacjaWToku)

    def test_idempotency_key_tylko_przy_publish(self):
        from sf_kit.api import Klient as K
        k = K.__new__(K)
        wolane = []
        k._wywolaj = lambda metoda, sciezka, **kw: wolane.append((sciezka, kw.get("dodatkowe"))) or {}
        k.wydaj_serwis(SID, klucz_idempotencji="sf-kit-abc")
        k.wydaj_serwis(SID)
        self.assertEqual(wolane[0], (f"sites/{SID}/publish", {"Idempotency-Key": "sf-kit-abc"}))
        self.assertIsNone(wolane[1][1])

    def test_if_match_i_trasy(self):
        from sf_kit.api import Klient
        k = Klient.__new__(Klient)
        wolane = []
        k._wywolaj = lambda metoda, sciezka, **kw: wolane.append((metoda, sciezka, kw)) or {}
        k.zapisz_tresc_strony(SID, "p-blog", STARE, notatka="n" * 400, etag="\"e3\"")
        k.zapisz_tresc_strony(SID, "p-blog", STARE)
        k.wydaj_serwis(SID)
        k.wydaj_serwis(SID, kiedy="2026-12-27T06:00:00+01:00")
        k.przywroc_wydanie(SID, "stare-1")
        k.wycofaj_serwis(SID)
        self.assertEqual(wolane[0][:2], ("PUT", f"sites/{SID}/pages/p-blog/tresc"))
        self.assertEqual(wolane[0][2]["dodatkowe"], {"If-Match": "\"e3\""})
        self.assertEqual(len(wolane[0][2]["cialo"]["notatka"]), 300)
        self.assertIsNone(wolane[1][2]["dodatkowe"])
        self.assertEqual(wolane[2][:2], ("POST", f"sites/{SID}/publish"))
        self.assertEqual(wolane[3][:2], ("POST", f"sites/{SID}/publikacje/zaplanuj"))
        self.assertEqual(wolane[4][:2], ("POST", f"sites/{SID}/publications/stare-1/przywroc"))
        self.assertEqual(wolane[5][:2], ("POST", f"sites/{SID}/publications/wycofaj"))


class TestPomocnicy(unittest.TestCase):
    def test_roznica_kolejnosc(self):
        r = sm.roznica(STARE, list(reversed(STARE)))
        self.assertTrue(r["kolejnosc"])
        self.assertFalse(sm.bez_zmian(r))
        self.assertTrue(sm.bez_zmian(sm.roznica(STARE, STARE)))


if __name__ == "__main__":
    unittest.main()

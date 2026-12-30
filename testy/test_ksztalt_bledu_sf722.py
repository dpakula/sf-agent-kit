"""Kit wobec jednego kształtu błędu SF (SF-722): `kod` i `komunikat` dokładane do KAŻDEJ odpowiedzi błędu JSON.

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. Nieznana trasa (`detail` "Not Found") rozpoznana w starym kształcie i w kształcie SF-722; brak obiektu (ten sam `kod`
   `nie_znaleziono`, inne `detail`) NIE jest brakiem trasy. Dotyczy `bloki_konsoli` (None) i `_na_wyjatek` (BrakTrasy).
2. Pozostałe odczyty błędów w Kicie dają po SF-722 to samo co przed: `detail` napisem, uprawnienie z 403, lista błędów
   raportu z 422, `detail.kod` = publikacja_w_toku przy 409, powód odnowienia klucza, komunikat 503.
Ciała odpowiadają `backend/app/core/ksztalt_bledu.uzupelnij` z gałęzi SF-722: `detail` bez zmian, dwa pola obok.
"""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import api, cli, rotacja  # noqa: E402


def sf722(detail, kod, komunikat=None, **reszta) -> str:
    """Ciało błędu po SF-722 (jak `uzupelnij`): `detail` bez zmian + `kod` + `komunikat`."""
    return json.dumps({"detail": detail, **reszta, "kod": kod,
                       "komunikat": komunikat or (detail if isinstance(detail, str) else "Nieprawidłowe dane.")})


TRASA_STARA = '{"detail":"Not Found"}'
TRASA_SF722 = sf722("Not Found", "nie_znaleziono")
OBIEKT_SF722 = sf722("Nie ma takiej sprawy", "nie_znaleziono")


class TestTrasaNieznana(unittest.TestCase):
    def test_trasa_w_obu_ksztaltach(self):
        self.assertTrue(api._trasa_nieznana(TRASA_STARA))
        self.assertTrue(api._trasa_nieznana(TRASA_SF722))

    def test_brak_obiektu_i_smieci_to_nie_trasa(self):
        for tresc in (OBIEKT_SF722, '{"detail":"Nie ma takiej sprawy"}', sf722("Not Found", "brak_uprawnien"),
                      '[{"detail":"Not Found"}]', "Not Found", "", None):
            with self.subTest(tresc=tresc):
                self.assertFalse(api._trasa_nieznana(tresc))

    def test_bloki_konsoli(self):
        k = api.Klient(baza="https://sf.example", klucz="sk_test", organizacja="org")
        with mock.patch.object(k, "_wywolaj", side_effect=api.BladAPI("404", kod=404, szczegoly=TRASA_SF722)):
            self.assertIsNone(k.bloki_konsoli("t1"))
        with mock.patch.object(k, "_wywolaj", side_effect=api.BladAPI("404", kod=404, szczegoly=OBIEKT_SF722)):
            with self.assertRaises(api.BladAPI):
                k.bloki_konsoli("t1")

    def test_na_wyjatek_brak_trasy(self):
        self.assertIsInstance(api.Klient._na_wyjatek(404, "GET", "flota/statki", TRASA_SF722), api.BrakTrasy)
        b = api.Klient._na_wyjatek(404, "GET", "tickets/x", OBIEKT_SF722)
        self.assertNotIsInstance(b, api.BrakTrasy)
        self.assertEqual(b.kod, 404)


class TestDlugiPowod(unittest.TestCase):
    """SF-722 podwaja treść (`detail` + `komunikat`): powód, który mieścił się w limicie, dalej ma być czytelny."""

    def test_powod_czytelny_tak_jak_przed_sf722(self):
        for kod in (403, 404, 409, 503):
            for n in (100, 230, 300, 450):
                powod = ("Powód odmowy ze słowami, łącznie z ąęć. " * 20)[:n].strip()
                with self.subTest(kod=kod, n=n):
                    self.assertEqual(api._detail(api._przytnij_blad(sf722(powod, "konflikt"), kod)), powod[:400])

    def test_obiekt_w_detail_i_limit(self):
        detail = {"kod": "publikacja_w_toku", "komunikat": "x" * 300, "publication_id": "p1"}
        t = api._przytnij_blad(sf722(detail, "publikacja_w_toku", "x" * 300), 409)
        self.assertIsInstance(api.Klient._na_wyjatek(409, "POST", "sites/s/publish", t), api.PublikacjaWToku)
        for tresc in ("<html>" + "y" * 900, sf722("z" * 900, "blad"), json.dumps(["a" * 900])):
            self.assertLessEqual(len(api._przytnij_blad(tresc, 500)), api.LIMIT_TRESCI_BLEDU)
        self.assertEqual(api._przytnij_blad(TRASA_SF722, 404), TRASA_SF722)      # krótkie ciało bez zmian


class TestPozostaleOdczyty(unittest.TestCase):
    def test_detail_napisem(self):
        self.assertEqual(api._detail(sf722("Kolejka pełna", "niedostepne")), "Kolejka pełna")
        blad = api.BladAPI("503", kod=503, szczegoly=sf722("Instalacja w toku", "niedostepne"))
        self.assertEqual(cli._detal_serwera(blad), "Instalacja w toku")

    def test_403_brakujace_uprawnienie(self):
        b = api.Klient._na_wyjatek(403, "POST", "tickets",
                                   sf722("API key lacks permission: tickets:write", "brak_uprawnien"), "moja-org")
        self.assertIsInstance(b, api.BrakUprawnienia)
        self.assertIn("`tickets:write`", str(b))

    def test_422_bledy_raportu(self):
        tresc = sf722("Raport ma błędy", "zle_dane", bledy=[{"blok": 2, "komunikat": "brak tytułu"}])
        self.assertEqual(api.bledy_raportu(api.BladAPI("422", kod=422, szczegoly=tresc)),
                         [{"blok": 2, "komunikat": "brak tytułu"}])

    def test_409_publikacja_w_toku(self):
        detail = {"kod": "publikacja_w_toku", "publication_id": "p1"}
        b = api.Klient._na_wyjatek(409, "POST", "sites/s/publish",
                                   sf722(detail, "publikacja_w_toku", "Publikacja w toku."))
        self.assertIsInstance(b, api.PublikacjaWToku)

    def test_rotacja_powod_z_detail(self):
        blad = api.BladAPI("409", kod=409, szczegoly=sf722("Klucz był już odnowiony", "konflikt"))
        self.assertEqual(rotacja._powod_z_odpowiedzi(blad), "Klucz był już odnowiony")


if __name__ == "__main__":
    unittest.main()

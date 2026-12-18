"""SF-694: paczka plików ponad limit SF dzielona przez Kit, a 403 z powodem serwera pokazuje ten powód.

v1.0.0 (18.12.2026) - APro Agents / borys-sf

Zgłoszenie: seweryn, 22 zrzuty do ADVERTPR-1715 → 403 „nie wolno ci tej operacji”, choć po jednym pliku działało.
SF przyjmuje ≤ 20 plików i ≤ 60 MB w jednym `POST /entries/with-attachments` i odrzuca większą paczkę kodem 403.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import multipart  # noqa: E402
from sf_kit.api import Klient  # noqa: E402


def pliki(katalog: Path, n: int, rozmiar: int = 10) -> list[Path]:
    wynik = []
    for i in range(n):
        p = katalog / f"{i:02d}-zrzut.png"
        p.write_bytes(b"\x89PNG" + b"0" * rozmiar)
        wynik.append(p)
    return wynik


class Podzial(unittest.TestCase):
    def test_22_pliki_to_20_i_2_w_kolejnosci(self):
        with tempfile.TemporaryDirectory() as k:
            p = pliki(Path(k), 22)
            paczki = multipart.podziel_na_paczki(p)
            self.assertEqual([len(x) for x in paczki], [20, 2])
            self.assertEqual([q for x in paczki for q in x], p)

    def test_limit_wagi(self):
        with tempfile.TemporaryDirectory() as k:
            p = pliki(Path(k), 5, rozmiar=96)                     # 100 B każdy
            self.assertEqual([len(x) for x in multipart.podziel_na_paczki(p, limit_bajtow=250)], [2, 2, 1])

    def test_w_limicie_jedna_paczka(self):
        with tempfile.TemporaryDirectory() as k:
            self.assertEqual(len(multipart.podziel_na_paczki(pliki(Path(k), 20))), 1)


class WysylkaWpisu(unittest.TestCase):
    def test_22_pliki_dwa_wpisy_z_dopiskiem(self):
        kl = Klient(baza="https://sf.test", klucz="sk_test")
        with tempfile.TemporaryDirectory() as k, \
                mock.patch.object(kl, "_wywolaj_surowo", side_effect=[{"id": "w1"}, {"id": "w2"}]) as w:
            wynik = kl.wpis_z_plikami("t1", "Zrzuty", pliki(Path(k), 22))
        self.assertEqual(w.call_count, 2)
        ciala = [c.kwargs["dane"] for c in w.call_args_list]
        self.assertIn(b"Zrzuty (1/2)", ciala[0])
        self.assertIn(b"Zrzuty (2/2)", ciala[1])
        self.assertEqual(ciala[0].count(b'name="files"'), 20)
        self.assertEqual((wynik["id"], wynik["paczki"]), ("w1", ["w1", "w2"]))

    def test_blad_drugiej_paczki_mowi_ktora_i_co_juz_jest(self):
        from sf_kit.api import BrakUprawnienia
        kl = Klient(baza="https://sf.test", klucz="sk_test")
        with tempfile.TemporaryDirectory() as k, \
                mock.patch.object(kl, "_wywolaj_surowo",
                                  side_effect=[{"id": "w1"}, BrakUprawnienia("x (403)", kod=403)]):
            with self.assertRaises(BrakUprawnienia) as b:
                kl.wpis_z_plikami("t1", "Zrzuty", pliki(Path(k), 22))
        self.assertIn("paczka 2/2 (2 plików) nie przeszła; wcześniejsze są już na sprawie: w1", str(b.exception))
        self.assertEqual(b.exception.kod, 403)

    def test_jedna_paczka_bez_dopisku_i_bez_listy(self):
        kl = Klient(baza="https://sf.test", klucz="sk_test")
        with tempfile.TemporaryDirectory() as k, \
                mock.patch.object(kl, "_wywolaj_surowo", return_value={"id": "w1"}) as w:
            wynik = kl.wpis_z_plikami("t1", "Zrzuty", pliki(Path(k), 3))
        self.assertNotIn(b"(1/1)", w.call_args.kwargs["dane"])
        self.assertEqual(wynik, {"id": "w1"})


class Komunikat403(unittest.TestCase):
    def test_powod_serwera_widoczny(self):
        tresc = json.dumps({"detail": "Za dużo plików w jednym żądaniu: 22 (limit 20)"})
        blad = Klient._na_wyjatek(403, "POST", "tickets/x/entries/with-attachments", tresc)
        self.assertIn("Serwer: Za dużo plików w jednym żądaniu: 22 (limit 20)", str(blad))

    def test_bez_powodu_jak_dotad(self):
        blad = Klient._na_wyjatek(403, "POST", "tickets/x/entries", "")
        self.assertIn("nie wolno ci tej operacji", str(blad))
        self.assertNotIn("Serwer:", str(blad))


if __name__ == "__main__":
    unittest.main()

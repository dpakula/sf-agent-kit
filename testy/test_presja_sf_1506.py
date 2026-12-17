"""ADVERTPR-1506 etap 2: `sf-kit status` bierze PRESJĘ z SF (`GET /api/v1/presja`), stare liczenie zostaje zapasem.

v1.0.0 (17.12.2026) - APro Agents / borys-sf

CZEGO PILNUJĄ
· mapowanie osoby z SF na kształt ekranu: procent, kolor, po terminie z otwartych, dni = punkty / pojemność, składowe
  (w tym „bez obsady”), tendencja z wskazniki.py zachowana;
· agent spoza Damiana/Agaty dostaje pasek z SF zamiast „brak danych (SF-289)”;
· SF bez trasy (404 → None), osoba ukryta (pusta lista), błąd klienta = ekran bez zmian;
· Damian nie jest pytany (P7: do zgody `zespol` SF i tak go ukrywa);
· `Klient.presja`: 404 → None, inny błąd leci dalej; parametry w zapytaniu.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import postac  # noqa: E402
from sf_kit.api import BladAPI, Klient  # noqa: E402
from testy.test_postac_1075 import dane, ekran  # noqa: E402

OSOBA = {"klucz": "user:1", "slug": "borys-sf", "procent": 113, "procent_dokladny": 112.5, "poziom": "czerwony",
         "otwarte": 4, "po_terminie": 3, "punkty": 9.0, "pojemnosc": 8.0, "pojemnosc_zrodlo": "manifest",
         "obciazenie": 0,
         "skladowe": [{"rodzaj": "zadania", "priorytet": "wysoki", "kubelek": "po_2x_tolerancji", "n": 1, "punkty": 4.0,
                       "pp": 50.0},
                      {"rodzaj": "bez_obsady", "n": 2, "po_terminie": 1, "punkty": 5.0, "pp": 62.5}]}


def klient(odp=None, blad=None):
    k = mock.Mock()
    if blad:
        k.presja.side_effect = blad
    else:
        k.presja.return_value = odp
    return k


class Mapowanie(unittest.TestCase):
    def test_pola_i_skladowe(self):
        pr = postac.presja_z_sf(OSOBA, {"tendencja": {"strzalka": "↗"}, "wglad": {"podpowiedzi": ["P"]}})
        self.assertEqual((pr["procent"], pr["kolor"], pr["pozycji"], pr["przeterminowanych"], pr["dni"]),
                         (113, "czerwony", 4, 3, 1.1))
        self.assertTrue(pr["z_sf"])
        self.assertEqual(pr["tendencja"], {"strzalka": "↗"})
        self.assertEqual(pr["wglad"]["podpowiedzi"], ["P"])
        opisy = [s["opis"] for s in pr["wglad"]["skladowe"]]
        self.assertEqual(opisy, ["1 poz. po 2× tolerancji (zadania, wysoki)", "2 spraw bez obsady (1 ponad 24 h)"])


class Ekran(unittest.TestCase):
    def test_agent_dostaje_pasek_z_sf(self):
        d = dane(manifest=4)
        przed = ekran(d, kto="borys-sf", rozbicie=False)
        self.assertIn("brak danych (presja agentów", przed)
        k = klient({"manifest": 9, "osoby": [OSOBA]})
        po = ekran(d, kto="borys-sf", rozbicie=False, klient=k)
        k.presja.assert_called_once_with(osoba="borys-sf", wymiar="osoba")
        self.assertIn("113 %", po)
        self.assertIn("3 z 4 poz. po terminie", po)
        self.assertIn("· SF", po)

    def test_rozbicie_pokazuje_bez_obsady(self):
        t = ekran(dane(manifest=4), kto="borys-sf", klient=klient({"osoby": [OSOBA]}))
        self.assertIn("2 spraw bez obsady (1 ponad 24 h)", t)

    def test_agata_slug_agata(self):
        k = klient({"osoby": [OSOBA]})
        t = ekran(dane(manifest=4), kto="agata", rozbicie=False, klient=k)
        k.presja.assert_called_once_with(osoba="agata", wymiar="osoba")
        self.assertIn("113 %", t)

    def test_zapas_gdy_sf_nie_zna_ukrywa_albo_pada(self):
        d = dane(manifest=4)
        wzor = ekran(d, kto="agata", rozbicie=False)
        for k in (klient(None), klient({"osoby": [], "ukrytych": 1}), klient(blad=BladAPI("x", kod=500)),
                  klient(blad=OSError("sieć"))):
            self.assertEqual(ekran(d, kto="agata", rozbicie=False, klient=k), wzor)

    def test_damian_nie_pytany_p7(self):
        k = klient({"osoby": [OSOBA]})
        ekran(dane(manifest=4), rozbicie=False, klient=k)
        k.presja.assert_not_called()


class KlientPresja(unittest.TestCase):
    def test_404_to_none_inne_bledy_dalej(self):
        kl = Klient(baza="https://sf.test", klucz="sk_test")
        with mock.patch.object(kl, "_wywolaj", side_effect=BladAPI("nie ma", kod=404)):
            self.assertIsNone(kl.presja(osoba="ja"))
        with mock.patch.object(kl, "_wywolaj", side_effect=BladAPI("403", kod=403)):
            with self.assertRaises(BladAPI):
                kl.presja(osoba="ja")

    def test_parametry(self):
        kl = Klient(baza="https://sf.test", klucz="sk_test")
        with mock.patch.object(kl, "_wywolaj", return_value={"osoby": []}) as w:
            kl.presja(osoba="borys-sf", pozycje=True)
        self.assertEqual(w.call_args.args, ("GET", "presja?wymiar=osoba&osoba=borys-sf&pozycje=1"))


if __name__ == "__main__":
    unittest.main()

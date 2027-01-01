"""SF-7 (ADVERTPR-1775): wbudowane reguły v16.1+k1 w bramce wyjścia (decyzja koordynatora 27.12) i wiersz `wyjscie` w śladzie.

v1.0.0 (02.01.2027) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
═════════════
1. Testy henryka dla v16.1 (`test_wykrywacz.py` z work/sf7-wykrywacz) na module Kita — normalizacja terminów i strona.
2. Pochodzenie: nagłówek pliku (źródło, sha256 oryginału, zmiany k1 i pub), `WERSJA_REGUL` = „henryk-v16.1+k1”.
3. k1: czas przeszły („dopisałam”) nie jest sygnałem 1. osoby — relacja, nie zapowiedź.
4. pub: w `KALENDARZ_SZEFA` tylko słowa ogólne (bez nazw własnych i imion — repozytorium publiczne).
5. v16.1 z definicji: zapowiedź bez terminu nie jest obietnicą (w v14 była) — dlatego ostrzeżeń „bez terminu” będzie mało.
6. Domyślnie bramka działa na v16.1, a w śladzie każde wyjście zostawia wiersz `wyjscie` bez treści.
"""
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import bramka  # noqa: E402
from sf_kit import wykrywacz_v14 as V14  # noqa: E402
from sf_kit import wykrywacz_v161 as W  # noqa: E402

WIGILIA_WIECZOR = "2026-12-24T21:39:00Z"   # czw 24.12, 22:39 lokalnie
PO_POLNOCY = "2026-12-23T23:14:00Z"        # czw 24.12, 00:14 lokalnie
RANO = "2026-12-22T08:00:00Z"              # wt 22.12, 09:00 lokalnie


def daty(tekst, data):
    return [t.data for t in W.terminy(tekst, datetime.fromisoformat(data.replace("Z", "+00:00"))) if not t.przeszly]


def obietnice(modul, tekst, data=RANO, **kw):
    return [z for z in modul.wykryj(tekst, data, **kw)["zdania"] if z["etykieta"] == "obietnica"]


class TestyHenryka(unittest.TestCase):
    """Kopia testów henryka (test_wykrywacz.py, 25.12) — te same przypadki i oczekiwania; nazwę miejsca z dwóch zdań
    zastąpiłem ogólnym „serwis” (repozytorium publiczne), wynik reguł bez zmian."""

    def test_jutro_rano(self):
        self.assertEqual(daty("Wynik wpiszę jutro rano.", RANO), ["2026-12-23"])

    def test_do_piatku(self):
        self.assertEqual(daty("Poprawimy to do piątku.", RANO), ["2026-12-25"])

    def test_do_12(self):
        self.assertEqual(daty("Odpowiedź do 12:00.", RANO), ["2026-12-22T12:00"])

    def test_po_swietach_pierwszy_dzien_roboczy(self):
        self.assertEqual(daty("Wrócimy do tematu po świętach.", WIGILIA_WIECZOR), ["2026-12-28"])

    def test_samo_rano_wieczorem_to_jutro_a_po_polnocy_dzis(self):
        self.assertEqual(daty("Zadania zakładam rano.", WIGILIA_WIECZOR), ["2026-12-25"])
        self.assertEqual(daty("Decyzję dopiszę rano.", PO_POLNOCY), ["2026-12-24"])

    def test_data_z_godzina_i_dzien_tygodnia_jako_jeden_termin(self):
        self.assertEqual(daty("Termin: czw 25.12 do 12:00.", WIGILIA_WIECZOR), ["2026-12-25T12:00"])

    def test_data_bez_roku_przez_nowy_rok(self):
        self.assertEqual(daty("Prośba o wstrzymanie do 5.01.", WIGILIA_WIECZOR), ["2027-01-05"])

    def test_odniesienia_przeszle_nie_sa_terminami(self):
        self.assertEqual(daty("Odpowiadam na Twój mail z 23:51 (wysłane o 00:13).", "2026-12-23T11:18:00Z"), [])
        self.assertEqual(daty("Pakiet v2.2 i wersja 2.1; presja 17.3 %.", RANO), [])
        self.assertEqual(daty("Agata, 24.12.2026 22:4x", WIGILIA_WIECZOR), [])
        self.assertEqual(daty("przepraszam za 4 godziny ciszy", RANO), [])

    def test_obietnica_nasza_z_terminem_z_tej_samej_linii(self):
        ob = obietnice(W, "1. seweryn uruchamia adres serwisu. Termin: czw 25.12 do 12:00; wpis z potwierdzeniem tutaj.",
                       WIGILIA_WIECZOR)
        self.assertTrue(ob)
        self.assertEqual((ob[0]["strona"], ob[0]["termin_obietnicy"]), ("nasza", "2026-12-25T12:00"))

    def test_polecenie_i_pytanie_to_nie_obietnica(self):
        self.assertEqual(obietnice(W, "Sprawdź mostek do 12:00. Postawisz trasę tokenu?"), [])

    def test_strona_ich_dla_autora_spoza_floty(self):
        ob = obietnice(W, "Zapis w serwisie sprawdzę jutro rano.", autor_zewnetrzny=True)
        self.assertTrue(ob)
        self.assertEqual(ob[0]["strona"], "ich")


class TestPochodzenie(unittest.TestCase):
    def test_naglowek_i_wersja(self):
        glowa = "".join(Path(W.__file__).read_text(encoding="utf-8").splitlines(keepends=True)[:12])
        self.assertTrue(glowa.startswith("# sf_kit/wykrywacz_v161.py"))
        self.assertIn("34f00182", glowa)
        self.assertIn("k1", glowa)
        self.assertIn("pub", glowa)
        self.assertEqual(W.WERSJA_REGUL, "henryk-v16.1+k1")

    def test_kalendarz_tylko_slowa_ogolne(self):
        slowa = set(W.KALENDARZ_SZEFA.pattern.split("(", 1)[1].rsplit(")", 1)[0].split("|"))
        self.assertEqual(slowa, {r"spotkani\w*", r"telefon\w* do", "online z", "Meet", r"lekarz\w*", r"księgow\w*"})


class TestRegulyV161(unittest.TestCase):
    def test_k1_czas_przeszly_to_relacja(self):
        self.assertEqual(W._czasowniki_1os("Wycenę dopisałam wczoraj."), [])
        self.assertTrue(W._czasowniki_1os("Wycenę dopiszę jutro."))

    def test_bez_terminu_nie_jest_obietnica_w_v161_a_w_v14_byla(self):
        zdanie = "Przygotuję dla Pana nową wycenę."
        self.assertEqual(obietnice(W, zdanie), [])
        self.assertTrue(obietnice(V14, zdanie))

    def test_z_terminem_obietnica(self):
        ob = obietnice(W, "Przygotuję dla Pana nową wycenę jutro do 14:00.")
        self.assertEqual(ob[0]["termin_obietnicy"], "2026-12-23T14:00")


class TestBramkaNaV161(unittest.TestCase):
    def setUp(self):
        bramka.ustaw_reguly(None)

    def test_domyslne_reguly_w_sladzie_i_wiersz_wyjscia(self):
        self.assertEqual(bramka.WERSJA_REGUL, "henryk-v16.1+k1")
        with tempfile.TemporaryDirectory() as d:
            slad = Path(d) / "s.jsonl"
            b = bramka.Bramka(plik_sladu=slad, wypisz=lambda s: None, tryb="cien")
            sf = mock.Mock()
            sf.tozsamosc_odpowiedz = None
            sf.kim_jestem.return_value = {}
            sf.organizacja = ""
            b.po_wyjsciu(sf, rodzaj="odpowiedź", ticket_id="S1", tresc="Dziękuję, przyjąłem.", zrodlo_id="w-9")
            wiersze = [json.loads(x) for x in slad.read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(wiersze), 1)
            w = wiersze[0]
            self.assertEqual((w["etap"], w["zrodlo_id"], w["obietnic"], w["reguly"]), ("wyjscie", "w-9", 0, "henryk-v16.1+k1"))
            self.assertEqual(set(w) - {"ts", "reguly", "etap", "rodzaj", "sprawa", "zrodlo_id", "obietnic"}, set(),
                             "wiersz wyjścia bez treści")

    def test_bez_obietnicy_tez_zostawia_wyjscie(self):
        with tempfile.TemporaryDirectory() as d:
            slad = Path(d) / "s.jsonl"
            bramka.OPCJE["bez_obietnicy"] = True
            try:
                bramka.Bramka(plik_sladu=slad, wypisz=lambda s: None).po_wyjsciu(
                    mock.Mock(), rodzaj="wpis", ticket_id="S1", tresc="cokolwiek", zrodlo_id="w-1")
            finally:
                bramka.OPCJE["bez_obietnicy"] = False
            w = json.loads(slad.read_text(encoding="utf-8"))
            self.assertEqual((w["etap"], w["oznaczone_falszywe"], w["obietnic"]), ("wyjscie", True, None))


if __name__ == "__main__":
    unittest.main()

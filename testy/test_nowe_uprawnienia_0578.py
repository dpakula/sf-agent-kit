"""Pole „nowe uprawnienia agentów w SF” w dzienniku wydań decyduje o liście `wydania_konta_uprawnien` (po 0.25.77).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. Gdy rekord ma pole „nowe uprawnienia agentów w SF”, ono decyduje (pierwsze słowo „nie” = zwalnia), także wbrew
   starszemu polu „uprawnienia agentów w SF: tak”; „nie sprawdzono”, „brak danych”, puste = jak „tak”.
2. Rekord bez nowego pola zachowuje się jak dotąd (decyduje starsze pole) — rekordy sprzed zmiany bez zaskoczeń.
3. `sprawdz_go`: przy „nowe … : nie” wystarcza konto z `wydania_konta_go`; przy „tak” kod 3 z nazwą pola w komunikacie.
4. `linie_rekordu` pokazuje nowe pole, gdy jest.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import wydania  # noqa: E402

SHA = "abcdef1234567890abcdef1234567890abcdef12"
REKORD = {"wersja": "9.9.9", "commit": SHA, "bramka": "ZIELONA (x)", "uprawnienia agentów w SF": "tak (polecenia superadmina)"}
ZADANIE = {"id": "z1", "status": "completed", "kind": "decide", "title": f"GO: wydanie Kita 9.9.9 @ {SHA[:7]}",
           "decyzja": {"odpowiedz": "Wybór: A — GO", "odpowiedzial": "koordynator@example.com", "numer": 7,
                       "odpowiedziano_at": "2026-12-30T00:00:00Z"}}


class TestPole(unittest.TestCase):
    def test_nowe_pole_ma_pierwszenstwo(self):
        for wartosc, wymaga in (("nie — tylko polecenia z kluczem superadmina", False), ("nie", False),
                                ("Nie (decyzja z 30.12)", False), ("tak — nowy zakres kluczy", True),
                                ("nie sprawdzono", True), ("nie-wiadomo", True), ("brak danych", True), ("", True)):
            self.assertEqual(wydania.wymaga_uprawnien({**REKORD, "nowe uprawnienia agentów w SF": wartosc}), wymaga, wartosc)

    def test_bez_nowego_pola_jak_dotad(self):
        self.assertTrue(wydania.wymaga_uprawnien(REKORD))
        self.assertFalse(wydania.wymaga_uprawnien({**REKORD, "uprawnienia agentów w SF": "nie"}))
        self.assertEqual(wydania.pole_uprawnien(REKORD), "uprawnienia agentów w SF")

    def test_nazwa_pola_wielka_litera_albo_pogrubiona_tez_decyduje(self):
        for nazwa in ("Nowe uprawnienia agentów w SF", "**nowe uprawnienia agentów w SF**"):
            r = wydania.czytaj(f"## 9.9.9\n- commit: {SHA}\n- uprawnienia agentów w SF: nie\n- {nazwa}: tak — nowy zakres\n")[0]
            self.assertTrue(wydania.wymaga_uprawnien(r), nazwa)

    def test_z_tekstu_dziennika(self):
        tekst = ("## 9.9.9\n- status: x\n- commit: " + SHA + "\n- uprawnienia agentów w SF: tak (opis)\n"
                 "- nowe uprawnienia agentów w SF: nie — tylko klucz superadmina\n- bramka: ZIELONA\n")
        r = wydania.czytaj(tekst)[0]
        self.assertFalse(wydania.wymaga_uprawnien(r))
        self.assertIn("- nowe uprawnienia agentów w SF: nie — tylko klucz superadmina", wydania.linie_rekordu(r))


class TestSprawdzGo(unittest.TestCase):
    def _go(self, rekord):
        return wydania.sprawdz_go(SHA, [ZADANIE], [rekord], konta_go="koordynator@example.com",
                                  konta_uprawnien="wlasciciel@example.com", autor="autor@example.com")

    def test_nie_wystarcza_koordynator(self):
        kod, opis, _ = self._go({**REKORD, "nowe uprawnienia agentów w SF": "nie — tylko klucz superadmina"})
        self.assertEqual(kod, wydania.GO_JEST, opis)

    def test_tak_wymaga_listy_uprawnien_z_nazwa_pola(self):
        kod, opis, _ = self._go({**REKORD, "nowe uprawnienia agentów w SF": "tak — nowy zakres kluczy"})
        self.assertEqual(kod, wydania.GO_UPRAWNIENIA)
        self.assertIn("„nowe uprawnienia agentów w SF”", opis)

    def test_stary_rekord_tak_jak_dotad(self):
        kod, opis, _ = self._go(REKORD)
        self.assertEqual(kod, wydania.GO_UPRAWNIENIA)
        self.assertIn("„uprawnienia agentów w SF”", opis)


if __name__ == "__main__":
    unittest.main()

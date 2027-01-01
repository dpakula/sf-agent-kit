"""0.25.64 (k1, ADVERTPR-1775): czas przeszły nie daje sygnału „1. os.” w kopii reguł v14 (przegląd okna 12b24596)."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import bramka  # noqa: E402
from types import SimpleNamespace  # noqa: E402

TERAZ = datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc)


def wykryj(s):
    return [(o.termin, o.pewnosc) for o in bramka.analizuj(s, teraz=TERAZ, sprawa="S")]


class TestCzasPrzeszly(unittest.TestCase):
    """Od 0.25.90 wbudowane są v16.1 (test_bramka_v161) — k1 w kopii v14 sprawdzamy na v14 wybranym jawnie."""
    def setUp(self):
        bramka.ustaw_reguly(SimpleNamespace(bramka_reguly="v14"))

    def tearDown(self):
        bramka.ustaw_reguly(None)

    def test_przeszly_nie_jest_obietnica(self):
        for s in ("Dopisałam pozycję do dziennika.", "Podałam zły parametr, stąd błąd.", "Wysłaliśmy wycenę.",
                  "Zrobiłem przegląd kolejki."):
            self.assertEqual(wykryj(s), [], s)

    def test_zapowiedzi_zostaja(self):
        self.assertEqual(wykryj("Dopiszę pozycję do dziennika jutro do 12:00."), [("2026-12-29T12:00+01:00", 0.75)])
        self.assertEqual(wykryj("Wyślę poprawioną ofertę."), [(None, 0.6)])
        self.assertEqual(wykryj("Zrobiłem to wczoraj i wyślę jutro do 10:00."), [("2026-12-29T10:00+01:00", 0.75)])

    def test_wersja_regul_w_sladzie(self):
        self.assertEqual(bramka.WERSJA_REGUL, "henryk-v14+k1")
        self.assertEqual(bramka.wczytaj_reguly("henryk-v14")[1], "henryk-v14+k1")


if __name__ == "__main__":
    unittest.main()

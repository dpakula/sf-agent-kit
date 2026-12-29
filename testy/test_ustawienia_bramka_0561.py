"""0.25.61: `sf-kit ustawienia bramka_tryb|bramka_reguly` — wdrożenie trybu cienia u floty bez edycji config.json."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import bramka, ustawienia as ust  # noqa: E402


class TestUstawieniaBramki(unittest.TestCase):
    def test_klucze_i_aliasy(self):
        self.assertIn("bramka_tryb", ust.LOKALNE)
        self.assertIn("bramka_reguly", ust.LOKALNE)
        self.assertEqual(ust.ALIASY["bramka.tryb"], "bramka_tryb")
        self.assertEqual(ust.ALIASY["bramka.reguly"], "bramka_reguly")

    def test_tryb_tylko_znane_wartosci(self):
        k = SimpleNamespace(bramka_tryb="")
        for w in ("cien", "OSTRZEGAJ", "wylaczona"):
            ust.zmien_lokalne(k, "bramka_tryb", w)
            self.assertEqual(k.bramka_tryb, w.lower())
            self.assertEqual(bramka.tryb(SimpleNamespace(profil="worker", bramka_tryb=k.bramka_tryb)), w.lower())
        with self.assertRaises(ValueError):
            ust.zmien_lokalne(k, "bramka_tryb", "blokuj")
        ust.zmien_lokalne(k, "bramka_tryb", "")
        self.assertIsNone(k.bramka_tryb)

    def test_reguly_tylko_istniejacy_plik_sciezka_bezwzgledna(self):
        k = SimpleNamespace(bramka_reguly="")
        with self.assertRaises(ValueError):
            ust.zmien_lokalne(k, "bramka_reguly", "/nie/ma/takiego.py")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "reguly.py"
            p.write_text("x = 1\n", encoding="utf-8")
            ust.zmien_lokalne(k, "bramka_reguly", str(p))
            self.assertEqual(k.bramka_reguly, str(p.resolve()))


if __name__ == "__main__":
    unittest.main()

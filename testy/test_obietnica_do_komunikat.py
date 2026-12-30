"""`--obietnica-do` przy wpisie wewnętrznym albo przy wyłączonej bramce: zdanie, dlaczego zadania-bramki nie ma.

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost · rezerwa zatwierdzona 30.12 (uwaga z przeglądu 27.12)

CZEGO PILNUJĘ
1. Wpis `internal` z `--obietnica-do` → „zadania-bramki nie założyłem, bo wpis jest internal …” (wpis wychodzi).
2. Wpis do klienta przy wyłączonej bramce (`Klient.bramka is None`) → „… bramka obietnic jest wyłączona …”.
3. Bez `--obietnica-do` → cisza; wpis do klienta przy włączonej bramce → bez tego zdania (zadanie zakłada bramka).
"""
import io
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import bramka, sekrety  # noqa: E402
from sf_kit.api import Klient  # noqa: E402

TID = "77b54e21-205f-47d8-9ceb-85b63ae22fc4"


class Test(unittest.TestCase):
    def setUp(self):
        sekrety.OPCJE["mimo_sekretu"] = False
        self.k = Klient(baza="https://sf.example", klucz="K")
        self.k.bramka = None

    def tearDown(self):
        bramka.OPCJE["obietnica_do"] = None

    def _wpis(self, widocznosc, obietnica_do="2026-12-31T16:00+01:00", z_bramka=None):
        bramka.OPCJE["obietnica_do"] = obietnica_do
        self.k.bramka = z_bramka
        err = io.StringIO()
        with mock.patch.object(self.k, "_wywolaj", return_value={"id": "w1"}) as w, redirect_stderr(err):
            self.k.wpis(TID, "Wyślę ofertę.", widocznosc=widocznosc)
        w.assert_called()
        return err.getvalue()

    def test_wewnetrzny(self):
        out = self._wpis("internal")
        self.assertIn("--obietnica-do: zadania-bramki nie założyłem, bo wpis jest internal", out)

    def test_bramka_wylaczona(self):
        out = self._wpis("external")
        self.assertIn("bramka obietnic jest wyłączona", out)

    def test_bez_flagi_cisza(self):
        self.assertNotIn("--obietnica-do", self._wpis("internal", obietnica_do=None))

    def test_wlaczona_bramka_bez_zdania(self):
        atrapa = mock.Mock()
        atrapa.przed_wyjsciem.return_value = []
        self.k.bramka_w_tle = False
        self.assertNotIn("zadania-bramki nie założyłem", self._wpis("external", z_bramka=atrapa))


if __name__ == "__main__":
    unittest.main()

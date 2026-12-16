"""C5 warstwa 2: lokalny ślad zmian statusu zadań (`sf_kit/slad_zadan.py`) dla kolektora kosztów floty.

v0.1 (16.12.2026) - APro Agents / ireneusz-localhost · ADVERTPR-1220

CZEGO TU PILNUJEMY
1. Udana zmiana statusu (`Klient.ustaw_status`) dopisuje linię: ts UTC, zadanie, status, sprawa/tytuł z odpowiedzi SF.
2. Nieudana (wyjątek API) — żadnej linii.
3. Ślad nigdy nie psuje zmiany statusu: błąd zapisu (katalog nie do zapisu) = wynik SF bez zmian, bez wyjątku.
4. Plik ma prawa 600; przycinanie zostawia ostatnie LIMIT_LINII.
5. Bez treści opisu zadania (tylko pola z listy).

Uruchomienie: `python3 -m unittest discover -s testy`
"""
import json
import os
import stat
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import slad_zadan  # noqa: E402
from sf_kit.api import BladAPI, Klient  # noqa: E402


class TestSlad(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.plik = self.tmp / "agent" / slad_zadan.NAZWA
        self.p = mock.patch.object(slad_zadan, "sciezka", return_value=self.plik)
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def _linie(self):
        return [json.loads(x) for x in self.plik.read_text().splitlines()] if self.plik.exists() else []

    def test_udana_zmiana_zostawia_slad(self):
        k = Klient(baza="https://x", klucz="sk_test", organizacja="o")
        odp = {"id": "z1", "status": "in_progress", "ticket_id": "t-uuid", "title": "Zrób X",
               "description": "TAJNA TREŚĆ OPISU"}
        with mock.patch.object(Klient, "_wywolaj", return_value=odp):
            self.assertEqual(k.ustaw_status("z1", "in_progress"), odp)
        (w,) = self._linie()
        self.assertEqual((w["zadanie"], w["status"], w["sprawa_id"], w["tytul"]), ("z1", "in_progress", "t-uuid", "Zrób X"))
        self.assertTrue(w["ts"].endswith("Z"))
        self.assertNotIn("TAJNA", self.plik.read_text())
        self.assertEqual(stat.S_IMODE(os.stat(self.plik).st_mode), 0o600)

    def test_nieudana_bez_sladu(self):
        k = Klient(baza="https://x", klucz="sk_test", organizacja="o")
        with mock.patch.object(Klient, "_wywolaj", side_effect=BladAPI("403", kod=403)):
            with self.assertRaises(BladAPI):
                k.ustaw_status("z1", "completed")
        self.assertEqual(self._linie(), [])

    def test_blad_zapisu_nie_psuje_statusu(self):
        k = Klient(baza="https://x", klucz="sk_test", organizacja="o")
        self.plik.parent.parent.mkdir(parents=True, exist_ok=True)
        self.plik.parent.write_text("to plik, nie katalog")          # mkdir / open muszą paść
        with mock.patch.object(Klient, "_wywolaj", return_value={"id": "z1"}):
            self.assertEqual(k.ustaw_status("z1", "completed"), {"id": "z1"})

    def test_zapisz_bez_sciezki_i_pustych(self):
        self.assertFalse(slad_zadan.zapisz("", "completed", plik=self.plik))
        self.assertFalse(slad_zadan.zapisz("z", "", plik=self.plik))
        with mock.patch.object(slad_zadan, "sciezka", return_value=None):
            self.assertFalse(slad_zadan.zapisz("z", "completed"))

    def test_przycinanie(self):
        with mock.patch.object(slad_zadan, "LIMIT_LINII", 5):
            for i in range(12):
                slad_zadan.zapisz(f"z{i}", "completed", plik=self.plik,
                                  teraz=datetime(2026, 12, 16, 8, i, tzinfo=timezone.utc))
        ids = [w["zadanie"] for w in self._linie()]
        self.assertLessEqual(len(ids), 6)
        self.assertEqual(ids[-1], "z11")
        self.assertEqual(stat.S_IMODE(os.stat(self.plik).st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()

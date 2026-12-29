"""`zlec --priorytet urgent` nie daje 422 (ADVERTPR-1595) — regresja na styku 0.25.1 (borys, AU-1 pkt 8) i 1436 (szacunek).

v1.0 (14.12.2026) - APro Agents / ireneusz

09.12: 13 zleceń padło na 422 („priority must be one of low, medium, high”). Poprawkę ma 0.25.1 (`_priorytet_i_tryb_zadania`:
urgent → high + tryb instant z uwagą). Ten test pilnuje jej przez CAŁE `zlec`, razem z wymaganym od 1436 szacunkiem.
"""
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, koordynator  # noqa: E402


class TestUrgent(unittest.TestCase):
    def test_urgent_idzie_jako_high_instant_z_uwaga(self):
        k = mock.Mock()
        k.zaloz_zadanie.return_value = {"id": "z1", "external_id": "FIRMA-T-1", "status": "queued"}
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "_koordynator", return_value=(k, SimpleNamespace(slug="firma"))), \
                mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(adres="https://sf.test")), \
                mock.patch.object(koordynator, "flota", return_value=[]), \
                mock.patch.object(koordynator, "znajdz_agenta",
                                  return_value=SimpleNamespace(slug="klaudiusz-firma", user_id="u")), \
                mock.patch.object(koordynator, "sprawdz_sprawe_dla_wykonawcy"), \
                mock.patch.object(cli.asystent, "znajdz_sprawe", return_value={"id": "s1", "ticket_number": 290}), \
                redirect_stdout(out), redirect_stderr(err):
            args = cli.zbuduj_parser().parse_args(
                ["zlec", "--sprawa", "FIRMA-290", "--agent-slug", "klaudiusz-firma", "--priorytet", "urgent",
                 "--tytul", "T", "--tresc", "x", "--szacunek-h", "1"])
            kod = args.funkcja(args)
        self.assertEqual(kod, 0, err.getvalue())
        kw = k.zaloz_zadanie.call_args.kwargs
        self.assertEqual((kw["priorytet"], kw["tryb_wykonania"], kw["szacunek_h"]), ("high", "instant", 1.0))
        self.assertIn("nie ma priorytetu urgent", err.getvalue())


if __name__ == "__main__":
    unittest.main()

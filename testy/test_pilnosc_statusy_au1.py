"""Pilność zadań z `tryb` (SF-121) i jeden słownik statusów zgodny z SF (ADVERTPR-1523, AU-1 pkt 8–9, 0.25.1).

v1.0.0 (02.12.2026) - APro Agents / borys-sf

Czego te testy pilnują (stan do 0.25.0, sprawdzony w audycie AU-1 na SF 61c17cc8):
  · zadanie w SF ma `priority` low/medium/high, pilność w `tryb` (instant | urgent | normal | low) i fladze
    `urgent`; Kit układał kolejkę i puszczał hamulec tempa wg `priority == "urgent"` — instant-urgent nie szło
    pierwsze, a hamulec zatrzymywał pilne,
  · `zlec --priorytet urgent` dostawał 422 — teraz high + `tryb_wykonania=instant` z uwagą; nowe `--tryb`,
  · statusy zadań w SF: queued, in_progress, on_hold, completed, failed; Kit szukał `zadanie EXT-ID`
    w `review/blocked/done` i nie widział wstrzymanych ani zakończonych; `cancelled`/`pending` nie istnieją.

Uruchomienie: `python3 -m unittest discover -s testy </dev/null`
"""
import argparse
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import api, cli, kolejka, koordynacja  # noqa: E402


def _z(i, prio="medium", **pola):
    return {"id": f"id-{i}", "external_id": f"z{i}", "priority": prio, "created_at": "2026-11-01T00:00:00Z", **pola}


class TestKolejnoscZTrybu(unittest.TestCase):

    def test_tryb_przed_priorytetem(self):
        lista = [_z(1, "high"), _z(2, "low", tryb="instant"), _z(3, "medium", tryb="urgent"),
                 _z(4, "high", tryb="low"), _z(5, "low")]
        self.assertEqual([z["external_id"] for z in kolejka.uloz(lista)], ["z2", "z3", "z1", "z5", "z4"])

    def test_nazwy_damiana_i_flaga(self):
        self.assertEqual(kolejka.tryb_zadania({"tryb_wykonania": "instant-urgent"}), "instant")
        self.assertEqual(kolejka.tryb_zadania({"tryb_wykonania": "instant"}), "urgent")
        self.assertEqual(kolejka.tryb_zadania({"tryb_wykonania": "niski"}), "low")
        self.assertEqual(kolejka.tryb_zadania({"urgent": True}), "urgent")      # SF przed migracją kolumny
        self.assertEqual(kolejka.tryb_zadania({"priority": "high"}), "normal")
        self.assertEqual(kolejka.tryb_zadania({"tryb": "dziwny"}), "normal")

    def test_tryb_wygrywa_z_flaga(self):
        self.assertEqual(kolejka.tryb_zadania({"tryb": "low", "urgent": True}), "low")

    def test_hamulec_puszcza_tylko_pilne(self):
        stoj = kolejka.Tempo(False, "3 w toku", "plik")
        self.assertTrue(kolejka.wolno_brac({"tryb": "instant"}, stoj))
        self.assertTrue(kolejka.wolno_brac({"tryb_wykonania": "instant"}, stoj))
        self.assertTrue(kolejka.wolno_brac({"urgent": True, "priority": "high"}, stoj))
        self.assertFalse(kolejka.wolno_brac({"priority": "high", "tryb": "normal"}, stoj))


class TestZlecTryb(unittest.TestCase):

    def test_urgent_to_high_i_instant_z_uwaga(self):
        prio, tryb, uwaga = cli._priorytet_i_tryb_zadania("urgent", None)
        self.assertEqual((prio, tryb), ("high", "instant"))
        self.assertIn("--tryb", uwaga)

    def test_urgent_nie_nadpisuje_jawnego_trybu(self):
        self.assertEqual(cli._priorytet_i_tryb_zadania("urgent", "instant-urgent")[:2], ("high", "instant-urgent"))

    def test_zwykly_priorytet_bez_zmian(self):
        self.assertEqual(cli._priorytet_i_tryb_zadania("low", "niski"), ("low", "niski", None))

    def test_parser_przyjmuje_tryb(self):
        a = cli.zbuduj_parser().parse_args(["zlec", "--tytul", "t", "--agent-slug", "a", "--sprawa", "S-1",
                                            "--tryb", "instant-urgent"])
        self.assertEqual(a.tryb, "instant-urgent")

    def test_cialo_zadania_ma_tryb_wykonania_a_nie_urgent(self):
        k = api.Klient.__new__(api.Klient)
        with mock.patch.object(api.Klient, "_wywolaj", return_value={}) as w:
            k.zaloz_zadanie(tytul="t", agent_id="7", ticket_id="s", priorytet="high", tryb_wykonania="instant")
        cialo = w.call_args.kwargs["cialo"]
        self.assertEqual((cialo["priority"], cialo["tryb_wykonania"]), ("high", "instant"))

    def test_bez_trybu_pole_nie_idzie(self):
        k = api.Klient.__new__(api.Klient)
        with mock.patch.object(api.Klient, "_wywolaj", return_value={}) as w:
            k.zaloz_zadanie(tytul="t", agent_id="7", ticket_id="s")
        self.assertNotIn("tryb_wykonania", w.call_args.kwargs["cialo"])   # SF dziedziczy tryb sprawy


class TestStatusyZadan(unittest.TestCase):
    SF = ("queued", "in_progress", "on_hold", "completed", "failed")   # SF tasks/models.py TASK_STATUSES

    def test_jeden_slownik_rowny_sf(self):
        self.assertEqual(cli.STATUSY_ZADAN_SF, self.SF)
        self.assertFalse(hasattr(cli, "_STATUSY_ZADAN"))
        self.assertTrue(set(koordynacja.OTWARTE_ZADANIA) <= set(self.SF))

    def _zadanie_po_ext(self, status_znalezionego):
        pytane = []

        def moje(*, slug, status):
            pytane.append(status)
            return [{"id": "u1", "external_id": "EXT-1", "status": status, "title": "T"}] \
                if status == status_znalezionego else []
        def szukaj(*, statusy, agent_slug=None, limit=200, offset=0, q=None):
            # 0.25.x (ADVERTPR-1602): `zadanie EXT-ID` pyta serwer raz (`q`), wszystkie statusy SF.
            pytane.extend(statusy)
            pozycje = [{"id": "u1", "external_id": "EXT-1", "status": status_znalezionego, "title": "T"}] \
                if status_znalezionego in statusy and offset == 0 else []
            return {"items": pozycje, "total": len(pozycje)}
        klient = SimpleNamespace(moje_zadania=moje, szukaj_zadan=szukaj)
        args = argparse.Namespace(zadanie="ext-1", status=None, notka=None)
        out = io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="borys")), \
                mock.patch.object(cli, "_klient", return_value=klient), redirect_stdout(out), \
                redirect_stderr(io.StringIO()):
            kod = cli.polecenie_zadanie(args)
        return kod, out.getvalue(), pytane

    def test_zadanie_ext_id_znajduje_wstrzymane_i_zakonczone(self):
        for status in ("on_hold", "completed", "failed"):
            with self.subTest(status=status):
                kod, out, pytane = self._zadanie_po_ext(status)
                self.assertEqual(kod, 0)
                self.assertIn(f"status: {status}", out)
                self.assertTrue(set(pytane) <= set(self.SF))

    def test_zadania_status_cancelled_to_blad_nie_zero(self):
        a = cli.zbuduj_parser().parse_args(["zadania", "S-1", "--status", "cancelled"])
        err = io.StringIO()
        with redirect_stderr(err), redirect_stdout(io.StringIO()):
            self.assertEqual(cli.polecenie_zadania(a), 2)

    def test_hurt_cancelled_zamyka_jako_failed(self):
        k = mock.Mock()
        with mock.patch.object(cli.koordynator, "znajdz_zadanie") as zn, redirect_stdout(io.StringIO()), \
                redirect_stderr(io.StringIO()):
            zn.return_value = mock.Mock(zadanie={"id": "z1", "external_id": "e1", "status": "queued"})
            a = argparse.Namespace(status="cancelled", notka="martwe", zadanie=["e1"])
            self.assertEqual(cli._odbierz_hurt(k, a), 0)
        k.ustaw_status.assert_called_once_with("z1", "failed")


if __name__ == "__main__":
    unittest.main()

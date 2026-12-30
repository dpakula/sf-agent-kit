"""Kit: zegar czasu pracy — `zadanie <id> --start | --stop`, zatrzymanie przy completed (ADVERTPR-1777 #5).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. `zegar`: otwarte wpisy z karty, `ma_wpisy` (pozycja z listy ich nie ma), linia stanu, czasy.
2. `--start` / `--stop` same: jedno żądanie zegara, 409/404 = kod 1 ze zdaniem, bez zmiany statusu.
3. `--status completed` z biegnącym zegarem: NAJPIERW stop, potem świeża karta (actual_hours > 0) — zamknięcie bez
   `--godziny` i bez drugiego wpisu czasu; pozycja z listy (bez time_entries) = dociągnięcie karty.
4. completed bez zegara: bez stopu (karta z time_entries = bez dodatkowego odczytu); zegar innej osoby (404) zostaje.
5. Błąd stopu (inny niż 404) = status NIE zmieniony (czas nie może przepaść). `--godziny` = bez dotykania zegara.
6. `--status in_progress --start` = status, potem zegar; flagi sprzeczne = kod 2 bez łączenia; karta pokazuje zegar.
Tylko atrapy — bez sieci i bez pęku kluczy.
"""
from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, zegar  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402

TID = "59c603c5-97ce-4094-bba7-aa1e124069af"
TERAZ = datetime.now(timezone.utc)
OTWARTY = {"id": "te1", "started_at": (TERAZ - timedelta(minutes=95)).isoformat(), "ended_at": None,
           "created_by": "ag@x.pl", "source": "timer"}
ZAMKNIETY = {"id": "te0", "started_at": "2026-12-30T08:00:00+00:00", "ended_at": "2026-12-30T09:00:00+00:00",
             "duration_sec": 3600}


class SF:
    """Atrapa: karta zadania (TaskDetailOut z time_entries) + zegar jak w SF (stop przelicza actual_hours)."""

    def __init__(self, *, wpisy=(), karta=True, actual=0.0, blad_stopu=None, blad_startu=None):
        self.z = {"id": TID, "external_id": "E1", "status": "in_progress", "version": 3, "title": "Zadanie",
                  "assigned_agent_slug": "ag", "actual_hours": actual}
        if karta:
            self.z["time_entries"] = [dict(w) for w in wpisy]
        self.blad_stopu, self.blad_startu = blad_stopu, blad_startu
        self.kroki: list[str] = []
        self.dodaj_czas = mock.Mock(side_effect=lambda *a, **k: self.kroki.append("dodaj_czas"))
        self.komentarz_zadania = mock.Mock()

    def zadanie(self, uuid):
        self.kroki.append("odczyt")
        return dict(self.z, time_entries=list(self.z.get("time_entries") or []))

    def zegar_start(self, uuid):
        self.kroki.append("start")
        if self.blad_startu:
            raise self.blad_startu
        return {"id": "te9", "started_at": TERAZ.isoformat(), "ended_at": None}

    def zegar_stop(self, uuid):
        self.kroki.append("stop")
        if self.blad_stopu:
            raise self.blad_stopu
        self.z["actual_hours"] = (self.z.get("actual_hours") or 0) + 1.5
        self.z["time_entries"] = [dict(w, ended_at=TERAZ.isoformat(), duration_sec=5700) if not w.get("ended_at") else w
                                  for w in self.z.get("time_entries") or []]
        return {"id": "te1", "duration_sec": 5700}

    def ustaw_status(self, uuid, status, wersja=None):
        self.kroki.append(f"status:{status}")
        return {}

    # pozycja z listy (bez time_entries) — szukanie po external_id
    def szukaj_zadan(self, *, statusy, agent_slug=None, limit=200, offset=0, q=None):
        z = {k: v for k, v in self.z.items() if k != "time_entries"}
        return {"items": [z] if q and q.lower() in z["external_id"].lower() else [], "total": 1}


def _uruchom(argv, k):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli, "_klient", return_value=k), \
            mock.patch.object(cli, "_tozsamosc", return_value=SimpleNamespace(z_nadaniami=[])), \
            mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="ag")), \
            redirect_stdout(out), redirect_stderr(err):
        args = cli.zbuduj_parser().parse_args(argv)
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


class TestModul(unittest.TestCase):
    def test_otwarte_i_stan(self):
        z = {"time_entries": [ZAMKNIETY, OTWARTY]}
        self.assertEqual(zegar.otwarte(z), [OTWARTY])
        self.assertTrue(zegar.ma_wpisy(z))
        self.assertFalse(zegar.ma_wpisy({"id": "x"}))
        self.assertEqual(zegar.otwarte({"id": "x"}), [])
        linia = zegar.linia_stanu(z, teraz=TERAZ)
        self.assertIn("zegar: biegnie od", linia)
        self.assertIn("(1 h 35 min)", linia)
        self.assertIn("ag@x.pl", linia)
        self.assertIsNone(zegar.linia_stanu({"time_entries": [ZAMKNIETY]}))

    def test_czasy(self):
        self.assertEqual(zegar.minuty_wpisu({"duration_sec": 5700}), "1 h 35 min")
        self.assertEqual(zegar.minuty_wpisu({"duration_sec": 600}), "10 min")
        self.assertEqual(zegar.minuty_wpisu({}), "?")
        self.assertEqual(zegar.trwa({"started_at": "zła"}), "?")


class TestPolecenie(unittest.TestCase):
    def test_start_i_stop_same(self):
        k = SF()
        kod, out, _ = _uruchom(["zadanie", TID, "--start"], k)
        self.assertEqual((kod, k.kroki), (0, ["odczyt", "start"]))
        self.assertIn("zegar E1: biegnie", out)
        k = SF(wpisy=[OTWARTY])
        kod, out, _ = _uruchom(["zadanie", TID, "--stop"], k)
        self.assertEqual(kod, 0)
        self.assertEqual(k.kroki, ["odczyt", "stop"])
        self.assertIn("zatrzymany · 1 h 35 min", out)

    def test_godziny_przy_biegnacym_zegarze_uwaga(self):
        kod, _, err = _uruchom(["zadanie", TID, "--status", "completed", "--godziny", "1"], SF(wpisy=[OTWARTY]))
        self.assertEqual(kod, 0)
        self.assertIn("zegar: biegnie", err)
        self.assertIn("drugi raz", err)
        _, _, err = _uruchom(["zadanie", TID, "--status", "completed", "--godziny", "1"], SF(wpisy=[ZAMKNIETY]))
        self.assertNotIn("biegnie", err)

    def test_notka_i_godziny_bez_statusu_odmowa(self):
        for opcje in (["--start", "--notka", "x"], ["--stop", "--godziny", "2"], ["--zrobione", "1", "--notka", "x"]):
            with self.subTest(opcje=opcje):
                k = SF(wpisy=[OTWARTY])
                kod, _, err = _uruchom(["zadanie", TID, *opcje], k)
                self.assertEqual((kod, [x for x in k.kroki if x != "odczyt"]), (2, []))
                self.assertIn("tylko z --status", err)

    def test_json_niesie_wynik_zegara(self):
        _, out, _ = _uruchom(["zadanie", TID, "--start", "--json"], SF())
        self.assertIn('"akcja": "start"', out)

    def test_409_i_404(self):
        k = SF(blad_startu=BladAPI("Timer already running", kod=409))
        kod, _, err = _uruchom(["zadanie", TID, "--start"], k)
        self.assertEqual(kod, 1)
        self.assertIn("już biegnie", err)
        k = SF(blad_stopu=BladAPI("No running timer", kod=404))
        kod, _, err = _uruchom(["zadanie", TID, "--stop"], k)
        self.assertEqual(kod, 1)
        self.assertIn("Nie masz biegnącego zegara", err)
        self.assertNotIn("status:", " ".join(k.kroki))

    def test_completed_z_biegnacym_zegarem(self):
        k = SF(wpisy=[OTWARTY])
        kod, out, err = _uruchom(["zadanie", TID, "--status", "completed"], k)
        self.assertEqual(kod, 0, err)
        self.assertEqual(k.kroki, ["odczyt", "stop", "odczyt", "status:completed"], "stop PRZED statusem")
        k.dodaj_czas.assert_not_called()
        self.assertIn("zegar zatrzymany", out)
        self.assertIn("czas już w SF: 1.5 h", out)

    def test_completed_pozycja_z_listy_dociaga_karte(self):
        k = SF(wpisy=[OTWARTY])
        kod, _, err = _uruchom(["zadanie", "E1", "--status", "completed"], k)
        self.assertEqual(kod, 0, err)
        self.assertEqual(k.kroki[:3], ["odczyt", "stop", "odczyt"])

    def test_completed_bez_zegara_bez_stopu(self):
        k = SF(wpisy=[ZAMKNIETY], actual=1.0)
        kod, _, err = _uruchom(["zadanie", TID, "--status", "completed"], k)
        self.assertEqual(kod, 0, err)
        self.assertEqual(k.kroki, ["odczyt", "status:completed"], "karta z time_entries = bez dodatkowego odczytu")

    def test_zegar_innej_osoby_zostaje(self):
        k = SF(wpisy=[OTWARTY], actual=1.0, blad_stopu=BladAPI("No running timer", kod=404))
        kod, _, err = _uruchom(["zadanie", TID, "--status", "completed"], k)
        self.assertEqual(kod, 0, err)
        self.assertIn("biegnie u innej osoby", err)
        self.assertIn("status:completed", k.kroki)

    def test_blad_stopu_status_bez_zmian(self):
        k = SF(wpisy=[OTWARTY], blad_stopu=BladAPI("serwer", kod=500))
        kod, _, err = _uruchom(["zadanie", TID, "--status", "completed"], k)
        self.assertEqual(kod, 1)
        self.assertNotIn("status:completed", k.kroki)
        self.assertIn("statusu nie zmieniam", err)

    def test_godziny_bez_zegara(self):
        k = SF(wpisy=[OTWARTY])
        kod, _, err = _uruchom(["zadanie", TID, "--status", "completed", "--godziny", "2"], k)
        self.assertEqual(kod, 0, err)
        self.assertNotIn("stop", k.kroki)

    def test_on_hold_zostawia_zegar(self):
        k = SF(wpisy=[OTWARTY])
        kod, _, err = _uruchom(["zadanie", TID, "--status", "queued", "--notka", "czeka: decyzja"], k)
        self.assertEqual(kod, 0, err)
        self.assertNotIn("stop", k.kroki)

    def test_in_progress_ze_startem(self):
        k = SF()
        k.z["status"] = "queued"
        kod, out, err = _uruchom(["zadanie", TID, "--status", "in_progress", "--start"], k)
        self.assertEqual(kod, 0, err)
        self.assertEqual(k.kroki, ["odczyt", "status:in_progress", "start"])

    def test_sprzeczne_flagi(self):
        for argv in (["--start", "--status", "completed"], ["--stop", "--status", "in_progress"],
                     ["--start", "--tytul", "x"]):
            with self.subTest(argv=argv):
                with mock.patch.object(cli, "_klient", side_effect=AssertionError("bez łączenia")):
                    kod, _, _ = _uruchom(["zadanie", TID, *argv], SF())
                self.assertEqual(kod, 2)

    def test_karta_pokazuje_zegar(self):
        kod, out, _ = _uruchom(["zadanie", TID], SF(wpisy=[OTWARTY]))
        self.assertEqual(kod, 0)
        self.assertIn("zegar: biegnie od", out)
        self.assertIn("--stop", out)


class TestPomoc(unittest.TestCase):
    def test_temat_i_przyklady(self):
        import re
        import shlex
        from sf_kit import przeglad
        agent = (Path(__file__).resolve().parents[1] / "AGENT.md").read_text(encoding="utf-8")
        trafienia = przeglad.temat(agent, "Zegar czasu pracy")
        self.assertEqual(len(trafienia), 1)
        sekcja = trafienia[0][1]
        for fraza in ("zatrzymuje Twój biegnący zegar sam", "policzy się dwa razy", "kod 1"):
            self.assertIn(fraza, sekcja)
        polecenia = [shlex.split(l.strip())[1:] for b in re.findall(r"```bash\n(.*?)```", sekcja, re.S)
                     for l in b.splitlines() if l.strip().startswith("sf-kit ")]
        self.assertEqual(len(polecenia), 3)
        for argv in polecenia:
            self.assertIs(cli.zbuduj_parser().parse_args(argv).funkcja, cli.polecenie_zadanie)


if __name__ == "__main__":
    unittest.main()

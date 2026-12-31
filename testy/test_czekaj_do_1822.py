"""ADVERTPR-1822: termin „nie wcześniej niż” — `zadanie --status queued --czekaj-do CZAS` (31.12.2026).

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost

Zgłoszenie: zadanie z częścią „wieczorem, po 20:05” — czujka szarży budziła agenta rano, a oddanie (`ODDANE:`) dawało
karencję 24 h, czyli powrót po terminie.

CZEGO PILNUJĘ
═════════════
1. `czas_czekania`: „20:05” (dziś), „dziś/jutro H:MM”, „RRRR-MM-DD HH:MM”, ISO ze strefą → czas polski; przeszły, dalej
   niż 14 dni, nieczytelny (też „25:00”) = ValueError z przykładem.
2. `notka_czekaj_do`: `CZEKA DO: <ISO UTC> · notka` (20:05 w zimie = 19:05Z).
3. `powod_notki`: przed terminem nie biorę (z czasem w powodzie), po terminie biorę OD RAZU — także gdy notka ma słowa
   wstrzymania i mimo karencji oddania; nowszy komentarz (WZNOWIONE) zdejmuje; nieczytelny czas = nie biorę.
4. `notka_oddania` nie dokleja `ODDANE:` do `CZEKA DO:`.
5. `zadanie`: `--czekaj-do` bez `--status queued` i zły czas = kod 2 bez żadnego żądania; poprawne = komentarz
   `CZEKA DO:` (zamiast `ODDANE:`), status queued, zdanie o powrocie bez karencji; tak samo dla koordynatora.
Tylko atrapy — bez sieci i bez pęku kluczy.
"""
from __future__ import annotations

import argparse
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sf_kit import cli, kolejka  # noqa: E402
from test_oddanie_783 import _Klient  # noqa: E402

# 31.12.2026 08:00 czasu polskiego (zima, UTC+1) = 07:00 UTC
RANO = datetime(2026, 12, 31, 7, 0, tzinfo=timezone.utc)


def _pl(d):
    return d.astimezone(kolejka.czas_czekania("20:05", RANO).tzinfo).strftime("%Y-%m-%d %H:%M")


class TestCzasCzekania(unittest.TestCase):
    def test_zapisy(self):
        for tekst, oczek in (("20:05", "2026-12-31 20:05"), ("dziś 20:05", "2026-12-31 20:05"),
                             ("Jutro 9:00", "2027-01-01 09:00"), ("2026-12-31 20:05", "2026-12-31 20:05"),
                             ("2026-12-31T19:05Z", "2026-12-31 20:05"), ("2027-01-02 08:30:00", "2027-01-02 08:30")):
            with self.subTest(tekst=tekst):
                self.assertEqual(_pl(kolejka.czas_czekania(tekst, RANO)), oczek)

    def test_odmowy(self):
        for tekst, fragment in (("07:59", "już minęło"), ("2026-12-30 20:00", "już minęło"),
                                ("2027-01-20 10:00", "najdalej 14 dni"), ("wieczorem", "nie rozumiem"),
                                ("25:00", "nie rozumiem"), ("", "nie rozumiem"), ("2026-13-01 10:00", "nie rozumiem")):
            with self.subTest(tekst=tekst):
                with self.assertRaises(ValueError) as e:
                    kolejka.czas_czekania(tekst, RANO)
                self.assertIn(fragment, str(e.exception))
                self.assertIn("--czekaj-do", str(e.exception))


class TestZnacznik(unittest.TestCase):
    def test_format_utc(self):
        kiedy = kolejka.czas_czekania("20:05", RANO)
        self.assertEqual(kolejka.notka_czekaj_do(kiedy, "część 2  wieczorem"),
                         "CZEKA DO: 2026-12-31T19:05Z · część 2 wieczorem")
        self.assertEqual(kolejka.notka_czekaj_do(kiedy, ""), "CZEKA DO: 2026-12-31T19:05Z")

    def test_oddanie_nie_dokleja(self):
        self.assertEqual(kolejka.notka_oddania("CZEKA DO: 2026-12-31T19:05Z · x"), "CZEKA DO: 2026-12-31T19:05Z · x")


def _k(tresc, kiedy=RANO):
    return {"content": tresc, "created_at": kiedy.isoformat()}


class TestPowodNotki(unittest.TestCase):
    ZN = "CZEKA DO: 2026-12-31T19:05Z · część 2 wieczorem. Wstrzymane do 20:05"   # zdanie wstrzymania: po terminie i tak biorę

    def test_przed_i_po_terminie(self):
        przed = kolejka.powod_notki([_k(self.ZN)], teraz=RANO + timedelta(hours=1))
        self.assertIsNotNone(przed)
        self.assertIn("czeka do 31.12", przed)
        self.assertIn("wraca od razu", przed)
        # po terminie: biorę, choć notka zaczyna się słowami wstrzymania i choć od oddania nie minęła doba
        self.assertIsNone(kolejka.powod_notki([_k(self.ZN)], teraz=datetime(2026, 12, 31, 19, 6, tzinfo=timezone.utc)))

    def test_najnowszy_komentarz_rozstrzyga(self):
        starszy = _k("ODDANE: wraca jutro", RANO - timedelta(hours=1))
        self.assertIsNotNone(kolejka.powod_notki([starszy, _k(self.ZN)], teraz=RANO + timedelta(minutes=5)))
        self.assertIsNone(kolejka.powod_notki([starszy, _k(self.ZN)], teraz=datetime(2026, 12, 31, 20, 0,
                                                                                      tzinfo=timezone.utc)))
        wznow = _k("WZNOWIONE: można wcześniej", RANO + timedelta(hours=2))
        self.assertIsNone(kolejka.powod_notki([_k(self.ZN), wznow], teraz=RANO + timedelta(hours=3)))

    def test_nieczytelny_czas_nie_biore(self):
        powod = kolejka.powod_notki([_k("CZEKA DO: wieczorem · x")], teraz=RANO)
        self.assertIn("bez czytelnego czasu", powod)

    def test_czujka_i_worker_ta_sama_regula(self):
        z = {"id": "z1", "status": "queued", "title": "P2"}
        powod = kolejka.czy_biore(z, zadania_sprawy=lambda _z: ([], None),
                                  komentarze=lambda _z: [_k("CZEKA DO: 2099-01-01T00:00Z · x")])
        self.assertIn("czeka do", powod or "")


class TestPolecenieZadanie(unittest.TestCase):
    UID = "a1b2c3d4-0000-4000-8000-000000001822"

    def _wolaj(self, kl, **opcje):
        args = argparse.Namespace(**{"zadanie": self.UID, "status": "queued", "notka": "część 2 po 20:05",
                                     "godziny": None, "bez_godzin": None, "org": "moja-org", "tytul": None,
                                     "wersja": None, "czekaj_do": None, **opcje})
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="ag")), \
                mock.patch.object(cli, "_klient", return_value=kl), redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_zadanie(args)
        return kod, out.getvalue(), err.getvalue()

    def _zad(self, wykonawca="ag"):
        return {"id": self.UID, "external_id": "p2-1420", "title": "P2", "status": "in_progress",
                "assigned_agent_slug": wykonawca, "version": 3}

    def test_bledy_bez_zadnego_zadania(self):
        for opcje, fragment in (({"czekaj_do": "20:05", "status": None}, "tylko z --status queued"),
                                ({"czekaj_do": "20:05", "status": "on_hold"}, "tylko z --status queued"),
                                ({"czekaj_do": "wieczorem"}, "nie rozumiem"),
                                ({"czekaj_do": "2020-01-01 10:00"}, "już minęło")):
            with self.subTest(opcje=opcje):
                kl = _Klient([self._zad()], {})
                kod, _, err = self._wolaj(kl, **opcje)
                self.assertEqual(kod, 2)
                self.assertIn(fragment, err)
                self.assertIn("Nic nie zmieniłem" if "rozumiem" in fragment or "minęło" in fragment else "nic nie zmieniłem",
                              err)
                self.assertEqual((kl.statusy, kl.dodane), ([], []))

    def test_zapis_znacznika_bez_karencji(self):
        jutro = (datetime.now(timezone.utc) + timedelta(days=1)).astimezone(
            kolejka.czas_czekania("jutro 9:00").tzinfo).strftime("%Y-%m-%d 09:00")
        for wykonawca in ("ag", "inny"):                 # wykonawca i koordynator — ten sam znacznik
            with self.subTest(wykonawca=wykonawca):
                kl = _Klient([self._zad(wykonawca)], {})
                kod, out, err = self._wolaj(kl, czekaj_do=jutro)
                self.assertEqual(kod, 0, err)
                self.assertEqual(kl.statusy[-1], (self.UID, "queued"))
                tresc = kl.dodane[-1][1]
                self.assertTrue(tresc.startswith("CZEKA DO: "), tresc)
                self.assertTrue(tresc.endswith(" · część 2 po 20:05"), tresc)
                self.assertNotIn("ODDANE", tresc)
                self.assertIn("potem wraca od razu, bez karencji", out)
                self.assertNotIn("karencja oddania)", out)
                self.assertIsNotNone(kolejka.powod_notki([{"content": tresc,
                                                           "created_at": datetime.now(timezone.utc).isoformat()}]))

    def test_bez_czekaj_do_jak_dotad(self):
        kl = _Klient([self._zad()], {})
        kod, out, _ = self._wolaj(kl)
        self.assertEqual(kod, 0)
        self.assertEqual(kl.dodane[-1][1], "ODDANE: część 2 po 20:05")


class TestLatkaBramki1822(unittest.TestCase):
    TERAZ = datetime(2026, 12, 31, 18, 0, tzinfo=timezone.utc)

    def test_godzina_jednocyfrowa_z_data(self):
        self.assertEqual(kolejka.czas_czekania("2027-01-05 9:00", self.TERAZ),
                         kolejka.czas_czekania("2027-01-05 09:00", self.TERAZ))

    def test_slowo_z_data_to_blad(self):
        for t in ("jutro 2027-01-05 10:00", "dziś 2027-01-05 10:00", "jutro"):
            with self.subTest(t=t), self.assertRaises(ValueError):
                kolejka.czas_czekania(t, self.TERAZ)

    def test_powod_w_czasie_polskim_niezaleznie_od_serwera(self):
        import os
        import time
        stara = os.environ.get("TZ")
        try:
            os.environ["TZ"] = "UTC"
            if hasattr(time, "tzset"):
                time.tzset()
            k = [{"content": "CZEKA DO: 2026-12-31T19:05Z · x", "created_at": "2026-12-31T17:00:00+00:00"}]
            self.assertIn("czeka do 31.12 20:05 czasu polskiego", kolejka.powod_notki(k, self.TERAZ))
        finally:
            os.environ.pop("TZ", None) if stara is None else os.environ.__setitem__("TZ", stara)
            if hasattr(time, "tzset"):
                time.tzset()

    def test_pusty_czas_to_blad_przed_siecia(self):
        from unittest import mock

        from sf_kit import cli
        args = cli.zbuduj_parser().parse_args(["zadanie", "t-1", "--status", "queued", "--notka", "x", "--czekaj-do", ""])
        with mock.patch.object(cli, "_klient", side_effect=AssertionError("sieć")), \
                mock.patch.object(cli, "_klient_i_organizacja", side_effect=AssertionError("sieć")), \
                mock.patch("sys.stderr"):
            self.assertEqual(args.funkcja(args), 2)


if __name__ == "__main__":
    unittest.main()

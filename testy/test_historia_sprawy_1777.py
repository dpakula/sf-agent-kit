"""Kit: `sf-kit sprawa <sprawa> --historia` — historia statusów i wykonawców (ADVERTPR-1777, SF-365).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. `historia_sprawy.czas`: s / min / h / d, zła wartość = „?”.
2. `linie`: odcinki (bieżący oznaczony), czas w statusach malejąco, zmiany statusu z kto/skąd, wykonawcy, czas
   przypisania (sprzed rejestru), ukryte wpisy; pusta historia nie wywraca się.
3. Ostrzeżenie okna tylko przy `obcieto: true` (z datą okna i licznikami) — przypadek 1601 (zmian 0, okno od 25.12).
4. Polecenie (atrapa klienta): dwa żądania (historia + licznik `limit=1`), tekst; `--json` = historia + `numer`,
   `dziennik`, `ostrzezenie`; brak trasy = kod 1 ze zdaniem; licznik nieczytelny = wynik + uwaga na stderr.
5. Parser: `sprawa X --historia`; temat pomocy „Historia sprawy” znajduje się, przykłady się parsują.
Tylko atrapy — bez sieci i bez pęku kluczy.
"""
from __future__ import annotations

import io
import json
import re
import shlex
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

KORZEN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KORZEN))

from sf_kit import cli, historia_sprawy as hs, przeglad  # noqa: E402
from sf_kit.api import BladAPI, BrakTrasy  # noqa: E402

TID = "11111111-1111-4111-8111-111111111111"
HISTORIA = {
    "sprawa_id": TID, "ukryte_wpisy": 2, "status_biezacy": "in_progress", "od": "2026-12-22T14:36:00+00:00",
    "teraz": "2026-12-30T20:00:00+00:00",
    "statusy": [{"status": "new", "od": "2026-12-22T14:36:00+00:00", "do": "2026-12-22T14:38:00+00:00", "sekundy": 120},
                {"status": "in_progress", "od": "2026-12-22T14:38:00+00:00", "do": None, "sekundy": 710000,
                 "biezacy": True}],
    "czas_w_statusach": {"new": 120, "in_progress": 710000},
    "zmiany_statusu": [{"kiedy": "2026-12-22T14:38:00+00:00", "z": "new", "na": "in_progress", "kto": "Koordynator",
                        "zrodlo": "tickets"}],
    "wykonawcy": {"biezacy": [{"user_id": "u1", "nazwa": "Anna"}],
                  "zmiany": [{"kiedy": "2026-12-23T08:00:00+00:00", "akcja": "dodany", "user_id": "u1", "nazwa": "Anna",
                              "kto": "Koordynator"}],
                  "czas_przypisania": [{"user_id": "u1", "nazwa": "Anna", "sekundy": 650000, "przed_rejestrem": False}]},
}
OBCIETY = {"razem": 3119, "w_oknie": 2018, "obcieto": True, "okno_od": "2026-12-25T23:14:46+00:00"}
PELNY = {"razem": 292, "w_oknie": 292, "obcieto": False, "okno_od": None}


class TestFormat(unittest.TestCase):
    def test_czas(self):
        for s, oczek in ((0, "0 s"), (45, "45 s"), (120, "2 min"), (3600, "1 h"), (3900, "1 h 5 min"),
                         (86400, "1 d"), (710000, "8 d 5 h"), (None, "?"), ("x", "?")):
            self.assertEqual(hs.czas(s), oczek, s)

    def test_linie_pelne(self):
        tekst = "\n".join(hs.linie(HISTORIA, numer="ABC-12", licznik=PELNY))
        self.assertIn("Historia sprawy ABC-12 · status: in_progress", tekst)
        self.assertIn("in_progress  ", tekst)
        self.assertIn("→ teraz  8 d 5 h  (bieżący)", tekst)
        self.assertIn("Czas w statusach: in_progress 8 d 5 h · new 2 min", tekst)
        self.assertIn("Zmiany statusu (1):", tekst)
        self.assertIn("new → in_progress  · Koordynator  · tickets", tekst)
        self.assertIn("Wykonawcy teraz: Anna", tekst)
        self.assertIn("dodany: Anna  · Koordynator", tekst)
        self.assertIn("Czas przypisania: Anna 7 d 12 h", tekst)
        self.assertIn("ponad poziom Twojego klucza: 2 wpisów", tekst)
        self.assertNotIn("⚠", tekst)

    def test_czas_w_statusach_malejaco_a_nie_alfabetycznie(self):
        tekst = "\n".join(hs.linie({"czas_w_statusach": {"in_progress": 60, "resolved": 7200, "new": 600}}))
        self.assertIn("Czas w statusach: resolved 2 h · new 10 min · in_progress 1 min", tekst)

    def test_linie_puste_i_bez_kto(self):
        tekst = "\n".join(hs.linie({"zmiany_statusu": [{"z": "a", "na": "b"}]}, numer="ABC-1"))
        self.assertIn("(brak)", tekst)
        self.assertIn("a → b", tekst)
        self.assertNotIn("·  ·", tekst)
        self.assertIn("Wykonawcy teraz: —", tekst)

    def test_ostrzezenie_okna(self):
        z = hs.ostrzezenie_okna(OBCIETY)
        for fraza in ("tylko okna dziennika SF", "3119 pozycji", "w oknie 2018", "nie są policzone", "nieprawdziwy"):
            self.assertIn(fraza, z)
        for lic in (PELNY, None, {}, {"obcieto": "true"}):
            self.assertIsNone(hs.ostrzezenie_okna(lic))
        self.assertIn("⚠ Historia sięga", "\n".join(hs.linie(HISTORIA, licznik=OBCIETY)))


class _Klient:
    def __init__(self, *, historia=None, blad=None, licznik=PELNY, blad_licznika=None):
        self.historia, self.blad, self.licznik, self.blad_licznika = historia or HISTORIA, blad, licznik, blad_licznika
        self.wolania = []

    def historia_statusow(self, sid):
        self.wolania.append(("historia", sid))
        if self.blad:
            raise self.blad
        return self.historia

    def wpisy_sprawy(self, sid, *, limit=100, offset=0):
        self.wolania.append(("licznik", sid, limit, offset))
        if self.blad_licznika:
            raise self.blad_licznika
        return self.licznik


class TestPolecenie(unittest.TestCase):
    def _uruchom(self, klient, json_=False):
        args = SimpleNamespace(sprawa="ABC-12", json=json_, org="moja-org")
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=({"id": TID, "ticket_prefix": "ABC",
                                                                         "ticket_number": 12}, None)), \
                redirect_stdout(out), redirect_stderr(err):
            kod = cli._sprawa_historia(klient, args)
        return kod, out.getvalue(), err.getvalue()

    def test_tekst_dwa_zadania(self):
        k = _Klient(licznik=OBCIETY)
        kod, out, err = self._uruchom(k)
        self.assertEqual(kod, 0)
        self.assertEqual(k.wolania, [("historia", TID), ("licznik", TID, 1, 0)])
        self.assertIn("Historia sprawy ABC-12", out)
        self.assertIn("⚠ Historia sięga tylko okna", out)

    def test_json(self):
        kod, out, _ = self._uruchom(_Klient(licznik=OBCIETY), json_=True)
        self.assertEqual(kod, 0)
        d = json.loads(out)
        self.assertEqual((d["numer"], d["dziennik"]["obcieto"], d["status_biezacy"]), ("ABC-12", True, "in_progress"))
        self.assertIn("okna dziennika", d["ostrzezenie"])
        d = json.loads(self._uruchom(_Klient(), json_=True)[1])
        self.assertIsNone(d["ostrzezenie"])

    def test_brak_trasy_i_odmowa(self):
        kod, out, err = self._uruchom(_Klient(blad=BrakTrasy("x", kod=404)))
        self.assertEqual((kod, out), (1, ""))
        self.assertIn("nie ma jeszcze historii statusów", err)
        kod, _, err = self._uruchom(_Klient(blad=BladAPI("brak tickets:read", kod=403)))
        self.assertEqual(kod, 1)
        self.assertIn("Nie pobrałem historii sprawy", err)

    def test_licznik_nieczytelny(self):
        kod, out, err = self._uruchom(_Klient(blad_licznika=BladAPI("x", kod=500)))
        self.assertEqual(kod, 0)
        self.assertIn("Historia sprawy ABC-12", out)
        self.assertIn("nie wiem, czy historia obejmuje całą sprawę", err)


class TestParserIPomoc(unittest.TestCase):
    def test_flaga(self):
        a = cli.zbuduj_parser().parse_args(["sprawa", "ABC-12", "--historia"])
        self.assertTrue(a.historia)
        self.assertFalse(cli.zbuduj_parser().parse_args(["sprawa", "ABC-12"]).historia)

    def test_temat_pomocy(self):
        trafienia = przeglad.temat((KORZEN / "AGENT.md").read_text(encoding="utf-8"), "Historia sprawy")
        self.assertEqual(len(trafienia), 1, [t for t, _ in trafienia])
        sekcja = trafienia[0][1]
        for fraza in ("okna dziennika", "--json", "ostrzezenie", "widoczne dla Twojego klucza"):
            self.assertIn(fraza, sekcja)
        polecenia = [shlex.split(l.strip())[1:] for b in re.findall(r"```bash\n(.*?)```", sekcja, re.S)
                     for l in b.splitlines() if l.strip().startswith("sf-kit ")]
        self.assertGreaterEqual(len(polecenia), 2)
        for argv in polecenia:
            self.assertTrue(cli.zbuduj_parser().parse_args(argv).historia, argv)


if __name__ == "__main__":
    unittest.main()

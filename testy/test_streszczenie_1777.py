"""Kit: `sf-kit sprawa <sprawa> --streszczenie` — skrót sprawy z SF, tylko na jawne polecenie (ADVERTPR-1777 #4).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. `streszczenie.kod`/`czekac`/`linie`: gotowy = 0 i treść; liczy_sie z poprzednim skrótem = 0 i znacznik „poprzedni”;
   liczy_sie bez skrótu = 3 i „ponów”; wylaczony / brak_dostawcy / czeka_na_migracje / blad = 1 ze zdaniem;
   zawsze przypomnienie, że to model (fakty na osi).
2. Polecenie: czeka (co ODSTEP_S, najwyżej --czekaj), dopóki liczy się bez skrótu; `--czekaj 0` = jedno zapytanie;
   zakres przekazany do SF; `--json` z `czekano_s`; brak trasy / odmowa = kod 1.
3. Streszczenie NIE jest wołane poza jawnym poleceniem: ani w karcie sprawy, ani w `nastepne` (żadne inne miejsce
   w sf_kit nie woła `streszczenie_sprawy`).
4. Parser i temat pomocy (przykłady się parsują, „tylko na jawne polecenie”).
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

from sf_kit import cli, przeglad, streszczenie as st  # noqa: E402
from sf_kit.api import BladAPI, BrakTrasy  # noqa: E402

TID = "11111111-1111-4111-8111-111111111111"
GOTOWY = {"state": "gotowy", "visibility": "internal", "zakres": "krotki", "recap_md": "**Gdzie jesteśmy**\nTak.",
          "stale": False, "generated_at": "2026-12-30T20:20:00+00:00"}
LICZY = {"state": "liczy_sie", "visibility": "internal", "zakres": "krotki", "recap_md": None}


class TestModul(unittest.TestCase):
    def test_stany(self):
        self.assertEqual((st.kod(GOTOWY), st.czekac(GOTOWY)), (0, False))
        self.assertEqual((st.kod(LICZY), st.czekac(LICZY)), (3, True))
        stary = dict(LICZY, recap_md="stary skrót", stale=True)
        self.assertEqual(st.kod(stary), 0)
        for stan in ("wylaczony", "brak_dostawcy", "czeka_na_migracje", "blad"):
            self.assertEqual(st.kod({"state": stan}), 1, stan)

    def test_linie(self):
        t = "\n".join(st.linie(GOTOWY, numer="ABC-12"))
        from datetime import datetime                     # data w strefie maszyny (UTC+14 to już 31.12)
        dzien = datetime.fromisoformat(GOTOWY["generated_at"]).astimezone().strftime("%d.%m.%Y")
        self.assertIn(f"Streszczenie sprawy ABC-12 · krotki · wariant internal · z {dzien}", t)
        self.assertIn("**Gdzie jesteśmy**", t)
        self.assertIn("fakty i decyzje sprawdzaj na osi", t)
        self.assertNotIn("poprzedni skrót", t)
        t = "\n".join(st.linie(dict(LICZY, recap_md="stary", stale=True)))
        self.assertIn("poprzedni skrót", t)
        self.assertIn("stary", t)
        t = "\n".join(st.linie(LICZY, czekano_s=60))
        self.assertIn("czekałem 60 s", t)
        self.assertIn("ponów za chwilę", t)
        self.assertIn("Magic AI", "\n".join(st.linie({"state": "wylaczony"})))
        self.assertIn("(TimeoutError)", "\n".join(st.linie({"state": "blad", "blad_klasa": "TimeoutError"})))


class _Klient:
    def __init__(self, odpowiedzi=None, blad=None):
        self.odpowiedzi, self.blad, self.zakresy = list(odpowiedzi or [GOTOWY]), blad, []

    def streszczenie_sprawy(self, sid, *, zakres="krotki"):
        self.zakresy.append(zakres)
        if self.blad:
            raise self.blad
        return self.odpowiedzi.pop(0) if len(self.odpowiedzi) > 1 else self.odpowiedzi[0]


class TestPolecenie(unittest.TestCase):
    def _uruchom(self, klient, *, czekaj=60, zakres="krotki", json_=False):
        args = SimpleNamespace(sprawa="ABC-12", zakres=zakres, czekaj=czekaj, json=json_, org="moja-org")
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=({"id": TID, "ticket_prefix": "ABC",
                                                                         "ticket_number": 12}, None)), \
                mock.patch.object(cli.time, "sleep") as spi, redirect_stdout(out), redirect_stderr(err):
            kod = cli._sprawa_streszczenie(klient, args)
        return kod, out.getvalue(), err.getvalue(), spi

    def test_czeka_az_gotowy(self):
        k = _Klient([LICZY, LICZY, GOTOWY])
        kod, out, _, spi = self._uruchom(k)
        self.assertEqual(kod, 0)
        self.assertEqual(len(k.zakresy), 3)
        self.assertEqual([c.args[0] for c in spi.call_args_list], [st.ODSTEP_S, st.ODSTEP_S])
        self.assertIn("**Gdzie jesteśmy**", out)

    def test_limit_czekania_kod_3(self):
        k = _Klient([LICZY])
        kod, out, _, spi = self._uruchom(k, czekaj=12)
        self.assertEqual(kod, 3)
        self.assertEqual(sum(c.args[0] for c in spi.call_args_list), 12)
        self.assertIn("czekałem 12 s", out)

    def test_bez_czekania(self):
        k = _Klient([LICZY])
        kod, _, _, spi = self._uruchom(k, czekaj=0)
        self.assertEqual((kod, len(k.zakresy)), (3, 1))
        spi.assert_not_called()

    def test_poprzedni_skrot_bez_czekania(self):
        k = _Klient([dict(LICZY, recap_md="stary", stale=True)])
        kod, out, _, spi = self._uruchom(k)
        self.assertEqual(kod, 0)
        spi.assert_not_called()
        self.assertIn("poprzedni skrót", out)

    def test_zakres_i_json(self):
        k = _Klient([LICZY, dict(GOTOWY, zakres="szeroki")])
        kod, out, _, _ = self._uruchom(k, zakres="szeroki", json_=True)
        self.assertEqual(kod, 0)
        self.assertEqual(set(k.zakresy), {"szeroki"})
        d = json.loads(out)
        self.assertEqual((d["numer"], d["czekano_s"], d["state"]), ("ABC-12", st.ODSTEP_S, "gotowy"))

    def test_brak_trasy_i_odmowa(self):
        kod, out, err, _ = self._uruchom(_Klient(blad=BrakTrasy("x", kod=404)))
        self.assertEqual((kod, out), (1, ""))
        self.assertIn("nie ma streszczeń", err)
        kod, _, err, _ = self._uruchom(_Klient(blad=BladAPI("x", kod=403)))
        self.assertEqual(kod, 1)
        self.assertIn("Nie pobrałem streszczenia", err)


class TestTylkoJawnie(unittest.TestCase):
    def test_nikt_inny_nie_wola(self):
        uzycia = []
        for plik in (KORZEN / "sf_kit").glob("*.py"):
            for nr, linia in enumerate(plik.read_text(encoding="utf-8").splitlines(), 1):
                if "streszczenie_sprawy(" in linia and "def streszczenie_sprawy" not in linia:
                    uzycia.append(f"{plik.name}:{nr}")
        self.assertTrue(uzycia)
        self.assertTrue(all(u.startswith("cli.py:") for u in uzycia), uzycia)
        zrodlo = (KORZEN / "sf_kit" / "cli.py").read_text(encoding="utf-8")
        i = zrodlo.index("def _sprawa_streszczenie")
        j = zrodlo.index("\ndef ", i + 10)
        self.assertEqual(zrodlo.count("streszczenie_sprawy("), zrodlo[i:j].count("streszczenie_sprawy("),
                         "wołane wyłącznie w _sprawa_streszczenie")


class TestParserIPomoc(unittest.TestCase):
    def test_parser(self):
        a = cli.zbuduj_parser().parse_args(["sprawa", "ABC-12", "--streszczenie", "--zakres", "wglad", "--czekaj", "0"])
        self.assertEqual((a.streszczenie, a.zakres, a.czekaj), (True, "wglad", 0))
        a = cli.zbuduj_parser().parse_args(["sprawa", "ABC-12"])
        self.assertEqual((a.streszczenie, a.zakres, a.czekaj), (False, "krotki", 60))

    def test_pomoc(self):
        trafienia = przeglad.temat((KORZEN / "AGENT.md").read_text(encoding="utf-8"), "Streszczenie sprawy")
        self.assertEqual(len(trafienia), 1)
        sekcja = trafienia[0][1]
        for fraza in ("Tylko na jawne polecenie", "kosztuje", "Kod 3", "sprawdzaj na osi"):
            self.assertIn(fraza, sekcja)
        polecenia = [shlex.split(l.strip())[1:] for b in re.findall(r"```bash\n(.*?)```", sekcja, re.S)
                     for l in b.splitlines() if l.strip().startswith("sf-kit ")]
        self.assertEqual(len(polecenia), 2)
        for argv in polecenia:
            self.assertTrue(cli.zbuduj_parser().parse_args(argv).streszczenie)


if __name__ == "__main__":
    unittest.main()

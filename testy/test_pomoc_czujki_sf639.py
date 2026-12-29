"""SF-639: temat pomocy o czujkach i alertach systemów (`sf-kit pomoc czujki`).

v1.0.0 (13.12.2026) - APro Agents / borys-sf · SF-639 (uwaga Agaty 11.12: „sf-kit pomoc czujki = brak polecenia i tematu”)

CZEGO PILNUJĄ
· `pomoc czujki` i `pomoc zdrowie` trafiają w rozdział 10b (słowa z uwagi SF-639), a `pomoc alert` do niego odsyła;
· rozdział mówi, co jest na PROD (alerty SF-598, `POST /console/alerty`), a czego nie ma (rejestr `/czujki/*`),
  ma tabelę drabiny dla 4 priorytetów i jedynie poprawny wzorzec szczegółów: ze stdin, nie w argumencie procesu;
· przykłady `sf-kit alert` z rozdziału przechodzą parser Kita (rozdział nie uczy nieistniejących flag).

Uruchomienie: `python3 -m unittest discover -s testy`
"""
import re
import shlex
import unittest
from pathlib import Path

from sf_kit import przeglad
from sf_kit.cli import zbuduj_parser

AGENT_MD = (Path(__file__).resolve().parents[1] / "AGENT.md").read_text(encoding="utf-8")
NAGLOWEK = "10b. Czujki, alerty i zdrowie systemów"


def _rozdzial() -> str:
    trafione = dict(przeglad.temat(AGENT_MD, "czujki"))
    tytul = next(t for t in trafione if t.startswith(NAGLOWEK))
    return trafione[tytul]


class TematCzujek(unittest.TestCase):
    def test_tematy_z_uwagi_trafiaja_w_rozdzial(self):
        for zapytanie in ("czujki", "Czujki", "zdrowie", "alerty"):
            tytuly = [t for t, _ in przeglad.temat(AGENT_MD, zapytanie)]
            self.assertTrue(any(t.startswith(NAGLOWEK) for t in tytuly), (zapytanie, tytuly))

    def test_pomoc_alert_odsyla_do_rozdzialu(self):
        self.assertTrue(any(t.startswith(NAGLOWEK) for t in przeglad.sekcje_z_poleceniem(AGENT_MD, "alert")))

    def test_stan_wdrozenia_i_drabina(self):
        tresc = _rozdzial()
        self.assertIn("POST /api/v1/console/alerty", tresc)
        self.assertIn("NIE ma go jeszcze na PROD", tresc)
        self.assertIn("/api/v1/czujki/*", tresc)
        for priorytet in ("urgent", "high", "medium", "low"):
            self.assertRegex(tresc, rf"\| `{priorytet}`")

    def test_przyklady_alertu_przechodza_parser(self):
        parser = zbuduj_parser()
        przyklady = [l.split("|", 1)[-1].strip() for l in _rozdzial().splitlines()
                     if re.search(r"(^|\|\s*)sf-kit alert ", l.strip())]
        self.assertGreaterEqual(len(przyklady), 2)
        for linia in przyklady:
            parser.parse_args(shlex.split(linia)[1:])      # zła flaga = SystemExit z argparse

    def test_szczegoly_ze_stdin_nie_w_argv(self):
        tresc = _rozdzial()
        self.assertIn("--tresc -", tresc)
        self.assertNotRegex(tresc, r"Bearer\s+\$")


if __name__ == "__main__":
    unittest.main()

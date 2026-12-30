"""Pomoc: trzy tematy z wydania po 0.25.77 — dubel zadania, zapis automatyczny delt wiedzy, powtórzona opcja.

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. `sf-kit pomoc "<temat>"` znajduje każdy z trzech tematów (pomoc szuka po nagłówkach AGENT.md).
2. Polecenia z przykładów w tych tematach parsują się prawdziwym parserem — przykład nie rozjedzie się z Kitem.
   Przykład z dwoma różnymi `--org` ma dać kod 2 (to właśnie pokazuje).
3. „Gdy coś nie działa” prowadzi od komunikatu kodu 2 do tematu.
"""
import contextlib
import io
import re
import shlex
import sys
import unittest
from pathlib import Path

KORZEN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KORZEN))

from sf_kit import cli, przeglad  # noqa: E402

AGENT_MD = (KORZEN / "AGENT.md").read_text(encoding="utf-8")
TEMATY = ("Powtórzona opcja", "Jedna praca = jedno zadanie", "Zapis automatyczny: delty wiedzy")


def _sekcja(zapytanie: str) -> str:
    trafienia = przeglad.temat(AGENT_MD, zapytanie)
    assert len(trafienia) == 1, (zapytanie, [t for t, _ in trafienia])
    return trafienia[0][1]


def _polecenia(tresc: str):
    for blok in re.findall(r"```bash\n(.*?)```", tresc, re.S):
        for linia in blok.splitlines():
            linia = linia.split("#", 1)[0].strip()
            if linia.startswith("sf-kit "):
                yield shlex.split(linia)[1:]


def _kod(argv) -> int:
    with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
        try:
            cli.zbuduj_parser().parse_args(argv)
        except SystemExit as e:
            return e.code
    return 0


class TestTematyPomocy(unittest.TestCase):
    def test_kazdy_temat_znajduje_pomoc(self):
        for t in TEMATY:
            with self.subTest(temat=t):
                self.assertTrue(_sekcja(t).strip())

    def test_przyklady_parsuja_sie(self):
        widziane = 0
        for t in TEMATY:
            for argv in _polecenia(_sekcja(t)):
                widziane += 1
                with self.subTest(argv=argv):
                    oczekiwany = 2 if argv.count("--org") == 2 else 0
                    self.assertEqual(_kod(argv), oczekiwany)
        self.assertGreaterEqual(widziane, 4)

    def test_gdy_cos_nie_dziala_prowadzi_do_tematu(self):
        tresc = _sekcja("Gdy coś nie działa")
        self.assertIn("podane dwa razy z różnymi wartościami", tresc)
        self.assertIn('sf-kit pomoc "Powtórzona opcja"', tresc)

    def test_delta_bez_danych_osobowych_i_topologii(self):
        tresc = _sekcja("Zapis automatyczny")
        for fraza in ("bez danych osobowych", "topologii infrastruktury", "--sucho"):
            self.assertIn(fraza, tresc)


if __name__ == "__main__":
    unittest.main()

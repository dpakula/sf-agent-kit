"""Pomoc: temat „Wynik dla skryptów: --json” (po 0.25.77) — znajdowany przez `pomoc`, przykłady parsują się parserem.

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost
"""
import re
import shlex
import sys
import unittest
from pathlib import Path

KORZEN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KORZEN))

from sf_kit import cli, przeglad  # noqa: E402

AGENT_MD = (KORZEN / "AGENT.md").read_text(encoding="utf-8")


class TestTematJson(unittest.TestCase):
    def test_temat_i_przyklady(self):
        trafienia = przeglad.temat(AGENT_MD, "Wynik dla skryptów")
        self.assertEqual(len(trafienia), 1)
        tresc = trafienia[0][1]
        for fraza in ('"ok": false', '"http"', "2>&1", "tasks", "zadanie", "whoami", "kolejka"):
            self.assertIn(fraza, tresc)
        polecenia = [shlex.split(l.split("|")[0])[1:] for b in re.findall(r"```bash\n(.*?)```", tresc, re.S)
                     for l in b.splitlines() if l.startswith("sf-kit ")]
        self.assertGreaterEqual(len(polecenia), 2)
        for argv in polecenia:
            with self.subTest(argv=argv):
                self.assertTrue(cli.zbuduj_parser().parse_args(argv).json)


if __name__ == "__main__":
    unittest.main()

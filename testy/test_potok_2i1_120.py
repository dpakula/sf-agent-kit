"""Zamknięty potok przy `2>&1`: kod 141, nie 120 (uwaga bramki 376670fb, po SF-788; 30.12.2026).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

ZDARZENIE
═════════
`sf-kit sprawa ADVERTPR-1601 --wszystkie 2>&1 | true` → kod 120 (sprawdzone na żywo 30.12). SF-788 kierował na
/dev/null tylko stdout; przy `2>&1` stderr wskazuje TEN SAM zamknięty potok, więc opróżnienie stderr przy wyjściu
interpretera padało i Python kończył kodem 120 („polecenie Kita się wywróciło”, choć to czytający zamknął potok).

CZEGO PILNUJĘ (prawdziwe deskryptory i podprocesy — atrapy strumieni tego nie odtworzą)
═════════════════════════════════════════════════════════════════════════════════════
1. Polecenie piszące > 64 KB, potok zamknięty od razu: `2>&1` → 141 (jak bez `2>&1`), nigdy 120; zero śladu stosu.
2. Stderr w OSOBNYM potoku zostaje nietknięty: komunikaty Kita docierają, kod 141.
3. `_ten_sam_potok`: ten sam potok (dwa deskryptory) = True; dwa różne potoki, zwykły plik = False.
Bez sieci i bez pęku kluczy (SF_KIT_MAPA_OPCJI=0, polecenie-atrapa).
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KORZEN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KORZEN))

from sf_kit import cli  # noqa: E402

DZIECKO = r'''
import sys
sys.path.insert(0, sys.argv[1])
from sf_kit import cli

def _uruchom(args):
    print("(uwaga na stderr przed wynikiem)", file=sys.stderr)
    for i in range(20000):
        print(f"linia {i} " + "x" * 40)
    print("(uwaga na stderr po wyniku)", file=sys.stderr)
    return 0

cli._uruchom = _uruchom
sys.exit(cli.main(["pomoc"]))
'''


def _srodowisko() -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SF_KIT_KEY", "SF_API_KEY"))}
    env.update(SF_KIT_MAPA_OPCJI="0", PYTHONDONTWRITEBYTECODE="1")
    return env


class TestPodproces(unittest.TestCase):
    def test_2i1_zamkniety_od_razu_141_nie_120(self):
        p = subprocess.Popen([sys.executable, "-B", "-c", DZIECKO, str(KORZEN)], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=_srodowisko())
        p.stdout.close()                                   # `| true`: czytający zamyka potok, nic nie czytając
        kod = p.wait(timeout=60)
        self.assertNotEqual(kod, 120, "opróżnienie stderr do zamkniętego potoku przy wyjściu interpretera")
        self.assertEqual(kod, cli.KOD_ZAMKNIETEGO_POTOKU)

    def test_stderr_osobno_dalej_dociera(self):
        p = subprocess.Popen([sys.executable, "-B", "-c", DZIECKO, str(KORZEN)], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, env=_srodowisko())
        p.stdout.close()
        bledy = p.stderr.read().decode("utf-8", "replace")
        kod = p.wait(timeout=60)
        self.assertEqual(kod, cli.KOD_ZAMKNIETEGO_POTOKU)
        self.assertIn("(uwaga na stderr przed wynikiem)", bledy)
        self.assertNotIn("Traceback", bledy)
        self.assertNotIn("BrokenPipeError", bledy)


class TestTenSamPotok(unittest.TestCase):
    def test_deskryptory(self):
        r1, w1 = os.pipe()
        r2, w2 = os.pipe()
        kopia = os.dup(w1)
        try:
            self.assertTrue(cli._ten_sam_potok(w1, kopia), "`2>&1` = kopia tego samego końca zapisu")
            self.assertFalse(cli._ten_sam_potok(w1, w2))
            with tempfile.TemporaryFile() as f:
                self.assertFalse(cli._ten_sam_potok(f.fileno(), f.fileno()), "zwykły plik to nie potok")
            self.assertFalse(cli._ten_sam_potok(w1, 9999))
        finally:
            for fd in (r1, w1, r2, w2, kopia):
                os.close(fd)


if __name__ == "__main__":
    unittest.main()

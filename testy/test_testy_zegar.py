"""Narzędzie bramki: bomby czasowe — shim zegara, porównanie z artefaktami, wybór interpretera w testy.sh.

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. `uruchamianie/zegar/porownaj.py`: czerwone testy z logu (format 3.11+ i starszy), lista artefaktów bez komentarzy,
   nowe = czerwone − znane; kody 0 / 1 / 2.
2. Shim `sitecustomize.py` (podproces z PYTHONPATH): SF_KIT_ZEGAR_DNI=N przesuwa time.time, datetime.now, date.today
   o N dni; bez zmiennej i przy 0 — zegar prawdziwy (kontrola).
3. `znane-artefakty.txt`: każdy wpis wskazuje istniejący test (lista nie gnije po zmianie nazw).
4. `testy.sh` bierze interpreter z SF_KIT_TESTY_PY, brak interpretera = kod 2; `testy-zegar.sh` odrzuca złe przesunięcie.
Bez sieci i bez pęku kluczy.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KORZEN = Path(__file__).resolve().parents[1]
ZEGAR = KORZEN / "uruchamianie" / "zegar"
sys.path.insert(0, str(ZEGAR))

import porownaj  # noqa: E402

LOG = """\
ERROR: test_a (test_mod.Klasa.test_a)
FAIL: test_b (test_mod.Klasa.test_b)
FAIL: test_c (test_inny.K)
  FAIL: test_d (test_mod.Klasa.test_d)
Ran 3 tests
"""


class TestPorownaj(unittest.TestCase):
    def test_czerwone_oba_formaty(self):
        self.assertEqual(porownaj.czerwone(LOG), {"test_mod.Klasa.test_a", "test_mod.Klasa.test_b",
                                                  "test_inny.K.test_c", "test_mod.Klasa.test_d"})

    def test_czerwone_w_subtest(self):
        log = ("FAIL: test_x (test_mod.K.test_x) (opcje=['--start', '--notka'])\nERROR: test_y (test_mod.K.test_y) [opis] (a=1)\n"
               "FAIL: test_z (test_mod.K) (v=None)\n")
        self.assertEqual(porownaj.czerwone(log), {f"test_mod.K.test_{x}" for x in "xyz"})

    def test_podtesty_i_nierozpoznana_czerwien(self):
        """v1.1.0: `FAIL: … (moduł.K.t) (dni=33)` to czerwony podtest — v1.0.0 gubił go i mówił „brak nowych bomb”."""
        log = ("FAIL: test_p (test_mod.K.test_p) (dni=33)\nFAIL: test_p (test_mod.K.test_p) (dni=400)\n"
               "ERROR: setUpClass (test_inny.K)\nFAIL: coś bez nawiasu\n")
        self.assertEqual(porownaj.czerwone(log), {"test_mod.K.test_p", "test_inny.K.setUpClass", "FAIL: coś bez nawiasu"})
        self.assertEqual(porownaj.nowe(log, "test_mod.K.test_p\n"), ["FAIL: coś bez nawiasu", "test_inny.K.setUpClass"])

    def test_nowe_minus_znane(self):
        znane = "# komentarz\n\ntest_mod.Klasa.test_a\n  test_inny.K.test_c  \ntest_naprawiony.X.y\n"
        self.assertEqual(porownaj.znane(znane), {"test_mod.Klasa.test_a", "test_inny.K.test_c", "test_naprawiony.X.y"})
        self.assertEqual(porownaj.nowe(LOG, znane), ["test_mod.Klasa.test_b", "test_mod.Klasa.test_d"])

    def test_main_kody(self):
        kat = Path(tempfile.mkdtemp())
        (kat / "log").write_text(LOG, encoding="utf-8")
        (kat / "wszystkie").write_text("\n".join(sorted(porownaj.czerwone(LOG))), encoding="utf-8")
        (kat / "puste").write_text("", encoding="utf-8")

        def kod(*a):
            r = subprocess.run([sys.executable, "-B", str(ZEGAR / "porownaj.py"), *a], capture_output=True, text=True)
            return r.returncode, r.stdout

        self.assertEqual(kod(str(kat / "log"), str(kat / "wszystkie")), (0, ""))
        k, out = kod(str(kat / "log"), str(kat / "puste"))
        self.assertEqual((k, len(out.splitlines())), (1, 4))
        self.assertEqual(kod(str(kat / "brak"), str(kat / "puste"))[0], 2)
        self.assertEqual(kod()[0], 2)


class TestShim(unittest.TestCase):
    PROBA = ("import time, datetime as d; print(int(time.time())); print(int(d.datetime.now().timestamp())); "
             "print(d.date.today().toordinal()); print(int(d.datetime.now(d.timezone.utc).timestamp())); "
             "print(int(time.mktime(time.localtime()))); print(int(time.mktime(time.strptime(time.strftime('%Y%m%d%H%M%S'), '%Y%m%d%H%M%S'))))")

    def _zegar(self, dni):
        env = {k: v for k, v in os.environ.items() if k != "SF_KIT_ZEGAR_DNI"}
        env["PYTHONPATH"] = str(ZEGAR)
        if dni is not None:
            env["SF_KIT_ZEGAR_DNI"] = str(dni)
        r = subprocess.run([sys.executable, "-B", "-c", self.PROBA], capture_output=True, text=True, env=env, check=True)
        return [int(x) for x in r.stdout.split()]

    @unittest.skipIf(os.environ.get("SF_KIT_ZEGAR_DNI") not in (None, "0"), "porównuje z prawdziwym zegarem — pod shimem bez sensu")
    def test_przesuniecie(self):
        """Odniesieniem jest dziecko BEZ zmiennej, nie zegar tego procesu: pod `testy-zegar.sh` sam ten test biegnie
        z przesuniętym zegarem (bieg 30.12 na eb41f39b: porównanie z zegarem rodzica było bombą we własnym teście)."""
        teraz, _, dzis, *_ = self._zegar(None)
        for dni, oczek in ((0, 0), (33, 33), (400, 400)):
            with self.subTest(dni=dni):
                t, dt, d, dt_utc, lt, sf = self._zegar(dni)
                for wartosc in (t, dt, dt_utc):              # sekundy od epoki
                    self.assertAlmostEqual(wartosc - teraz, oczek * 86400, delta=120)
                for wartosc in (lt, sf):                       # przez czas lokalny: ± zmiana czasu
                    self.assertAlmostEqual(wartosc - teraz, oczek * 86400, delta=3720)
                self.assertIn(d - dzis, (oczek, oczek + 1))


class TestArtefaktyIstnieja(unittest.TestCase):
    def test_kazdy_wpis_to_istniejacy_test(self):
        for wpis in porownaj.znane((ZEGAR / "znane-artefakty.txt").read_text(encoding="utf-8")):
            modul, klasa, metoda = wpis.split(".")
            zrodlo = (KORZEN / "testy" / f"{modul}.py").read_text(encoding="utf-8")
            self.assertRegex(zrodlo, rf"class {re.escape(klasa)}\b", wpis)
            self.assertIn(f"def {metoda}(", zrodlo, wpis)


class TestSkrypty(unittest.TestCase):
    def test_testy_sh_interpreter(self):
        tekst = (KORZEN / "uruchamianie" / "testy.sh").read_text(encoding="utf-8")
        self.assertIn('PY="${SF_KIT_TESTY_PY:-python3}"', tekst)
        r = subprocess.run(["bash", str(KORZEN / "uruchamianie" / "testy.sh")], capture_output=True, text=True,
                           env={**os.environ, "SF_KIT_TESTY_PY": "/nie/ma/takiego/pythona"}, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Nie ma interpretera „/nie/ma/takiego/pythona”", r.stderr)

    def test_zestaw_ktory_nie_dobiegl_to_nie_brak_bomb(self):
        """Proces zabity przed końcem: log bez „Ran …” i bez FAIL — kod 2, nie „brak nowych bomb”."""
        kat = Path(tempfile.mkdtemp())
        for wzgl in ("uruchamianie/zegar/porownaj.py", "uruchamianie/zegar/znane-artefakty.txt", "uruchamianie/testy-zegar.sh",
                     "uruchamianie/zegar/sitecustomize.py"):
            (kat / wzgl).parent.mkdir(parents=True, exist_ok=True)
            (kat / wzgl).write_text((KORZEN / wzgl).read_text(encoding="utf-8"), encoding="utf-8")
        for plik, tresc in (("sf_kit/__init__.py", ""), ("testy/x", ""), ("log", "Killed\n"),
                            ("uruchamianie/testy.sh", f'echo "  log: {kat}/log"; exit 1\n')):
            (kat / plik).parent.mkdir(parents=True, exist_ok=True)
            (kat / plik).write_text(tresc, encoding="utf-8")
        r = subprocess.run(["bash", str(kat / "uruchamianie" / "testy-zegar.sh"), "33"], capture_output=True, text=True,
                           stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("NIE DOBIEGŁ", r.stderr)

    def test_testy_zegar_zle_przesuniecie(self):
        r = subprocess.run(["bash", str(KORZEN / "uruchamianie" / "testy-zegar.sh"), "0", "x"], capture_output=True,
                           text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 2)
        self.assertIn("Przesunięcie „x”", r.stderr)

    def test_bez_zmiennej_przed_polskim_cudzyslowem(self):
        """Pułapka 30.12: `"$PY”"` — bash bierze bajty „”” za część nazwy zmiennej (set -u = unbound)."""
        for nazwa in ("testy.sh", "testy-zegar.sh"):
            tekst = (KORZEN / "uruchamianie" / nazwa).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"\$[A-Za-z_][A-Za-z0-9_]*[„”]", tekst), nazwa)


if __name__ == "__main__":
    unittest.main()

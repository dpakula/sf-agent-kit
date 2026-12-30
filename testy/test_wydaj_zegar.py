"""wydaj.sh 1.6.0 — bomby czasowe jako kontrola wydania: `testy-zegar.sh` z wydawanego commitu, pominięcie tylko jawnie.

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. Czerwony zegar (kod 1 albo 2) = STOP, bez tagu i bez wypchnięcia; zielony = tag i wypchnięcie.
2. Commit bez `uruchamianie/testy-zegar.sh` = STOP (nie cicha informacja).
3. Zegar idzie dopiero po zgodzie: bez zgody nie biegnie.
4. `--bez-zegara "powód"`: zegar nie biegnie, powód trafia do rekordu `## <wersja>` w dzienniku PRZED tagiem; bez
   dziennika, bez rekordu, z rekordem innego commitu albo z krótkim powodem = odmowa, origin i dziennik nietknięte.
5. `--sucho`: czerwony zegar = „NIE:” i kod 1; z `--bez-zegara` tylko „zapisałbym”, dziennik nietknięty.
Atrapa: commit z `sf-kit` (zgoda = kod podany w teście) i `testy-zegar.sh` (kod podany w teście, ślad biegu w pliku).
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from testy.test_wydaj_sucho_0577 import GLOWA, WYDAJ, git, wpis

POWOD = "commit sprzed testy-zegar.sh, zegar puszczony ręcznie na tym samym SHA"


@unittest.skipUnless(shutil.which("git") and shutil.which("bash"), "potrzebny git i bash")
class TestWydajZegar(unittest.TestCase):
    def _repo(self, d, *, zegar, go):
        origin, klon = Path(d) / "origin.git", Path(d) / "klon"
        slad = Path(d) / "zegar-biegl"
        git("init", "-q", "--bare", str(origin), cwd=d)
        git("init", "-q", "-b", "main", str(klon), cwd=d)
        git("remote", "add", "origin", str(origin), cwd=klon)
        (klon / "ZMIANY.md").write_text(GLOWA + wpis("9.9.1", "2026-02-02", "9.9.0"), encoding="utf-8")
        git("add", "-A", cwd=klon); git("commit", "-q", "-m", "9.9.1", cwd=klon); git("tag", "v9.9.1", cwd=klon)
        git("push", "-q", "origin", "main", "v9.9.1", cwd=klon)
        (klon / "sf_kit").mkdir()
        (klon / "sf_kit" / "__init__.py").write_text('WERSJA = "9.9.9"\n')
        (klon / "install.sh").write_text('REF="${SF_KIT_REF:-v9.9.9}"\n')
        (klon / "ZMIANY.md").write_text(GLOWA + wpis("9.9.9", "dzień tagu v9.9.9", "9.9.1") + "\n" +
                                        wpis("9.9.1", "2026-02-02", "9.9.0"), encoding="utf-8")
        (klon / "sf-kit").write_text(f"import sys\nsys.exit({go})\n")
        if zegar is not None:
            (klon / "uruchamianie").mkdir()
            (klon / "uruchamianie" / "testy-zegar.sh").write_text(
                f'echo "bieg w $(pwd)" > "{slad}"\necho "+33 dni: atrapa kod {zegar}"\nexit {zegar}\n')
        git("add", "-A", cwd=klon); git("commit", "-q", "-m", "wydanie", cwd=klon)
        return klon, git("rev-parse", "HEAD", cwd=klon), origin, slad

    def _wydaj(self, *argi, zegar=0, go=0, dziennik=None, rekord_sha=None):
        """→ (kod, wyjście, tag v9.9.9 na origin?, zegar biegł?, treść dziennika po albo None)."""
        with tempfile.TemporaryDirectory() as d:
            klon, sha, origin, slad = self._repo(d, zegar=zegar, go=go)
            env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                   "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
                   "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com"}
            env.pop("SF_KIT_WYDANIA", None)
            sciezka = None
            if dziennik is not None:
                sciezka = Path(d) / "WYDANIA.md"
                sciezka.write_text(dziennik.format(sha=rekord_sha or sha), encoding="utf-8")
                env["SF_KIT_WYDANIA"] = str(sciezka)
            r = subprocess.run(["bash", str(WYDAJ), *argi, "9.9.9", sha, str(klon)], capture_output=True, text=True,
                               stdin=subprocess.DEVNULL, env=env)
            tag = bool(git("ls-remote", "--tags", str(origin), "refs/tags/v9.9.9", cwd=d))
            po = sciezka.read_text(encoding="utf-8") if sciezka else None
            return r.returncode, r.stdout + r.stderr, tag, slad.exists(), po

    DZIENNIK = ("# Dziennik\n\n## 9.9.9\n- status: KANDYDAT WYDANIA\n- commit: {sha}\n- bramka: ZIELONA\n\n"
                "## 9.9.1\n- status: wydane\n")

    # 1. czerwony zegar = odmowa; zielony = wydanie
    def test_czerwony_zegar_odmowa(self):
        for kod_zegara in (1, 2):
            with self.subTest(zegar=kod_zegara):
                kod, out, tag, biegl, _ = self._wydaj(zegar=kod_zegara)
                self.assertEqual(kod, 1, out)
                self.assertIn(f"STOP: testy-zegar.sh na ", out)
                self.assertIn(f"kod {kod_zegara}", out)
                self.assertTrue(biegl, out)
                self.assertFalse(tag, "czerwony zegar nie może dać tagu")
                self.assertNotIn("OK: main =", out)

    def test_zielony_zegar_wydaje(self):
        kod, out, tag, biegl, _ = self._wydaj(zegar=0)
        self.assertEqual(kod, 0, out)
        self.assertIn("zegar: brak bomb czasowych (testy-zegar.sh kod 0)", out)
        self.assertIn("+33 dni: atrapa kod 0", out)                  # wyjście zegara widać w przebiegu
        self.assertTrue(biegl)
        self.assertTrue(tag, out)

    # 2. brak skryptu w commicie
    def test_commit_bez_skryptu_stop(self):
        kod, out, tag, _, _ = self._wydaj(zegar=None)
        self.assertEqual(kod, 1, out)
        self.assertIn("nie ma uruchamianie/testy-zegar.sh", out)
        self.assertIn("--bez-zegara", out)
        self.assertFalse(tag)

    # 3. bez zgody zegar nie biegnie
    def test_bez_zgody_zegar_nie_biegnie(self):
        kod, out, tag, biegl, _ = self._wydaj(zegar=0, go=2)
        self.assertEqual(kod, 1, out)
        self.assertIn("STOP: brak zgody", out)
        self.assertFalse(biegl, "zegar przed zgodą = minuty na próżno")
        self.assertFalse(tag)

    # 4. --bez-zegara
    def test_pominiecie_z_powodem_w_dzienniku(self):
        kod, out, tag, biegl, po = self._wydaj("--bez-zegara", POWOD, zegar=1, dziennik=self.DZIENNIK)
        self.assertEqual(kod, 0, out)
        self.assertFalse(biegl, "pominięty zegar nie biegnie")
        self.assertTrue(tag, out)
        rekord = po.split("## 9.9.1")[0]
        self.assertIn("- testy-zegar: POMINIĘTE (", rekord)
        self.assertIn(POWOD, rekord)
        self.assertNotIn("POMINIĘTE", po.split("## 9.9.1")[1], "linia w rekordzie wydawanej wersji, nie w innym")
        self.assertIn("## 9.9.1\n- status: wydane\n", po)

    def test_pominiecie_forma_z_rownasciem(self):
        kod, out, tag, _, po = self._wydaj(f"--bez-zegara={POWOD}", zegar=None, dziennik=self.DZIENNIK)
        self.assertEqual(kod, 0, out)
        self.assertIn(POWOD, po)

    def test_pominiecie_bez_dziennika_stop(self):
        kod, out, tag, biegl, _ = self._wydaj("--bez-zegara", POWOD, zegar=0)
        self.assertEqual(kod, 1, out)
        self.assertIn("SF_KIT_WYDANIA", out)
        self.assertIn("bez śladu nie wydaję", out)
        self.assertFalse(tag)
        self.assertFalse(biegl)

    def test_pominiecie_rekord_innego_commitu_stop(self):
        kod, out, tag, _, po = self._wydaj("--bez-zegara", POWOD, dziennik=self.DZIENNIK, rekord_sha="abcdef1234567")
        self.assertEqual(kod, 1, out)
        self.assertIn("nie wskazuje commitu", out)
        self.assertFalse(tag)
        self.assertNotIn("POMINIĘTE", po)

    def test_pominiecie_bez_rekordu_wersji_stop(self):
        kod, out, tag, _, po = self._wydaj("--bez-zegara", POWOD, dziennik="# Dziennik\n\n## 9.9.1\n- commit: {sha}\n")
        self.assertEqual(kod, 1, out)
        self.assertIn("nie ma rekordu ## 9.9.9", out)
        self.assertFalse(tag)
        self.assertNotIn("POMINIĘTE", po)

    def test_krotki_albo_brak_powodu(self):
        for argi in (("--bez-zegara", "bo tak"), ("--bez-zegara",), ("--bez-zegara", "--sucho"), ("--bez-zegara=",)):
            with self.subTest(argi=argi):
                kod, out, tag, biegl, po = self._wydaj(*argi, dziennik=self.DZIENNIK)
                self.assertEqual(kod, 2, out)
                self.assertIn("wymaga powodu", out)
                self.assertFalse(tag)
                self.assertFalse(biegl)
                self.assertNotIn("POMINIĘTE", po)

    def test_nieznana_opcja(self):
        kod, out, tag, _, _ = self._wydaj("--bez-zegarka")
        self.assertEqual(kod, 2, out)
        self.assertIn("Nieznana opcja", out)
        self.assertFalse(tag)

    # 5. --sucho
    def test_sucho_czerwony_zegar(self):
        kod, out, tag, biegl, _ = self._wydaj("--sucho", zegar=1)
        self.assertEqual(kod, 1, out)
        self.assertIn("NIE: testy-zegar.sh na ", out)
        self.assertIn("GOTOWY DO WYDANIA: NIE — kontrole: 1 do poprawy", out)
        self.assertTrue(biegl)
        self.assertFalse(tag)

    def test_sucho_zielony_z_zgoda(self):
        kod, out, tag, _, _ = self._wydaj("--sucho", zegar=0)
        self.assertEqual(kod, 0, out)
        self.assertIn("GOTOWY DO WYDANIA: TAK", out)
        self.assertFalse(tag)

    def test_sucho_pominiecie_nie_pisze(self):
        kod, out, tag, biegl, po = self._wydaj("--sucho", "--bez-zegara", POWOD, dziennik=self.DZIENNIK)
        self.assertEqual(kod, 0, out)
        self.assertIn("zapisałbym w rekordzie ## 9.9.9", out)
        self.assertNotIn("POMINIĘTE", po)
        self.assertFalse(biegl)
        self.assertFalse(tag)


if __name__ == "__main__":
    unittest.main()

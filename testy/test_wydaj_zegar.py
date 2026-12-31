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
import sys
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

    def _wydaj(self, *argi, zegar=0, go=0, dziennik="domyślny", rekord_sha=None, dowiazanie=False, tryb=None, env_dod=None):
        """→ (kod, wyjście, tag v9.9.9 na origin?, zegar biegł?, treść dziennika po albo None).
        `dziennik=None` = bez SF_KIT_WYDANIA; domyślnie rekord 9.9.9 wskazujący wydawany commit (1.7.0 wymaga dziennika).
        Ostatni stan (prawa pliku, czy dowiązanie zostało) w self.po_dzienniku."""
        if dziennik == "domyślny":
            dziennik = self.DZIENNIK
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
                if tryb is not None:
                    os.chmod(sciezka, tryb)
                env["SF_KIT_WYDANIA"] = str(sciezka)
                if dowiazanie:
                    link = Path(d) / "dziennik-link.md"
                    link.symlink_to(sciezka)
                    env["SF_KIT_WYDANIA"] = str(link)
            env.update(env_dod or {})
            r = subprocess.run(["bash", str(WYDAJ), *argi, "9.9.9", sha, str(klon)], capture_output=True, text=True,
                               stdin=subprocess.DEVNULL, env=env)
            tag = bool(git("ls-remote", "--tags", str(origin), "refs/tags/v9.9.9", cwd=d))
            po = sciezka.read_text(encoding="utf-8") if sciezka else None
            self.po_dzienniku = None
            if sciezka:
                link = Path(d) / "dziennik-link.md"
                self.po_dzienniku = {"tryb": os.stat(sciezka).st_mode & 0o777,
                                     "dowiazanie": link.is_symlink() if dowiazanie else None}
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
        kod, out, tag, biegl, _ = self._wydaj("--bez-zegara", POWOD, zegar=0, dziennik=None)
        self.assertEqual(kod, 1, out)
        self.assertIn("SF_KIT_WYDANIA", out)
        self.assertIn("bez śladu nie wydaję", out)
        self.assertFalse(tag)
        self.assertFalse(biegl)

    def test_pominiecie_rekord_innego_commitu_stop(self):
        kod, out, tag, _, po = self._wydaj("--bez-zegara", POWOD, dziennik=self.DZIENNIK, rekord_sha="abcdef1234567")
        self.assertEqual(kod, 1, out)
        self.assertIn("pierwszy SHA w „- commit:” to abcdef1", out)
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

    # 1.7.0 — zielony zegar też w dzienniku; ustaw-wersje.sh bez linii nie ogłasza (uwaga bramki b30bb548)
    def test_zielony_zegar_zapisany_w_rekordzie(self):
        kod, out, tag, _, po = self._wydaj(zegar=0)
        self.assertEqual(kod, 0, out)
        rekord = po.split("## 9.9.1")[0]
        self.assertRegex(rekord, r"- testy-zegar: kod 0 \(\d{4}-\d\d-\d\d \d\d:\d\d UTC, [0-9a-f]{7}, wydaj\.sh, ")
        self.assertTrue(tag)

    def test_zielony_zegar_bez_dziennika_stop(self):
        kod, out, tag, biegl, _ = self._wydaj(zegar=0, dziennik=None)
        self.assertEqual(kod, 1, out)
        self.assertTrue(biegl)
        self.assertIn("SF_KIT_WYDANIA", out)
        self.assertIn("bez śladu nie wydaję", out)
        self.assertFalse(tag, "bez śladu zegara w dzienniku nie ma tagu")

    def test_sucho_zielony_bez_dziennika_nie(self):
        kod, out, tag, _, _ = self._wydaj("--sucho", zegar=0, dziennik=None)
        self.assertEqual(kod, 1, out)
        self.assertIn("NIE: wyniku zegara nie zapisałem", out)
        self.assertFalse(tag)

    def test_skrot_commitu_w_nawiasie_nie_wystarcza(self):
        dz = ("## 9.9.9\n- commit: 1234567890abcdef (poprzedni kandydat {sha} — nie wydawać)\n- bramka: ZIELONA\n")
        kod, out, tag, _, po = self._wydaj(zegar=0, dziennik=dz)
        self.assertEqual(kod, 1, out)
        self.assertIn("pierwszy SHA w „- commit:” to 1234567", out)
        self.assertFalse(tag)
        self.assertNotIn("testy-zegar", po)

    def test_dziennik_jako_dowiazanie_i_prawa(self):
        kod, out, tag, _, po = self._wydaj(zegar=0, dowiazanie=True, tryb=0o640)
        self.assertEqual(kod, 0, out)
        self.assertIn("- testy-zegar: kod 0", po, "wpis w prawdziwym dzienniku, nie w kopii zamiast dowiązania")
        self.assertTrue(self.po_dzienniku["dowiazanie"], "dowiązanie zostało dowiązaniem")
        self.assertEqual(self.po_dzienniku["tryb"], 0o640, "prawa pliku bez zmian")

    def test_powod_liczony_w_znakach(self):
        for jezyk in ("C", "pl_PL.UTF-8"):
            with self.subTest(LANG=jezyk):
                kod, out, tag, _, po = self._wydaj("--bez-zegara", "ąęółżźćń", env_dod={"LANG": jezyk, "LC_ALL": jezyk})
                self.assertEqual(kod, 2, out)
                self.assertIn("wymaga powodu", out)
                self.assertFalse(tag)


@unittest.skipUnless(shutil.which("bash"), "potrzebny bash")
class TestDziennikZegara(unittest.TestCase):
    """`uruchamianie/zegar/dziennik_zegara.py sprawdz` — kontrola, którą woła `ustaw-wersje.sh` przed ogłoszeniem."""

    NARZ = Path(__file__).resolve().parents[1] / "uruchamianie" / "zegar" / "dziennik_zegara.py"
    SHA = "83d0cc737bd3b19b9f8beb570154922eb922a329"

    def _sprawdz(self, rekord, sha=None):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "W.md"
            p.write_text(rekord, encoding="utf-8")
            r = subprocess.run([sys.executable, "-B", str(self.NARZ), "sprawdz", str(p), "9.9.9", sha or self.SHA],
                               capture_output=True, text=True)
            return r.returncode, r.stdout + r.stderr

    def test_zielony_i_pominiety_przechodza(self):
        for linia in ("- testy-zegar: kod 0 (2026-12-31 01:10 UTC, 83d0cc7, wydaj.sh, ktos)",
                      "- testy-zegar: POMINIĘTE (2026-12-31 01:10 UTC, 83d0cc7, wydaj.sh --bez-zegara, ktos): powód długi"):
            with self.subTest(linia=linia[:30]):
                kod, out = self._sprawdz(f"## 9.9.9\n- commit: {self.SHA}\n{linia}\n")
                self.assertEqual(kod, 0, out)

    def test_brak_linii_albo_linia_innego_commitu(self):
        for rekord in (f"## 9.9.9\n- commit: {self.SHA}\n- bramka: ZIELONA\n",
                       f"## 9.9.9\n- commit: {self.SHA}\n- testy-zegar: kod 0 (2026-12-31, abcdef1, wydaj.sh, x)\n",
                       f"## 9.9.9\n- commit: {self.SHA}\n- testy-zegar: kod 1 (2026-12-31, 83d0cc7, wydaj.sh, x)\n",
                       f"## 9.9.8\n- commit: {self.SHA}\n- testy-zegar: kod 0 (2026-12-31, 83d0cc7, wydaj.sh, x)\n"):
            with self.subTest(rekord=rekord[:60]):
                kod, out = self._sprawdz(rekord)
                self.assertEqual(kod, 1, out)

    def test_bez_dziennika(self):
        r = subprocess.run([sys.executable, "-B", str(self.NARZ), "sprawdz", "", "9.9.9", self.SHA],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("SF_KIT_WYDANIA", r.stdout)

    def test_ustaw_wersje_wola_kontrole_przed_ogloszeniem(self):
        tresc = (Path(__file__).resolve().parents[1] / "uruchamianie" / "ustaw-wersje.sh").read_text(encoding="utf-8")
        kontrola = tresc.index("dziennik_zegara.py\" sprawdz")
        self.assertLess(kontrola, tresc.index("curl -sS -w"), "kontrola zegara przed ogłoszeniem")
        self.assertIn("nie ogłaszam", tresc[kontrola:kontrola + 300])


if __name__ == "__main__":
    unittest.main()

"""Po 0.25.78 — `python3 -m sf_kit.wydanie` (commit wydania jednym poleceniem) i `zmiany --sprawdz` bez zakresu.

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost (propozycja 42702025, GO koordynatora)

CZEGO PILNUJĘ
1. `zmiany`: wpis wydawanej wersji bez zakresu (albo z pustym) = błąd `--sprawdz` (bramka 082afe13: przechodził);
   `--zapisz --zakres` wpisuje zakres i zastępuje przejęty; `--zakres` bez `--zapisz` = kod 2.
2. `wydanie.ustaw_numer`: cztery pliki (WERSJA, install.sh, install.ps1, marketplace.json); brak wzorca = błąd.
3. `wydanie` złe wejście = kod 2 bez zmian: wersja nie X.Y.Z, za krótki zakres, wersja starsza, brudne drzewo.
4. Pełny przebieg na kopii drzewa Kita z origin i tagiem poprzedniej wersji: `--sucho` = gotowe, prawdziwe drzewo
   nietknięte; bez `--sucho` = numer, wtyczki, ZMIANY.md (zakres, cofnięcie do tagu), mapa opcji — i wszystkie kontrole.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

KORZEN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KORZEN))

from sf_kit import WERSJA, wydania, wydanie, zmiany  # noqa: E402

GLOWA = "# Zmiany\n\n"
ENV_GIT = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def git(*a, cwd):
    return subprocess.run(["git", *a], cwd=cwd, env=ENV_GIT, check=True, capture_output=True, text=True).stdout


class TestZmianyZakres(unittest.TestCase):
    WYDANE = {"9.9.1": {"data": "2026-02-02", "wpis": None}}

    def test_sprawdz_bez_zakresu_i_z_pustym(self):
        for wpis in ("## 9.9.2\n- data: dzień tagu v9.9.2\n- jak cofnąć: do 9.9.1 (`SF_KIT_REF=v9.9.1`)\n",
                     "## 9.9.2\n- data: dzień tagu v9.9.2\n- zakres:   \n- jak cofnąć: do 9.9.1 (`SF_KIT_REF=v9.9.1`)\n"):
            with self.subTest(wpis=wpis):
                tekst = GLOWA + wpis + "\n## 9.9.1\n- data: 2026-02-02\n- zakres: x\n- jak cofnąć: do 9.9.0 (`SF_KIT_REF=v9.9.0`)\n"
                self.assertTrue(any("brak zakresu" in p for p in zmiany.sprawdz(tekst, "9.9.2", self.WYDANE)))

    def test_zapisz_z_zakresem_zastepuje_przejety(self):
        tekst = GLOWA + "## 9.9.2\n- data: dzień tagu v9.9.2\n- zakres: stary\n- jak cofnąć: do 9.9.0 (`SF_KIT_REF=v9.9.0`)\n"
        nowy, _ = zmiany.uloz(tekst, "9.9.3", self.WYDANE, nowy_zakres="  nowy   zakres wydania ")
        r = wydania.czytaj(nowy)[0]
        self.assertEqual((r["wersja"], r["zakres"]), ("9.9.3", "nowy zakres wydania"))
        self.assertEqual(zmiany.sprawdz(nowy, "9.9.3", self.WYDANE), [])

    def test_zakres_bez_zapisz(self):
        self.assertEqual(zmiany.main(["9.9.2", "--sprawdz", "--zakres", "x"]), 2)


class TestNumer(unittest.TestCase):
    def test_cztery_pliki_i_brak_wzorca(self):
        with tempfile.TemporaryDirectory() as d:
            k = Path(d)
            (k / "sf_kit").mkdir()
            (k / ".claude-plugin").mkdir()
            (k / "sf_kit/__init__.py").write_text('# x\nWERSJA = "1.2.3"\n')
            (k / "install.sh").write_text('REF="${SF_KIT_REF:-v1.2.3}"\n')
            (k / "install.ps1").write_text("$ref = if ($env:SF_KIT_REF) { $env:SF_KIT_REF } else { 'v1.2.3' }\n")
            (k / ".claude-plugin/marketplace.json").write_text('{"plugins": [{"name": "a", "version": "1.2.3"}]}\n')
            self.assertEqual(len(wydanie.ustaw_numer(k, "1.2.4")), 4)
            self.assertIn('WERSJA = "1.2.4"', (k / "sf_kit/__init__.py").read_text())
            self.assertIn("v1.2.4}", (k / "install.sh").read_text())
            self.assertIn("'v1.2.4'", (k / "install.ps1").read_text())
            self.assertIn('"version": "1.2.4"', (k / ".claude-plugin/marketplace.json").read_text())
            self.assertEqual(wydanie.ustaw_numer(k, "1.2.4"), [])
            (k / "install.sh").write_text("REF=main\n")
            with self.assertRaisesRegex(ValueError, "install.sh"):
                wydanie.ustaw_numer(k, "1.2.5")


@unittest.skipUnless(shutil.which("git"), "potrzebny git")
class TestPrzebieg(unittest.TestCase):
    """Kopia drzewa Kita jako repo z origin; poprzednia wersja (bieżąca WERSJA) otagowana na origin."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="test-wydanie-")
        d = Path(cls.tmp)
        cls.origin, cls.klon = d / "origin.git", d / "klon"
        pliki = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=KORZEN,
                               capture_output=True, text=True, check=True).stdout.split("\n")
        for p in filter(None, pliki):
            zr = KORZEN / p
            if zr.is_file() and "__pycache__" not in p:
                (cls.klon / p).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(zr, cls.klon / p)
        git("init", "-q", "--bare", str(cls.origin), cwd=d)
        git("init", "-q", "-b", "main", cwd=cls.klon)
        git("remote", "add", "origin", str(cls.origin), cwd=cls.klon)
        zm = cls.klon / "ZMIANY.md"
        tekst = zm.read_text(encoding="utf-8")
        zm.write_text(tekst.replace(f"- data: dzień tagu v{WERSJA}", "- data: 2026-12-30", 1), encoding="utf-8")
        git("add", "-A", cwd=cls.klon)
        git("commit", "-q", "-m", f"release {WERSJA}", cwd=cls.klon)
        git("tag", f"v{WERSJA}", cwd=cls.klon)
        git("push", "-q", "origin", "main", f"v{WERSJA}", cwd=cls.klon)
        cls.nast = ".".join(WERSJA.split(".")[:2] + [str(int(WERSJA.split(".")[2]) + 1)])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _wydanie(self, *argi):
        r = subprocess.run([sys.executable, "-B", "-m", "sf_kit.wydanie", *argi, "--klon", str(self.klon)],
                           cwd=self.klon, capture_output=True, text=True, env={**ENV_GIT, "PYTHONDONTWRITEBYTECODE": "1"})
        return r.returncode, r.stdout + r.stderr

    def test_1_zle_wejscie(self):
        for argi in (["1.2", "--zakres", "dość długi opis"], [self.nast, "--zakres", "krótki"],
                     ["0.0.1", "--zakres", "dość długi opis zakresu"]):
            with self.subTest(argi=argi):
                self.assertEqual(self._wydanie(*argi)[0], 2)

    def test_2_sucho_gotowe_i_drzewo_nietkniete(self):
        kod, out = self._wydanie(self.nast, "--zakres", "podpowiedź wersji opcji, zapis meta hurtem", "--sucho")
        self.assertEqual(kod, 0, out)
        for fraza in (f"tak: numer {self.nast}", "tak: zmiany --sprawdz", "tak: opcje_wersje --sprawdz",
                      "tak: pakiet --sprawdz", ".claude-plugin/marketplace.json", "GOTOWY DO COMMITA WYDANIA (na sucho)"):
            self.assertIn(fraza, out)
        self.assertEqual(git("status", "--porcelain", cwd=self.klon), "")

    def test_3_prawdziwy_przebieg_i_brudne_drzewo(self):
        kod, out = self._wydanie(self.nast, "--zakres", "podpowiedź wersji opcji, zapis meta hurtem")
        self.assertEqual(kod, 0, out)
        self.assertIn(f'WERSJA = "{self.nast}"', (self.klon / "sf_kit/__init__.py").read_text())
        r = wydania.czytaj((self.klon / "ZMIANY.md").read_text(encoding="utf-8"))[0]
        self.assertEqual((r["wersja"], r["zakres"]), (self.nast, "podpowiedź wersji opcji, zapis meta hurtem"))
        self.assertIn(f"do {WERSJA}", r["jak cofnąć"])
        self.assertIn(f'"wersja": "{self.nast}"', (self.klon / "sf_kit/opcje_wersje.json").read_text())
        kod2, out2 = self._wydanie(self.nast, "--zakres", "podpowiedź wersji opcji, zapis meta hurtem")
        self.assertEqual(kod2, 2, out2)
        self.assertIn("niezapisane zmiany", out2)
        git("checkout", "-q", "--", ".", cwd=self.klon)

    def test_4_tagi_i_obce_pliki(self):
        """Bramka seweryn-watcher 30.12: bez tagu obecnej wersji mówiło „GOTOWY” i gubiło jej wpis; obcy plik szedł do commita."""
        zakres = ("--zakres", "podpowiedź wersji opcji, zapis meta hurtem")
        kod, out = self._wydanie(WERSJA, *zakres, "--sucho")
        self.assertEqual(kod, 2, out)
        self.assertIn("już wyszła", out)
        obcy = self.klon / "notatki.txt"
        obcy.write_text("x")
        try:
            kod, out = self._wydanie(self.nast, *zakres)
            self.assertEqual(kod, 2, out)
            self.assertIn("notatki.txt", out)
        finally:
            obcy.unlink()
        self.assertEqual(git("status", "--porcelain", cwd=self.klon), "")
        git("push", "-q", "origin", f":refs/tags/v{WERSJA}", cwd=self.klon)
        try:
            kod, out = self._wydanie(self.nast, *zakres, "--sucho")
            self.assertEqual(kod, 2, out)
            self.assertIn(f"{WERSJA} nie ma tagu", out)
            self.assertNotIn(f"{WERSJA} nie ma tagu", self._wydanie(self.nast, *zakres, "--sucho", "--pomin-niewydana")[1])
        finally:
            git("push", "-q", "origin", f"v{WERSJA}", cwd=self.klon)


if __name__ == "__main__":
    unittest.main()

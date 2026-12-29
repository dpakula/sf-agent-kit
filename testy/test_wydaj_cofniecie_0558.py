"""0.25.58 — `uruchamianie/wydaj.sh` sprawdza, że cel cofnięcia z ZMIANY.md jest tagiem na origin (uwaga bramki 0.25.55).

Atrapa: lokalne repozytorium „origin” (bare) i klon z commitem wydania. Bez sieci i bez SF: przy istniejącym tagu skrypt
przechodzi sprawdzenie cofnięcia i zatrzymuje się dopiero dalej (zgoda), przy braku tagu — STOP z powodem.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

KORZEN = Path(__file__).resolve().parents[1]
WYDAJ = KORZEN / "uruchamianie" / "wydaj.sh"


def git(*args, cwd):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


@unittest.skipUnless(shutil.which("git") and shutil.which("bash"), "potrzebny git i bash")
class TestCofniecieNaOrigin(unittest.TestCase):
    def _repo(self, d, zmiany, tagi):
        origin, klon = Path(d) / "origin.git", Path(d) / "klon"
        git("init", "-q", "--bare", str(origin), cwd=d)
        git("init", "-q", "-b", "main", str(klon), cwd=d)
        (klon / "plik").write_text("baza\n")
        git("add", "-A", cwd=klon)
        git("commit", "-q", "-m", "baza", cwd=klon)
        git("remote", "add", "origin", str(origin), cwd=klon)
        git("push", "-q", "origin", "main", cwd=klon)
        for t in tagi:
            git("tag", t, cwd=klon)
            git("push", "-q", "origin", t, cwd=klon)
        (klon / "sf_kit").mkdir()
        (klon / "sf_kit" / "__init__.py").write_text('WERSJA = "9.9.9"\n')
        (klon / "install.sh").write_text('REF="${SF_KIT_REF:-v9.9.9}"\n')
        (klon / "ZMIANY.md").write_text(zmiany, encoding="utf-8")
        git("add", "-A", cwd=klon)
        git("commit", "-q", "-m", "wydanie", cwd=klon)
        return klon, git("rev-parse", "HEAD", cwd=klon)

    def _wydaj(self, zmiany, tagi):
        with tempfile.TemporaryDirectory() as d:
            klon, sha = self._repo(d, zmiany, tagi)
            r = subprocess.run(["bash", str(WYDAJ), "9.9.9", sha, str(klon)], capture_output=True, text=True,
                               env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
            return r.returncode, r.stdout + r.stderr

    WPIS = "# Zmiany\n\n## 9.9.9\n- data: dzień tagu v9.9.9\n- zakres: x\n- jak cofnąć: do 9.9.1 (`SF_KIT_REF=v9.9.1`)\n\n" \
           "## 9.9.1\n- data: 2026-01-01\n- zakres: y\n- jak cofnąć: do 9.9.0 (`SF_KIT_REF=v9.9.0`)\n"

    def test_brak_tagu_celu_stop(self):
        kod, out = self._wydaj(self.WPIS, tagi=["v9.9.0"])
        self.assertEqual(kod, 1, out)
        self.assertIn("cel cofnięcia v9.9.1", out)
        self.assertIn("nie istnieje jako tag na origin", out)

    def test_tag_celu_jest_idzie_dalej(self):
        kod, out = self._wydaj(self.WPIS, tagi=["v9.9.1"])
        self.assertIn("cofnięcie: tag v9.9.1 jest na origin", out)
        self.assertNotIn("cel cofnięcia", out)
        self.assertEqual(kod, 1, out)                       # dalej brak Kita w atrapie → zatrzymanie na zgodzie
        self.assertIn("brak zgody", out)

    def test_brak_wpisu_wersji_stop(self):
        kod, out = self._wydaj(self.WPIS.replace("## 9.9.9", "## 9.9.8"), tagi=["v9.9.1"])
        self.assertEqual(kod, 1, out)
        self.assertIn("nie ma wpisu ## 9.9.9", out)

    def test_cel_tylko_z_wpisu_tej_wersji(self):
        """Cel z wpisu 9.9.1 (9.9.0, otagowany) nie ratuje wpisu 9.9.9 bez linii cofnięcia."""
        zmiany = self.WPIS.replace("- jak cofnąć: do 9.9.1 (`SF_KIT_REF=v9.9.1`)\n", "")
        kod, out = self._wydaj(zmiany, tagi=["v9.9.0", "v9.9.1"])
        self.assertEqual(kod, 1, out)
        self.assertIn("nie podaje „jak cofnąć", out)


if __name__ == "__main__":
    unittest.main()

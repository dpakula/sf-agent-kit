"""0.25.77 — `uruchamianie/wydaj.sh --sucho`: pełna kontrola gotowości do wydania bez tagu i bez wypchnięcia.

v1.0.0 (29.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. `--sucho` sprawdza WSZYSTKO (nie przerywa na pierwszym błędzie) i każdy problem wypisuje jako „NIE: …”.
2. Werdykt „GOTOWY DO WYDANIA: TAK/NIE” i kod: 1 = kontrola nie przeszła, 2/3 = kontrole tak, zgody brak.
3. Nigdy nie tworzy tagu ani nie wypycha (origin bez zmian); tryb zwykły dalej zatrzymuje się na pierwszym STOP.
4. Nowa kontrola: tag wydawanej wersji już jest na origin = STOP / NIE.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

KORZEN = Path(__file__).resolve().parents[1]
WYDAJ = KORZEN / "uruchamianie" / "wydaj.sh"
GLOWA = "# Zmiany\n\n"


def wpis(w, data, cel):
    return f"## {w}\n- data: {data}\n- zakres: x\n- jak cofnąć: do {cel} (`SF_KIT_REF=v{cel}`)\n"


def git(*args, cwd):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


@unittest.skipUnless(shutil.which("git") and shutil.which("bash"), "potrzebny git i bash")
class TestSucho(unittest.TestCase):
    def _repo(self, d, *, wersja="9.9.9", install="9.9.9", zmiany=None, tag_wersji=False):
        origin, klon = Path(d) / "origin.git", Path(d) / "klon"
        git("init", "-q", "--bare", str(origin), cwd=d)
        git("init", "-q", "-b", "main", str(klon), cwd=d)
        git("remote", "add", "origin", str(origin), cwd=klon)
        (klon / "ZMIANY.md").write_text(GLOWA + wpis("9.9.1", "2026-02-02", "9.9.0"), encoding="utf-8")
        git("add", "-A", cwd=klon); git("commit", "-q", "-m", "9.9.1", cwd=klon); git("tag", "v9.9.1", cwd=klon)
        git("push", "-q", "origin", "main", "v9.9.1", cwd=klon)
        (klon / "sf_kit").mkdir()
        (klon / "sf_kit" / "__init__.py").write_text(f'WERSJA = "{wersja}"\n')
        (klon / "install.sh").write_text(f'REF="${{SF_KIT_REF:-v{install}}}"\n')
        (klon / "uruchamianie").mkdir()                       # v1.6.0 wydaj.sh: kontrola zegara (atrapa zielona)
        (klon / "uruchamianie" / "testy-zegar.sh").write_text("exit 0\n")
        (klon / "ZMIANY.md").write_text(zmiany if zmiany is not None else
                                        GLOWA + wpis("9.9.9", "dzień tagu v9.9.9", "9.9.1") + "\n" +
                                        wpis("9.9.1", "2026-02-02", "9.9.0"), encoding="utf-8")
        git("add", "-A", cwd=klon); git("commit", "-q", "-m", "wydanie", cwd=klon)
        if tag_wersji:
            git("tag", "v9.9.9", cwd=klon); git("push", "-q", "origin", "v9.9.9", cwd=klon); git("tag", "-d", "v9.9.9", cwd=klon)
        return klon, git("rev-parse", "HEAD", cwd=klon), origin

    def _wydaj(self, *argi, **repo):
        with tempfile.TemporaryDirectory() as d:
            klon, sha, origin = self._repo(d, **repo)
            przed = git("for-each-ref", "--format=%(refname) %(objectname)", cwd=origin)
            dz = Path(d) / "WYDANIA.md"                       # wydaj.sh 1.7.0: wynik zegara idzie do rekordu
            dz.write_text(f"## 9.9.9\n- commit: {sha}\n- bramka: ZIELONA\n", encoding="utf-8")
            r = subprocess.run(["bash", str(WYDAJ), *argi, "9.9.9", sha, str(klon)], capture_output=True, text=True,
                               stdin=subprocess.DEVNULL,
                               env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                                    "SF_KIT_WYDANIA": str(dz)})
            po = git("for-each-ref", "--format=%(refname) %(objectname)", cwd=origin)
            return r.returncode, r.stdout + r.stderr, przed == po

    def test_zgodny_kandydat_bez_zgody(self):
        kod, out, origin_bez_zmian = self._wydaj("--sucho")
        for fraza in ("tak: nad origin/main", "tak: WERSJA = 9.9.9", "tak: install.sh wskazuje v9.9.9",
                      "tak: tagu v9.9.9 jeszcze nie ma", "cofnięcie: tag v9.9.1 jest na origin", "ZMIANY.md zgodny z tagami",
                      "GOTOWY DO WYDANIA: NIE — kontrole tak, zgody brak (kod"):
            self.assertIn(fraza, out)
        self.assertIn(kod, (2, 3), out)
        self.assertNotIn("NIE: ", out)
        self.assertTrue(origin_bez_zmian)

    def test_wszystkie_problemy_naraz(self):
        kod, out, origin_bez_zmian = self._wydaj("--sucho", wersja="9.9.8", install="9.9.7",
                                                 zmiany=GLOWA + wpis("9.9.9", "dzień tagu v9.9.9", "9.9.0") + "\n" +
                                                 wpis("9.9.1", "2026-02-02", "9.9.0"))
        self.assertEqual(kod, 1, out)
        for fraza in ("NIE: WERSJA w", "NIE: install.sh w", "NIE: cel cofnięcia v9.9.0", "NIE: ZMIANY.md w",
                      "GOTOWY DO WYDANIA: NIE — kontrole: 4 do poprawy"):
            self.assertIn(fraza, out)
        self.assertTrue(origin_bez_zmian)

    def test_tag_wersji_juz_jest(self):
        kod, out, _ = self._wydaj("--sucho", tag_wersji=True)
        self.assertEqual(kod, 1, out)
        self.assertIn("NIE: tag v9.9.9 już jest na origin", out)

    def test_tryb_zwykly_staje_na_pierwszym(self):
        kod, out, origin_bez_zmian = self._wydaj(wersja="9.9.8", install="9.9.7")
        self.assertEqual(kod, 1, out)
        self.assertIn("STOP: WERSJA w", out)
        self.assertNotIn("install.sh w", out)
        self.assertNotIn("GOTOWY DO WYDANIA", out)
        self.assertTrue(origin_bez_zmian)


if __name__ == "__main__":
    unittest.main()

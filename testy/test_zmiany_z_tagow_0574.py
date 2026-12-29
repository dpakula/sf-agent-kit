"""0.25.74 — `ZMIANY.md` z tagów wydań (`python3 -m sf_kit.zmiany`) i kontrola w `uruchamianie/wydaj.sh`.

v1.0.0 (29.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. `uloz`: pierwszy wpis = wydawana wersja; „jak cofnąć” = najnowszy wydany tag starszy od niej (przykład z 29.12: plik
   cofał 0.25.71 do 0.25.31, a 0.25.70 wyszła wcześniej); wpis wydanej wersji wraca z jej tagu z datą tagu; wpisy
   niewydane znikają; zakres i data bieżącego wpisu bez zmian; brak wpisu i w pliku, i w tagu = brak do dopisania.
2. `sprawdz` łapie każdy z tych rozjazdów, a plik ułożony przez `uloz` przechodzi bez uwag.
3. `wydaj.sh`: rozjazd = STOP z poleceniem naprawy (przed zgodą); zgodny plik idzie dalej (do zgody).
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

from sf_kit import wydania, zmiany  # noqa: E402

GLOWA = "# Zmiany\n\nopis\n\n<!-- format -->\n\n"


def wpis(w, data, zakres, cel):
    return f"## {w}\n- data: {data}\n- zakres: {zakres}\n- jak cofnąć: do {cel} (`SF_KIT_REF=v{cel}`)\n"


#: Stan z 29.12: plik zakłada wydanie 0.25.71 zamiast 0.25.70, a 0.25.70 wychodzi pierwsza.
PLIK = GLOWA + "\n".join([wpis("0.25.71", "dzień tagu v0.25.71", "karencja oddania", "0.25.31"),
                          wpis("0.25.31", "2026-12-29", "profil", "0.25.30"),
                          wpis("0.25.30", "2026-12-28", "kurs", "0.25.29")])
WYDANE = {"0.25.29": {"data": "2026-12-25", "wpis": None},
          "0.25.30": {"data": "2026-12-28", "wpis": None},
          "0.25.31": {"data": "2026-12-29", "wpis": None},
          "0.25.70": {"data": "2026-12-30", "wpis": {"wersja": "0.25.70", "data": "dzień tagu v0.25.70",
                                                     "zakres": "linia nad 0.25.31", "jak cofnąć": "do 0.25.31 (`SF_KIT_REF=v0.25.31`)"}}}


class TestUloz(unittest.TestCase):
    def test_po_wydaniu_0_25_70(self):
        nowy, braki = zmiany.uloz(PLIK, "0.25.71", WYDANE)
        r = wydania.czytaj(nowy)
        self.assertEqual([x["wersja"] for x in r], ["0.25.71", "0.25.70", "0.25.31", "0.25.30"])
        self.assertEqual(r[0]["jak cofnąć"], "do 0.25.70 (`SF_KIT_REF=v0.25.70`)")
        self.assertEqual((r[0]["data"], r[0]["zakres"]), ("dzień tagu v0.25.71", "karencja oddania"))
        self.assertEqual((r[1]["data"], r[1]["zakres"], r[1]["jak cofnąć"]),
                         ("2026-12-30", "linia nad 0.25.31", "do 0.25.31 (`SF_KIT_REF=v0.25.31`)"))
        self.assertTrue(nowy.startswith(GLOWA))
        self.assertEqual(braki, [])
        self.assertEqual(zmiany.sprawdz(nowy, "0.25.71", WYDANE), [])

    def test_wpis_niewydany_znika(self):
        tekst = GLOWA + wpis("0.25.73", "dzień tagu v0.25.73", "p2", "0.25.31") + "\n" + \
            wpis("0.25.72", "dzień tagu v0.25.72", "p1", "0.25.31") + "\n" + wpis("0.25.31", "2026-12-29", "x", "0.25.30")
        nowy, _ = zmiany.uloz(tekst, "0.25.73", {k: WYDANE[k] for k in ("0.25.29", "0.25.30", "0.25.31")})
        self.assertEqual([x["wersja"] for x in wydania.czytaj(nowy)], ["0.25.73", "0.25.31"])

    def test_nie_dokladam_starszych_niz_historia_pliku(self):
        nowy, _ = zmiany.uloz(PLIK, "0.25.71", WYDANE)
        self.assertNotIn("## 0.25.29", nowy)

    def test_brak_wpisu_w_pliku_i_w_tagu(self):
        w = dict(WYDANE, **{"0.25.70": {"data": "2026-12-30", "wpis": None}})
        _, braki = zmiany.uloz(PLIK, "0.25.71", w)
        self.assertEqual(braki, ["0.25.70"])
        self.assertIn("brak wpisu wydanej 0.25.70 (dopisz ręcznie — brak w tagu)", zmiany.sprawdz(PLIK, "0.25.71", w))

    def test_nowa_wersja_przejmuje_wpis_niewydanej_linii(self):
        nowy, _ = zmiany.uloz(PLIK, "0.25.74", WYDANE)
        r = wydania.czytaj(nowy)
        self.assertEqual((r[0]["wersja"], r[0]["data"], r[0]["zakres"], r[0]["jak cofnąć"]),
                         ("0.25.74", "dzień tagu v0.25.74", "karencja oddania", "do 0.25.70 (`SF_KIT_REF=v0.25.70`)"))
        self.assertNotIn("## 0.25.71", nowy)

    def test_zakres_bez_powtorzenia_wydanej(self):
        """Opis zbiorczy linii: po wydaniu 0.25.70 wpis następnej wersji zostaje z samą różnicą (0.25.76)."""
        tekst = GLOWA + wpis("0.25.74", "dzień tagu v0.25.74", "linia nad 0.25.31; plik zmian z tagów", "0.25.31") + \
            "\n" + wpis("0.25.31", "2026-12-29", "profil", "0.25.30")
        r = wydania.czytaj(zmiany.uloz(tekst, "0.25.74", WYDANE)[0])
        self.assertEqual((r[0]["zakres"], r[0]["jak cofnąć"]), ("plik zmian z tagów", "do 0.25.70 (`SF_KIT_REF=v0.25.70`)"))
        # zakres, który NIE zaczyna się od poprzedniego, zostaje w całości
        r = wydania.czytaj(zmiany.uloz(PLIK, "0.25.71", WYDANE)[0])
        self.assertEqual(r[0]["zakres"], "karencja oddania")

    def test_nowa_wersja_po_samych_wydanych_dostaje_szkielet(self):
        tekst = GLOWA + wpis("0.25.31", "2026-12-29", "profil", "0.25.30")
        r = wydania.czytaj(zmiany.uloz(tekst, "0.25.74", WYDANE)[0])
        self.assertEqual((r[0]["wersja"], r[0].get("zakres", ""), r[1]["wersja"]), ("0.25.74", "", "0.25.70"))


class TestSprawdz(unittest.TestCase):
    def test_rozjazdy(self):
        problemy = zmiany.sprawdz(PLIK, "0.25.71", WYDANE)
        self.assertIn("0.25.71: cofnięcie powinno iść do 0.25.70 (najnowszy wydany tag), jest 0.25.31", problemy)
        self.assertIn("brak wpisu wydanej 0.25.70", problemy)

    def test_pierwszy_wpis_i_niewydane(self):
        problemy = zmiany.sprawdz(PLIK, "0.25.72", WYDANE)
        self.assertTrue(any(p.startswith("pierwszy wpis to 0.25.71") for p in problemy), problemy)
        self.assertIn("0.25.71: wpis wersji niewydanej (poza 0.25.72) — nie należy do ZMIANY.md", problemy)

    def test_data_wydanej_z_tagu(self):
        tekst = PLIK.replace("- data: 2026-12-29", "- data: dzień tagu v0.25.31")
        w = {k: WYDANE[k] for k in ("0.25.29", "0.25.30", "0.25.31")}
        self.assertIn("0.25.31: data powinna być datą tagu (2026-12-29), jest „dzień tagu v0.25.31”",
                      zmiany.sprawdz(tekst, "0.25.71", w))

    def test_zgodny_bez_uwag_i_paczka_dzis(self):
        w = {k: WYDANE[k] for k in ("0.25.29", "0.25.30", "0.25.31")}
        self.assertEqual(zmiany.sprawdz(PLIK, "0.25.71", w), [])


def git(*args, cwd):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


@unittest.skipUnless(shutil.which("git") and shutil.which("bash"), "potrzebny git i bash")
class TestWydajIZapis(unittest.TestCase):
    """Atrapa: bare origin z tagami v9.9.0 i v9.9.1 (ten z ZMIANY.md), klon z commitem wydania 9.9.9."""

    def _repo(self, d, zmiany_wydania):
        origin, klon = Path(d) / "origin.git", Path(d) / "klon"
        git("init", "-q", "--bare", str(origin), cwd=d)
        git("init", "-q", "-b", "main", str(klon), cwd=d)
        git("remote", "add", "origin", str(origin), cwd=klon)
        (klon / "ZMIANY.md").write_text(GLOWA + wpis("9.9.0", "2026-01-01", "a", "9.8.0"), encoding="utf-8")
        git("add", "-A", cwd=klon); git("commit", "-q", "-m", "9.9.0", cwd=klon); git("tag", "v9.9.0", cwd=klon)
        (klon / "ZMIANY.md").write_text(GLOWA + wpis("9.9.1", "dzień tagu v9.9.1", "b", "9.9.0") + "\n" +
                                        wpis("9.9.0", "2026-01-01", "a", "9.8.0"), encoding="utf-8")
        git("add", "-A", cwd=klon); git("commit", "-q", "-m", "9.9.1", cwd=klon); git("tag", "v9.9.1", cwd=klon)
        git("push", "-q", "origin", "main", "v9.9.0", "v9.9.1", cwd=klon)
        (klon / "sf_kit").mkdir()
        (klon / "sf_kit" / "__init__.py").write_text('WERSJA = "9.9.9"\n')
        (klon / "install.sh").write_text('REF="${SF_KIT_REF:-v9.9.9}"\n')
        (klon / "ZMIANY.md").write_text(zmiany_wydania, encoding="utf-8")
        git("add", "-A", cwd=klon); git("commit", "-q", "-m", "wydanie", cwd=klon)
        return klon, git("rev-parse", "HEAD", cwd=klon)

    def _wydaj(self, zmiany_wydania):
        with tempfile.TemporaryDirectory() as d:
            klon, sha = self._repo(d, zmiany_wydania)
            r = subprocess.run(["bash", str(KORZEN / "uruchamianie" / "wydaj.sh"), "9.9.9", sha, str(klon)],
                               capture_output=True, text=True, stdin=subprocess.DEVNULL,
                               env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
            return r.returncode, r.stdout + r.stderr

    def test_cofniecie_do_starszego_tagu_stop(self):
        kod, out = self._wydaj(GLOWA + wpis("9.9.9", "dzień tagu v9.9.9", "c", "9.9.0") + "\n" +
                               wpis("9.9.0", "2026-01-01", "a", "9.8.0"))
        self.assertEqual(kod, 1, out)
        self.assertIn("cofnięcie powinno iść do 9.9.1", out)
        self.assertIn("python3 -m sf_kit.zmiany 9.9.9 --zapisz", out)
        self.assertNotIn("brak zgody", out)

    def test_zgodny_idzie_do_zgody(self):
        kod, out = self._wydaj(GLOWA + wpis("9.9.9", "dzień tagu v9.9.9", "c", "9.9.1") + "\n" +
                               wpis("9.9.1", "2026-02-02", "b", "9.9.0") + "\n" + wpis("9.9.0", "2026-01-01", "a", "9.8.0"))
        self.assertIn("ZMIANY.md zgodny z tagami", out)
        self.assertEqual(kod, 1, out)                      # atrapa bez Kita → zatrzymanie na zgodzie
        self.assertIn("brak zgody", out)

    def test_zapisz_naprawia_z_tagu(self):
        with tempfile.TemporaryDirectory() as d:
            klon, _ = self._repo(d, GLOWA + wpis("9.9.9", "dzień tagu v9.9.9", "c", "9.9.0") + "\n" +
                                 wpis("9.9.0", "2026-01-01", "a", "9.8.0"))
            kod = zmiany.main(["9.9.9", "--klon", str(klon), "--zapisz"])
            self.assertEqual(kod, 0)
            r = wydania.czytaj((klon / "ZMIANY.md").read_text(encoding="utf-8"))
            self.assertEqual([x["wersja"] for x in r], ["9.9.9", "9.9.1", "9.9.0"])
            self.assertEqual(r[0]["jak cofnąć"], "do 9.9.1 (`SF_KIT_REF=v9.9.1`)")
            self.assertRegex(r[1]["data"], r"^\d{4}-\d{2}-\d{2}$")
            self.assertEqual(zmiany.main(["9.9.9", "--klon", str(klon), "--sprawdz"]), 0)


if __name__ == "__main__":
    unittest.main()

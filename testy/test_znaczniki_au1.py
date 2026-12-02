"""Znaczniki sekcji Kita nie mogą zjeść tekstu użytkownika (ADVERTPR-1523, AU-1 U1, 0.25.1).

v1.0.0 (02.12.2026) - APro Agents / borys-sf

Czego te testy pilnują — odtworzone w audycie AU-1 02.12:
  · `sf-kit:start` bez `sf-kit:end` (człowiek albo szablon floty skasował koniec): 1. `start --odswiez`
    dopisywał nową sekcję na końcu, 2. kasował WSZYSTKO od starego znacznika do końca nowej sekcji —
    razem z notatkami człowieka; `sf-kit update` odpala to sam we wszystkich zapamiętanych katalogach,
  · ten sam błąd w globalnym AGENTS.md Codexa i Kimi (`instalator_pakietu`),
  · przy niespójnych znacznikach Kit ODMAWIA zapisu (plik zostaje bajt w bajt) i mówi, co poprawić,
  · przed każdą zmianą pliku zostaje kopia `<plik>.sf-kit-bak`.

Uruchomienie: `python3 -m unittest discover -s testy </dev/null`
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import codex_pakiet, instalator_pakietu, pakiet, sekcja, start  # noqa: E402

README = Path("/opt/sf-kit/README.md")
NOTATKI = "## Moje notatki\n\nNie kasuj mnie.\n"


def _przygotuj(katalog, slug="formarketing"):
    return start.przygotuj(katalog, org_slug=slug, org_nazwa="ForMarketing", readme=README, agent=None)


class TestStartOsieroconyZnacznik(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.k = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _osierocony(self):
        """CLAUDE.md po ręcznym skasowaniu `sf-kit:end` i z notatkami człowieka pod spodem."""
        _przygotuj(self.k)
        plik = self.k / "CLAUDE.md"
        tresc = plik.read_text(encoding="utf-8").replace(start.ZNACZNIK_KONIEC, "")
        plik.write_text(tresc + "\n" + NOTATKI, encoding="utf-8")
        return plik

    def test_dwa_odswiezenia_nie_kasuja_notatek(self):
        """Scenariusz z audytu: dwa razy `start --odswiez` — notatki muszą przeżyć."""
        plik = self._osierocony()
        _przygotuj(self.k, slug="nowa")
        _przygotuj(self.k, slug="nowa")
        self.assertIn(NOTATKI, plik.read_text(encoding="utf-8"))

    def test_odmowa_zostawia_plik_bajt_w_bajt_i_mowi_co_poprawic(self):
        plik = self._osierocony()
        przed = plik.read_bytes()
        raport = "\n".join(_przygotuj(self.k, slug="nowa"))
        self.assertEqual(plik.read_bytes(), przed)
        self.assertIn("NIE ZMIENIONY", raport)
        self.assertIn("sf-kit:end", raport)
        self.assertFalse((self.k / "CLAUDE.md.sf-kit-bak").exists())

    def test_drugi_plik_dalej_sie_odswieza(self):
        """Odmowa dotyczy pliku z niespójnymi znacznikami, nie całego `start`."""
        self._osierocony()
        _przygotuj(self.k, slug="nowa")
        self.assertIn("--org nowa", (self.k / "AGENTS.md").read_text(encoding="utf-8"))

    def test_zdublowana_sekcja_to_odmowa(self):
        _przygotuj(self.k)
        plik = self.k / "CLAUDE.md"
        tresc = plik.read_text(encoding="utf-8")
        plik.write_text(tresc + "\n" + NOTATKI + "\n" + tresc, encoding="utf-8")
        przed = plik.read_bytes()
        _przygotuj(self.k, slug="nowa")
        self.assertEqual(plik.read_bytes(), przed)

    def test_sam_koniec_bez_poczatku_to_odmowa(self):
        plik = self.k / "CLAUDE.md"
        plik.write_text(NOTATKI + start.ZNACZNIK_KONIEC + "\n", encoding="utf-8")
        przed = plik.read_bytes()
        _przygotuj(self.k)
        self.assertEqual(plik.read_bytes(), przed)

    def test_kopia_przed_zmiana(self):
        _przygotuj(self.k, slug="stara")
        plik = self.k / "CLAUDE.md"
        stara = plik.read_bytes()
        _przygotuj(self.k, slug="nowa")
        self.assertEqual((self.k / "CLAUDE.md.sf-kit-bak").read_bytes(), stara)
        self.assertIn("--org nowa", plik.read_text(encoding="utf-8"))

    def test_bez_zmiany_bez_kopii(self):
        _przygotuj(self.k)
        _przygotuj(self.k)
        self.assertFalse((self.k / "CLAUDE.md.sf-kit-bak").exists())

    def test_ma_sekcje_widzi_osierocony_i_odswiezenie_go_zglasza(self):
        """`update` musi trafić w taki katalog i powiedzieć człowiekowi, a nie przemilczeć."""
        self._osierocony()
        self.assertTrue(start.ma_sekcje(self.k))


class TestWstawSekcje(unittest.TestCase):
    S, K = "<!-- a:start -->", "<!-- a:end -->"

    def _sekcja(self, t="nowa"):
        return f"{self.S}\n{t}\n{self.K}\n"

    def test_spojne_podmienia(self):
        stary = "x\n" + self._sekcja("stara") + "y\n"
        self.assertEqual(sekcja.wstaw(stary, self._sekcja(), self.S, self.K), "x\n" + self._sekcja() + "y\n")

    def test_brak_znacznikow_dopisuje(self):
        self.assertEqual(sekcja.wstaw("x\n", self._sekcja(), self.S, self.K), "x\n\n" + self._sekcja())

    def test_niespojne(self):
        for stary in (f"{self.S}\nx\n", f"x\n{self.K}\n", f"{self.K}\n{self.S}\n",
                      self._sekcja() + self._sekcja(), f"{self.S}\n{self._sekcja()}"):
            with self.subTest(stary=stary), self.assertRaises(sekcja.NiespojneZnaczniki):
                sekcja.wstaw(stary, self._sekcja(), self.S, self.K)


class TestPakietCodexOsieroconyZnacznik(unittest.TestCase):
    """Globalny `~/.codex/AGENTS.md` (i Kimi — ten sam instalator)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dom = Path(self._tmp.name)
        self.plik = self.dom / "AGENTS.md"
        self.cel = instalator_pakietu.Cel(
            nazwa="Codex", zrodlo=pakiet.KORZEN / pakiet.KATALOG_CODEX, plik_instrukcji=lambda: self.plik,
            katalog_skilli=lambda: self.dom / "skills", start=pakiet.CODEX_START,
            koniec=pakiet.CODEX_KONIEC, podpowiedz="")

    def tearDown(self):
        self._tmp.cleanup()

    def test_dwie_instalacje_nie_kasuja_notatek(self):
        ok, _ = instalator_pakietu.zainstaluj(self.cel)
        self.assertTrue(ok)
        tresc = self.plik.read_text(encoding="utf-8").replace(pakiet.CODEX_KONIEC, "")
        self.plik.write_text(tresc + "\n" + NOTATKI, encoding="utf-8")
        przed = self.plik.read_bytes()
        ok1, raport = instalator_pakietu.zainstaluj(self.cel)
        instalator_pakietu.zainstaluj(self.cel)
        self.assertIn(NOTATKI, self.plik.read_text(encoding="utf-8"))
        self.assertEqual(self.plik.read_bytes(), przed)
        self.assertFalse(ok1)
        self.assertIn("NIE ZMIENIONY", "\n".join(raport))

    def test_kopia_przed_zmiana(self):
        self.plik.write_text(NOTATKI, encoding="utf-8")
        instalator_pakietu.zainstaluj(self.cel)
        self.assertEqual(Path(str(self.plik) + ".sf-kit-bak").read_text(encoding="utf-8"), NOTATKI)
        self.assertIn(NOTATKI, self.plik.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

"""P12 (ADVERTPR-1775, decyzja Agaty po audycie ignacego): jedna linia „skąd najnowszy Kit” w pomocy update, AGENT.md, README.

v1.0.0 (25.12.2026) - APro Agents / ireneusz-localhost

Źródłem wydań jest SF (`sf-kit update`), nie git origin — `main` w repozytorium bywa starsze od wydania (25.12: 0.25.14
przy wydaniach do 0.25.28), a agent, który budował od origin, zdublował gotową pracę.
"""
import contextlib
import io
import unittest
from pathlib import Path

from sf_kit import cli, przeglad

LINIA = "Najnowszy Kit: `sf-kit update` (wydanie wskazane przez SF; `--check` pokazuje wersje)"
KORZEN = Path(cli.__file__).resolve().parent.parent


class TestLiniaP12(unittest.TestCase):
    def test_pomoc_update(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            cli.main(["update", "--help"])
        tekst = " ".join(out.getvalue().split())
        self.assertIn(LINIA, tekst)
        self.assertIn("nie git origin", tekst)

    def test_agent_md_i_readme(self):
        md = przeglad.czytaj_agent_md(KORZEN / "AGENT.md")
        sekcja = " ".join("\n".join(tr for _, tr in przeglad.temat(md, "Aktualizacje Kita")).split())
        self.assertIn(LINIA, sekcja)
        self.assertIn(LINIA, " ".join((KORZEN / "README.md").read_text(encoding="utf-8").split()))


if __name__ == "__main__":
    unittest.main()

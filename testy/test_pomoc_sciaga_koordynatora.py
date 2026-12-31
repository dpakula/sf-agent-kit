"""Pomoc koordynatora: lista zadań sprawy przed `zlec` i „GO wydania = decyzja z SHA” (31.12.2026, zadanie da4d8ae2).

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost

Luka: koordynator nie znalazł `sf-kit zadania <sprawa>` (jest od 0.22) i nie wiedział, że `wydaj.sh` wymaga decyzji
w SF z SHA w tytule (GO we wpisie albo w dzienniku nie wystarcza). Pilnuję, żeby oba hasła były w pomocy.

CZEGO PILNUJĘ
═════════════
1. `sf-kit pomoc --tematy` ma temat „Ściąga koordynatora”, a `sf-kit pomoc "Ściąga koordynatora"` pokazuje: listę zadań
   sprawy (`zadania <sprawa>`, `sprawa … --zadania`), dubel przy `zlec`, GO = decyzja z SHA i `wydania --sprawdz-go`.
2. § 10q zaczyna się od ostrzeżenia, że GO we wpisie / w dzienniku nie jest zgodą dla skryptów.
3. `sf-kit zlec --help` odsyła do listy zadań sprawy i do ściągi.
"""
from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli  # noqa: E402

AGENT_MD = (Path(__file__).resolve().parents[1] / "AGENT.md").read_text(encoding="utf-8")


def _wolaj(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            kod = cli.main(argv)
        except SystemExit as e:
            kod = e.code
    return kod, out.getvalue() + err.getvalue()


class TestSciaga(unittest.TestCase):
    def test_temat_w_spisie(self):
        _, wyj = _wolaj(["pomoc", "--tematy"])
        self.assertIn("Ściąga koordynatora", wyj)

    def test_tresc_tematu(self):
        _, wyj = _wolaj(["pomoc", "Ściąga koordynatora"])
        for t in ("sf-kit zadania ABC-12", "sprawa ABC-12 --zadania", "UWAGA (dubel?)", "decyzja w SF z SHA w tytule",
                  "wydania --sprawdz-go", "--opcja A=GO", "wydania_konta_go"):
            self.assertIn(t, wyj)

    def test_ostrzezenie_w_10q(self):
        sekcja = AGENT_MD.split("### 10q.", 1)[1][:900]
        self.assertIn("Najczęstsza pomyłka:", sekcja)
        self.assertIn("nie jest zgodą dla skryptów", sekcja)

    def test_zlec_help_odsyla(self):
        _, wyj = _wolaj(["zlec", "--help"])
        self.assertIn("sf-kit zadania <sprawa>", wyj)
        self.assertIn("Ściąga koordynatora", wyj)


if __name__ == "__main__":
    unittest.main()

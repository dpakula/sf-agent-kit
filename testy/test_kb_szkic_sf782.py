"""Kit: uwaga o widoczności szkiców Bazy wiedzy — TYMCZASOWE, do wdrożenia SF-782.

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

USUNĄĆ po wydaniu SF-782 na PROD: ten plik, `cli.UWAGA_SZKIC_KB` (i jej wydruk w `_kb_po_zapisie`) oraz zdanie
w AGENT.md §10t (punkt „Status”).

CZEGO PILNUJĘ
1. Odczyt po zapisie `kb dodaj|edytuj`: szkic = uwaga, że widzą go wszyscy członkowie Organizacji, także
   klienci-członkowie; opublikowany dokument — bez uwagi.
2. AGENT.md §10t ma to samo zdanie, bez numeru sprawy (paczka publiczna).
Tylko atrapy — bez sieci i bez pęku kluczy.
"""
from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

KORZEN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KORZEN))

from sf_kit import cli, przeglad  # noqa: E402


class TestSzkicKb(unittest.TestCase):
    def _po_zapisie(self, status):
        """Odczyt po zapisie (`_kb_po_zapisie`, wspólny dla `kb dodaj` i `kb edytuj`) z atrapą klienta."""
        po = {"id": "d1", "title": "T", "status": status, "kind": "tech_spec", "body": "x"}
        klient = mock.Mock(spec=["dokument_kb"])
        klient.dokument_kb.return_value = po
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            kod = cli._kb_po_zapisie(klient, "d1", {"title": "T", "status": status}, co="Dodane", json_=False)
        return kod, out.getvalue()

    def test_uwaga_tylko_przy_szkicu(self):
        kod, out = self._po_zapisie("draft")
        self.assertEqual(kod, 0)
        self.assertIn(f"uwaga: {cli.UWAGA_SZKIC_KB}", out)
        kod, out = self._po_zapisie("published")
        self.assertEqual(kod, 0)
        self.assertNotIn("klienci-członkowie", out)

    def test_uwaga_w_kodzie_i_pomocy(self):
        self.assertIn("także klienci-członkowie", cli.UWAGA_SZKIC_KB)
        sekcja = przeglad.temat((KORZEN / "AGENT.md").read_text(encoding="utf-8"), "Zapis Bazy wiedzy")[0][1]
        self.assertIn("widzą dziś wszyscy członkowie Organizacji, także klienci-członkowie", sekcja)
        self.assertNotIn("SF-782", sekcja)


if __name__ == "__main__":
    unittest.main()

"""`sf-kit zadanie <8 znaków id>` (ADVERTPR-1602, błąd z „ostatniego nieudanego polecenia”).

v1.0 (14.12.2026) - APro Agents / ireneusz

10.12 Agata: `sf-kit zadanie 331ee960` → „Nie znalazłem zadania”. Listy pokazują 8 znaków id, a `zadanie` brało tylko
pełne uuid albo external_id. Teraz skrót ≥ 8 znaków szuka w kolejce Organizacji (jak `odbierz`, SF-656).
"""
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli  # noqa: E402

PELNE = "331ee960-1111-4111-8111-111111111111"


def _klient(zadania):
    k = mock.Mock()
    k.organizacja = "org-dom"
    k.moje_zadania.return_value = []

    def lista(*, status, limit, offset):
        pozycje = [z for z in zadania if z["status"] == status][offset:offset + limit]
        return {"items": pozycje, "total": len([z for z in zadania if z["status"] == status])}
    k.zadania.side_effect = lista
    return k


def _uruchom(argv, k):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli, "_klient", return_value=k), \
            mock.patch.object(cli, "_tozsamosc", return_value=SimpleNamespace(z_nadaniami=[])), \
            mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="agata")), \
            redirect_stdout(out), redirect_stderr(err):
        args = cli.zbuduj_parser().parse_args(argv)
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


class TestSkrot(unittest.TestCase):
    def test_osiem_znakow_znajduje(self):
        k = _klient([{"id": PELNE, "external_id": "kickoff:x.md", "status": "in_progress", "title": "T"}])
        kod, out, err = _uruchom(["zadanie", "331ee960"], k)
        self.assertEqual(kod, 0, err)
        self.assertIn(PELNE, out)

    def test_niejednoznaczny_odmowa(self):
        k = _klient([{"id": PELNE, "external_id": "a", "status": "queued"},
                     {"id": "331ee960-2222-4222-8222-222222222222", "external_id": "b", "status": "queued"}])
        kod, _, err = _uruchom(["zadanie", "331ee960"], k)
        self.assertEqual(kod, 2)
        self.assertIn("pasuje do 2 zadań", err)

    def test_za_krotki_nie_jest_skrotem(self):
        k = _klient([{"id": PELNE, "external_id": "a", "status": "queued"}])
        kod, _, err = _uruchom(["zadanie", "331ee9"], k)
        self.assertEqual(kod, 1)
        k.zadania.assert_not_called()


if __name__ == "__main__":
    unittest.main()

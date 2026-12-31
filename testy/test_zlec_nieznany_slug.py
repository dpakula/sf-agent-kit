"""`sf-kit zlec` z nieznanym `--agent-slug`: kod 2, Organizacja w zdaniu, podpowiedzi slugów też w JSON (31.12.2026).

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost (zadanie 2fea23df, ADVERTPR-1790)

Zgłoszenie: `sf-kit --org klient-b zlec --agent-slug seweryn …` „nic nie wypisał i nie założył zadania” (slug:
seweryn-localhost). Na 0.25.85 odmowa z podpowiedzią była, ale bez nazwy Organizacji, a w `--json` podpowiedź siedziała
tylko w zdaniu — skrypt czytający z JSON samo `task_id` nie pokazywał nic. `zlec --decyzja` z nieznanym slugiem kończył
się śladem wyjątku (`Odmowa` poza `try`).

CZEGO PILNUJĘ
═════════════
1. `zlec`: kod 2, „W Organizacji klient-b nie ma agenta „seweryn”. Może: seweryn-localhost, seweryn-sklep,
   seweryn-watcher?”, zadania nie zakłada; `--json`: `ok: false`, `kod: 2`, `podobne` = lista slugów.
2. Slug bez podobnych: kod 2, bez „Może”, bez pola `podobne` w JSON.
3. `zlec --decyzja --agent-slug <nieznany>`: kod 2 z tym samym zdaniem, bez wyjątku i bez bloku.
4. `nawyki.blad` z pustymi polami dodatkowymi — kształt JSON jak dotąd.
Tylko atrapy — bez sieci i bez pęku kluczy.
"""
from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, nawyki  # noqa: E402

SLUGI = ["seweryn-localhost", "seweryn-sklep", "seweryn-watcher", "inny-agent"]


class _K:
    def __init__(self):
        self.zalozone = []

    def agenci(self):
        return [{"user_id": f"u{i}", "agent_slug": s, "full_name": s, "email": f"{s}@x.test"} for i, s in enumerate(SLUGI)]

    def zaloz_zadanie(self, **k):
        self.zalozone.append(k)
        return {"id": "t1"}


def _uruchom(argv, klient):
    args = cli.zbuduj_parser().parse_args(argv)
    out, err = io.StringIO(), io.StringIO()
    org = SimpleNamespace(slug="klient-b")
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="ag", adres="https://x")), \
            mock.patch.object(cli, "_koordynator", return_value=(klient, org)), \
            mock.patch.object(cli, "_klient_dla_zapisu", return_value=(klient, org)), \
            mock.patch.object(cli.konsola, "zaloz_blok", side_effect=AssertionError("blok nie powinien powstać")), \
            redirect_stdout(out), redirect_stderr(err):
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


ZLEC = ["zlec", "--tytul", "T", "--sprawa", "ABC-1", "--tresc", "x", "--szacunek-h", "1"]


class TestZlec(unittest.TestCase):
    def test_nieznany_slug_kod_2_z_organizacja_i_podpowiedzia(self):
        k = _K()
        kod, out, err = _uruchom(ZLEC + ["--agent-slug", "seweryn"], k)
        self.assertEqual(kod, 2)
        self.assertIn("W Organizacji klient-b nie ma agenta „seweryn”. Może: seweryn-localhost, seweryn-sklep, "
                      "seweryn-watcher?", err)
        self.assertEqual(k.zalozone, [])
        self.assertEqual(out, "")

    def test_json_z_podobnymi(self):
        kod, out, _ = _uruchom(ZLEC + ["--agent-slug", "seweryn", "--json"], _K())
        dane = json.loads(out)
        self.assertEqual((kod, dane["ok"], dane["kod"]), (2, False, 2))
        self.assertEqual(dane["podobne"], ["seweryn-localhost", "seweryn-sklep", "seweryn-watcher"])
        self.assertIn("W Organizacji klient-b", dane["blad"])

    def test_bez_podobnych(self):
        kod, out, err = _uruchom(ZLEC + ["--agent-slug", "zupelnie-obcy", "--json"], _K())
        self.assertEqual(kod, 2)
        self.assertNotIn("Może:", err)
        self.assertNotIn("podobne", json.loads(out))

    def test_znany_slug_zaklada(self):
        k = _K()
        with mock.patch.object(cli.asystent, "znajdz_sprawe", return_value={"id": "s1", "ticket_number": 1}), \
                mock.patch.object(cli.koordynator, "sprawdz_sprawe_dla_wykonawcy"), \
                mock.patch.object(cli.koordynator, "ostrzezenia_dostepu", return_value=[]):
            k.lustro_agentow = lambda: []
            k.komentarz_zadania = lambda *a, **kw: None
            k.bramka = None
            kod, _, err = _uruchom(ZLEC + ["--agent-slug", "seweryn-localhost"], k)
        self.assertEqual(kod, 0, err)
        self.assertEqual(k.zalozone[0]["agent_id"], "u0")


class TestDecyzja(unittest.TestCase):
    def test_nieznany_slug_bez_wyjatku(self):
        argv = ["zlec", "--decyzja", "--tytul", "Czy?", "--sprawa", "ABC-1", "--tresc", "Czy?", "--agent-slug", "seweryn",
                "--opcja", "A=Tak", "--opcja", "B=Nie", "--json"]
        kod, out, err = _uruchom(argv, _K())
        self.assertEqual(kod, 2, err)
        self.assertIn("W Organizacji klient-b nie ma agenta „seweryn”", err)
        self.assertEqual(json.loads(out)["podobne"], ["seweryn-localhost", "seweryn-sklep", "seweryn-watcher"])


class TestNawykiBlad(unittest.TestCase):
    def test_puste_pola_pomijane(self):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            self.assertEqual(nawyki.blad(SimpleNamespace(json=True), "x", 2, podobne=[]), 2)
        self.assertEqual(sorted(json.loads(out.getvalue())), ["blad", "http", "kod", "ok"])


if __name__ == "__main__":
    unittest.main()

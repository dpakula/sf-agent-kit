"""Lista zadań sprawy pod `sprawa X --zadania` i ostrzeżenie o dublu przy `zlec` (31.12.2026, zadanie 3c0d0937).

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost

Luka z 31.12: koordynator przed `zlec` szukał dubla w `zadania-org --json` — lista zadań sprawy jest od 0.22
(`zadania <sprawa>`), ale nie przy karcie sprawy i bez żadnej podpowiedzi przy zlecaniu.

CZEGO PILNUJĘ
═════════════
1. `sprawa X --zadania` woła tę samą funkcję co `zadania X` (sprawa, Organizacja, --json przekazane; bez filtrów).
2. `koordynator.dublety_zlecenia`: otwarte (queued/in_progress/on_hold) zadanie TEGO SAMEGO wykonawcy o TYM SAMYM tytule
   (bez wielkości liter i nadmiarowych odstępów); zamknięte, inny wykonawca, inny tytuł = nie dubel.
3. `zlec`: dubel = jedna linia „UWAGA (dubel?)” z id i podpowiedzią `zadania <sprawa>`, zadanie i tak powstaje
   (decyduje zlecający); błąd odczytu listy = bez ostrzeżenia, zlecenie idzie.
Tylko atrapy — bez sieci i bez pęku kluczy.
"""
from __future__ import annotations

import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, koordynator  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402


def _z(i, status, slug, tytul):
    return {"id": f"t{i}", "status": status, "assigned_agent_slug": slug, "title": tytul}


class TestDublety(unittest.TestCase):
    def test_reguly(self):
        lista = [_z(1, "queued", "ag", "Bramka  Kita X"), _z(2, "completed", "ag", "Bramka Kita X"),
                 _z(3, "in_progress", "inny", "Bramka Kita X"), _z(4, "on_hold", "ag", "Bramka Kita Y"),
                 _z(5, "in_progress", "ag", "bramka kita x")]
        self.assertEqual([z["id"] for z in koordynator.dublety_zlecenia(lista, tytul="Bramka Kita X", slug="ag")],
                         ["t1", "t5"])
        self.assertEqual(koordynator.dublety_zlecenia(lista, tytul="", slug="ag"), [])
        self.assertEqual(koordynator.dublety_zlecenia(lista, tytul="Bramka Kita X", slug=None), [])
        self.assertEqual(koordynator.dublety_zlecenia(None, tytul="x", slug="ag"), [])


class _K:
    def __init__(self, zadania=None, blad=None):
        self.zadania, self.blad, self.zalozone = zadania or [], blad, []
        self.bramka = None

    def agenci(self):
        return [{"user_id": "u1", "agent_slug": "ag", "full_name": "ag", "email": "ag@x.test"}]

    def lustro_agentow(self):
        return []

    def zadania_sprawy_stronami(self, ticket_id):
        if self.blad:
            raise self.blad
        return {"zadania": self.zadania, "razem": len(self.zadania), "kompletne": True}

    def zaloz_zadanie(self, **k):
        self.zalozone.append(k)
        return {"id": "nowe", "external_id": "x-1"}

    def komentarz_zadania(self, *a, **k):
        return {}


def _zlec(klient, tytul="Bramka Kita X"):
    args = cli.zbuduj_parser().parse_args(["zlec", "--tytul", tytul, "--agent-slug", "ag", "--sprawa", "ABC-1",
                                           "--tresc", "x", "--szacunek-h", "1"])
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="ko", adres="https://x")), \
            mock.patch.object(cli, "_koordynator", return_value=(klient, SimpleNamespace(slug="org-a"))), \
            mock.patch.object(cli.asystent, "znajdz_sprawe", return_value={"id": "s1", "ticket_number": 1}), \
            mock.patch.object(cli.koordynator, "sprawdz_sprawe_dla_wykonawcy"), \
            mock.patch.object(cli.koordynator, "ostrzezenia_dostepu", return_value=[]), \
            mock.patch.object(cli, "_jak_wolac", return_value="sf-kit"), \
            redirect_stdout(out), redirect_stderr(err):
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


class TestZlecDubel(unittest.TestCase):
    def test_dubel_ostrzega_ale_zaklada(self):
        k = _K([_z(7, "in_progress", "ag", "bramka kita x")])
        kod, _, err = _zlec(k)
        self.assertEqual(kod, 0, err)
        self.assertEqual(len(k.zalozone), 1)
        self.assertIn("UWAGA (dubel?)", err)
        self.assertIn("id t7", err)
        self.assertIn("sf-kit zadania ABC-1", err)

    def test_bez_dubla_cisza(self):
        k = _K([_z(7, "completed", "ag", "Bramka Kita X"), _z(8, "queued", "inny", "Bramka Kita X")])
        kod, _, err = _zlec(k)
        self.assertEqual((kod, len(k.zalozone)), (0, 1))
        self.assertNotIn("dubel", err)

    def test_blad_odczytu_nie_zatrzymuje(self):
        k = _K(blad=BladAPI("serwer", kod=500))
        kod, _, err = _zlec(k)
        self.assertEqual((kod, len(k.zalozone)), (0, 1))
        self.assertNotIn("dubel", err)


class TestSprawaZadania(unittest.TestCase):
    def test_alias(self):
        args = cli.zbuduj_parser().parse_args(["--org", "org-a", "sprawa", "ABC-1", "--zadania", "--json"])
        zlapane = {}

        def _zadania(ns):
            zlapane.update(vars(ns))
            return 0
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="ko", adres="https://x")), \
                mock.patch.object(cli, "polecenie_zadania", side_effect=_zadania), \
                mock.patch.object(cli, "_klient", side_effect=AssertionError("karta sprawy nie powinna być czytana")):
            self.assertEqual(args.funkcja(args), 0)
        self.assertEqual((zlapane["sprawa"], zlapane["org"], zlapane["json"]), ("ABC-1", "org-a", True))
        self.assertEqual((zlapane["status"], zlapane["agent_slug"], zlapane["pelne"]), (None, None, False))


if __name__ == "__main__":
    unittest.main()

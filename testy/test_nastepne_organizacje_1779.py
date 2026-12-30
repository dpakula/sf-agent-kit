"""ADVERTPR-1779: `sf-kit nastepne` mówi, w których Organizacjach patrzył i które pominął bez nadań (30.12.2026).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

Zgłoszenie 25.12: agent widział „Kolejka pusta (1 Organizacji)”, a zadania leżały w drugiej Organizacji — tej, w której
jego klucz nie miał nadań. Kit czyta tylko Organizacje z nadaniami (odczyt kolejki bez nich i tak by odmówił), ale
nie mówił, że jakąś pominął.

CZEGO PILNUJĘ
═════════════
1. Pusta kolejka: zdanie wymienia przejrzane Organizacje po slugach i pominięte bez nadań z podpowiedzią `whoami`;
   `--json` ma `organizacje` i `bez_nadan`. Bez Organizacji pominiętych — bez dopisku.
2. `--org X`, gdzie klucz nie ma nadań: jasne zdanie i `powod: bez_nadan` (nie „Kolejka pusta, 0 Organizacji”);
   `--org` nieznanej Organizacji: `powod: brak_organizacji`. Kolejki nie czytamy.
Tylko atrapy — bez sieci i bez pęku kluczy.
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli  # noqa: E402
from sf_kit.tozsamosc import Organizacja, Tozsamosc  # noqa: E402


class _Klient:
    def __init__(self):
        self.czytane = []

    def w_organizacji(self, uuid):
        self.czytane.append(uuid)
        return self

    def moje_zadania(self, *, slug, status="queued"):
        return []


class TestOrganizacje(unittest.TestCase):
    def setUp(self):
        kat = tempfile.mkdtemp()
        self.konf = SimpleNamespace(slug="ag", tryb="kolejka", rejestr_floty=str(Path(kat) / "brak.json"),
                                    tempo_katalog=kat, adres="https://sf.test")
        self.orgi = [Organizacja("u1", "advertpro-co", "ADVERTpro.co", uprawnienia=["tasks:own"]),
                     Organizacja("u2", "klient-a", "Klient A", uprawnienia=[])]

    def _uruchom(self, **flagi):
        k = _Klient()
        args = SimpleNamespace(**{"po_end_task": False, "sucho": True, "mimo_to": False, "json": False,
                                  "org": None, **flagi})
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=self.konf), \
                mock.patch.object(cli, "_klient_bez_organizacji", return_value=k), \
                mock.patch.object(cli, "_tozsamosc", return_value=Tozsamosc("A", "agent", "sk", "user", False,
                                                                           self.orgi)), \
                mock.patch.object(cli, "_zalegle_agenta", return_value=([], None, None)), \
                redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_nastepne(args)
        return kod, out.getvalue(), k

    def test_pusta_kolejka_wymienia_pominiete(self):
        kod, out, k = self._uruchom()
        self.assertEqual(kod, 0)
        self.assertIn("1 Organizacji: advertpro-co", out)
        self.assertIn("pominięte, bo klucz nie ma w nich nadań: klient-a", out)
        self.assertIn("sf-kit whoami", out)
        self.assertEqual(k.czytane, ["u1"])                     # Organizacji bez nadań nie czytamy

    def test_json(self):
        _, out, _ = self._uruchom(json=True)
        dane = json.loads(out)
        self.assertEqual(dane["powod"], "pusta")
        self.assertEqual(dane["organizacje"], ["advertpro-co"])
        self.assertEqual(dane["bez_nadan"], ["klient-a"])

    def test_bez_pominietych_bez_dopisku(self):
        self.orgi = self.orgi[:1]
        _, out, _ = self._uruchom()
        self.assertIn("(1 Organizacji: advertpro-co).", out)
        self.assertNotIn("pominięte", out)

    def test_org_bez_nadan(self):
        kod, out, k = self._uruchom(org="klient-a", json=True)
        self.assertEqual(kod, 0)
        dane = json.loads(out)
        self.assertEqual(dane["powod"], "bez_nadan")
        self.assertIn("nie ma nadań", dane["podjete"] or out)
        self.assertEqual(k.czytane, [])

    def test_org_nieznana(self):
        _, out, k = self._uruchom(org="nie-ma")
        self.assertIn("nie jesteś członkiem", out)
        self.assertEqual(k.czytane, [])
        self.assertEqual(json.loads(self._uruchom(org="nie-ma", json=True)[1])["powod"], "brak_organizacji")


if __name__ == "__main__":
    unittest.main()

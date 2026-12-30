"""ADVERTPR-1790 (tymczasowo): `sf-kit nastepne` bierze najpierw zadania z toru agenta — ustawienie `tory` (30.12.2026).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost · decyzja Agaty 30.12 (wariant tymczasowy, do floty z torem statku)

Zgłoszenie 27.12: k-general dostał najstarsze high z całej kolejki (Project English, Kalisz) zamiast toru 1601/1420.
Tor statku żyje w trasach floty, których na PROD nie ma — do tego czasu tor podaje ustawienie lokalne `tory`.

CZEGO PILNUJĘ
═════════════
1. `najpierw_tory`: zadania spraw toru (po `ticket_ref` bez wielkości liter albo po `ticket_id`) na czoło, obie grupy
   w kolejności wejścia (stabilnie); puste/spacje/przecinki = bez zmian.
2. `nastepne` (atrapa) z `tory=ADVERTPR-1601`: bierze zadanie toru, choć poza torem jest zadanie o wyższym priorytecie;
   bez ustawienia — zwykła kolejność (wyższy priorytet).
Tylko atrapy — bez sieci i bez pęku kluczy.
"""
from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sf_kit import cli, kolejka  # noqa: E402
from sf_kit.tozsamosc import Organizacja, Tozsamosc  # noqa: E402
from test_martwe_771 import _KlientNastepne, ext_z, iso, karta  # noqa: E402


def _z(i, sprawa, ref, prio="medium"):
    return {"id": f"t-{i}", "external_id": ext_z(1, f"zad{i}"), "title": f"Zadanie {i}", "status": "queued",
            "priority": prio, "ticket_id": sprawa, "ticket_ref": ref, "version": 1, "created_at": iso(1 + i / 100)}


class TestNajpierwTory(unittest.TestCase):
    def test_kolejnosc(self):
        a, b, c, d = _z(1, "s-x", "PE-7"), _z(2, "s-1601", "ADVERTPR-1601"), _z(3, "s-y", "KAL-962"), \
            _z(4, "s-1420", "ADVERTPR-1420")
        self.assertEqual([z["id"] for z in kolejka.najpierw_tory([a, b, c, d], "advertpr-1601, s-1420")],
                         ["t-2", "t-4", "t-1", "t-3"])
        self.assertEqual([z["id"] for z in kolejka.najpierw_tory([a, b, c, d], " ,  ")], ["t-1", "t-2", "t-3", "t-4"])
        self.assertEqual([z["id"] for z in kolejka.najpierw_tory([a, b], None)], ["t-1", "t-2"])
        self.assertEqual(kolejka.najpierw_tory([], "ADVERTPR-1601"), [])


class TestNastepneTory(unittest.TestCase):
    def setUp(self):
        self.kat = Path(tempfile.mkdtemp())
        self.orgi = [Organizacja("u1", "advertpro-co", "ADVERTpro.co", uprawnienia=["a", "b", "c"])]
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc)
        cli._tozsamosc = lambda kl: Tozsamosc("A", "agent", "sk", "user", False, self.orgi)

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc = self._stare

    def _uruchom(self, tory):
        konf = SimpleNamespace(slug="ag", tryb="kolejka", rejestr_floty=str(self.kat / "brak.json"),
                               tempo_katalog=str(self.kat), adres="https://sf.test", tory=tory)
        cli.konfiguracja.wczytaj = lambda: konf
        obce = _z(1, "s-pe", "PE-7", prio="high")
        toru = _z(2, "s-1601", "ADVERTPR-1601", prio="medium")
        kl = _KlientNastepne([obce, toru], {"s-pe": karta("open", wpisy=[iso(1)], prefiks="PE", numer=7),
                                            "s-1601": karta("open", wpisy=[iso(1)], prefiks="ADVERTPR", numer=1601)})
        cli._klient_bez_organizacji = lambda k: kl
        args = SimpleNamespace(po_end_task=False, sucho=False, mimo_to=False, json=False, org=None)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_nastepne(args)
        return kod, kl, err.getvalue()

    def test_tor_przed_wyzszym_priorytetem(self):
        kod, kl, err = self._uruchom("ADVERTPR-1601")
        self.assertEqual(kod, 0, err)
        self.assertEqual(kl.statusy, ["t-2"])

    def test_bez_toru_zwykla_kolejnosc(self):
        kod, kl, err = self._uruchom("")
        self.assertEqual(kod, 0, err)
        self.assertEqual(kl.statusy, ["t-1"])



class TestSeparatoryTorow(unittest.TestCase):
    def test_przecinek_srednik_i_odstep(self):
        from sf_kit import kolejka
        z = [{"ticket_ref": "C-3"}, {"ticket_ref": "A-1"}, {"ticket_ref": "B-2"}]
        for tory in ("A-1,B-2", "A-1; B-2", "a-1 b-2"):
            self.assertEqual([x["ticket_ref"] for x in kolejka.najpierw_tory(z, tory)], ["A-1", "B-2", "C-3"], tory)

if __name__ == "__main__":
    unittest.main()

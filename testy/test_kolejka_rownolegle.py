"""`kolejka --do-wziecia` szybciej: kontrole zadań równolegle (`kolejka.czy_biore_wiele`, `SF_KIT_ROWNOLEGLE`).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost · akcept koordynatora 30.12 (zadanie 2)

POMIAR (advertpro-co, tylko odczyt, 30.12): po kolei 28–37 s, 3 wątki 11–12 s, 6 wątków 14–16 s (SF przy większej
równoległości sam zwalnia) → domyślnie 3.

CZEGO PILNUJĘ
1. Wynik i KOLEJNOŚĆ jak przy sprawdzaniu po kolei (także gdy kontrole kończą się w innej kolejności).
2. Równolegle naprawdę szybciej (atrapa z opóźnieniem jak SF).
3. Błąd jednej kontroli nie wywraca reszty: „nie sprawdziłem (…)” = rodzaj „nieczytelne”, ostrożnie nie biorę.
4. `SF_KIT_ROWNOLEGLE`: domyślnie 3, zakres 1–16, zła wartość = 3; 1 = po kolei.
5. CLI `kolejka --do-wziecia`: ten sam wypis przy 1 i 3 wątkach.
"""
import io
import os
import random
import sys
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, kolejka  # noqa: E402

TERAZ = datetime.now(timezone.utc).isoformat()


def zad(i):
    return {"id": f"z{i}", "external_id": f"zad-{i}", "title": f"Zadanie {i}", "status": "queued",
            "assigned_agent_slug": "ag", "ticket_id": None}


class _Klient:
    """Atrapa: szczegół zadania z komentarzami, z losowym opóźnieniem (jak SF); co trzecie zadanie wstrzymane."""

    def __init__(self, opoznienie=0.0, blad_dla=None):
        self.opoznienie, self.blad_dla = opoznienie, blad_dla
        self.rownoczesnie, self.max_rownoczesnie, self._blok = 0, 0, threading.Lock()

    def zadanie(self, tid):
        with self._blok:
            self.rownoczesnie += 1
            self.max_rownoczesnie = max(self.max_rownoczesnie, self.rownoczesnie)
        try:
            if self.opoznienie:
                time.sleep(self.opoznienie * random.uniform(0.5, 1.5))
            if tid == self.blad_dla:
                raise RuntimeError("SF 503")
            n = int(tid[1:])
            kom = [{"content": "WSTRZYMANE: do decyzji", "created_at": TERAZ}] if n % 3 == 0 else []
            return {"id": tid, "comments": kom}
        finally:
            with self._blok:
                self.rownoczesnie -= 1


class TestWiele(unittest.TestCase):
    def test_wynik_i_kolejnosc_jak_po_kolei(self):
        zadania = [zad(i) for i in range(12)]
        po_kolei = kolejka.czy_biore_wiele(_Klient(), zadania, watki=1)
        rownolegle = kolejka.czy_biore_wiele(_Klient(opoznienie=0.01), zadania, watki=4)
        self.assertEqual(rownolegle, po_kolei)
        self.assertEqual([p is not None for p in po_kolei], [i % 3 == 0 for i in range(12)])

    def test_rownolegle_szybciej(self):
        zadania = [zad(i) for i in range(9)]
        t0 = time.monotonic()
        kolejka.czy_biore_wiele(_Klient(opoznienie=0.05), zadania, watki=1)
        po_kolei = time.monotonic() - t0
        kl = _Klient(opoznienie=0.05)
        t0 = time.monotonic()
        kolejka.czy_biore_wiele(kl, zadania, watki=3)
        rownolegle = time.monotonic() - t0
        self.assertLess(rownolegle, po_kolei * 0.7, (po_kolei, rownolegle))
        self.assertLessEqual(kl.max_rownoczesnie, 3)
        self.assertGreater(kl.max_rownoczesnie, 1)

    def test_blad_odczytu_jednego_zadania(self):
        """Błąd odczytu komentarzy obsługuje już kontrola notki — „nie odczytałem” = nieczytelne; reszta sprawdzona."""
        wynik = kolejka.czy_biore_wiele(_Klient(blad_dla="z4"), [zad(i) for i in range(6)], watki=3)
        self.assertEqual(kolejka.rodzaj_powodu(wynik[4]), "nieczytelne", wynik[4])
        self.assertIsNone(wynik[5])

    def test_wyjatek_spoza_kontroli_nie_wywraca_reszty(self):
        def _czy(klient, z, pamiec, progi=None, karty=None):
            if z["id"] == "z2":
                raise KeyError("brak pola")
            return None
        with mock.patch.object(kolejka, "czy_biore_klientem", side_effect=_czy):
            wynik = kolejka.czy_biore_wiele(_Klient(), [zad(i) for i in range(5)], watki=3)
        self.assertTrue(wynik[2].startswith("nie sprawdziłem (KeyError"), wynik[2])
        self.assertEqual(kolejka.rodzaj_powodu(wynik[2]), "nieczytelne")
        self.assertEqual([w for i, w in enumerate(wynik) if i != 2], [None] * 4)

    def test_rownoleglosc_z_env(self):
        for wartosc, oczek in ((None, 3), ("1", 1), ("8", 8), ("0", 1), ("99", 16), ("x", 3)):
            with mock.patch.dict(os.environ, {} if wartosc is None else {"SF_KIT_ROWNOLEGLE": wartosc}, clear=False):
                if wartosc is None:
                    os.environ.pop("SF_KIT_ROWNOLEGLE", None)
                self.assertEqual(kolejka.rownoleglosc(), oczek, wartosc)


class TestCli(unittest.TestCase):
    def _uruchom(self, watki):
        zadania = [zad(i) for i in range(7)]
        kl = _Klient(opoznienie=0.005)
        args = SimpleNamespace(status="queued", agent_slug="ag", stare=None, do_wziecia=True)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {"SF_KIT_ROWNOLEGLE": str(watki)}), \
                mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                mock.patch.object(cli, "_klient_i_organizacja", return_value=(kl, SimpleNamespace(slug="moja-org"))), \
                mock.patch.object(cli.koordynator, "strony_zadan", return_value=(zadania, False)), \
                redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(cli.polecenie_kolejka(args), 0)
        return out.getvalue(), err.getvalue()

    def test_ten_sam_wypis_przy_1_i_3_watkach(self):
        self.assertEqual(self._uruchom(1), self._uruchom(3))


if __name__ == "__main__":
    unittest.main()

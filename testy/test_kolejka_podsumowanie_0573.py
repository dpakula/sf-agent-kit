"""P2 (0.25.73): `status --kolejka --do-wziecia` / `kolejka --do-wziecia` — podsumowanie pominiętych według rodzaju.

v1.0.0 (29.12.2026) - APro Agents / ireneusz-localhost · Kit 0.25.73

CZEGO PILNUJĘ
1. Rodzaj powodu: martwe, oddane (karencja), wstrzymane (notka), czeka (zależności, relacje, bramka startu),
   nieczytelne (nie odczytałem) — z tych samych napisów, które zwraca `kolejka.czy_biore`.
2. Podsumowanie „Pominięte (nie do wzięcia): N — …” na stdout, także gdy nic nie zostało do wzięcia.
3. Linia podsumowania nie wygląda jak wiersz zadania (`  [status] ext → slug`) — parser kolejki w czujce floty jej nie
   policzy; wiersze zadań do wzięcia bez zmian.
"""
import io
import re
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, kolejka  # noqa: E402

#: Wzór wiersza zadania, jaki czyta czujka floty (wiersz statusu + linia tytułu).
WIERSZ_ZADANIA = re.compile(r"^\s+\[(queued|in_progress)\s*\]\s+(\S+)\s+→\s+(\S+)\s*\n\s+(.+)$", re.M)


class TestRodzaj(unittest.TestCase):
    def test_rodzaje(self):
        przypadki = {
            "sprawa ABC-1 resolved": "martwe",
            "zadanie > 30 dni, sprawa ABC-1 bez wpisu od 02.11": "martwe",
            "oddane do kolejki 29.12 18:00 — wraca po 30.12 18:00 (karencja 24 h): „ODDANE: x”": "oddane",
            "notka: „WSTRZYMANE: do decyzji”": "wstrzymane",
            "czeka na W4 (queued)": "czeka",
            "czeka na zadanie (relacja „blokuje” w SF): „E4” (in_progress)": "czeka",
            "bramka startu w tytule („[czeka na start] …”)": "czeka",
            "komentarzy zadania nie odczytałem (503) — nie wiem, czy nie jest wstrzymane": "nieczytelne",
            "lista zadań sprawy niekompletna (3 z 9)": "nieczytelne",
        }
        for powod, rodzaj in przypadki.items():
            self.assertEqual(kolejka.rodzaj_powodu(powod), rodzaj, powod)
        self.assertIsNone(kolejka.rodzaj_powodu(None))

    def test_podsumowanie(self):
        tekst = kolejka.podsumowanie_pominietych(["sprawa A-1 closed", "sprawa A-2 resolved", "notka: „Czeka na X.”",
                                                  "oddane do kolejki 29.12 18:00 — wraca po … (karencja 24 h): „x”"])
        self.assertEqual(tekst, "Pominięte (nie do wzięcia): 4 — martwe (do zamknięcia albo odświeżenia) 2, "
                                "oddane w karencji 1, wstrzymane notką 1")
        self.assertEqual(kolejka.podsumowanie_pominietych([]), "")


class TestPolecenie(unittest.TestCase):
    TERAZ = datetime.now(timezone.utc).isoformat()
    ZYWE = {"id": "z1", "external_id": "zwykle", "title": "Zwykłe", "status": "queued", "assigned_agent_slug": "ag",
            "ticket_id": None}
    ODDANE = {"id": "z2", "external_id": "oddane", "title": "Oddane", "status": "queued", "assigned_agent_slug": "ag",
              "ticket_id": None}

    def _uruchom(self, zadania):
        kl = mock.Mock(spec=["zadanie"])
        kl.zadanie.side_effect = lambda tid: {"comments": [{"content": "ODDANE: wraca po P4", "created_at": self.TERAZ}]
                                              if tid == "z2" else []}
        args = SimpleNamespace(status="queued", agent_slug="ag", stare=None, do_wziecia=True)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                mock.patch.object(cli, "_klient_i_organizacja", return_value=(kl, SimpleNamespace(slug="moja-org"))), \
                mock.patch.object(cli.koordynator, "strony_zadan", return_value=(zadania, False)), \
                redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(cli.polecenie_kolejka(args), 0)
        return out.getvalue(), err.getvalue()

    def test_podsumowanie_pod_lista_i_parser_czujki(self):
        out, err = self._uruchom([self.ZYWE, self.ODDANE])
        self.assertIn("Pominięte (nie do wzięcia): 1 — oddane w karencji 1", out)
        self.assertEqual([m.group(2) for m in WIERSZ_ZADANIA.finditer(out)], ["zwykle"])
        self.assertIn("pomijam oddane (ag): oddane do kolejki", err)

    def test_same_pominiete_mowi_ze_kolejka_nie_jest_pusta(self):
        out, _ = self._uruchom([self.ODDANE])
        self.assertIn("Nic do wzięcia w „moja-org” dla ag.", out)
        self.assertIn("Pominięte (nie do wzięcia): 1", out)
        self.assertEqual(list(WIERSZ_ZADANIA.finditer(out)), [])

    def test_bez_pominietych_bez_podsumowania(self):
        out, _ = self._uruchom([self.ZYWE])
        self.assertNotIn("Pominięte", out)


if __name__ == "__main__":
    unittest.main()

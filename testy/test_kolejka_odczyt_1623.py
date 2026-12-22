"""`sf-kit kolejka` to odczyt — bez `plans:write`; `odbierz` (także `--hurt`) dalej przy koordynatorze (ADVERTPR-1623).

v1.0 (14.12.2026) - APro Agents / ireneusz · zgłoszenie Agaty (dariusz 3 × 14.12 bez dostępu do kolejki)

SF `GET /tasks` (tasks/router.py `list_tasks`) nie sprawdza `plans:write` — tylko członkostwo i widoczne projekty. Bramka
była wyłącznie w Kicie (`_koordynator`). Wzór: `flota` (ADVERTPR-1574).

CZEGO PILNUJEMY
1. `kolejka` i `kolejka --stare 14d` działają kluczem wykonawcy (`tasks:own`, `tickets:read`) — bramka koordynatora
   nie jest wołana.
2. `--stare` podpowiada sprzątanie z zaznaczeniem, że to koordynator (`plans:write`).
3. `odbierz` i `odbierz --hurt` dalej przez bramkę koordynatora — klucz wykonawcy dostaje odmowę, zero zapisów.
4. Cała kolejka, nie strona na status (14.12: 235 z ~370): wszystkie strony, `--agent-slug` filtrem serwera,
   bezpiecznik stron = „UWAGA: to nie jest cała kolejka”.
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
from sf_kit.tozsamosc import Organizacja  # noqa: E402

STARE = "2026-11-01T00:00:00Z"
ZADANIA = {
    "queued": [{"id": "a1", "external_id": "stare-1", "status": "queued", "assigned_agent_slug": "dariusz",
                "updated_at": STARE, "created_at": STARE, "title": "Stare"}],
    "in_progress": [{"id": "a2", "external_id": "swieze-1", "status": "in_progress", "assigned_agent_slug": "arek",
                     "updated_at": "2099-01-01T00:00:00Z", "created_at": "2099-01-01T00:00:00Z", "title": "Świeże"}],
    "on_hold": [],
}


class Lista:
    """`szukaj_zadan` jak w SF: wielowartościowy status, slug, strony."""

    def __init__(self, zadania):
        self.zadania, self.pytania = zadania, []

    def __call__(self, *, statusy, agent_slug=None, limit=200, offset=0, **kw):
        self.pytania.append((tuple(statusy), agent_slug, offset))
        p = [z for z in self.zadania if z["status"] in statusy and (not agent_slug or z["assigned_agent_slug"] == agent_slug)]
        return {"items": p[offset:offset + limit], "total": len(p)}


def _uruchom(argv, zadania=None):
    k = mock.Mock()
    k.szukaj_zadan.side_effect = Lista(zadania if zadania is not None else [z for v in ZADANIA.values() for z in v])
    k.zadania.side_effect = AssertionError("stary tor: strona na status")
    org = Organizacja("org-1", "advertpro-co", "ADVERTpro.co", uprawnienia=["tasks:own", "tickets:read"])
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli, "_klient_i_organizacja", return_value=(k, org)) as zwykly, \
            mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="dariusz")), \
            mock.patch.object(cli, "_koordynator", side_effect=SystemExit("bramka koordynatora")) as bramka, \
            redirect_stdout(out), redirect_stderr(err):
        try:
            kod = cli.main(argv)
        except SystemExit as w:
            kod = w.code
    return kod, out.getvalue() + err.getvalue(), k, zwykly, bramka


class TestOdczytKolejki(unittest.TestCase):
    def test_kolejka_bez_plans_write(self):
        kod, out, k, zwykly, bramka = _uruchom(["kolejka"])
        self.assertEqual(kod, 0, out)
        self.assertIn("stare-1", out)
        self.assertIn("swieze-1", out)
        zwykly.assert_called_once()
        bramka.assert_not_called()

    def test_stare_bez_plans_write_z_podpowiedzia(self):
        kod, out, _, _, bramka = _uruchom(["kolejka", "--stare", "14d"])
        self.assertEqual(kod, 0, out)
        self.assertIn("stare-1", out)
        self.assertNotIn("swieze-1", out)
        self.assertIn("koordynator, `plans:write`", out)
        bramka.assert_not_called()


class TestCalaKolejka(unittest.TestCase):
    def test_wszystkie_strony(self):
        duzo = [dict(ZADANIA["queued"][0], id=f"q{i}", external_id=f"q-{i}") for i in range(450)]
        kod, out, k, _, _ = _uruchom(["kolejka"], duzo)
        self.assertEqual(kod, 0)
        self.assertIn("(450)", out)
        self.assertIn("q-449", out)
        self.assertNotIn("UWAGA: to nie jest cała kolejka", out)

    def test_slug_filtrem_serwera(self):
        kod, out, k, _, _ = _uruchom(["kolejka", "--agent-slug", "dariusz"])
        self.assertEqual({p[1] for p in k.szukaj_zadan.side_effect.pytania}, {"dariusz"})
        self.assertIn("stare-1", out)
        self.assertNotIn("swieze-1", out)

    def test_bezpiecznik_mowi(self):
        from sf_kit import api
        duzo = [dict(ZADANIA["queued"][0], id=f"q{i}", external_id=f"q-{i}")
                for i in range(api.NA_STRONE * api.STRON_NAJWYZEJ + 1)]
        kod, out, _, _, _ = _uruchom(["kolejka"], duzo)
        self.assertIn("UWAGA: to nie jest cała kolejka — bezpiecznik stron", out)


class TestZapisDalejKoordynator(unittest.TestCase):
    def test_odbierz_i_hurt_przez_bramke(self):
        for argv in (["odbierz", "stare-1"], ["odbierz", "stare-1", "--hurt", "--notka", "porządki"]):
            with self.subTest(argv=argv):
                kod, out, k, _, bramka = _uruchom(argv)
                bramka.assert_called_once()
                self.assertIn("bramka koordynatora", str(kod) + out)
                k.ustaw_status.assert_not_called()
                k.komentarz_zadania.assert_not_called()


if __name__ == "__main__":
    unittest.main()

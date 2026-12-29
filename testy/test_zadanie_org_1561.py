"""`sf-kit zadanie`: powód 403 z serwera, `on_hold` dla `tasks:own`, zadanie z innej Organizacji (ADVERTPR-1561, 0.24.2).

v1.0 (14.12.2026) - APro Agents / ireneusz

k-firma 07.12: `nastepne` wzięło zadanie w Org firma, potem `zadanie <id> --status on_hold|completed` → 403, zadania
zostały in_progress. dariusz 12.12: `--status on_hold` na D05 → 403. SF (tasks/router.py) mówi dokładnie dlaczego
(`tasks:own` pozwala: in_progress, queued, completed, failed; „nie jest przypisane do ciebie”) — Kit to gubił.

CZEGO PILNUJEMY
1. 403 na PATCH /tasks pokazuje `detail` serwera dosłownie; zgadywanie tylko bez `detail`.
2. `on_hold` odrzucone → podpowiedź `--status queued --notka` albo koordynator.
3. Zadania nie ma w Organizacji domyślnej → Kit szuka w pozostałych z nadaniami i działa tam; z jawnym `--org` — nie.
4. `--status queued` jest dostępne (oddanie do kolejki, dozwolone dla `tasks:own`).

Uruchomienie: `python3 -m unittest discover -s testy`
"""
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import api, cli  # noqa: E402
from sf_kit.api import BladAPI, BrakUprawnienia  # noqa: E402

UUID = "e3e0665d-ca82-4de1-aafa-3281309e1e57"
DETAIL_ON_HOLD = ("`tasks:own` pozwala ustawić: in_progress, queued, completed, failed. "
                  "Status `on_hold` wymaga uprawnień prowadzącego.")


class TestPowodZSerwera(unittest.TestCase):
    def test_detail_doslownie(self):
        b = api.Klient._na_wyjatek(403, "PATCH", f"tasks/{UUID}", json.dumps({"detail": DETAIL_ON_HOLD}))
        self.assertIsInstance(b, BrakUprawnienia)
        self.assertIn("Serwer: `tasks:own` pozwala ustawić", str(b))
        self.assertNotIn("jedno z dwojga", str(b))

    def test_bez_detail_zapas(self):
        b = api.Klient._na_wyjatek(403, "PATCH", f"tasks/{UUID}", "")
        self.assertIn("jedno z dwojga", str(b))


class Org(SimpleNamespace):
    pass


def _uruchom(argv, klient, *, inne=()):
    out, err = io.StringIO(), io.StringIO()
    toz = SimpleNamespace(z_nadaniami=[Org(uuid="org-dom", slug="advertpro-co"), *inne])
    with mock.patch.object(cli, "_klient", return_value=klient), \
            mock.patch.object(cli, "_tozsamosc", return_value=toz), \
            mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="dariusz")), \
            redirect_stdout(out), redirect_stderr(err):
        args = cli.zbuduj_parser().parse_args(argv)
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


def _klient(zadanie_w=None, *, org="org-dom"):
    """Atrapa: zadanie jest tylko w Organizacji `zadanie_w`; `w_organizacji` zwraca klona."""
    k = mock.Mock()
    k.organizacja = org

    def zadanie(uuid):
        if org == zadanie_w:
            return {"id": UUID, "external_id": "d05", "status": "in_progress", "version": 2, "actual_hours": 1}
        raise BladAPI("404", kod=404)
    k.zadanie.side_effect = zadanie
    k.w_organizacji.side_effect = lambda o: _klient(zadanie_w, org=o)
    return k


class TestOnHold(unittest.TestCase):
    def test_podpowiedz_queued(self):
        k = _klient("org-dom")
        k.ustaw_status.side_effect = BrakUprawnienia(f"nie wolno (403). Serwer: {DETAIL_ON_HOLD}", kod=403)
        kod, _, err = _uruchom(["zadanie", UUID, "--status", "on_hold", "--notka", "czeka na start"], k)
        self.assertEqual(kod, 1)
        self.assertIn("--status queued", err)
        self.assertIn("Serwer: `tasks:own`", err)

    def test_queued_dostepne(self):
        k = _klient("org-dom")
        kod, out, _ = _uruchom(["zadanie", UUID, "--status", "queued", "--notka", "czeka na kickoff"], k)
        self.assertEqual(kod, 0)
        k.ustaw_status.assert_called_once_with(UUID, "queued", wersja=2)


class TestInnaOrganizacja(unittest.TestCase):
    def test_znaleziony_w_innej_i_dziala_tam(self):
        k = _klient("org-firma")
        kod, out, err = _uruchom(["zadanie", UUID, "--status", "completed"], k,
                                 inne=[Org(uuid="org-firma", slug="firma")])
        self.assertEqual(kod, 0, err)
        self.assertIn("Organizacji firma", err)
        k.ustaw_status.assert_not_called()                      # na kliencie domyślnym nic
        self.assertIn("completed", out)

    def test_jawne_org_nie_szuka_dalej(self):
        k = _klient("org-firma")
        kod, _, err = _uruchom(["--org", "advertpro-co", "zadanie", UUID], k, inne=[Org(uuid="org-firma", slug="firma")])
        self.assertEqual(kod, 1)
        self.assertIn("Nie znalazłem", err)
        k.w_organizacji.assert_not_called()

    def test_nigdzie_nie_ma(self):
        kod, _, err = _uruchom(["zadanie", UUID], _klient(None), inne=[Org(uuid="org-firma", slug="firma")])
        self.assertEqual(kod, 1)
        self.assertIn("przejrzane Organizacje: 2", err)


if __name__ == "__main__":
    unittest.main()

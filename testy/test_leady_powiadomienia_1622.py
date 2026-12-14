"""`sf-kit leady --powiadomienia [--wszystkie-org]` — odbiorcy maila o nowym leadzie (ADVERTPR-1622).

v1.0 (14.12.2026) - APro Agents / ireneusz · luka zgłoszona przez k-radziborza (tabela czujek leadów, ADVERTPR-1581)

SF ma `GET /tickets/widoki/leady/powiadomienia` (AIRONI-2: czyta każdy członek, klucz API z `tickets:read`), a Kit nie
miał polecenia — agent sprawdzał to ręcznym API.

CZEGO PILNUJEMY
1. Klient woła dokładnie `GET tickets/widoki/leady/powiadomienia`; brak `emaile` = pusta lista.
2. Jedna Organizacja: adresy w wierszu; pusto = „mail o nowym leadzie NIE wychodzi” (to stan do naprawy, nie OK).
3. `--wszystkie-org`: wiersz na każdą Organizację z nadaniami; błąd jednej (403, 404) nie przerywa reszty, kod 0;
   wszystkie bez odczytu = kod 1.
4. `--json`: {slug: {"emaile": […]}} albo {slug: {"blad", "kod"}}.
5. Zakazy: z numerem leada, `--wszystkie-org` bez `--powiadomienia` → kod 2, zero zapytań.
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


class Klient:
    def __init__(self, po_org, org="u1"):
        self.po_org, self.organizacja = po_org, org
        self.pytania: list[str] = []

    def w_organizacji(self, uuid):
        k = Klient(self.po_org, uuid)
        k.pytania = self.pytania
        return k

    def powiadomienia_leadow(self):
        self.pytania.append(self.organizacja)
        w = self.po_org[self.organizacja]
        if isinstance(w, Exception):
            raise w
        return w


ORGI = [SimpleNamespace(uuid="u1", slug="advertpro-co"), SimpleNamespace(uuid="u2", slug="szarlotka"),
        SimpleNamespace(uuid="u3", slug="aironi")]


def _uruchom(argv, klient):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="k-radziborz")), \
            mock.patch.object(cli, "_klient_i_organizacja", return_value=(klient, ORGI[0])), \
            mock.patch.object(cli, "_klient_bez_organizacji", return_value=klient), \
            mock.patch.object(cli, "_tozsamosc", return_value=SimpleNamespace(z_nadaniami=ORGI)), \
            redirect_stdout(out), redirect_stderr(err):
        args = cli.zbuduj_parser().parse_args(argv)
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


class TestKlient(unittest.TestCase):
    def test_trasa_i_ksztalt(self):
        kl = api.Klient(baza="https://sf.test", klucz="k", organizacja="o")
        with mock.patch.object(kl, "_wywolaj", return_value={"emaile": ["a@x.pl", "b@y.pl"]}) as w:
            self.assertEqual(kl.powiadomienia_leadow(), ["a@x.pl", "b@y.pl"])
        self.assertEqual(w.call_args.args, ("GET", "tickets/widoki/leady/powiadomienia"))
        with mock.patch.object(kl, "_wywolaj", return_value={}):
            self.assertEqual(kl.powiadomienia_leadow(), [])


class TestPolecenie(unittest.TestCase):
    def test_jedna_org(self):
        kod, out, _ = _uruchom(["leady", "--powiadomienia"], Klient({"u1": ["biuro@advertpro.co"]}))
        self.assertEqual(kod, 0)
        self.assertEqual(out.strip(), "advertpro-co\tbiuro@advertpro.co")

    def test_pusto_to_brak_maila(self):
        kod, out, _ = _uruchom(["leady", "--powiadomienia"], Klient({"u1": []}))
        self.assertEqual(kod, 0)
        self.assertIn("mail o nowym leadzie NIE wychodzi", out)

    def test_wszystkie_org_blad_jednej_nie_przerywa(self):
        kl = Klient({"u1": ["a@x.pl"], "u2": BrakUprawnienia("403", kod=403), "u3": BladAPI("404", kod=404)})
        kod, out, err = _uruchom(["leady", "--powiadomienia", "--wszystkie-org"], kl)
        self.assertEqual(kod, 0)
        self.assertEqual(kl.pytania, ["u1", "u2", "u3"])
        wiersze = out.strip().splitlines()
        self.assertEqual(wiersze[0], "advertpro-co\ta@x.pl")
        self.assertIn("szarlotka\t? — brak `tickets:read`", wiersze[1])
        self.assertIn("aironi\t? — SF nie zna tej trasy", wiersze[2])
        self.assertIn("2 z 3 Organizacji bez odczytu", err)

    def test_wszystkie_bez_odczytu_kod_1(self):
        kl = Klient({o.uuid: BladAPI("x", kod=500) for o in ORGI})
        kod, _, _ = _uruchom(["leady", "--powiadomienia", "--wszystkie-org"], kl)
        self.assertEqual(kod, 1)

    def test_json(self):
        kl = Klient({"u1": ["a@x.pl"], "u2": [], "u3": BrakUprawnienia("403", kod=403)})
        kod, out, _ = _uruchom(["leady", "--powiadomienia", "--wszystkie-org", "--json"], kl)
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(out), {"advertpro-co": {"emaile": ["a@x.pl"]}, "szarlotka": {"emaile": []},
                                           "aironi": {"blad": "brak `tickets:read` w tej Organizacji", "kod": 403}})

    def test_zakazy_bez_zapytan(self):
        for argv in (["leady", "ADVERTPR-1", "--powiadomienia"], ["leady", "--wszystkie-org"]):
            with self.subTest(argv=argv):
                kl = Klient({})
                kod, _, err = _uruchom(argv, kl)
                self.assertEqual((kod, kl.pytania), (2, []))

    def test_lista_leadow_bez_zmian(self):
        kl = mock.Mock()
        kl.sprawy.return_value = []
        with mock.patch.object(cli, "_klient", return_value=kl):
            kod, out, _ = _uruchom(["leady"], kl)
        self.assertEqual(kod, 0)
        self.assertIn("Brak leadów", out)
        kl.powiadomienia_leadow.assert_not_called()


if __name__ == "__main__":
    unittest.main()

"""`sf-kit flota` (lista) bez `plans:write` (ADVERTPR-1574).

v1.0 (14.12.2026) - APro Agents / ireneusz

borys-sf 08.12: wykonawca pisał koordynatorowi skrypt zleceń (SF-625) i nie mógł odczytać slugów, bo `flota` wymagała
`plans:write` — w skrypcie wylądował `cezary` zamiast `cezary-dpakula`. SF `GET /agents` nie wymaga uprawnienia poza
członkostwem; blokada była tylko w Kicie.

CZEGO PILNUJEMY
1. Lista floty idzie zwykłym wyborem Organizacji (członek z nadaniami), NIE przez bramkę koordynatora.
2. `--json`: slug, nazwa, user_id, da_sie_zlecic — do skryptów.
3. `zlec` dalej wymaga `plans:write` (bramka koordynatora bez zmian).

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

from sf_kit import cli  # noqa: E402
from sf_kit.tozsamosc import Organizacja, Tozsamosc  # noqa: E402

AGENCI = [{"user_id": "u1", "agent_slug": "cezary-dpakula", "full_name": "Cezary", "email": "c@x.pl"},
          {"user_id": "u2", "agent_slug": None, "full_name": "Stare", "email": "s@x.pl"}]


def _uruchom(argv):
    k = mock.Mock()
    k.agenci.return_value = AGENCI
    org = Organizacja("org-1", "sf", "SalesForge", uprawnienia=["context:read", "tickets:read"])
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli, "_klient_i_organizacja", return_value=(k, org)) as zwykly, \
            mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
            mock.patch.object(cli, "_koordynator", side_effect=SystemExit("bramka koordynatora")) as bramka, \
            redirect_stdout(out), redirect_stderr(err):
        kod = cli.main(argv)
    return kod, out.getvalue(), zwykly, bramka


class TestOdczytFloty(unittest.TestCase):
    def test_lista_bez_plans_write(self):
        kod, out, zwykly, bramka = _uruchom(["flota"])
        self.assertEqual(kod, 0)
        self.assertIn("cezary-dpakula", out)
        zwykly.assert_called_once()
        bramka.assert_not_called()

    def test_json_do_skryptow(self):
        kod, out, _, _ = _uruchom(["flota", "--json"])
        d = json.loads(out)
        self.assertEqual(kod, 0)
        self.assertEqual(d["org"], "sf")
        self.assertEqual([(a["slug"], a["da_sie_zlecic"]) for a in d["agenci"]],
                         [("cezary-dpakula", True), (None, False)])

    def test_zlec_nadal_za_bramka_koordynatora(self):
        toz = Tozsamosc("A", "agent", "sk", "user", False,
                        [Organizacja("org-1", "sf", "SalesForge", uprawnienia=["context:read"])])
        with mock.patch.object(cli, "_klient_bez_organizacji", return_value=mock.Mock()), \
                mock.patch.object(cli, "_tozsamosc", return_value=toz), \
                mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(organizacja="")):
            with self.assertRaises(SystemExit) as stop:
                cli._koordynator(SimpleNamespace(organizacja=""), SimpleNamespace(org="sf"))
        self.assertIn("plans:write", str(stop.exception))


if __name__ == "__main__":
    unittest.main()

"""`zlec` ostrzega zlecającego o dostępach wykonawcy (kolejka toru floty C6 = B6, 15.12.2026).

v1.0 (15.12.2026) - APro Agents / ireneusz

B6: wykonawca bez dostępu staje z pytaniem, którego nikt nie czyta (dariusz 14.12; ignacy bez klucza SF 15.12). Kit przy
`zlec` czyta `GET /agents` (kit_seen_at, kit_below_min) i `GET /agents/lustro` (kluczy, uwagi SF) i MÓWI zlecającemu, co
może zatrzymać wykonawcę. Ostrzeżenie, nie odmowa — zadanie powstaje.

CZEGO PILNUJEMY
1. Brak kluczy / Kit nigdy niewidziany / cisza ≥ 3 dni / poniżej minimalnej / uwagi SF → zdania; świeży Kit z kluczem = [].
2. `zlec` wypisuje ostrzeżenia na stderr i w `--json` (`dostepy_wykonawcy`), a zadanie i tak zakłada.
3. Błąd odczytu lustra albo listy agentów nie zatrzymuje zlecenia.
"""
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, koordynator  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402

TERAZ = datetime(2026, 12, 15, 20, 0, tzinfo=timezone.utc)


class TestOstrzezenia(unittest.TestCase):
    def test_przypadki(self):
        o = koordynator.ostrzezenia_dostepu
        swiezy = {"kit_seen_at": (TERAZ - timedelta(hours=2)).isoformat(), "kit_version": "0.25.0"}
        self.assertEqual(o(swiezy, {"kluczy": 1, "uwagi": []}, teraz=TERAZ), [])
        self.assertTrue(any("żadnego klucza" in x for x in o(swiezy, {"kluczy": 0}, teraz=TERAZ)))
        self.assertTrue(any("nigdy nie odezwał" in x for x in o({}, {"kluczy": 1}, teraz=TERAZ)))
        stary = {"kit_seen_at": (TERAZ - timedelta(days=4)).isoformat()}
        self.assertTrue(any("milczy od 4 dni" in x for x in o(stary, None, teraz=TERAZ)))
        self.assertTrue(any("poniżej minimalnej" in x for x in o({**swiezy, "kit_below_min": True}, None, teraz=TERAZ)))
        self.assertIn("SF o wykonawcy: 61 nieodebranych wiadomości przy 4 zadaniach w toku",
                      o(swiezy, {"kluczy": 2, "uwagi": ["61 nieodebranych wiadomości przy 4 zadaniach w toku"]}, teraz=TERAZ))


class TestZlec(unittest.TestCase):
    def _zlec(self, k, *extra):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "_koordynator", return_value=(k, SimpleNamespace(slug="advertpro-co"))), \
                mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(adres="https://sf.test")), \
                mock.patch.object(koordynator, "flota", return_value=[]), \
                mock.patch.object(koordynator, "znajdz_agenta", return_value=SimpleNamespace(slug="ignacy", user_id="u-ig")), \
                mock.patch.object(koordynator, "sprawdz_sprawe_dla_wykonawcy"), \
                mock.patch.object(cli.asystent, "znajdz_sprawe", return_value={"id": "s1", "ticket_number": 1420}), \
                redirect_stdout(out), redirect_stderr(err):
            args = cli.zbuduj_parser().parse_args(["zlec", "--sprawa", "ADVERTPR-1420", "--agent-slug", "ignacy",
                                                   "--tytul", "T", "--tresc", "x", "--szacunek-h", "1", *extra])
            kod = args.funkcja(args)
        return kod, out.getvalue(), err.getvalue()

    def _klient(self, lustro=None, blad_lustra=False):
        k = mock.Mock()
        k.zaloz_zadanie.return_value = {"id": "z1", "external_id": "T-1", "status": "queued"}
        k.agenci.return_value = [{"user_id": "u-ig", "agent_slug": "ignacy", "kit_seen_at": None}]
        if blad_lustra:
            k.lustro_agentow.side_effect = BladAPI("500", kod=500)
        else:
            k.lustro_agentow.return_value = lustro if lustro is not None else [{"user_id": "u-ig", "kluczy": 0, "uwagi": []}]
        return k

    def test_ostrzega_i_zaklada(self):
        k = self._klient()
        kod, out, err = self._zlec(k)
        self.assertEqual(kod, 0, err)
        k.zaloz_zadanie.assert_called_once()
        self.assertIn("UWAGA (dostępy ignacy): wykonawca nie ma w tej Organizacji żadnego klucza API", err)
        self.assertIn("nigdy nie odezwał", err)

    def test_json(self):
        kod, out, _ = self._zlec(self._klient(), "--json")
        d = json.loads(out)
        self.assertEqual(len(d["dostepy_wykonawcy"]), 2)

    def test_blad_lustra_nie_zatrzymuje(self):
        k = self._klient(blad_lustra=True)
        kod, out, err = self._zlec(k)
        self.assertEqual(kod, 0, err)
        k.zaloz_zadanie.assert_called_once()
        self.assertIn("nigdy nie odezwał", err)            # z listy agentów nadal
        self.assertNotIn("żadnego klucza", err)


if __name__ == "__main__":
    unittest.main()

"""0.25.3 pkt 3 (AU-1 poz. 19 i 11, ADVERTPR-1523): odczyt sprawy po numerze i filtr zadań po agencie po stronie SF.

v1.0.0 (17.12.2026) - APro Agents / borys-sf
"""
import sys
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import asystent  # noqa: E402
from sf_kit.api import BladAPI, Klient  # noqa: E402


class TestSprawaPoNumerze(unittest.TestCase):
    def test_numer_z_prefiksem_jednym_zadaniem_widzi_tez_leada(self):
        klient = mock.Mock()
        klient.sprawa_po_numerze.return_value = {"id": "L1", "kind": "lead", "ticket_number": 55}
        self.assertEqual(asystent.znajdz_sprawe(klient, "MGPLAZA-55")["id"], "L1")
        klient.sprawa_po_numerze.assert_called_once_with("MGPLAZA-55")
        klient.sprawy.assert_not_called()

    def test_404_wraca_do_listy(self):
        klient = mock.Mock()
        klient.sprawa_po_numerze.side_effect = BladAPI("Ticket not found", kod=404)
        klient.sprawy.return_value = [{"id": "S1", "ticket_number": 7, "ticket_prefix": "SF"}]
        self.assertEqual(asystent.znajdz_sprawe(klient, "SF-7")["id"], "S1")

    def test_sam_numer_zostaje_na_liscie_i_odmawia_przy_kilku(self):
        klient = mock.Mock()
        klient.sprawy.return_value = [{"id": "A", "ticket_number": 7, "ticket_prefix": "SF"},
                                      {"id": "B", "ticket_number": 7, "ticket_prefix": "FM"}]
        with self.assertRaises(ValueError):
            asystent.znajdz_sprawe(klient, "7")
        klient.sprawa_po_numerze.assert_not_called()

    def test_klient_wola_trase_by_number(self):
        k = Klient(baza="https://sf.test", klucz="x" * 20)
        with mock.patch.object(k, "_wywolaj", return_value={"id": "S1"}) as w:
            k.sprawa_po_numerze("FM-12")
        self.assertEqual(w.call_args.args, ("GET", "tickets/by-number/FM-12"))


class TestFiltrZadanPoAgencie(unittest.TestCase):
    def _klient(self, strony):
        k = Klient(baza="https://sf.test", klucz="x" * 20)
        sciezki = []

        def _wywolaj(metoda, sciezka, **kw):
            sciezki.append(sciezka)
            return strony.pop(0) if strony else {"items": [], "total": 0}
        return k, sciezki, _wywolaj

    def test_moje_zadania_pyta_serwer_o_swoj_slug(self):
        k, sciezki, w = self._klient([{"items": [{"id": "Z1", "assigned_agent_slug": "borys-sf"}], "total": 1}])
        with mock.patch.object(k, "_wywolaj", side_effect=w):
            wynik = k.moje_zadania(slug="borys-sf")
        parametry = urllib.parse.parse_qs(urllib.parse.urlparse(sciezki[0]).query)
        self.assertEqual(parametry["assigned_agent_slug"], ["borys-sf"])
        self.assertEqual([z["id"] for z in wynik.zadania], ["Z1"])

    def test_serwer_bez_filtra_nadal_daje_tylko_moje(self):
        """Bezpiecznik: serwer, który parametru nie zna, oddaje całą kolejkę — Kit odsiewa u siebie."""
        k, _, w = self._klient([{"items": [{"id": "Z1", "assigned_agent_slug": "inny"},
                                           {"id": "Z2", "assigned_agent_slug": "borys-sf"}], "total": 2}])
        with mock.patch.object(k, "_wywolaj", side_effect=w):
            wynik = k.moje_zadania(slug="borys-sf")
        self.assertEqual([z["id"] for z in wynik.zadania], ["Z2"])


if __name__ == "__main__":
    unittest.main()

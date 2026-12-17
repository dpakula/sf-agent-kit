"""0.25.3 (AU-1 P1–P4, ADVERTPR-1523): e-mail i telefon osoby zasłonięte w karcie i liście leadów oraz w uwagach.

v1.0.0 (17.12.2026) - APro Agents / borys-sf
"""
import argparse
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, dane_osobowe, uwagi  # noqa: E402

KARTA = {
    "numer": "MGPLAZA-55", "ticket_id": "0b1c2d3e-4f50-6172-8394-a5b6c7d8e9f0",
    "tytul": "Jazda próbna — jan.kowalski@firma.pl, tel. 601 234 567",
    "status": "new", "priorytet": "medium", "created_at": "2026-12-17T08:00:00+00:00",
    "osoba": {"nazwa": "Jan Kowalski", "email": "jan.kowalski@firma.pl", "telefon": "+48 601-234-567"},
    "zrodlo": {"wartosc": "formularz", "integracja": "mg"},
    "zgody": [{"kod": "marketing", "wersja": "2", "udzielona": False},
              {"kod": "kontakt", "wersja": "2", "udzielona": True}],
    "przekazanie": {"stan": "brak", "wysylki": []},
}


def _uruchom(argv: list[str], karta=KARTA, lista=None):
    args = cli.zbuduj_parser().parse_args(["--org", "mg-plaza", "leady", *argv])
    klient = mock.Mock()
    klient.lead.return_value = karta
    klient.sprawy.return_value = lista or []
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=mock.Mock()), \
            mock.patch.object(cli, "_klient", return_value=klient), \
            mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=({"id": KARTA["ticket_id"]}, None)), \
            redirect_stdout(out), redirect_stderr(err):
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


class TestMaskowanieJakSF(unittest.TestCase):
    def test_znaczniki_sf(self):
        self.assertEqual(dane_osobowe.maskuj_tekst("pisz na a.b@x.com.pl"), "pisz na [e-mail]")
        self.assertEqual(dane_osobowe.maskuj_tekst("tel +48 601-234-567 wieczorem"), "tel [numer] wieczorem")

    def test_data_iso_zostaje(self):
        self.assertEqual(dane_osobowe.maskuj_tekst("termin 2026-12-17"), "termin 2026-12-17")

    def test_osoba_kontakt_zawsze_zasloniety_imie_zostaje(self):
        o = dane_osobowe.maskuj_osobe({"nazwa": "Jan", "email": "nie-adres", "telefon": "12"})
        self.assertEqual(o, {"nazwa": "Jan", "email": "[e-mail]", "telefon": "[numer]"})

    def test_json_nie_niszczy_identyfikatorow_i_dat(self):
        w = dane_osobowe.maskuj_rekurencyjnie(KARTA)
        self.assertEqual((w["ticket_id"], w["created_at"]), (KARTA["ticket_id"], KARTA["created_at"]))
        self.assertEqual(w["osoba"]["email"], "[e-mail]")
        self.assertEqual(KARTA["osoba"]["email"], "jan.kowalski@firma.pl", "oryginał nie może się zmienić")


class TestKartaLeada(unittest.TestCase):
    def test_domyslnie_bez_emaila_i_telefonu(self):
        kod, out, _ = _uruchom(["MGPLAZA-55"])
        self.assertEqual(kod, 0)
        for jawne in ("jan.kowalski@firma.pl", "601", "234-567"):
            self.assertNotIn(jawne, out)
        self.assertIn("Jan Kowalski", out)
        self.assertIn("[e-mail]", out)

    def test_pelne_pokazuje_z_ostrzezeniem(self):
        _, out, err = _uruchom(["MGPLAZA-55", "--pelne"])
        self.assertIn("jan.kowalski@firma.pl", out)
        self.assertIn("pełne dane osobowe", err)

    def test_json_zasloniety(self):
        _, out, _ = _uruchom(["MGPLAZA-55", "--json"])
        self.assertEqual(json.loads(out)["osoba"]["telefon"], "[numer]")

    def test_zgoda_nieudzielona_nie_liczy_sie_jak_udzielona(self):
        _, out, _ = _uruchom(["MGPLAZA-55"])
        self.assertIn("Zgody: 1 udzielone z 2", out)
        self.assertIn("marketing (wersja 2): NIE udzielona", out)

    def test_lista_leadow_zasloniona(self):
        lista = [{"id": "L1", "ticket_number": 55, "ticket_prefix": "MGPLAZA", "status": "new",
                  "title": "Lead od jan@firma.pl", "osoba": KARTA["osoba"]}]
        _, out, _ = _uruchom([], lista=lista)
        self.assertNotIn("jan@firma.pl", out)
        self.assertNotIn("jan.kowalski@firma.pl", out)


class TestPrzekazanieCrmZeStatusuSF(unittest.TestCase):
    """0.25.3 pkt 2 (fałszywy alarm 02.12): „Przekazanie do CRM: brak” przy leadzie, który JEST w CRM."""

    def test_status_crm_przy_stanie_kolejki_brak_mowi_jest_w_crm(self):
        karta = {**KARTA, "status_crm": {"crm": "autobahn", "stan": "w_toku", "etap": "Kontakt",
                                         "handlowiec": "Ola", "lead_id": "4711"}}
        _, out, _ = _uruchom(["MGPLAZA-55"], karta=karta)
        self.assertIn("Status w CRM (autobahn): w toku", out)
        self.assertIn("lead JEST w CRM", out)
        self.assertNotIn("Przekazanie do CRM: brak\n", out)

    def test_bez_statusu_brak_nie_udaje_pewnosci(self):
        _, out, _ = _uruchom(["MGPLAZA-55"])
        self.assertIn("To NIE znaczy „nie wysłano”", out)
        self.assertIn("sf-kit sprawa MGPLAZA-55", out)

    def test_status_czeka_na_pierwszy_odczyt(self):
        karta = {**KARTA, "status_crm": {"crm": "autobahn", "stan": None},
                 "przekazanie": {"stan": "wyslane", "wysylki": []}}
        _, out, _ = _uruchom(["MGPLAZA-55"], karta=karta)
        self.assertIn("czeka na pierwszy odczyt z CRM", out)
        self.assertIn("Przekazanie do CRM: wyslane", out)


class TestUwagaBezDanychOsobowych(unittest.TestCase):
    def test_wyczysc_zaslania_email_i_telefon(self):
        t = uwagi.wyczysc("leady --szukaj jan@firma.pl → 500, klient dzwonił z 601 234 567", proza=True)
        self.assertNotIn("jan@firma.pl", t)
        self.assertNotIn("601 234 567", t)


if __name__ == "__main__":
    unittest.main()

"""`sf-kit zalegle` — zadania in_progress bez ruchu > progu (zadanie kit-sf-kit-zalegle, ADVERTPR-1601).

v1.0.0 (26.12.2026) - APro Agents / ireneusz-localhost · przykład: ABC-195 eryka (w toku od 16.12, praca skończona 16.12).
"""
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, zalegle  # noqa: E402
from sf_kit.api import BladAPI, WynikSzukania  # noqa: E402

TERAZ = datetime(2026, 12, 25, 4, 18, tzinfo=timezone.utc)
ABC195 = {"id": "f195", "external_id": "lead-z-czatu-abcd-odrzucony-przez-system-20261216", "ticket_id": "t195",
          "ticket_ref": "ABC-195", "title": "Lead z czatu ABCD odrzucony przez System", "status": "in_progress",
          "updated_at": "2026-12-16T18:18:00Z", "board_started_at": "2026-12-16T18:18:00Z"}
WPIS_ERYKA = {"created_at": "2026-12-16T18:17:00Z", "author_name": "api:eryk klucz osobisty", "visibility": "konsola",
              "content": "Przyczyna odrzucenia (eryk, 16.12): czat nie przekazał modelu"}
WPIS_CZUJKI = {"created_at": "2026-12-25T04:00:00Z", "author_name": "agata", "author_email": "agata@dpakula.pl",
               "visibility": "internal", "content": "Postój: eryk stoi 30 min"}


class TestModul(unittest.TestCase):
    def test_abc195_zalegle_wpis_czujki_nie_jest_ruchem(self):
        z = zalegle.klasyfikuj(ABC195, [WPIS_ERYKA, WPIS_CZUJKI], org="moja-org", slug="eryk", konto_email=None,
                               teraz=TERAZ)
        self.assertIsNotNone(z)
        self.assertEqual(z.ruch, zalegle.czas("2026-12-16T18:18:00Z"))
        self.assertIs(z.ostatni_wpis, WPIS_CZUJKI, "pokazujemy ostatni wpis dowolnego autora")
        self.assertEqual(z.komenda_domknij(), 'sf-kit --org moja-org zadanie lead-z-czatu-abcd-odrzucony-przez-'
                                              'system-20261216 --status completed --godziny <H> --notka "…"')

    def test_swiezy_wpis_agenta_to_ruch(self):
        swiezy = {**WPIS_ERYKA, "created_at": (TERAZ - timedelta(hours=2)).isoformat()}
        self.assertIsNone(zalegle.klasyfikuj(ABC195, [swiezy], org="f", slug="eryk", konto_email=None, teraz=TERAZ))

    def test_wpis_po_emailu_konta(self):
        w = {"created_at": (TERAZ - timedelta(hours=1)).isoformat(), "author_email": "Eryk@Firma.pl"}
        self.assertTrue(zalegle.wpis_agenta(w, slug="eryk", konto_email="eryk@firma.pl"))
        self.assertFalse(zalegle.wpis_agenta(WPIS_CZUJKI, slug="eryk", konto_email="eryk@firma.pl"))

    def test_bez_sprawy_tylko_updated_at(self):
        bez = {**ABC195, "ticket_id": None}
        z = zalegle.klasyfikuj(bez, None, org="f", slug="eryk", konto_email=None, teraz=TERAZ)
        self.assertEqual(z.uwagi, [])
        z2 = zalegle.klasyfikuj(ABC195, None, org="f", slug="eryk", konto_email=None, teraz=TERAZ)
        self.assertIn("wpisów sprawy nie odczytałem", z2.uwagi[0])

    def test_prog(self):
        self.assertEqual(zalegle.prog_z_tekstu("36h"), 36 * 3600)
        self.assertEqual(zalegle.prog_z_tekstu("2d"), 172800)
        self.assertEqual(zalegle.prog_z_tekstu(None), 86400)
        with self.assertRaises(ValueError):
            zalegle.prog_z_tekstu("jutro")
        self.assertIsNone(zalegle.klasyfikuj(ABC195, [], org="f", slug="eryk", konto_email=None, teraz=TERAZ,
                                             prog_s=10 * 86400))

    def test_tekst_jak_w_specyfikacji(self):
        z = zalegle.klasyfikuj(ABC195, [WPIS_ERYKA], org="moja-org", slug="eryk", konto_email=None, teraz=TERAZ)
        t = zalegle.tekst([z], kto="eryk", organizacji=3, teraz=TERAZ, prog_s=86400)
        for fraza in ("Zadania w toku bez ruchu > 24 h — eryk (3 Organizacji)", "moja-org · ABC-195 ·",
                      "(8 d 10 h temu)", "domknij: sf-kit --org moja-org", "odłóż:   wpis na sprawie",
                      "Razem: 1 zaległe (próg 24 h)."):
            self.assertIn(fraza, t)


class _Org(SimpleNamespace):
    def pasuje(self, w):
        return w in (self.slug, self.uuid)


class TestPolecenie(unittest.TestCase):
    def _uruchom(self, kl, orgi, **flagi):
        toz = SimpleNamespace(z_nadaniami=orgi, konto_email=None)
        args = SimpleNamespace(prog=None, json=False, org=None, **flagi)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="eryk")), \
                mock.patch.object(cli, "_klient_bez_organizacji", return_value=kl), \
                mock.patch.object(cli, "_tozsamosc", return_value=toz), redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_zalegle(args)
        return kod, out.getvalue(), err.getvalue()

    def _klient(self, zadania, wpisy):
        kl = mock.Mock()
        kl.w_organizacji.return_value = kl
        kl.moje_zadania.return_value = WynikSzukania(zadania=zadania, przejrzano=len(zadania), wszystkich=len(zadania))
        kl.sprawa.return_value = {"entries": wpisy}
        return kl

    def test_sa_zalegle_kod_5(self):
        kl = self._klient([ABC195], [WPIS_ERYKA])
        kod, out, _ = self._uruchom(kl, [_Org(slug="moja-org", uuid="u1")])
        self.assertEqual(kod, zalegle.KOD_SA)
        self.assertIn("ABC-195", out)
        kl.moje_zadania.assert_called_with(slug="eryk", status="in_progress")

    def test_swieze_zadanie_bez_odczytu_karty(self):
        swieze = {**ABC195, "updated_at": datetime.now(timezone.utc).isoformat()}
        kl = self._klient([swieze], [])
        kod, out, _ = self._uruchom(kl, [_Org(slug="moja-org", uuid="u1")])
        self.assertEqual(kod, zalegle.KOD_BRAK)
        kl.sprawa.assert_not_called()

    def test_blad_we_wszystkich_org_kod_1(self):
        kl = self._klient([], [])
        kl.moje_zadania.side_effect = BladAPI("500", kod=500)
        self.assertEqual(self._uruchom(kl, [_Org(slug="a", uuid="u1")])[0], zalegle.KOD_BLAD)

    def test_zly_prog_kod_2(self):
        args = SimpleNamespace(prog="jutro", json=False, org=None)
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            self.assertEqual(cli.polecenie_zalegle(args), 2)


if __name__ == "__main__":
    unittest.main()

"""SF-7 (0.25.60): bramka obietnic na `poczta … --wyslij` i `wpis-widocznosc … external` + `--obietnica-do DATA`.

1. Mail ze szkicu i wpis podniesiony do `external` przechodzą przez ten sam tryb ostrzegania (przed operacją, bez blokady),
   a po operacji przez cień (zadania-bramki, ślad z wersją reguł).
2. Wyrównanie poziomu wpisu z plikami (bez `ticket_id`/`entry_id`) nie przechodzi bramki drugi raz.
3. `--obietnica-do`: obietnica bez terminu dostaje datę z flagi → brak ostrzeżenia, zadanie-bramka z tą datą; gdy reguły
   nic nie znalazły — pierwsze zdanie; zły zapis daty = kod 2 przed wysłaniem; wyklucza się z `--bez-obietnicy`.
"""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import bramka, cli  # noqa: E402
from sf_kit.api import Klient  # noqa: E402

BEZ_TERMINU = "Wyślę poprawioną ofertę."
TERAZ = datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc)
ORYG = bramka.analizuj


def wiersze(plik):
    return [json.loads(l) for l in Path(plik).read_text(encoding="utf-8").splitlines()] if Path(plik).exists() else []


class Baza(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.slad = Path(self.d.name) / "slad.jsonl"
        self.komunikaty = []
        bramka.OPCJE.update(bez_obietnicy=False, obietnica_do=None)
        self.p = mock.patch.object(bramka, "analizuj", side_effect=lambda t, **kw: ORYG(t, teraz=TERAZ, **kw))
        self.p.start()

    def tearDown(self):
        self.p.stop()
        bramka.OPCJE.update(bez_obietnicy=False, obietnica_do=None)
        self.d.cleanup()

    def bramka(self, tryb="ostrzegaj"):
        return bramka.Bramka(plik_sladu=self.slad, wypisz=self.komunikaty.append, tryb=tryb)


class TestKlientPocztaIWidocznosc(unittest.TestCase):
    def _klient(self):
        k = Klient(baza="https://sf.example.com", klucz="sk_test_x")
        self.kolejnosc = []
        b = mock.Mock()
        b.przed_wyjsciem.side_effect = lambda **kw: self.kolejnosc.append(("przed", kw["rodzaj"], kw["tresc"]))
        b.po_wyjsciu.side_effect = lambda kl, **kw: self.kolejnosc.append(("po", kw["rodzaj"], kw["tresc"]))
        k.bramka, k.bramka_w_tle = b, False
        return k

    def _post(self, odp):
        return lambda metoda, sciezka, **kw: self.kolejnosc.append((metoda, sciezka.split("/")[-1])) or odp

    def test_poczta_z_trescia_z_cli(self):
        k = self._klient()
        with mock.patch.object(Klient, "_wywolaj", side_effect=self._post({"stan": "wyslana"})), \
                mock.patch.object(Klient, "w_organizacji", return_value=mock.Mock()):
            k.wyslij_szkic_poczty("S1", nr=2, klucz="k", tresc=BEZ_TERMINU)
        self.assertEqual(self.kolejnosc, [("przed", "poczta", BEZ_TERMINU), ("POST", "wyslij"), ("po", "poczta", BEZ_TERMINU)])

    def test_poczta_bez_tresci_czyta_szkic(self):
        k = self._klient()
        odp = {"wersja": {"nr": 2, "tresc_text": BEZ_TERMINU}}
        with mock.patch.object(Klient, "szkic_poczty", return_value=odp) as szkic, \
                mock.patch.object(Klient, "_wywolaj", side_effect=self._post({})), \
                mock.patch.object(Klient, "w_organizacji", return_value=mock.Mock()):
            k.wyslij_szkic_poczty("S1", nr=2, klucz="k")
        szkic.assert_called_once_with("S1")
        self.assertEqual(self.kolejnosc[0], ("przed", "poczta", BEZ_TERMINU))

    def test_poczta_blad_odczytu_szkicu_nie_zatrzymuje(self):
        k = self._klient()
        err = io.StringIO()
        with redirect_stderr(err), mock.patch.object(Klient, "szkic_poczty", side_effect=RuntimeError("503")), \
                mock.patch.object(Klient, "_wywolaj", side_effect=self._post({"stan": "wyslana"})) as post, \
                mock.patch.object(Klient, "w_organizacji", return_value=mock.Mock()):
            self.assertEqual(k.wyslij_szkic_poczty("S1", nr=2, klucz="k"), {"stan": "wyslana"})
        post.assert_called_once()
        self.assertIn("nie odczytałem", err.getvalue())

    def test_widocznosc_external_czyta_wpis_i_sprawdza(self):
        k = self._klient()
        with mock.patch.object(Klient, "wpis_sprawy", return_value={"content": BEZ_TERMINU}) as wpis, \
                mock.patch.object(Klient, "_wywolaj", side_effect=self._post({"visibility": "public"})), \
                mock.patch.object(Klient, "w_organizacji", return_value=mock.Mock()):
            k.zmien_widocznosc("T1", "external", ticket_id="S1", entry_id="E1")
        wpis.assert_called_once_with("S1", "E1")
        self.assertEqual(self.kolejnosc, [("przed", "zmiana widoczności", BEZ_TERMINU), ("PATCH", "visibility"),
                                          ("po", "zmiana widoczności", BEZ_TERMINU)])

    def test_widocznosc_wewnetrzna_i_wyrownanie_bez_bramki(self):
        k = self._klient()
        with mock.patch.object(Klient, "wpis_sprawy") as wpis, \
                mock.patch.object(Klient, "_wywolaj", side_effect=self._post({})):
            k.zmien_widocznosc("T1", "internal", ticket_id="S1", entry_id="E1")
            k.zmien_widocznosc("T1", "external")                       # wyrównanie po wpisie z plikami
        wpis.assert_not_called()
        self.assertEqual(self.kolejnosc, [("PATCH", "visibility"), ("PATCH", "visibility")])

    def test_cli_wpis_widocznosc_przekazuje_sprawe_i_wpis(self):
        src = Path(cli.__file__).read_text(encoding="utf-8")
        self.assertIn('klient.zmien_widocznosc(tid, args.poziom, powod=args.powod, ticket_id=str(sprawa["id"]),', src)


class TestObietnicaDo(Baza):
    def test_termin_z_flagi(self):
        self.assertEqual(bramka.termin_z_flagi("2027-01-05", dzis=date(2026, 12, 28)), "2027-01-05T16:00+01:00")
        self.assertEqual(bramka.termin_z_flagi("2027-01-05 10:30", dzis=date(2026, 12, 28)), "2027-01-05T10:30+01:00")
        self.assertEqual(bramka.termin_z_flagi("jutro", dzis=date(2026, 12, 28)), "2026-12-29T16:00+01:00")
        with self.assertRaises(ValueError):
            bramka.termin_z_flagi("w przyszłym tygodniu")

    def test_bez_ostrzezenia_i_zadanie_z_data(self):
        bramka.OPCJE["obietnica_do"] = "2027-01-05T16:00+01:00"
        b = self.bramka()
        self.assertEqual(b.przed_wyjsciem(rodzaj="wpis", ticket_id="S1", tresc=BEZ_TERMINU), [])
        self.assertEqual(self.komunikaty, [])
        klient = mock.Mock(na_rzecz=None)
        klient.zaloz_zadanie.return_value = {"id": "Z1"}
        with mock.patch.object(b, "czy_flota", return_value=True), mock.patch.object(b, "_juz_jest", return_value=None), \
                mock.patch.object(b, "_konto", return_value="ja"):
            w = b.po_wyjsciu(klient, rodzaj="wpis", ticket_id="S1", tresc=BEZ_TERMINU)
        self.assertEqual(klient.zaloz_zadanie.call_args.kwargs["termin"], "2027-01-05T16:00+01:00")
        self.assertEqual(w[0]["termin_zrodlo"], "flaga")
        self.assertEqual(w[0]["zadanie"], "Z1")
        self.assertEqual([r["termin_zrodlo"] for r in wiersze(self.slad) if r.get("etap") == "wykryto"], ["flaga"])

    def test_gdy_regul_brak_pierwsze_zdanie(self):
        bramka.OPCJE["obietnica_do"] = "2027-01-05T16:00+01:00"
        o = bramka.z_flagi([], "> cytat klienta\nPrzygotujemy wycenę. Reszta bez znaczenia.", "S1")
        self.assertEqual([(x.zdanie, x.termin, x.termin_zrodlo) for x in o],
                         [("Przygotujemy wycenę.", "2027-01-05T16:00+01:00", "flaga")])

    def test_termin_z_tresci_wygrywa(self):
        bramka.OPCJE["obietnica_do"] = "2027-01-05T16:00+01:00"
        o = bramka.z_flagi(ORYG("Wyślę ofertę jutro do 12:00.", teraz=TERAZ, sprawa="S1"), "", "S1")
        self.assertEqual(o[0].termin, "2026-12-29T12:00+01:00")

    def test_bez_flagi_bez_zmian(self):
        o = ORYG(BEZ_TERMINU, teraz=TERAZ, sprawa="S1")
        self.assertIs(bramka.z_flagi(o, BEZ_TERMINU, "S1"), o)


class TestCliFlagi(unittest.TestCase):
    def tearDown(self):
        bramka.OPCJE.update(bez_obietnicy=False, obietnica_do=None)

    def test_parser(self):
        p = cli.zbuduj_parser()
        for argv in (["wpis", "S1", "--tresc", "x"], ["raport", "S1", "r.md"], ["odpowiedz", "S1", "--tresc", "x"],
                     ["poczta", "odpowiedz", "S1", "--opis", "x.md"]):
            try:
                a = p.parse_args(argv + ["--obietnica-do", "jutro"])
            except SystemExit:
                self.fail(argv)
            self.assertEqual(a.obietnica_do, "jutro", argv)

    def _wykonaj(self, argv):
        err = io.StringIO()
        with redirect_stderr(err), mock.patch.object(cli, "_uruchom", return_value=0) as uruchom:
            kod = cli._wykonaj(cli.zbuduj_parser(), argv)
        return kod, err.getvalue(), uruchom

    def test_zla_data_i_sprzecznosc_zatrzymuja_przed_wyslaniem(self):
        kod, err, uruchom = self._wykonaj(["wpis", "S1", "--tresc", "x", "--obietnica-do", "kiedyś"])
        self.assertEqual(kod, 2)
        self.assertIn("--obietnica-do", err)
        uruchom.assert_not_called()
        kod, err, uruchom = self._wykonaj(["wpis", "S1", "--tresc", "x", "--obietnica-do", "jutro", "--bez-obietnicy"])
        self.assertEqual(kod, 2)
        self.assertIn("wykluczają się", err)
        uruchom.assert_not_called()

    def test_dobra_data_ustawia_opcje(self):
        # Polecenie liczy „przeszłość” od zegara, więc data też od zegara (stała 2027-01-05 wybuchała 6.01.2027).
        dzien = date.today() + timedelta(days=7)
        kod, _, uruchom = self._wykonaj(["wpis", "S1", "--tresc", "x", "--obietnica-do", dzien.isoformat()])
        self.assertEqual(kod, 0)
        uruchom.assert_called_once()
        self.assertTrue(bramka.OPCJE["obietnica_do"].startswith(f"{dzien.isoformat()}T16:00+0"), bramka.OPCJE["obietnica_do"])


class TestSysExitWRegulach(unittest.TestCase):
    """Watcher b1c37c93: plik reguł z `sys.exit()` nie może przerwać polecenia ani zatrzymać wiadomości."""

    def tearDown(self):
        bramka.ustaw_reguly(None)

    def test_wczytanie(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "zly.py"
            p.write_text("import sys\nsys.exit(3)\n", encoding="utf-8")
            err = io.StringIO()
            with redirect_stderr(err):
                self.assertEqual(bramka.wczytaj_reguly(str(p))[1], bramka.WBUDOWANE_REGULY)
            self.assertIn("nie wczytałem", err.getvalue())

    def test_analiza_przed_i_po_wysylce(self):
        k = Klient(baza="https://sf.example.com", klucz="sk_test_x")
        b = mock.Mock()
        b.przed_wyjsciem.side_effect = SystemExit(3)
        b.po_wyjsciu.side_effect = SystemExit(3)
        k.bramka, k.bramka_w_tle = b, False
        err = io.StringIO()
        with redirect_stderr(err), mock.patch.object(Klient, "_wywolaj", return_value={"id": "w1"}) as post, \
                mock.patch.object(Klient, "w_organizacji", return_value=mock.Mock()):
            self.assertEqual(k.wpis("S1", BEZ_TERMINU, widocznosc="public")["id"], "w1")
        post.assert_called_once()


if __name__ == "__main__":
    unittest.main()

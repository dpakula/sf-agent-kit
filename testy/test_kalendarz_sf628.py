"""Kit: `sf-kit kalendarz` — kalendarz SF bez ręcznego API (SF-628, tor SF-629).

v1.0.0 (09.12.2026) - APro Agents / borys-sf

CZEGO PILNUJĄ
· okno: domyślnie dziś + 14 dni, samo --od / samo --do, --do przed --od i > 400 dni = kod 2 bez zapytania;
· --typy po polsku i w API, --zewnetrzne dokłada `external` (bez niego serwer pomija warstwę ICS);
· siatka = jedno GET `/calendar?from&to[&types][&mine]`, wydruk w strefie z odpowiedzi, całodniówka bez godzin;
· `wydarzenie`: „RRRR-MM-DD HH:MM” w strefie Organizacji (zima +01:00), koniec domyślnie +1 h, koniec < start = kod 2,
  całodniówka w południe UTC; brak id w odpowiedzi = kod 1;
· `subskrypcje --nowa`: bez --do = kod 2 i ZERO zapytań; adres z tokenem trafia do pliku 600, NIGDY na stdout/stderr;
  istniejący plik nie jest nadpisywany;
· `moje-kalendarze`: maska adresu, stan błędu widoczny; --odswiez = POST …/odswiez, błąd pobrania = kod 3;
· `moje-kalendarze --dodaj` czyta adres z PLIKU: brak pliku/adresu = kod 2 bez zapytania; adres tylko w ciele POST,
  nigdy na stdout/stderr; parser nie ma opcji przyjmującej adres wprost.

Uruchomienie: `python3 -m unittest testy.test_kalendarz_sf628`
"""
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, kalendarz  # noqa: E402
from sf_kit.api import BladAPI, Klient  # noqa: E402

TOKEN_URL = "https://sales-forge.pl/api/v1/calendar/ics/org-uuid/TAJNY-TOKEN-123"
SIATKA = {"from": "2026-12-09T00:00:00+01:00", "to": "2026-12-23T00:00:00+01:00", "timezone": "Europe/Warsaw",
          "truncated_days": [],
          "events": [
              {"id": "event:1", "type": "event", "title": "Przegląd", "starts_at": "2026-12-10T08:00:00Z",
               "ends_at": "2026-12-10T09:30:00Z", "all_day": False},
              {"id": "ticket:2:created", "type": "ticket", "title": "Nowa sprawa", "starts_at": "2026-12-09T07:35:00Z",
               "powod": "created", "ref": "SF-629"},
              {"id": "external:3", "type": "external", "title": "Urlop", "starts_at": "2026-12-11T12:00:00Z",
               "all_day": True, "ref": "iCloud"},
          ]}
MOJE = [{"id": "k1", "nazwa": "iCloud Garaż", "url_maska": "p42-caldav.icloud.com/…/abc.ics", "enabled": True,
         "last_fetch_at": "2026-12-09T07:00:00Z", "last_status": "blad",
         "last_error": "serwer kalendarza odmówił dostępu", "last_event_count": 12}]


def klient_z(odpowiedzi: dict, wywolania: list) -> Klient:
    k = Klient(baza="https://sf.test", klucz="x", organizacja="org-uuid")

    def _wywolaj(metoda, sciezka, *, cialo=None):
        wywolania.append((metoda, sciezka, cialo))
        for fragment, odp in odpowiedzi.items():
            if sciezka.startswith(fragment):
                if isinstance(odp, Exception):
                    raise odp
                return odp
        raise BladAPI("brak", kod=404)

    k._wywolaj = _wywolaj
    return k


def odpowiedzi(**zmiany):
    o = {"calendar/ustawienia": {"domyslna_strefa": "Europe/Warsaw"}, "calendar/moje-kalendarze/": {},
         "calendar/moje-kalendarze": MOJE, "calendar/subskrypcje": [], "calendar/wydarzenia": {},
         "calendar/nadchodzace": [], "calendar/terminy": [], "calendar?": SIATKA}
    o.update(zmiany)
    return o


def uruchom(argv, klient):
    args = cli.zbuduj_parser().parse_args(["--org", "sf", *argv])
    org = SimpleNamespace(slug="sf", uuid="org-uuid", nazwa="SalesForge")
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
            mock.patch.object(cli, "_klient_i_organizacja", return_value=(klient, org)), \
            redirect_stdout(out), redirect_stderr(err):
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


class TestCzysteFunkcje(unittest.TestCase):
    def test_okno(self):
        d = date(2026, 12, 9)
        self.assertEqual(kalendarz.okno(None, None, dzis=d), (d, date(2026, 12, 23)))
        self.assertEqual(kalendarz.okno("2026-12-01", None, dni=7, dzis=d), (date(2026, 12, 1), date(2026, 12, 8)))
        self.assertEqual(kalendarz.okno(None, "2026-12-31", dni=10, dzis=d), (date(2026, 12, 21), date(2026, 12, 31)))
        for od, do in (("2026-12-10", "2026-12-01"), ("2026-01-01", "2027-12-31"), ("10.12.2026", None)):
            with self.assertRaises(kalendarz.ZleWejscie):
                kalendarz.okno(od, do, dzis=d)

    def test_typy(self):
        self.assertIsNone(kalendarz.typy(None))
        self.assertEqual(kalendarz.typy("sprawy,zadanie,event"), ["ticket", "task", "event"])
        self.assertEqual(kalendarz.typy(None, zewnetrzne=True), ["ticket", "task", "milestone", "event", "external"])
        with self.assertRaises(kalendarz.ZleWejscie):
            kalendarz.typy("urlopy")

    def test_cialo_wydarzenia_strefa_i_domyslny_koniec(self):
        tz = kalendarz.strefa("Europe/Warsaw")
        c = kalendarz.cialo_wydarzenia(tytul=" Przegląd ", start="2026-12-10 09:00", koniec=None, caly_dzien=False,
                                       opis=None, miejsce="Łódź", tz=tz)
        self.assertEqual(c["starts_at"], "2026-12-10T09:00:00+01:00")
        self.assertEqual(c["ends_at"], "2026-12-10T10:00:00+01:00")
        self.assertEqual((c["title"], c["location"], c["all_day"]), ("Przegląd", "Łódź", False))
        lato = kalendarz.cialo_wydarzenia(tytul="x", start="2026-07-01 09:00", koniec="2026-07-01 09:30",
                                          caly_dzien=False, opis=None, miejsce=None, tz=tz)
        self.assertEqual(lato["starts_at"], "2026-07-01T09:00:00+02:00")
        dzien = kalendarz.cialo_wydarzenia(tytul="x", start="2026-12-24", koniec=None, caly_dzien=True,
                                           opis=None, miejsce=None, tz=tz)
        self.assertEqual(dzien["starts_at"], "2026-12-24T12:00:00+00:00")
        self.assertNotIn("ends_at", dzien)
        for start, koniec in (("2026-12-10 10:00", "2026-12-10 09:00"), ("jutro", None)):
            with self.assertRaises(kalendarz.ZleWejscie):
                kalendarz.cialo_wydarzenia(tytul="x", start=start, koniec=koniec, caly_dzien=False, opis=None,
                                           miejsce=None, tz=tz)

    def test_linie_siatki_strefa_i_calodniowka(self):
        linie = kalendarz.linie_siatki(SIATKA)
        self.assertIn("śr 09.12 08:35", linie[0])
        self.assertIn("(utworzona)", linie[0])
        self.assertIn("cz 10.12 09:00–10:30", linie[1])
        self.assertIn("pt 11.12  cały dzień", linie[2])
        obciete = kalendarz.linie_siatki({**SIATKA, "truncated_days": ["2026-12-10"]})
        self.assertIn("obciął", obciete[-1])


class TestPolecenie(unittest.TestCase):
    def test_siatka_jedno_get_z_parametrami(self):
        wywolania: list = []
        kod, out, _ = uruchom(["kalendarz", "--od", "2026-12-09", "--dni", "14", "--zewnetrzne", "--moje"],
                              klient_z(odpowiedzi(), wywolania))
        self.assertEqual(kod, 0)
        self.assertEqual(len(wywolania), 1)
        metoda, sciezka, _ = wywolania[0]
        self.assertEqual(metoda, "GET")
        self.assertIn("from=2026-12-09&to=2026-12-23", sciezka)
        self.assertIn("types=ticket%2Ctask%2Cmilestone%2Cevent%2Cexternal", sciezka)
        self.assertIn("mine=true", sciezka)
        self.assertIn("Urlop", out)

    def test_zle_okno_bez_zapytania(self):
        wywolania: list = []
        kod, _, err = uruchom(["kalendarz", "--od", "2026-12-10", "--do", "2026-12-01"], klient_z(odpowiedzi(), wywolania))
        self.assertEqual((kod, wywolania), (2, []))
        self.assertIn("przed", err)

    def test_wydarzenie(self):
        wywolania: list = []
        w = {"id": "e-1", "title": "Przegląd", "starts_at": "2026-12-10T08:00:00Z", "ends_at": "2026-12-10T09:00:00Z"}
        kod, out, _ = uruchom(["kalendarz", "wydarzenie", "--tytul", "Przegląd", "--start", "2026-12-10 09:00"],
                              klient_z(odpowiedzi(**{"calendar/wydarzenia": w}), wywolania))
        self.assertEqual(kod, 0)
        post = [c for m, s, c in wywolania if m == "POST"]
        self.assertEqual(post, [{"title": "Przegląd", "starts_at": "2026-12-10T09:00:00+01:00", "all_day": False,
                                 "ends_at": "2026-12-10T10:00:00+01:00"}])
        self.assertIn("id: e-1", out)
        kod, _, err = uruchom(["kalendarz", "wydarzenie", "--tytul", "x", "--start", "2026-12-10 09:00"],
                              klient_z(odpowiedzi(), []))
        self.assertEqual(kod, 1)
        self.assertIn("nie potwierdził", err)

    def test_nowa_subskrypcja_bez_pliku_nic_nie_wysyla(self):
        wywolania: list = []
        kod, out, err = uruchom(["kalendarz", "subskrypcje", "--nowa", "iPhone"], klient_z(odpowiedzi(), wywolania))
        self.assertEqual((kod, wywolania), (2, []))
        self.assertIn("--do", err)

    def test_nowa_subskrypcja_adres_tylko_w_pliku_600(self):
        odp = odpowiedzi(**{"calendar/subskrypcje": {"id": "s1", "label": "iPhone", "url": TOKEN_URL}})
        with tempfile.TemporaryDirectory() as kat:
            cel = Path(kat) / "feed.txt"
            kod, out, err = uruchom(["kalendarz", "subskrypcje", "--nowa", "iPhone", "--do", str(cel)],
                                    klient_z(odp, []))
            self.assertEqual(kod, 0)
            self.assertNotIn("TAJNY-TOKEN", out + err)
            self.assertEqual(cel.read_text().strip(), TOKEN_URL)
            self.assertEqual(stat.S_IMODE(os.stat(cel).st_mode), 0o600)
            wywolania: list = []
            kod, _, err = uruchom(["kalendarz", "subskrypcje", "--nowa", "x", "--do", str(cel)], klient_z(odp, wywolania))
            self.assertEqual((kod, wywolania), (2, []))
            self.assertEqual(cel.read_text().strip(), TOKEN_URL)

    def test_moje_kalendarze_i_odswiez(self):
        kod, out, _ = uruchom(["kalendarz", "moje-kalendarze"], klient_z(odpowiedzi(), []))
        self.assertEqual(kod, 0)
        self.assertIn("p42-caldav.icloud.com/…/abc.ics", out)
        self.assertIn("BŁĄD", out)
        wywolania: list = []
        odp = odpowiedzi(**{"calendar/moje-kalendarze/": {"status": "blad", "blad": "404"}})
        kod, out, _ = uruchom(["kalendarz", "moje-kalendarze", "--odswiez", "k1"], klient_z(odp, wywolania))
        self.assertEqual(kod, 3)
        self.assertEqual(wywolania[0][:2], ("POST", "calendar/moje-kalendarze/k1/odswiez"))

    def test_nadchodzace_dni_nie_koliduja_z_oknem(self):
        wywolania: list = []
        kod, _, _ = uruchom(["kalendarz", "nadchodzace", "--dni", "30"], klient_z(odpowiedzi(), wywolania))
        self.assertEqual(kod, 0)
        self.assertIn("dni=30", [s for _, s, _ in wywolania if s.startswith("calendar/nadchodzace")][0])

    def test_dodanie_kalendarza_z_pliku_bez_echa(self):
        adres = "webcal://p42-caldav.icloud.com/published/2/SEKRET-ICLOUD"
        k = {"id": "k9", "nazwa": "Garaż", "url_maska": "p42-caldav.icloud.com/…/ICLOUD", "enabled": True,
             "last_status": "ok", "last_event_count": 3}
        with tempfile.TemporaryDirectory() as kat:
            plik = Path(kat) / "adres.txt"
            plik.write_text("\n" + adres + "\n")
            wywolania: list = []
            kod, out, err = uruchom(["kalendarz", "moje-kalendarze", "--dodaj", "Garaż", "--z-pliku", str(plik)],
                                    klient_z(odpowiedzi(**{"calendar/moje-kalendarze": k}), wywolania))
            self.assertEqual(kod, 0)
            self.assertEqual(wywolania, [("POST", "calendar/moje-kalendarze", {"nazwa": "Garaż", "url": adres})])
            self.assertNotIn("SEKRET", out + err)
            self.assertIn("p42-caldav.icloud.com/…/ICLOUD", out)
            plik.write_text("to nie adres\n")
            for argv in (["--dodaj", "Garaż", "--z-pliku", str(plik)], ["--dodaj", "Garaż"],
                         ["--dodaj", "G", "--z-pliku", str(Path(kat) / "brak.txt")]):
                wywolania = []
                kod, out, err = uruchom(["kalendarz", "moje-kalendarze", *argv], klient_z(odpowiedzi(), wywolania))
                self.assertEqual((kod, wywolania), (2, []), argv)

    def test_brak_opcji_na_adres_ics(self):
        pomoc = cli.zbuduj_parser().parse_args(["kalendarz", "moje-kalendarze"])
        self.assertFalse(any(k in vars(pomoc) for k in ("url", "adres")))


if __name__ == "__main__":
    unittest.main()

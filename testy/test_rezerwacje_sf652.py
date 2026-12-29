"""Kit: `sf-kit rezerwacje` / `sf-kit rezerwacja <id> --odwolaj|--potwierdz` — rezerwacje zasobów bez ręcznego API (SF-652).

v1.1.1 (13.12.2026) - APro Agents / borys-sf · luka z bramki a7858a70: akcja polecenia w kontroli śladu
v1.1.0 (13.12.2026) - APro Agents / borys-sf · uwagi bramki 2b3cfc4d: niejednoznaczna nazwa zasobu, bez drugiego
  identycznego śladu przy powtórnym --odwolaj
v1.0.0 (13.12.2026) - APro Agents / borys-sf

CZEGO PILNUJĄ
· lista: bez filtrów = gołe GET `/calendar/rezerwacje` (serwer bierze „od wczoraj”); --od/--do w strefie Organizacji,
  --do WŁĄCZNIE (do API idzie początek dnia następnego); --zasob po slugu/nazwie/id → uuid zasobu; nieznany zasób
  i --do przed --od = kod 2 bez zapytania o rezerwacje; 503 (brak migracji) i 403 (brak tickets:update) z komunikatem;
· zmiana: tylko PEŁNE id (skrót = kod 2, zero zapytań); --odwolaj i --potwierdz wykluczają się i jedno jest wymagane;
  sukces = status z ODPOWIEDZI SF (inny status = kod 1, bez śladu); 404 = kod 1;
· ślad na osi: wewnętrzny wpis na sprawie rezerwacji z zasobem, terminem w strefie Organizacji i --notka;
  wpis nieudany albo rezerwacja bez sprawy z --notka = kod 3 (zmiana statusu się udała, ślad nie);
· --notka pusta albo > 500 znaków = kod 2 bez zapytań;
· dwa zasoby o tej samej nazwie = kod 2 (nie pierwszy z listy); powtórne --odwolaj, gdy NAJNOWSZY ślad tej rezerwacji
  to ta sama akcja bez nowej notki = bez drugiego wpisu (wskazany istniejący); błąd odczytu dziennika = ślad i tak.

Uruchomienie: `python3 -m unittest testy.test_rezerwacje_sf652`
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

from sf_kit import cli, kalendarz  # noqa: E402
from sf_kit.api import BladAPI, Klient  # noqa: E402

REZ_ID = "5f0c2b8e-1d2a-4c3b-9e4f-a1b2c3d4e5f6"
SPRAWA = "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"
ZASOBY = [{"id": "11111111-2222-4333-8444-555555555555", "slug": "studio-przyklad", "nazwa": "Studio Przykład Łódź"},
          {"id": "66666666-7777-4888-8999-000000000000", "slug": "myjnia", "nazwa": "Myjnia"}]
REZ = {"id": REZ_ID, "title": "Detailing — Anna", "starts_at": "2026-12-19T09:00:00Z", "ends_at": "2026-12-19T10:00:00Z",
       "status": "do_potwierdzenia", "zrodlo": "lead", "ticket_id": SPRAWA, "kolizja": False,
       "zasob_id": ZASOBY[0]["id"], "zasob_slug": "studio-przyklad", "zasob_nazwa": "Studio Przykład Łódź"}


def klient_z(odpowiedzi: dict, wywolania: list) -> Klient:
    k = Klient(baza="https://sf.test", klucz="x", organizacja="org-uuid")

    def _wywolaj(metoda, sciezka, *, cialo=None):
        wywolania.append((metoda, sciezka, cialo))
        for fragment, odp in odpowiedzi.items():
            if sciezka.startswith(fragment):
                if isinstance(odp, Exception):
                    raise odp
                return odp(sciezka) if callable(odp) else odp
        raise BladAPI("brak", kod=404)

    k._wywolaj = _wywolaj
    return k


def odpowiedzi(**zmiany):
    o = {"calendar/ustawienia": {"domyslna_strefa": "Europe/Warsaw"}, "calendar/zasoby": ZASOBY,
         "calendar/rezerwacje/": lambda s: {**REZ, "status": "odwolane" if s.endswith("/odwolaj") else "potwierdzone"},
         "calendar/rezerwacje": [REZ], f"tickets/{SPRAWA}/entries": {"id": "wpis-1"}}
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


def sciezki(wywolania, metoda=None):
    return [s for m, s, _ in wywolania if metoda is None or m == metoda]


class TestCzysteFunkcje(unittest.TestCase):
    def test_czy_uuid(self):
        self.assertTrue(kalendarz.czy_uuid(REZ_ID))
        self.assertTrue(kalendarz.czy_uuid(REZ_ID.upper()))
        for zly in ("5f0c2b8e", "", None, REZ_ID + "0", "5f0c2b8e1d2a4c3b9e4fa1b2c3d4e5f6"):
            self.assertFalse(kalendarz.czy_uuid(zly), zly)

    def test_okno_rezerwacji_do_wlacznie_w_strefie(self):
        tz = kalendarz.strefa("Europe/Warsaw")
        self.assertEqual(kalendarz.okno_rezerwacji(None, None, tz), (None, None))
        self.assertEqual(kalendarz.okno_rezerwacji("2026-12-01", "2026-12-01", tz),
                         ("2026-12-01T00:00:00+01:00", "2026-12-02T00:00:00+01:00"))
        self.assertEqual(kalendarz.okno_rezerwacji(None, "2026-07-31", tz), (None, "2026-08-01T00:00:00+02:00"))
        for od, do in (("2026-12-10", "2026-12-01"), ("10.12.2026", None), (None, "jutro")):
            with self.assertRaises(kalendarz.ZleWejscie):
                kalendarz.okno_rezerwacji(od, do, tz)

    def test_zasob_po_slugu_nazwie_i_id(self):
        for w in ("studio-przyklad", "STUDIO PRZYKŁAD ŁÓDŹ", ZASOBY[0]["id"]):
            self.assertEqual(kalendarz.zasob_po_nazwie(ZASOBY, w)["slug"], "studio-przyklad", w)
        with self.assertRaises(kalendarz.ZleWejscie) as e:
            kalendarz.zasob_po_nazwie(ZASOBY, "garaz")                       # bez dopasowań częściowych
        self.assertIn("studio-przyklad (Studio Przykład Łódź)", str(e.exception))

    def test_zasob_niejednoznaczny_to_blad_nie_pierwszy_z_listy(self):
        dwa = ZASOBY + [{"id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "slug": "myjnia-2", "nazwa": "Myjnia"}]
        with self.assertRaises(kalendarz.ZleWejscie):
            kalendarz.zasob_po_nazwie(dwa, "myjnia ")
        self.assertEqual(kalendarz.zasob_po_nazwie(dwa, "myjnia-2")["slug"], "myjnia-2")   # slug rozstrzyga

    def test_slad_juz_jest_tylko_gdy_najnowszy_to_ta_sama_akcja(self):
        z = kalendarz.znacznik_sladu(REZ_ID)
        odw = {"id": "w1", "created_at": "2026-12-13T10:00:00Z", "content": f"Rezerwacja X na T odwołana {z}."}
        pot = {"id": "w2", "created_at": "2026-12-13T11:00:00Z", "content": f"Rezerwacja X na T potwierdzona {z}."}
        cudzy = {"id": "w3", "created_at": "2026-12-13T12:00:00Z",
                 "content": f"Rezerwacja X na T odwołana {kalendarz.znacznik_sladu(SPRAWA)}."}
        self.assertIsNone(kalendarz.slad_juz_jest([], REZ_ID, "odwolaj", None))
        self.assertEqual(kalendarz.slad_juz_jest([odw, cudzy], REZ_ID, "odwolaj", None), "w1")
        self.assertIsNone(kalendarz.slad_juz_jest([pot, odw], REZ_ID, "odwolaj", None))    # najnowszy = potwierdzenie
        self.assertEqual(kalendarz.slad_juz_jest([pot, odw], REZ_ID, "potwierdz", None), "w2")
        self.assertIsNone(kalendarz.slad_juz_jest([odw], REZ_ID, "odwolaj", "nowy powód"))
        z_notka = {**odw, "content": odw["content"] + "\n\nNotka: test"}
        self.assertEqual(kalendarz.slad_juz_jest([z_notka], REZ_ID, "odwolaj", "test"), "w1")

    def test_notka(self):
        self.assertIsNone(kalendarz.sprawdz_notke(None))
        self.assertEqual(kalendarz.sprawdz_notke("  test Damiana  "), "test Damiana")
        for zla in ("   ", "x" * 501):
            with self.assertRaises(kalendarz.ZleWejscie):
                kalendarz.sprawdz_notke(zla)

    def test_linia_i_slad(self):
        tz = kalendarz.strefa("Europe/Warsaw")
        linia = kalendarz.linia_rezerwacji({**REZ, "kolizja": True}, tz)
        self.assertIn("so 19.12 10:00–11:00  KOLIZJA", linia)
        self.assertIn("KOLIZJA, do potwierdzenia", linia)
        self.assertIn(f"id: {REZ_ID}", linia)
        self.assertNotIn("KOLIZJA", kalendarz.linia_rezerwacji({**REZ, "kolizja": True, "status": "odwolane"}, tz))
        slad = kalendarz.tresc_sladu(REZ, "odwolaj", tz, "rezerwacja testowa")
        self.assertIn("Studio Przykład Łódź na 19.12.2026 10:00 odwołana", slad)
        self.assertIn("Notka: rezerwacja testowa", slad)
        self.assertNotIn("Notka", kalendarz.tresc_sladu(REZ, "potwierdz", tz, None))


class TestLista(unittest.TestCase):
    def test_bez_filtrow_gole_get(self):
        w = []
        kod, out, _ = uruchom(["rezerwacje"], klient_z(odpowiedzi(), w))
        self.assertEqual(kod, 0)
        self.assertIn("calendar/rezerwacje", sciezki(w))
        self.assertNotIn("calendar/zasoby", sciezki(w))
        self.assertIn("Detailing — Anna", out)
        self.assertIn("sf-kit rezerwacja <id>", out)

    def test_filtry_w_strefie_i_zasob_po_slugu(self):
        w = []
        kod, _, _ = uruchom(["rezerwacje", "--od", "2026-12-01", "--do", "2026-12-31", "--zasob", "studio-przyklad",
                             "--status", "do_potwierdzenia"], klient_z(odpowiedzi(), w))
        self.assertEqual(kod, 0)
        zapytanie = [s for s in sciezki(w) if s.startswith("calendar/rezerwacje?")][0]
        self.assertIn("od=2026-12-01T00%3A00%3A00%2B01%3A00", zapytanie)
        self.assertIn("do=2027-01-01T00%3A00%3A00%2B01%3A00", zapytanie)
        self.assertIn(f"zasob={ZASOBY[0]['id']}", zapytanie)
        self.assertIn("status=do_potwierdzenia", zapytanie)

    def test_zle_dane_bez_zapytania_o_rezerwacje(self):
        for argv in (["--zasob", "garaz"], ["--od", "2026-12-10", "--do", "2026-12-01"]):
            w = []
            kod, _, err = uruchom(["rezerwacje", *argv], klient_z(odpowiedzi(), w))
            self.assertEqual(kod, 2, argv)
            self.assertFalse([s for s in sciezki(w) if s.startswith("calendar/rezerwacje")], argv)

    def test_503_i_403_z_komunikatem(self):
        for blad, fraza in ((BladAPI("x", kod=503), "migrację"), (BladAPI("x", kod=403), "tickets:update")):
            kod, _, err = uruchom(["rezerwacje"], klient_z(odpowiedzi(**{"calendar/rezerwacje": blad}), []))
            self.assertEqual(kod, 1)
            self.assertIn(fraza, err)

    def test_json(self):
        kod, out, _ = uruchom(["rezerwacje", "--json"], klient_z(odpowiedzi(), []))
        self.assertEqual((kod, json.loads(out)[0]["id"]), (0, REZ_ID))


class TestZmiana(unittest.TestCase):
    def test_odwolanie_z_notka_zostawia_slad_na_sprawie(self):
        w = []
        kod, out, err = uruchom(["rezerwacja", REZ_ID, "--odwolaj", "--notka", "rezerwacja testowa"],
                                klient_z(odpowiedzi(), w))
        self.assertEqual(kod, 0, err)
        self.assertIn(f"calendar/rezerwacje/{REZ_ID}/odwolaj", sciezki(w, "POST"))
        wpis = [c for m, s, c in w if s == f"tickets/{SPRAWA}/entries"][0]
        self.assertEqual(wpis["visibility"], "internal")
        self.assertIn("odwołana", wpis["content"])
        self.assertIn("Notka: rezerwacja testowa", wpis["content"])
        self.assertIn("wpis wpis-1", out)

    def test_potwierdzenie(self):
        w = []
        kod, out, _ = uruchom(["rezerwacja", REZ_ID, "--potwierdz"], klient_z(odpowiedzi(), w))
        self.assertEqual(kod, 0)
        self.assertIn(f"calendar/rezerwacje/{REZ_ID}/potwierdz", sciezki(w, "POST"))
        self.assertIn("Rezerwacja potwierdzona", out)

    def test_skrot_id_i_zla_notka_bez_zapytan(self):
        for argv in (["5f0c2b8e", "--odwolaj"], [REZ_ID, "--odwolaj", "--notka", "x" * 501]):
            w = []
            kod, _, _ = uruchom(["rezerwacja", *argv], klient_z(odpowiedzi(), w))
            self.assertEqual((kod, w), (2, []), argv)

    def test_akcja_wymagana_i_jedna(self):
        for argv in ([REZ_ID], [REZ_ID, "--odwolaj", "--potwierdz"]):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                cli.zbuduj_parser().parse_args(["--org", "sf", "rezerwacja", *argv])

    def test_status_z_odpowiedzi_inny_niz_oczekiwany_to_porazka_bez_sladu(self):
        w = []
        o = odpowiedzi(**{"calendar/rezerwacje/": {**REZ, "status": "do_potwierdzenia"}})
        kod, _, err = uruchom(["rezerwacja", REZ_ID, "--odwolaj"], klient_z(o, w))
        self.assertEqual(kod, 1)
        self.assertIn("nie potwierdził", err)
        self.assertNotIn(f"tickets/{SPRAWA}/entries", sciezki(w))

    def test_404(self):
        kod, _, err = uruchom(["rezerwacja", REZ_ID, "--odwolaj"],
                              klient_z(odpowiedzi(**{"calendar/rezerwacje/": BladAPI("x", kod=404)}), []))
        self.assertEqual(kod, 1)
        self.assertIn("Nie ma takiej rezerwacji", err)

    def test_bez_sprawy_notka_bez_miejsca_kod_3(self):
        w = []
        o = odpowiedzi(**{"calendar/rezerwacje/": {**REZ, "ticket_id": None, "status": "odwolane"}})
        kod, out, err = uruchom(["rezerwacja", REZ_ID, "--odwolaj", "--notka", "test"], klient_z(o, w))
        self.assertEqual(kod, 3)
        self.assertIn("Rezerwacja odwołana", out)
        self.assertIn("notki nie ma gdzie zapisać", err)
        self.assertFalse([s for s in sciezki(w) if s.startswith("tickets/")])

    def test_slad_nieudany_kod_3(self):
        o = odpowiedzi(**{f"tickets/{SPRAWA}/entries": BladAPI("odmowa", kod=403)})
        kod, out, err = uruchom(["rezerwacja", REZ_ID, "--odwolaj"], klient_z(o, []))
        self.assertEqual(kod, 3)
        self.assertIn("Rezerwacja odwołana", out)
        self.assertIn("nie zapisał się", err)

    def test_powtorne_odwolanie_bez_drugiego_sladu(self):
        slad = {"id": "w-stary", "created_at": "2026-12-13T10:00:00Z",
                "content": f"Rezerwacja Garaż na 19.12.2026 10:00 odwołana {kalendarz.znacznik_sladu(REZ_ID)}."}
        w = []
        o = {f"tickets/{SPRAWA}/entries?": {"pozycje": [slad]}, **odpowiedzi()}     # GET dziennika przed POST-em
        kod, out, _ = uruchom(["rezerwacja", REZ_ID, "--odwolaj"], klient_z(o, w))
        self.assertEqual(kod, 0)
        self.assertIn("już jest: wpis w-stary", out)
        self.assertNotIn(f"tickets/{SPRAWA}/entries", sciezki(w, "POST"))

    def test_inna_akcja_w_dzienniku_daje_nowy_slad(self):
        """Luka z bramki a7858a70: polecenie musi przekazać do kontroli śladu SWOJĄ akcję — najnowszy ślad
        „potwierdzona” nie wstrzymuje śladu odwołania (mutant z zamienioną akcją przeżywał)."""
        slad = {"id": "w-pot", "created_at": "2026-12-13T10:00:00Z",
                "content": f"Rezerwacja Garaż na 19.12.2026 10:00 potwierdzona {kalendarz.znacznik_sladu(REZ_ID)}."}
        for argv, pisze in ((["--odwolaj"], True), (["--potwierdz"], False)):
            w = []
            o = {f"tickets/{SPRAWA}/entries?": {"pozycje": [slad]}, **odpowiedzi()}
            kod, _, _ = uruchom(["rezerwacja", REZ_ID, *argv], klient_z(o, w))
            self.assertEqual(kod, 0, argv)
            self.assertEqual(f"tickets/{SPRAWA}/entries" in sciezki(w, "POST"), pisze, argv)

    def test_dziennik_nieczytelny_slad_i_tak(self):
        w = []
        o = {f"tickets/{SPRAWA}/entries?": BladAPI("x", kod=500), **odpowiedzi()}
        kod, _, _ = uruchom(["rezerwacja", REZ_ID, "--odwolaj"], klient_z(o, w))
        self.assertEqual(kod, 0)
        self.assertIn(f"tickets/{SPRAWA}/entries", sciezki(w, "POST"))

    def test_json(self):
        kod, out, _ = uruchom(["rezerwacja", REZ_ID, "--potwierdz", "--json"], klient_z(odpowiedzi(), []))
        d = json.loads(out)
        self.assertEqual((kod, d["rezerwacja"]["status"], d["wpis_sladu"]), (0, "potwierdzone", "wpis-1"))


if __name__ == "__main__":
    unittest.main()

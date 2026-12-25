"""Kit: `sf-kit szukaj` i `sf-kit termin` (ADVERTPR-1775, tor SF-7, P7).

v1.0.0 (25.12.2026) - APro Agents / ignacy

CZEGO PILNUJĄ
· szukaj dosłownie = jedno GET `/szukaj?q&zakres&limit` (domyślnie sprawy,wpisy); `--sprawa` filtruje po numerze po
  stronie Kita; pusty wynik = kod 0 + podpowiedź `--wektorowo`;
· szukaj --wektorowo = jedno POST `/retrieval/szukaj` ze `zrodla` ZAWSZE jawnymi (klucz API bez nich widzi tylko KB),
  `sprawa_id` z numeru; `uwaga` i pewność trafiają na wydruk (cisza nie udaje braku danych);
· `ustalenia` tylko po znaczeniu, nieznane źródło, limit poza zakresem = kod 2 BEZ zapytania do wyszukiwarki;
· termin: numer sprawy → `entity_type=ticket`; „RRRR-MM-DD” = cały dzień (południe UTC), „RRRR-MM-DD HH:MM” = strefa
  Organizacji; brak id w odpowiedzi = kod 1; zła data = kod 2 bez POST;
· termin dla zadania po external_id → `entity_type=task`;
· `zglos --termin` nie twierdzi już, że „sprawa nie ma pola terminu” (osobny test w test_windows_zglos_0155).

Uruchomienie: `python3 -m unittest testy.test_szukaj_termin_1775`
"""
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, szukanie, kalendarz  # noqa: E402
from sf_kit.api import BladAPI, Klient  # noqa: E402

SPRAWA = {"id": "11111111-2222-4333-8444-555555555555", "ticket_prefix": "ADVERTPR", "ticket_number": 1775}
DOSLOWNE = {"q": "bramka termin", "zakres": ["sprawy", "wpisy"], "razem": 2, "wyniki": [
    {"rodzaj": "sprawa", "tytul": "Tor SF-7: Pamięć i bramka", "fragment": "Sedno …", "sprawa": "ADVERTPR-1775",
     "kiedy": "2026-12-24T23:09:00Z"},
    {"rodzaj": "wpis", "tytul": "Inna sprawa", "fragment": "termin …", "sprawa": "ADVERTPR-1601",
     "kiedy": "2026-12-20T10:00:00Z"}]}
WEKTOROWE = {"zapytanie": "x", "model": "intfloat/multilingual-e5-small", "wyniki": [
    {"tresc": "Wycenę odeślemy do poniedziałku.", "wynik": 0.912, "zrodlo": {"rodzaj": "entry"},
     "sprawa": {"id": SPRAWA["id"], "numer": "ADVERTPR-1775", "tytul": "Tor SF-7"}}],
    "pewnosc": {"poziom": "srednia"}, "pominieto_bez_dostepu": 1,
    "uwaga": "indeks spraw i wpisów jest w tyle: …"}


def klient_z(odpowiedzi: dict, wywolania: list) -> Klient:
    k = Klient(baza="https://sf.test", klucz="x", organizacja="org-uuid")

    def _wywolaj(metoda, sciezka, *, cialo=None):
        wywolania.append((metoda, sciezka, cialo))
        for fragment, odp in odpowiedzi.items():
            if sciezka.startswith(fragment):
                if isinstance(odp, Exception):
                    raise odp
                return odp(cialo) if callable(odp) else odp
        raise BladAPI("brak", kod=404)

    k._wywolaj = _wywolaj
    return k


def uruchom(argv, klient):
    args = cli.zbuduj_parser().parse_args(["--org", "advertpro-co", *argv])
    org = SimpleNamespace(slug="advertpro-co", uuid="org-uuid", nazwa="ADVERTpro.co")
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="ignacy")), \
            mock.patch.object(cli, "_klient_i_organizacja", return_value=(klient, org)), \
            redirect_stdout(out), redirect_stderr(err):
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


class TestCzysteFunkcje(unittest.TestCase):
    def test_zrodla(self):
        self.assertEqual(szukanie.zrodla(None, wektorowo=False), ["sprawy", "wpisy"])
        self.assertEqual(szukanie.zrodla(None, wektorowo=True), ["ticket", "entry"])
        self.assertEqual(szukanie.zrodla("kb,ticket,wpis", wektorowo=True), ["kb_document", "ticket", "entry"])
        self.assertEqual(szukanie.zrodla("ustalenia", wektorowo=True), ["ustalenie"])
        for tekst, wekt in (("ustalenia", False), ("maile", True), (",", True)):
            with self.assertRaises(kalendarz.ZleWejscie):
                szukanie.zrodla(tekst, wektorowo=wekt)

    def test_czas_terminu(self):
        tz = kalendarz.strefa("Europe/Warsaw")
        self.assertEqual(szukanie.czas_terminu("2026-12-28", tz), ("2026-12-28T12:00:00+00:00", True))
        self.assertEqual(szukanie.czas_terminu("2026-12-28 09:30", tz), ("2026-12-28T09:30:00+01:00", False))
        with self.assertRaises(kalendarz.ZleWejscie):
            szukanie.czas_terminu("jutro", tz)


class TestSzukaj(unittest.TestCase):
    def test_doslownie_jedno_get_i_filtr_sprawy(self):
        wyw: list = []
        k = klient_z({"szukaj?": DOSLOWNE, "tickets/by-number/": SPRAWA}, wyw)
        kod, out, _ = uruchom(["szukaj", "bramka", "termin", "--sprawa", "ADVERTPR-1775"], k)
        self.assertEqual(kod, 0)
        get = [w for w in wyw if w[1].startswith("szukaj?")]
        self.assertEqual(len(get), 1)
        self.assertIn("q=bramka+termin", get[0][1])
        self.assertIn("zakres=sprawy%2Cwpisy", get[0][1])
        self.assertIn("ADVERTPR-1775", out)
        self.assertNotIn("ADVERTPR-1601", out, "--sprawa ma odsiać wyniki innych spraw")

    def test_doslownie_pusto_podpowiada_wektorowo(self):
        k = klient_z({"szukaj?": {"wyniki": [], "razem": 0}}, [])
        kod, out, _ = uruchom(["szukaj", "obietnica", "klienta"], k)
        self.assertEqual(kod, 0)
        self.assertIn("--wektorowo", out)

    def test_wektorowo_zrodla_jawne_sprawa_i_uwaga(self):
        wyw: list = []
        k = klient_z({"retrieval/szukaj": WEKTOROWE, "tickets/by-number/": SPRAWA}, wyw)
        kod, out, _ = uruchom(["szukaj", "obiecaliśmy", "termin", "--wektorowo", "--sprawa", "ADVERTPR-1775"], k)
        self.assertEqual(kod, 0)
        post = [w for w in wyw if w[1] == "retrieval/szukaj"]
        self.assertEqual(len(post), 1)
        self.assertEqual(post[0][0], "POST")
        self.assertEqual(post[0][2]["zrodla"], ["ticket", "entry"], "bez jawnych źródeł klucz API widzi tylko KB")
        self.assertEqual(post[0][2]["sprawa_id"], SPRAWA["id"])
        self.assertIn("0.912", out)
        self.assertIn("uwaga SF: indeks spraw i wpisów jest w tyle", out)
        self.assertIn("pominięte bez dostępu: 1", out)

    def test_zle_wejscie_bez_zapytania(self):
        for argv in (["szukaj", "x", "--zrodla", "ustalenia"], ["szukaj", "x", "--zrodla", "maile"],
                     ["szukaj", "x", "--limit", "500"], ["szukaj", "x", "--wektorowo", "--limit", "60"]):
            wyw: list = []
            kod, _, _ = uruchom(argv, klient_z({"szukaj?": DOSLOWNE, "retrieval/szukaj": WEKTOROWE}, wyw))
            self.assertEqual(kod, 2, argv)
            self.assertFalse([w for w in wyw if w[1].startswith(("szukaj?", "retrieval/"))], argv)

    def test_blad_api_kod_1(self):
        kod, _, err = uruchom(["szukaj", "x"], klient_z({"szukaj?": BladAPI("429 limit", kod=429)}, []))
        self.assertEqual(kod, 1)
        self.assertIn("advertpro-co", err)


class TestTermin(unittest.TestCase):
    def _odp(self, **zmiany):
        o = {"calendar/ustawienia": {"domyslna_strefa": "Europe/Warsaw"}, "tickets/by-number/": SPRAWA,
             "calendar/terminy": lambda cialo: {"id": "d1", **cialo}}
        o.update(zmiany)
        return o

    def test_sprawa_caly_dzien(self):
        wyw: list = []
        kod, out, _ = uruchom(["termin", "ADVERTPR-1775", "2026-12-28", "--etykieta", "wycena dla klienta"],
                              klient_z(self._odp(), wyw))
        self.assertEqual(kod, 0)
        post = [w for w in wyw if w[1] == "calendar/terminy"]
        self.assertEqual(len(post), 1)
        self.assertEqual(post[0][2], {"entity_type": "ticket", "entity_id": SPRAWA["id"],
                                      "due_at": "2026-12-28T12:00:00+00:00", "kind": "due", "all_day": True,
                                      "label": "wycena dla klienta"})
        self.assertIn("ADVERTPR-1775", out)
        self.assertIn("28.12.2026 (cały dzień)", out)

    def test_sprawa_godzina_w_strefie_organizacji(self):
        wyw: list = []
        kod, out, _ = uruchom(["termin", "ADVERTPR-1775", "2026-12-28 09:30", "--rodzaj", "reminder"],
                              klient_z(self._odp(), wyw))
        self.assertEqual(kod, 0)
        cialo = [w for w in wyw if w[1] == "calendar/terminy"][0][2]
        self.assertEqual((cialo["due_at"], cialo["kind"], cialo["all_day"]),
                         ("2026-12-28T09:30:00+01:00", "reminder", False))
        self.assertIn("przypomnienie", out)

    def test_zadanie_po_external_id(self):
        wyw: list = []
        zadanie = {"id": "99999999-2222-4333-8444-555555555555", "external_id": "kickoff:2026-12-25-ignacy-p7.md"}
        with mock.patch.object(cli.koordynator, "po_external_id", return_value=(zadanie, 1, False)):
            kod, _, _ = uruchom(["termin", "kickoff:2026-12-25-ignacy-p7.md", "2026-12-29"],
                                klient_z(self._odp(), wyw))
        self.assertEqual(kod, 0)
        cialo = [w for w in wyw if w[1] == "calendar/terminy"][0][2]
        self.assertEqual((cialo["entity_type"], cialo["entity_id"]), ("task", zadanie["id"]))

    def test_zla_data_bez_post(self):
        wyw: list = []
        kod, _, err = uruchom(["termin", "ADVERTPR-1775", "jutro"], klient_z(self._odp(), wyw))
        self.assertEqual(kod, 2)
        self.assertFalse([w for w in wyw if w[1] == "calendar/terminy"])
        self.assertIn("RRRR-MM-DD", err)

    def test_brak_id_w_odpowiedzi_kod_1(self):
        kod, _, err = uruchom(["termin", "ADVERTPR-1775", "2026-12-28"],
                              klient_z(self._odp(**{"calendar/terminy": {}}), []))
        self.assertEqual(kod, 1)
        self.assertIn("nie potwierdził", err)


if __name__ == "__main__":
    unittest.main()

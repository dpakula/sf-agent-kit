"""Kit: `sf-kit zrodla` — odczyt źródeł danych (reklamy) bez ręcznego API (SF-608, FM-118).

v1.0.0 (01.12.2026) - APro Agents / borys-sf

CZEGO PILNUJĄ
· bez argumentu = rejestr źródeł (wszystkie strony `GET /zrodla`, offset po 200);
· źródło po id albo DOKŁADNEJ nazwie; `--provider meta` bez wskazań = wszystkie źródła dostawcy;
· cztery trasy (kampanie, dane, podział z `?dni=`, przebiegi), `--czesci` wybiera, `--dni` 1–90 (zła = kod 2 bez zapytania);
· polecenie wysyła WYŁĄCZNIE GET;
· w wyniku nie ma `created_by`, `konto`, `konto_maska` ani adresów e-mail (na każdym poziomie, także w podziale);
· część niedostępna = `{"_blad": kod}` + zdanie w `uwagi` + kod 3; zły klucz = kod 1.

Uruchomienie: `python3 -m unittest testy.test_zrodla_sf608`
"""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, zrodla_danych  # noqa: E402
from sf_kit.api import BladAPI, Klient, ZlyKlucz  # noqa: E402

META = "aaaaaaaa-1111-4222-8333-444444444444"
FEED = "bbbbbbbb-1111-4222-8333-444444444444"
REJESTR = [
    {"id": META, "provider": "meta", "nazwa": "Meta Ads · konta MG", "status": "ok", "enabled": True,
     "konto_maska": "Jan K*****", "created_by": "Damian Pakuła <damian@dpakula.pl>", "last_error": None},
    {"id": FEED, "provider": "feed_xml", "nazwa": "Feed salonu", "status": "blad", "enabled": False,
     "konto_maska": None, "created_by": "agata@dpakula.pl", "last_error": "401 od biuro@salon.pl"},
]
KAMPANIE = {"okno": {"od": "2026-11-18", "do": "2026-12-01", "dni": 14},
            "kampanie": [{"id": "120240101491990764", "nazwa": "Formularze MG", "konto": "Jan Kowalski (konto)",
                          "koszt": 4214.13, "klikniecia": 6047.0, "leady_meta": 3.0, "leady_sf": 2, "dopasowanie": []}],
            "bez_dopasowania": [{"kampania": None, "tresc": None, "leady": 10, "powod": "bez_utm"}],
            "leady_dostepne": True, "leady_sf_razem": 12, "leady_sf_dopasowane": 2, "pusto": False, "powod": None}
DANE = {"okno": {"od": "2026-11-18", "do": "2026-12-01", "dni": 14},
        "metryki": [{"kod": "spend", "etykieta": "Wydatki", "format": "waluta", "addytywna": True, "suma": 13893.09}],
        "dni": [{"dzien": "2026-11-18", "wartosci": {"spend": 900.0}}], "pozycje": [], "pusto": False, "powod": None}
PODZIAL = {"okno": None, "metryki": [], "pusto": False, "powod": None,
           "kampanie": [{"id": "1", "nazwa": "K", "konto": "Anna Nowak", "wartosci": {}, "dni": [],
                         "zestawy": [{"id": "2", "nazwa": "Z", "wartosci": {}, "dni": [],
                                      "reklamy": [{"id": "3", "nazwa": "R", "wartosci": {}, "dni": []}]}]}]}
PRZEBIEGI = {"pozycje": [{"started_at": "2026-12-01T15:48:36Z", "status": "ok", "pobrane": 10, "zapisane": 10,
                          "wywolania": 1, "blad": None, "uwaga": "oświadczenie złożone przez ola@firma.pl"}]}


def klient_z(odpowiedzi: dict, wywolania: list, *, strona: int = 200) -> Klient:
    k = Klient(baza="https://sf.test", klucz="x", organizacja="org-uuid")

    def _wywolaj(metoda, sciezka, *, cialo=None):
        wywolania.append((metoda, sciezka))
        if sciezka.startswith("zrodla?"):
            offset = int(sciezka.split("offset=")[1])
            return {"razem": len(REJESTR), "pozycje": REJESTR[offset:offset + strona]}
        for fragment, odp in odpowiedzi.items():
            if fragment in sciezka:
                if isinstance(odp, Exception):
                    raise odp
                return odp
        raise BladAPI("brak", kod=404)

    k._wywolaj = _wywolaj
    return k


def odpowiedzi(**zmiany):
    o = {"/kampanie": KAMPANIE, "/dane": DANE, "/podzial": PODZIAL, "/przebiegi": PRZEBIEGI}
    o.update(zmiany)
    return o


def uruchom(argv, klient):
    args = cli.zbuduj_parser().parse_args(["--org", "formarketing", *argv])
    org = SimpleNamespace(slug="formarketing", uuid="org-uuid", nazwa="ForMarketing")
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
            mock.patch.object(cli, "_klient_i_organizacja", return_value=(klient, org)), \
            redirect_stdout(out), redirect_stderr(err):
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


class TestCzysteFunkcje(unittest.TestCase):
    def test_wybor_po_id_nazwie_i_dostawcy(self):
        self.assertEqual([z["id"] for z in zrodla_danych.wybierz_zrodla(REJESTR, ["feed SALONU", META])[0]], [FEED, META])
        self.assertEqual(zrodla_danych.wybierz_zrodla(REJESTR, ["Meta"]), ([], ["Meta"]))   # fragment nazwy nie łapie
        self.assertEqual([z["id"] for z in zrodla_danych.wybierz_zrodla(REJESTR, [], provider="META")[0]], [META])
        self.assertEqual(zrodla_danych.wybierz_zrodla(REJESTR, [FEED], provider="meta"), ([], [FEED]))

    def test_dni_i_czesci(self):
        self.assertEqual((zrodla_danych.dni(None), zrodla_danych.dni("90")), (14, 90))
        for zle in ("0", "91", "tydzień"):
            with self.assertRaises(zrodla_danych.ZleWejscie):
                zrodla_danych.dni(zle)
        self.assertEqual(zrodla_danych.czesci("przebiegi, kampanie"), ("kampanie", "przebiegi"))
        with self.assertRaises(zrodla_danych.ZleWejscie):
            zrodla_danych.czesci("kampanie,leady")

    def test_sciezki(self):
        s = zrodla_danych.sciezki(META, 30)
        self.assertEqual(s, {"kampanie": f"zrodla/{META}/kampanie?dni=30", "dane": f"zrodla/{META}/dane?dni=30",
                             "podzial": f"zrodla/{META}/podzial?dni=30", "przebiegi": f"zrodla/{META}/przebiegi"})

    def test_bez_osob_na_kazdym_poziomie(self):
        czyste = json.dumps(zrodla_danych.bez_osob({"r": REJESTR, "p": PODZIAL, "k": KAMPANIE, "b": PRZEBIEGI}),
                            ensure_ascii=False)
        for zakazane in ("@", "created_by", "konto_maska", '"konto"', "Kowalski", "Nowak", "Jan K"):
            self.assertNotIn(zakazane, czyste)
        self.assertIn("120240101491990764", czyste)                  # id kampanii zostaje (łączy z UTM)


class TestPolecenie(unittest.TestCase):
    def test_bez_argumentu_rejestr_wszystkie_strony(self):
        wywolania: list = []
        kod, out, _ = uruchom(["zrodla"], klient_z(odpowiedzi(), wywolania, strona=1))
        self.assertEqual(kod, 0)
        self.assertEqual([s for _, s in wywolania], ["zrodla?limit=200&offset=0", "zrodla?limit=200&offset=1"])
        self.assertIn(f"meta\tok\tMeta Ads · konta MG\t{META}", out)
        self.assertIn("(wyłączone)", out)
        self.assertNotIn("@", out)

    def test_rejestr_json_bez_osob(self):
        kod, out, _ = uruchom(["zrodla", "--json"], klient_z(odpowiedzi(), []))
        self.assertEqual(kod, 0)
        self.assertNotIn("created_by", out)
        self.assertEqual(json.loads(out)[1]["last_error"], "401 od biuro")

    def test_pelny_odczyt_tylko_get(self):
        wywolania: list = []
        kod, out, _ = uruchom(["zrodla", "--provider", "meta", "--dni", "30", "--json"], klient_z(odpowiedzi(), wywolania))
        self.assertEqual(kod, 0)
        self.assertEqual({m for m, _ in wywolania}, {"GET"})
        self.assertEqual(len(wywolania), 5)                         # rejestr + 4 części
        self.assertTrue(all("dni=30" in s for _, s in wywolania[1:4]))
        dane = json.loads(out)
        self.assertEqual((dane["wersja"], dane["dni"], dane["organizacja"]), ("zrodla-1.0.0", 30, "formarketing"))
        z = dane["zrodla"][0]
        self.assertEqual((z["id"], z["kampanie"]["leady_sf_razem"], len(z["podzial"]["kampanie"][0]["zestawy"])), (META, 12, 1))
        for zakazane in ("@", "created_by", "konto", "Kowalski", "Nowak"):
            self.assertNotIn(zakazane, out)

    def test_czesci_i_podsumowanie(self):
        wywolania: list = []
        kod, out, _ = uruchom(["zrodla", "Meta Ads · konta MG", "--czesci", "kampanie,przebiegi"],
                              klient_z(odpowiedzi(), wywolania))
        self.assertEqual(kod, 0)
        self.assertEqual(len(wywolania), 3)
        self.assertIn("kampanie: 1 · koszt 4214,13 · leady SF 12 (dopasowane 2)", out)
        self.assertIn("Formularze MG: koszt 4214,13", out)
        self.assertIn("przebiegi: 1 — ostatni 2026-12-01T15:48 ok", out)
        self.assertNotIn("  dane:", out)

    def test_blad_czesci_kod_3(self):
        kod, out, _ = uruchom(["zrodla", META, "--json"], klient_z(odpowiedzi(**{"/podzial": BladAPI("x", kod=403)}), []))
        self.assertEqual(kod, 3)
        dane = json.loads(out)
        self.assertEqual(dane["zrodla"][0]["podzial"], {"_blad": 403})
        self.assertTrue(any("podzial: brak uprawnienia" in u for u in dane["uwagi"]))

    def test_zly_klucz_i_zle_dni(self):
        self.assertEqual(uruchom(["zrodla", META], klient_z(odpowiedzi(**{"/dane": ZlyKlucz("k", kod=401)}), []))[0], 1)
        wywolania: list = []
        kod, _, err = uruchom(["zrodla", META, "--dni", "120"], klient_z(odpowiedzi(), wywolania))
        self.assertEqual((kod, wywolania), (2, []))
        self.assertIn("1–90", err)

    def test_nieznane_zrodlo(self):
        kod, _, err = uruchom(["zrodla", "Google Ads"], klient_z(odpowiedzi(), []))
        self.assertEqual(kod, 1)
        self.assertIn("Google Ads", err)

    def test_zapis_do_katalogu(self):
        with tempfile.TemporaryDirectory() as kat:
            kod, _, err = uruchom(["zrodla", "--wszystkie", "--zapisz", kat + "/"], klient_z(odpowiedzi(), []))
            pliki = list(Path(kat).glob("zrodla-*.json"))
            self.assertEqual((kod, len(pliki)), (0, 1))
            self.assertEqual(len(json.loads(pliki[0].read_text(encoding="utf-8"))["zrodla"]), 2)
            self.assertIn("Zapisano:", err)


if __name__ == "__main__":
    unittest.main()

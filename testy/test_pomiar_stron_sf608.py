"""Kit: `sf-kit pomiar-stron` — odczyt pomiaru stron bez przeglądarki (SF-608).

v1.1.0 (15.12.2026) - APro Agents / borys-sf · SF-670: piąta trasa (`zachowanie`) — liczniki wywołań
v1.0.0 (01.12.2026) - APro Agents / borys-sf

CZEGO PILNUJĄ
· strona znajdowana po domenie (z `www.`, protokołem, ścieżką), id, slugu i DOKŁADNEJ nazwie; „auto” nie łapie czterech salonów;
· cztery trasy (szereg, kampanie, dziennik, zgody/statystyki) z tym samym oknem; zgody dostają `dni` ≤ 90 z uwagą;
· polecenie wysyła WYŁĄCZNIE GET (Kit tylko czyta);
· wynik ma kształt `pomiar-DATA.json` (wersja, zebrano, od, do, serwisy[id, slug, nazwa, domena, 4 części], meta, leady, uwagi);
· adresów e-mail nie ma w wyniku (dziennik niesie „Imię <adres>”), `zlecil_id` wypada;
· część niedostępna (403 dziennika) = `{"_blad": 403}` + zdanie w `uwagi` + kod 3; zły klucz = kod 1; zła data = kod 2 bez zapytania.

Uruchomienie: `python3 -m unittest testy.test_pomiar_stron_sf608`
"""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, pomiar_stron  # noqa: E402
from sf_kit.api import BladAPI, Klient, ZlyKlucz  # noqa: E402

K = "11111111-2222-4333-8444-555555555555"
L = "66666666-7777-4888-9999-000000000000"
STRONY = [
    {"id": K, "slug": "auto-kielce", "nazwa": "Auto Kielce", "domena": "https://www.auto-kielce.test/"},
    {"id": L, "slug": "auto-lublin", "nazwa": "Auto Lublin", "domena": "auto-lublin.test"},
]
SZEREG = {"serwis": {"id": K}, "od": "2026-11-01", "do": "2026-11-30", "pomiar_wlasny": True, "pomiar_od": "2026-11-05",
          "dzienne": [{"dzien": "2026-11-05", "urzadzenie": "mobile", "wejscia": 10}], "cele": [], "leady_dzienne": [],
          "razem": {"wejscia": 10, "klikniecia": 2, "formularze": 1, "decyzje": 8, "leady": 1, "leady_ze_zgoda": 1}}
KAMPANIE = {"kampanie": [{"kampania": "zima", "wejscia": 4}, {"kampania": "zima", "medium": "cpc", "wejscia": 3},
                         {"kampania": None, "wejscia": 1}], "razem": {"wejscia": 8}}
DZIENNIK = {"od": "2026-11-01", "do": "2026-11-30", "pozycje": [
    {"id": "a", "kiedy": "2026-11-20T10:00:00+00:00", "rodzaj": "zgody", "tytul": "Zmiana banera",
     "opis": "zmienił dariusz@dpakula.pl", "kto": "Damian Pakuła <damian@dpakula.pl>",
     "zmiany": {"kontakt": {"bylo": "biuro@auto-kielce.test", "jest": "salon@auto-kielce.test"}}, "zrodlo": "os"},
    {"id": "b", "kiedy": "2026-11-10T10:00:00+00:00", "rodzaj": "publikacja", "tytul": "Publikacja serwisu",
     "kto": "agata@dpakula.pl", "zlecil_id": "99999999-0000-4000-8000-000000000000", "zrodlo": "publikacja"}]}
ZGODY = {"dni": 31, "dzienne": [], "razem": [{"urzadzenie": "mobile", "decyzje": 5, "marketing": 2, "analityka": 3,
                                              "odmowa": 2}], "baner": []}


def klient_z(odpowiedzi: dict, wywolania: list) -> Klient:
    """Prawdziwy Klient z podmienionym `_wywolaj`. `odpowiedzi`: fragment ścieżki → dane albo wyjątek."""
    k = Klient(baza="https://sf.test", klucz="x", organizacja="org-uuid")

    def _wywolaj(metoda, sciezka, *, cialo=None):
        wywolania.append((metoda, sciezka))
        for fragment, odp in odpowiedzi.items():
            if fragment in sciezka:
                if isinstance(odp, Exception):
                    raise odp
                return odp
        raise BladAPI("brak", kod=404)

    k._wywolaj = _wywolaj
    return k


def uruchom(argv: list[str], klient: Klient) -> tuple[int, str, str]:
    args = cli.zbuduj_parser().parse_args(["--org", "zrodlo", *argv])
    org = SimpleNamespace(slug="zrodlo", uuid="org-uuid", nazwa="Zrodlo")
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
            mock.patch.object(cli, "_klient_i_organizacja", return_value=(klient, org)), \
            redirect_stdout(out), redirect_stderr(err):
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


def odpowiedzi(**zmiany):
    o = {"zgody/statystyki": ZGODY, "/szereg": SZEREG, "/kampanie": KAMPANIE, "/dziennik": DZIENNIK}
    o.update(zmiany)
    o["sites"] = STRONY                  # na końcu: `sites/{id}/zgody` łapie się wcześniej
    return o


class TestWyborStrony(unittest.TestCase):
    def test_domena_w_kazdym_zapisie(self):
        for w in ("auto-kielce.test", "https://www.Auto-Kielce.test/oferta?x=1", "www.auto-kielce.test", K, "auto-kielce",
                  "aUTO kielce"):
            trafione, brak = pomiar_stron.wybierz_strony(STRONY, [w])
            self.assertEqual(([s["id"] for s in trafione], brak), ([K], []), w)

    def test_fragment_nazwy_nie_lapie_wielu(self):
        self.assertEqual(pomiar_stron.wybierz_strony(STRONY, ["auto"]), ([], ["auto"]))

    def test_kolejnosc_bez_dubli_i_brakujace(self):
        trafione, brak = pomiar_stron.wybierz_strony(STRONY, ["auto-lublin.test", "auto-kielce.test", K, "auto-radom.test"])
        self.assertEqual([s["id"] for s in trafione], [L, K])
        self.assertEqual(brak, ["auto-radom.test"])

    def test_czysta_domena(self):
        self.assertEqual(pomiar_stron.czysta_domena("HTTP://WWW.a.pl:8080/x"), "a.pl")
        self.assertEqual(pomiar_stron.czysta_domena(None), "")


class TestOkno(unittest.TestCase):
    DZIS = date(2026, 12, 1)

    def test_domyslnie_30_dni_do_dzis(self):
        self.assertEqual(pomiar_stron.okno(None, None, dzis=self.DZIS), (date(2026, 11, 2), self.DZIS))

    def test_zle_okna(self):
        for od, do in (("2026-12-02", "2026-12-01"), ("1.11.2026", None), ("2025-01-01", "2026-12-01")):
            with self.assertRaises(pomiar_stron.ZleWejscie):
                pomiar_stron.okno(od, do, dzis=self.DZIS)

    def test_dni_zgod_z_limitem_i_uwaga(self):
        self.assertEqual(pomiar_stron.dni_zgod(date(2026, 11, 1), dzis=self.DZIS), (31, None))
        dni, uwaga = pomiar_stron.dni_zgod(date(2026, 1, 1), dzis=self.DZIS)
        self.assertEqual(dni, 90)
        self.assertIn("90", uwaga)
        dni, uwaga = pomiar_stron.dni_zgod(date(2026, 11, 1), date(2026, 11, 30), dzis=self.DZIS)
        self.assertEqual(dni, 31)
        self.assertIn("do dziś", uwaga)

    def test_sciezki_czterech_tras(self):
        s = pomiar_stron.sciezki(K, date(2026, 11, 1), date(2026, 11, 30), 31)
        self.assertEqual(s["szereg"], f"pomiar-stron/{K}/szereg?od=2026-11-01&do=2026-11-30")
        self.assertEqual(s["dziennik"], f"pomiar-stron/{K}/dziennik?od=2026-11-01&do=2026-11-30")
        self.assertEqual(s["statystyki_zgod"], f"sites/{K}/zgody/statystyki?dni=31")
        self.assertEqual(set(s), set(pomiar_stron.CZESCI))


class TestBezAdresow(unittest.TestCase):
    def test_imie_zostaje_adres_znika(self):
        self.assertEqual(pomiar_stron.bez_adresow("Damian Pakuła <damian@dpakula.pl>"), "Damian Pakuła")
        self.assertEqual(pomiar_stron.bez_adresow("agata@dpakula.pl"), "agata")
        self.assertEqual(pomiar_stron.bez_adresow("zmienił a.b@x.com.pl wczoraj"), "zmienił a.b wczoraj")

    def test_rekurencyjnie_i_bez_id_kont(self):
        czyste = pomiar_stron.bez_adresow(DZIENNIK)
        self.assertNotIn("@", json.dumps(czyste))
        self.assertNotIn("zlecil_id", json.dumps(czyste))
        self.assertEqual(czyste["pozycje"][0]["zmiany"]["kontakt"]["jest"], "salon")
        self.assertEqual(czyste["pozycje"][1]["kto"], "agata")


class TestPolecenie(unittest.TestCase):
    def test_pelny_wynik_tylko_get_bez_adresow(self):
        wywolania: list = []
        kod, out, _ = uruchom(["pomiar-stron", "www.auto-kielce.test", "--od", "2026-11-01", "--do", "2026-11-30",
                               "--json"], klient_z(odpowiedzi(), wywolania))
        self.assertEqual(kod, 0)
        self.assertEqual({m for m, _ in wywolania}, {"GET"})
        self.assertEqual(len(wywolania), 6)                          # /sites + 5 tras jednej strony (SF-670: + zachowanie)
        dane = json.loads(out)
        self.assertEqual(list(dane)[:7], ["wersja", "zrodlo", "organizacja", "zebrano", "od", "do", "serwisy"])
        self.assertEqual((dane["wersja"], dane["od"], dane["do"], dane["meta"], dane["leady"]),
                         ("zbieracz-1.0.0", "2026-11-01", "2026-11-30", [], []))
        s = dane["serwisy"][0]
        self.assertEqual((s["id"], s["slug"], s["nazwa"], s["domena"]), (K, "auto-kielce", "Auto Kielce", "auto-kielce.test"))
        self.assertEqual(s["szereg"]["razem"]["wejscia"], 10)
        self.assertEqual(len(s["dziennik"]["pozycje"]), 2)
        self.assertNotIn("@", out)

    def test_dziennik_403_to_blad_czesci_i_kod_3(self):
        kod, out, _ = uruchom(["pomiar", "auto-kielce.test", "auto-lublin.test", "--json"],
                              klient_z(odpowiedzi(**{"/dziennik": BladAPI("x", kod=403)}), []))
        self.assertEqual(kod, 3)
        dane = json.loads(out)
        self.assertEqual([s["dziennik"] for s in dane["serwisy"]], [{"_blad": 403}, {"_blad": 403}])
        self.assertEqual(dane["serwisy"][1]["szereg"]["razem"]["wejscia"], 10)   # reszta części przyszła
        self.assertTrue(any("pages:write" in u for u in dane["uwagi"]))

    def test_podsumowanie_w_terminalu(self):
        # `--do` jawnie: bez niego okno sięga do DZIŚ, a od 6.12.2027 przekroczyłoby MAKS_DNI (400) — kod 2 (bomba czasowa
        # wykryta przebiegiem testów z zegarem +365 dni, 30.12.2026).
        kod, out, _ = uruchom(["pomiar-stron", "auto-kielce.test", "--od", "2026-11-01", "--do", "2026-11-30"],
                              klient_z(odpowiedzi(), []))
        self.assertEqual(kod, 0)
        self.assertIn("wejścia 10", out)
        self.assertIn("kampanie: 2 — zima (7 wejść), (bez kampanii) (1 wejście)", out)
        self.assertIn("dziennik zmian: 2 pozycji", out)
        self.assertIn("decyzje 5", out)
        self.assertNotIn("@", out)

    def test_zapis_do_katalogu(self):
        with tempfile.TemporaryDirectory() as kat:
            kod, _, err = uruchom(["pomiar-stron", "auto-kielce.test", "--do", "2026-11-30", "--zapisz", kat + "/"],
                                  klient_z(odpowiedzi(), []))
            plik = Path(kat) / "pomiar-2026-11-30.json"
            self.assertEqual(kod, 0)
            self.assertTrue(plik.exists())
            self.assertEqual(json.loads(plik.read_text(encoding="utf-8"))["do"], "2026-11-30")
            self.assertIn(str(plik), err)

    def test_bez_strony_lista(self):
        kod, out, _ = uruchom(["pomiar-stron"], klient_z(odpowiedzi(), []))
        self.assertEqual(kod, 0)
        self.assertIn("auto-kielce.test\tAuto Kielce", out)
        self.assertIn("2 strony.", out)

    def test_nieznana_strona_kod_1(self):
        kod, _, err = uruchom(["pomiar-stron", "auto-radom.test"], klient_z(odpowiedzi(), []))
        self.assertEqual(kod, 1)
        self.assertIn("auto-radom.test", err)

    def test_zly_klucz_kod_1(self):
        kod, _, _ = uruchom(["pomiar-stron", "auto-kielce.test"],
                            klient_z(odpowiedzi(**{"/szereg": ZlyKlucz("klucz", kod=401)}), []))
        self.assertEqual(kod, 1)

    def test_zla_data_bez_zapytania(self):
        wywolania: list = []
        kod, _, err = uruchom(["pomiar-stron", "auto-kielce.test", "--od", "1.11.2026"], klient_z(odpowiedzi(), wywolania))
        self.assertEqual((kod, wywolania), (2, []))
        self.assertIn("RRRR-MM-DD", err)

    def test_wszystkie(self):
        wywolania: list = []
        kod, out, _ = uruchom(["pomiar-stron", "--wszystkie", "--json"], klient_z(odpowiedzi(), wywolania))
        self.assertEqual(kod, 0)
        self.assertEqual([s["id"] for s in json.loads(out)["serwisy"]], [K, L])
        self.assertEqual(len(wywolania), 11)                         # /sites + 2 × 5 tras


if __name__ == "__main__":
    unittest.main()

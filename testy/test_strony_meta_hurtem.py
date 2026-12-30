"""Po 0.25.78 — `sf-kit strony <serwis> meta --z plik.csv|json`: tytuły i opisy wielu podstron naraz.

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost (luka z `sf-kit uwaga` 30.12: tytuły od klienta dla wielu stron)

CZEGO PILNUJĘ
1. Plik: CSV (`,` `;` tab, nagłówek, BOM) i JSON (lista albo {"strony": [...]}); kolumna strony: strona | page_id |
   sciezka | slug; pusta komórka CSV = bez zmian, JSON `"opis": ""` = usuń; duplikat, brak strony, brak obu pól,
   > 500 wierszy = błąd CAŁEGO pliku (wszystkie błędy naraz).
2. Zanim cokolwiek zapisze: każda podstrona istnieje i każdy wiersz jest poprawny — inaczej zero zapisów, kod 1.
3. `--sucho`: plan „przed → po” dla każdej strony, zero zapisów (także z `--json`: plan w JSON).
4. Zapis: `PATCH` z `If-Match` (etag z odczytu tej strony), pełne `meta` z podmienionym `opis` (inne klucze zostają);
   strona bez zmian = bez żądania; 409/403 jednej strony nie zatrzymuje reszty, kod 1 i podsumowanie;
   odczyt po zapisie (rozjazd = „nie weszło”).
5. `--z` z `<podstrona>`/`--tytul`/`--opis` albo bez pliku = kod 2 bez żądania.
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

from sf_kit import cli, strony_modul as sm  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402

SERWIS = {"id": "s-1", "slug": "przykladsalonik", "domena": "przykladsalonik.pl", "nazwa": "Przykład"}


def _strony():
    return {
        "p-1": {"id": "p-1", "sciezka": "/oferta/", "slug": "oferta", "tytul": "Oferta", "etag": "e1",
                "meta": {"opis": "Stary", "noindex": False, "og_title": "OG"}},
        "p-2": {"id": "p-2", "sciezka": "/kontakt/", "slug": "kontakt", "tytul": "Kontakt", "etag": "e2",
                "meta": {"opis": "Zadzwoń"}},
        "p-3": {"id": "p-3", "sciezka": "/o-nas/", "slug": "o-nas", "tytul": "O nas", "etag": "e3", "meta": {}},
    }


class SF:
    def __init__(self, bledy=None, rozjazd=()):
        self.dane = _strony()
        self.zapisy, self.bledy, self.rozjazd = [], bledy or {}, set(rozjazd)

    def strony(self):
        return [SERWIS]

    def odczyt_serwisu(self, sid, pod=None):
        if pod and pod.startswith("pages?"):
            return list(self.dane.values())
        if pod and pod.startswith("pages/"):
            p = self.dane.get(pod.split("/", 1)[1])
            return json.loads(json.dumps(p)) if p else None
        return {}

    def zmien_meta_strony(self, sid, pid, cialo, *, etag=None):
        self.zapisy.append((pid, cialo, etag))
        if pid in self.bledy:
            raise self.bledy[pid]
        if pid not in self.rozjazd:
            self.dane[pid].update(json.loads(json.dumps(cialo)))
        return self.dane[pid]


def _plik(tresc, rozszerzenie=".csv"):
    f = tempfile.NamedTemporaryFile("w", suffix=rozszerzenie, delete=False, encoding="utf-8")
    f.write(tresc)
    f.close()
    return f.name


def _uruchom(argv, sf=None):
    sf = sf or SF()
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
            mock.patch.object(cli, "_klient_i_organizacja", return_value=(sf, SimpleNamespace(slug="moja-org"))), \
            mock.patch.object(cli, "_klient", return_value=sf), \
            redirect_stdout(out), redirect_stderr(err):
        args = cli.zbuduj_parser().parse_args(["--org", "moja-org", "strony", "przykladsalonik", "meta", *argv])
        try:
            kod = args.funkcja(args)
        except SystemExit as e:
            kod = e.code
    return kod, out.getvalue(), err.getvalue(), sf


class TestPlik(unittest.TestCase):
    def test_csv_srednik_bom_puste_komorki(self):
        w = sm.wczytaj_meta_hurtem("﻿strona;tytul;opis\n/oferta/;Nowa oferta;\n\nkontakt;;Nowy opis\n", "a.csv")
        self.assertEqual([(x["strona"], x["tytul"], x["opis"]) for x in w],
                         [("/oferta/", "Nowa oferta", None), ("kontakt", None, "Nowy opis")])

    def test_csv_przecinek_page_id_cudzyslow(self):
        w = sm.wczytaj_meta_hurtem('page_id,opis\np-1,"Opis, z przecinkiem"\n', "a.csv")
        self.assertEqual(w[0]["opis"], "Opis, z przecinkiem")

    def test_json_lista_i_obiekt_usuwanie_opisu(self):
        w = sm.wczytaj_meta_hurtem('{"strony": [{"sciezka": "/oferta/", "opis": ""}]}', "a.json")
        self.assertEqual((w[0]["strona"], w[0]["opis"]), ("/oferta/", ""))
        self.assertEqual(len(sm.wczytaj_meta_hurtem('[{"strona": "p-1", "tytul": "T"}]', "x")), 1)

    def test_bledy_calego_pliku_naraz(self):
        with self.assertRaises(sm.ZleWejscie) as cm:
            sm.wczytaj_meta_hurtem("strona,tytul,opis\n,T,\np-1,,\np-2,A,\np-2,B,\n", "a.csv")
        tekst = str(cm.exception)
        for fraza in ("wiersz 2: brak strony", "wiersz 3 (p-1): ani tytułu, ani opisu", "wiersz 5: strona „p-2” już była"):
            self.assertIn(fraza, tekst)

    def test_naglowek_i_limit(self):
        with self.assertRaisesRegex(sm.ZleWejscie, "nagłówek"):
            sm.wczytaj_meta_hurtem("/oferta/;Tytuł\n", "a.csv")
        with self.assertRaisesRegex(sm.ZleWejscie, "najwyżej 500"):
            sm.wczytaj_meta_hurtem("strona,tytul\n" + "".join(f"s{i},T\n" for i in range(501)), "a.csv")
        with self.assertRaisesRegex(sm.ZleWejscie, "JSON"):
            sm.wczytaj_meta_hurtem("[1, 2]", "a.json")


class TestPolecenie(unittest.TestCase):
    PLIK = "strona;tytul;opis\n/oferta/;Nowa oferta;Nowy opis\nkontakt;Kontakt;Zadzwoń\no-nas;O firmie;\n"

    def test_sucho_plan_bez_zapisu(self):
        kod, out, _, sf = _uruchom(["--z", _plik(self.PLIK), "--sucho"])
        self.assertEqual((kod, sf.zapisy), (0, []))
        self.assertIn("stron 3, do zmiany 2, bez zmian 1", out)
        self.assertIn("tytuł: „Oferta” → „Nowa oferta”", out)
        self.assertIn("„Stary” → „Nowy opis”", out)
        self.assertIn("/kontakt/: bez zmian", out)
        self.assertIn("Na sucho — nic nie zapisałem.", out)

    def test_zapis_if_match_pelne_meta(self):
        kod, out, _, sf = _uruchom(["--z", _plik(self.PLIK)])
        self.assertEqual(kod, 0, out)
        self.assertEqual([(p, e) for p, _, e in sf.zapisy], [("p-1", "e1"), ("p-3", "e3")])
        self.assertEqual(sf.zapisy[0][1], {"tytul": "Nowa oferta",
                                           "meta": {"opis": "Nowy opis", "noindex": False, "og_title": "OG"}})
        self.assertEqual(sf.zapisy[1][1], {"tytul": "O firmie"})
        self.assertIn("Zapisane: 2, bez zmian: 1, nie weszło: 0.", out)

    def test_blad_jednej_strony_nie_zatrzymuje_reszty(self):
        sf = SF(bledy={"p-1": BladAPI("konflikt", kod=409)})
        kod, out, err, sf = _uruchom(["--z", _plik(self.PLIK)], sf)
        self.assertEqual(kod, 1)
        self.assertEqual([p for p, _, _ in sf.zapisy], ["p-1", "p-3"])
        self.assertIn("✗ /oferta/: ktoś zmienił stronę w międzyczasie (409)", err)
        self.assertIn("✓ /o-nas/", out)
        self.assertIn("Zapisane: 1, bez zmian: 1, nie weszło: 1.", out)

    def test_rozjazd_po_zapisie(self):
        kod, out, err, _ = _uruchom(["--z", _plik(self.PLIK)], SF(rozjazd={"p-3"}))
        self.assertEqual(kod, 1)
        self.assertIn("✗ /o-nas/: po zapisie SF nie pokazuje nowej wartości: tytuł", err)

    def test_nieznana_strona_zero_zapisow(self):
        kod, _, err, sf = _uruchom(["--z", _plik(self.PLIK + "/nie-ma/;X;\n")])
        self.assertEqual((kod, sf.zapisy), (1, []))
        self.assertIn("nic nie zapisałem", err)
        self.assertIn("/nie-ma/", err)

    def test_pusty_tytul_w_json_zero_zapisow(self):
        kod, _, err, sf = _uruchom(["--z", _plik('[{"strona": "p-1", "tytul": " "}, {"strona": "p-2", "opis": "A"}]',
                                                ".json")])
        self.assertEqual((kod, sf.zapisy), (1, []))
        self.assertIn("Tytuł strony nie może być pusty", err)

    def test_json_wynik_sucho(self):
        kod, out, _, sf = _uruchom(["--z", _plik(self.PLIK), "--sucho", "--json"])
        d = json.loads(out.strip().splitlines()[-1])
        self.assertTrue(d["sucho"])
        self.assertEqual([x["id"] for x in d["plan"] if x["zmiana"]], ["p-1", "p-3"])

    def test_zle_uzycie_bez_zadania(self):
        for argv in (["oferta", "--z", _plik(self.PLIK)], ["--z", _plik(self.PLIK), "--tytul", "X"],
                     ["--z", "/nie/ma/pliku.csv"]):
            with self.subTest(argv=argv):
                kod, _, err, sf = _uruchom(argv)
                self.assertNotEqual(kod, 0)
                self.assertEqual(sf.zapisy, [])


class TestBramka3012(unittest.TestCase):
    """Pliki takie, jakie przysyła klient, i awarie w połowie zapisu (bramka seweryn-watcher 30.12.2026)."""

    def _bajty(self, tresc, kod="utf-8"):
        nazwa = _plik("")
        Path(nazwa).write_bytes(tresc.encode(kod))
        return ["--z", nazwa]

    def _zapisy(self, sf):
        return [(p, c.get("tytul"), (c.get("meta") or {}).get("opis")) for p, c, _ in sf.zapisy]

    def test_excel_cp1250_i_utf16(self):
        for kod, sep in (("cp1250", ";"), ("utf-16", "\t")):
            with self.subTest(kod=kod):
                rc, _, _, sf = _uruchom(self._bajty(f"strona{sep}tytuł{sep}opis\r\n/oferta/{sep}Łóżka{sep}Świetne\r\n", kod))
                self.assertEqual((rc, self._zapisy(sf)), (0, [("p-1", "Łóżka", "Świetne")]))

    def test_separator_w_tresci_bez_cudzyslowu_zero_zapisow(self):
        for t in ("strona,tytul,opis\n/oferta/,Opony, felgi i serwis,Opis\n", "strona;tytul;opis\n/oferta/;T;Opony; felgi\n"):
            with self.subTest(t=t):
                rc, _, err, sf = _uruchom(self._bajty(t + "/nie-ma/\n"))
                self.assertEqual((rc, sf.zapisy), (1, []))
                self.assertIn("wiersz 2: więcej kolumn", err)

    def test_separator_z_naglowka_a_nie_z_tresci(self):
        rc, _, _, sf = _uruchom(self._bajty('strona;tytul;opis\n/oferta/;Oferta, cennik;"Hotel ""Róża"", 1, 2, 3"\n'))
        self.assertEqual(self._zapisy(sf), [("p-1", "Oferta, cennik", 'Hotel "Róża", 1, 2, 3')])

    def test_ta_sama_strona_sciezka_i_slug(self):
        rc, _, err, sf = _uruchom(self._bajty("strona;tytul\n/oferta/;A\noferta;B\np-1;C\n"))
        self.assertEqual((rc, sf.zapisy), (1, []))
        self.assertEqual(err.count("ta sama strona co w wierszu 2"), 2)

    def test_brak_odpowiedzi_rozstrzyga_odczyt(self):
        sf = SF(bledy={"p-1": BladAPI("brak odpowiedzi", kod=None)})
        prawdziwy = sf.zmien_meta_strony

        def weszlo_bez_odpowiedzi(sid, pid, cialo, *, etag=None):
            sf.dane[pid].update(cialo)
            return prawdziwy(sid, pid, cialo, etag=etag)
        sf.zmien_meta_strony = weszlo_bez_odpowiedzi
        rc, out, err, _ = _uruchom(self._bajty("strona;tytul\n/oferta/;N1\n"), sf)
        self.assertEqual(rc, 0)
        self.assertNotIn("odmówił", err)

    def _padajacy(self):
        sf = SF()
        czytaj = sf.odczyt_serwisu

        def odczyt(sid, pod=None):
            if sf.zapisy and pod == f"pages/{sf.zapisy[-1][0]}":
                raise BladAPI("502", kod=502)
            return czytaj(sid, pod)
        sf.odczyt_serwisu = odczyt
        return sf

    def test_awaria_odczytu_nie_przerywa_i_ma_podsumowanie(self):
        sf = self._padajacy()
        rc, out, err, _ = _uruchom(self._bajty("strona;tytul\n/oferta/;N1\n/kontakt/;N2\n"), sf)
        self.assertEqual((rc, len(sf.zapisy)), (1, 2))
        self.assertIn("NIE WIEM", err)
        self.assertIn("nie weszło: 2", out)

    def test_trzy_awarie_z_rzedu_koncza(self):
        sf = self._padajacy()
        sf.dane["p-4"] = {**sf.dane["p-3"], "id": "p-4", "sciezka": "/cennik/", "slug": "cennik"}
        rc, out, _, _ = _uruchom(self._bajty("strona;tytul\n" + "".join(f"p-{i};N{i}\n" for i in range(1, 5))), sf)
        self.assertEqual((rc, len(sf.zapisy)), (1, 3))
        self.assertIn("1 nie próbowane", out)

    def test_json_stdout_to_tylko_json(self):
        for extra in ([], ["--sucho"]):
            _, out, err, _ = _uruchom(self._bajty("strona;tytul\n/oferta/;N1\n") + ["--json", *extra])
            json.loads(out)
            self.assertIn("Metadane z", err)


class TestNieznaneKlucze(unittest.TestCase):
    """Polecenie koordynatora 30.12 (eafab8a5): nieznany klucz/kolumna = odmowa całego pliku; alias `meta.opis`."""

    def test_json_nieznany_klucz_odmowa_z_numerem_wiersza(self):
        with self.assertRaises(sm.ZleWejscie) as cm:
            sm.wczytaj_meta_hurtem('[{"page_id": "p-1", "tytul": "A"}, {"page_id": "p-2", "tytul": "B", "h1": "X"}]', "a.json")
        self.assertIn("wiersz 2: nieznany klucz „h1”", str(cm.exception))
        self.assertNotIn("wiersz 1", str(cm.exception))

    def test_json_alias_meta_opis(self):
        w = sm.wczytaj_meta_hurtem('{"strony": [{"page_id": "p-1", "tytul": "T", "meta.opis": "Opis z odczytu"}]}', "a.json")
        self.assertEqual((w[0]["tytul"], w[0]["opis"]), ("T", "Opis z odczytu"))

    def test_json_opis_i_meta_opis_naraz(self):
        with self.assertRaisesRegex(sm.ZleWejscie, "„opis” podane dwa razy"):
            sm.wczytaj_meta_hurtem('[{"page_id": "p-1", "opis": "a", "meta.opis": "b"}]', "a.json")

    def test_csv_nieznana_kolumna_odmowa(self):
        with self.assertRaises(sm.ZleWejscie) as cm:
            sm.wczytaj_meta_hurtem("Adres;Tytuł dziś;Tytuł nowy\n/;A;B\n", "a.csv")
        self.assertIn("nieznana kolumna „Adres”, „Tytuł dziś”, „Tytuł nowy”", str(cm.exception))

    def test_csv_ta_sama_kolumna_dwa_razy(self):
        with self.assertRaisesRegex(sm.ZleWejscie, "ta sama kolumna dwa razy: opis"):
            sm.wczytaj_meta_hurtem("strona;opis;description\n/;a;b\n", "a.csv")

    def test_csv_alias_i_pusta_kolumna_na_koncu(self):
        w = sm.wczytaj_meta_hurtem("ścieżka;Tytuł;meta.opis;\n/oferta/;T;O;\n", "a.csv")
        self.assertEqual((w[0]["strona"], w[0]["tytul"], w[0]["opis"]), ("/oferta/", "T", "O"))
        with self.assertRaisesRegex(sm.ZleWejscie, "wiersz 2: wartość w kolumnie bez nagłówka"):
            sm.wczytaj_meta_hurtem("strona;tytul;\n/oferta/;T;coś\n", "a.csv")

    def test_dwie_strony_w_jednym_wierszu_odmowa(self):
        for tresc, ext in (("page_id;sciezka;tytul\np-1;/kontakt/;T\n", ".csv"),
                           ('[{"sciezka": "/kontakt/", "page_id": "p-1", "tytul": "T"}]', ".json")):
            with self.subTest(ext=ext):
                kod, _, err, sf = _uruchom(["--z", _plik(tresc, ext)])
                self.assertEqual((kod, sf.zapisy), (1, []))
                self.assertIn("inna strona: „/kontakt/”", err)
        kod, _, _, sf = _uruchom(["--z", _plik("page_id;sciezka;tytul\np-1;oferta;T\n")])
        self.assertEqual((kod, len(sf.zapisy)), (0, 1))

    def test_wartosc_w_ktorejkolwiek_pustej_kolumnie(self):
        for wiersz in ("/oferta/;T;coś;", "/oferta/;T;;coś"):
            with self.subTest(wiersz=wiersz), self.assertRaisesRegex(sm.ZleWejscie, "bez nagłówka"):
                sm.wczytaj_meta_hurtem(f"strona;tytul;;\n{wiersz}\n", "a.csv")

    def test_polecenie_zero_zapisow_przy_nieznanym_kluczu(self):
        kod, _, err, sf = _uruchom(["--z", _plik('[{"strona": "p-1", "tytul": "N", "tekst": "x"}]', ".json")])
        self.assertEqual((kod, sf.zapisy), (1, []))
        self.assertIn("nieznany klucz „tekst”", err)


if __name__ == "__main__":
    unittest.main()

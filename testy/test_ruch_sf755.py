"""SF-755 (watcher 74cabb94): Kit odciąża API SF PROD — okno karty, numer bez drugiej karty, gzip, zadania po kodach.

v1.0.0 (25.12.2026) - APro Agents / ireneusz-localhost

Pomiar na PROD 25.12 (`sf-kit sprawa ADVERTPR-1601`): 0.25.29 = 11 żądań / 2,97 MB; 0.25.31 = 7 / 71 KB.
Testy pilnują KSZTAŁTU ruchu (które trasy, ile razy), bo regres tu nie psuje wyniku — tylko serwer.
"""
import gzip
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import api, asystent, cli, kolejka, kontekst, numery_spraw  # noqa: E402
from sf_kit.api import Klient  # noqa: E402

TID = "23bc100f-b02f-4905-96ed-6891205b495d"


def _wpisy(n, *, od=0):
    return [{"id": f"w{i}", "created_at": f"2026-12-{10 + i // 100:02d}T{(i % 100) // 4:02d}:{i % 4 * 15:02d}:00Z",
             "entry_type": "note", "content": f"wpis {i}", "attachments": []} for i in range(od, od + n)]


class _Siec:
    """Atrapa `_wywolaj`: zapisuje ścieżki, odpowiada wg reguł (prefiks ścieżki → odpowiedź albo funkcja)."""

    def __init__(self, reguly):
        self.reguly, self.sciezki = reguly, []

    def __call__(self, metoda, sciezka, **_):
        self.sciezki.append(sciezka)
        for prefiks, odp in self.reguly:
            if sciezka.startswith(prefiks):
                return odp(sciezka) if callable(odp) else json.loads(json.dumps(odp))
        raise api.BladAPI("brak", kod=404)


def _klient(reguly):
    k = Klient(baza="https://sf.test", klucz="x" * 20, organizacja="org-1")
    siec = _Siec(reguly)
    k._wywolaj = siec
    return k, siec


class TestKarta(unittest.TestCase):
    def test_ostatnie_to_kontrakt_a_z_sufitem_200(self):
        k, siec = _klient([("tickets/", {"id": TID, "entries": []})])
        k.sprawa(TID, ostatnie=15)
        k.sprawa(TID, ostatnie=999)
        k.sprawa(TID)
        self.assertEqual(siec.sciezki, [f"tickets/{TID}?wpisy=ostatnie&limit=15",
                                        f"tickets/{TID}?wpisy=ostatnie&limit=200", f"tickets/{TID}"])

    def test_karta_po_numerze_nie_jest_pobierana_drugi_raz(self):
        k, siec = _klient([("tickets/by-number/", {"id": TID, "entries": _wpisy(3)})])
        k.sprawa_po_numerze("ADVERTPR-1601")
        karta = k.sprawa(TID)
        self.assertEqual(len(karta["entries"]), 3)
        self.assertEqual(siec.sciezki, ["tickets/by-number/ADVERTPR-1601"], "jedno żądanie na numer i kartę")
        self.assertEqual(k.numery.get("ADVERTPR-1601"), TID)

    def test_przekazanie_karty_jest_jednorazowe_i_krotkie(self):
        k, siec = _klient([("tickets/by-number/", {"id": TID}), (f"tickets/{TID}", {"id": TID, "status": "open"})])
        k.sprawa_po_numerze("ADVERTPR-1601")
        k.sprawa(TID)
        k.sprawa(TID)                                   # drugi odczyt = świeży z serwera
        self.assertEqual(siec.sciezki[-1], f"tickets/{TID}")
        k.sprawa_po_numerze("ADVERTPR-1601")
        with mock.patch.object(api.time, "monotonic", return_value=10 ** 9):
            k.sprawa(TID)                               # po KARTA_PO_NUMERZE_S — też z serwera
        self.assertEqual(siec.sciezki.count(f"tickets/{TID}"), 2)

    def test_dluga_sprawa_okno_z_ogona_dziennika(self):
        """PROD 25.12: okno serwera jest z 200 NAJSTARSZYCH — powyżej sufitu ogon z dziennika (2 żądania)."""
        okno_serwera = {"id": TID, "entries": _wpisy(50, od=150),
                        "wpisy_strona": {"razem": 1082, "zwrocono": 50, "kursor_wczesniej": "k"}}

        def dziennik(sciezka):
            q = urllib.parse.parse_qs(sciezka.split("?", 1)[1])
            limit, offset = int(q["limit"][0]), int(q["offset"][0])
            return {"razem": 1052, "pozycje": _wpisy(min(limit, 1052 - offset), od=offset)}

        k, siec = _klient([(f"tickets/{TID}/entries", dziennik), (f"tickets/{TID}", okno_serwera)])
        karta = kontekst.karta(k, TID, ostatnie=50)
        self.assertEqual(karta["entries"][-1]["id"], "w1051", "ostatni wpis sprawy, nie 200. najstarszy")
        self.assertEqual(len(karta["entries"]), 50)
        self.assertEqual(karta["wpisy_strona"]["zrodlo"], "dziennik")
        self.assertEqual(siec.sciezki[1:], [f"tickets/{TID}/entries?limit=1&offset=0",
                                            f"tickets/{TID}/entries?limit=200&offset=852"])

    @staticmethod
    def _dziennik_z_oknem(razem, okno):
        """Jak SF na PROD: `razem` = cała sprawa, stronicowane tylko `okno` NAJNOWSZYCH (SUFIT_ODCZYTU)."""
        def dziennik(sciezka):
            q = urllib.parse.parse_qs(sciezka.split("?", 1)[1])
            limit, offset = int(q["limit"][0]), int(q["offset"][0])
            start = razem - okno
            return {"razem": razem, "pozycje": _wpisy(max(0, min(limit, okno - offset)), od=start + offset)}
        return dziennik

    def test_1420_okno_2000_ogon_z_konca_okna(self):
        """Bramka f0f7a476: 1420 `razem` 6417, okno ~1987 — od `razem - 50` pusto; 0.25.35 bierze offset 1800."""
        okno_serwera = {"id": TID, "entries": _wpisy(50, od=150),
                        "wpisy_strona": {"razem": 6430, "zwrocono": 50, "kursor_wczesniej": "k"}}
        k, siec = _klient([(f"tickets/{TID}/entries", self._dziennik_z_oknem(6417, 1987)),
                           (f"tickets/{TID}", okno_serwera)])
        karta = kontekst.karta(k, TID, ostatnie=50)
        self.assertEqual(karta["entries"][-1]["id"], "w6416")
        self.assertEqual(len(karta["entries"]), 50)
        self.assertEqual(siec.sciezki[-1], f"tickets/{TID}/entries?limit=200&offset=1800")
        self.assertNotIn("ostrzezenie", karta["wpisy_strona"])

    def test_okno_dluzsze_niz_2000_czyta_do_konca(self):
        """Po 0.25.78 (ADVERTPR-1601, sonda 30.12: `razem` 2999, okno 2009 pozycji — wpisy + bloki): strona 1800–2000
        była pełna, a 9 najnowszych (16:07–16:28) leżało za nią. `--ostatnie` ma kończyć się na ostatniej pozycji."""
        okno_serwera = {"id": TID, "entries": _wpisy(50, od=150),
                        "wpisy_strona": {"razem": 2999, "zwrocono": 50, "kursor_wczesniej": "k"}}
        k, siec = _klient([(f"tickets/{TID}/entries", self._dziennik_z_oknem(2999, 2009)),
                           (f"tickets/{TID}", okno_serwera)])
        karta = kontekst.karta(k, TID, ostatnie=6)
        self.assertEqual([w["id"] for w in karta["entries"]], [f"w{i}" for i in range(2993, 2999)])
        self.assertEqual(siec.sciezki[-2:], [f"tickets/{TID}/entries?limit=200&offset=1800",
                                             f"tickets/{TID}/entries?limit=200&offset=2000"])
        self.assertNotIn("ostrzezenie", karta["wpisy_strona"])
        # okno przez granicę stron: 20 ostatnich = 11 ze strony 1800–2000 + 9 z ostatniej
        k2, _ = _klient([(f"tickets/{TID}/entries", self._dziennik_z_oknem(2999, 2009)),
                         (f"tickets/{TID}", okno_serwera)])
        self.assertEqual([w["id"] for w in kontekst.karta(k2, TID, ostatnie=20)["entries"]],
                         [f"w{i}" for i in range(2979, 2999)])

    def test_pelna_strona_na_koncu_razem_bez_dodatkowego_zadania(self):
        """Strona kończy się dokładnie na `razem` — nie ma czego doczytywać, zostają 2 żądania (licznik + strona)."""
        okno_serwera = {"id": TID, "entries": _wpisy(50, od=150),
                        "wpisy_strona": {"razem": 2000, "zwrocono": 50, "kursor_wczesniej": "k"}}
        k, siec = _klient([(f"tickets/{TID}/entries", self._dziennik_z_oknem(2000, 2000)),
                           (f"tickets/{TID}", okno_serwera)])
        karta = kontekst.karta(k, TID, ostatnie=5)
        self.assertEqual(karta["entries"][-1]["id"], "w1999")
        self.assertEqual(siec.sciezki[1:], [f"tickets/{TID}/entries?limit=1&offset=0",
                                            f"tickets/{TID}/entries?limit=200&offset=1800"])

    @staticmethod
    def _dziennik_z_polem(razem, okno, *, w_oknie="=okno", tylko_licznik=False):
        """Jak SF na PROD od grudnia: każda odpowiedź niesie `w_oknie` (dokładna liczba pozycji do stronicowania) i
        `obcieto`. `tylko_licznik` = podana wartość tylko w liczniku (`limit=1`), strony mają aktualne okno (wyścig)."""
        baza = TestKarta._dziennik_z_oknem(razem, okno)

        def dziennik(sciezka):
            odp = baza(sciezka)
            licznik = "limit=1&" in sciezka
            odp["w_oknie"] = okno if w_oknie == "=okno" or (tylko_licznik and not licznik) else w_oknie
            odp["obcieto"] = okno < razem
            return odp
        return dziennik

    def _ogon(self, dziennik, ile):
        k, siec = _klient([(f"tickets/{TID}/entries", dziennik)])
        return kontekst._ogon_dziennika(k, TID, ile), siec.sciezki

    def test_w_oknie_jedna_strona_od_konca_okna(self):
        """Sonda PROD 30.12: 1601 `razem` 3062 / `w_oknie` 2015, 1420 8848 / 2031 — strona od `w_oknie − 200`, bez 1800."""
        for razem, okno in ((3062, 2015), (8848, 2031), (6417, 1987)):
            with self.subTest(razem=razem, okno=okno):
                wpisy, sciezki = self._ogon(self._dziennik_z_polem(razem, okno), 6)
                self.assertEqual([w["id"] for w in wpisy], [f"w{i}" for i in range(razem - 6, razem)])
                self.assertEqual(sciezki, [f"tickets/{TID}/entries?limit=1&offset=0",
                                           f"tickets/{TID}/entries?limit=200&offset={okno - 200}"])

    def test_w_oknie_sprawa_nieobcieta(self):
        wpisy, sciezki = self._ogon(self._dziennik_z_polem(292, 292), 3)
        self.assertEqual([w["id"] for w in wpisy], ["w289", "w290", "w291"])
        self.assertEqual(sciezki[-1], f"tickets/{TID}/entries?limit=200&offset=92")
        wpisy, sciezki = self._ogon(self._dziennik_z_polem(40, 40), 3)
        self.assertEqual((wpisy[-1]["id"], sciezki[-1]), ("w39", f"tickets/{TID}/entries?limit=200&offset=0"))

    def test_w_oknie_urosło_po_liczniku_doczytuje(self):
        """Nowa pozycja między licznikiem a stroną: licznik mówi 2015, okno ma już 2016 — pełna strona, doczytanie."""
        dziennik = self._dziennik_z_polem(3063, 2016, w_oknie=2015, tylko_licznik=True)
        wpisy, sciezki = self._ogon(dziennik, 3)
        self.assertEqual(wpisy[-1]["id"], "w3062")
        self.assertEqual(sciezki[-2:], [f"tickets/{TID}/entries?limit=200&offset=1815",
                                        f"tickets/{TID}/entries?limit=200&offset=2015"])

    def test_w_oknie_zmalało_po_liczniku_cofa_sie(self):
        """Ukryte po liczniku: licznik 2015, okno 1700 — pusta strona od 1815, cofanie jak dotąd."""
        wpisy, sciezki = self._ogon(self._dziennik_z_polem(3062, 1700, w_oknie=2015, tylko_licznik=True), 3)
        self.assertEqual(wpisy[-1]["id"], "w3061")
        self.assertEqual(sciezki[-1], f"tickets/{TID}/entries?limit=200&offset=1615")

    def test_w_oknie_niepoprawne_to_dawna_droga(self):
        """Brak pola, bool, napis, ujemne, 0, większe niż `razem` — zgadywanie od 1800 jak w 0.25.78."""
        for zle in (None, True, "2015", -1, 0, 4000):
            with self.subTest(w_oknie=zle):
                wpisy, sciezki = self._ogon(self._dziennik_z_polem(3062, 2015, w_oknie=zle), 3)
                self.assertEqual(wpisy[-1]["id"], "w3061")
                self.assertEqual(sciezki[1], f"tickets/{TID}/entries?limit=200&offset=1800")

    def test_okno_rosnie_w_trakcie_doczytywania_kolejnych_stron(self):
        """Bramka 0deb3d6f, 7. mutant (przeżywał): koniec okna z odpowiedzi KAŻDEJ doczytywanej strony, nie tylko
        z pierwszej. Licznik mówi 2000; strona 1800 — już 2200; strona 2000 — 2201 (wpis dopisany między stronami).
        Koniec okna z pierwszej strony (2200) zatrzymałby czytanie przed stroną 2200 i zgubił najnowszy wpis."""
        razem, okno_na_koncu = 3201, 2201
        start = razem - okno_na_koncu
        wolania = []

        def dziennik(sciezka):
            q = urllib.parse.parse_qs(sciezka.split("?", 1)[1])
            limit, offset = int(q["limit"][0]), int(q["offset"][0])
            wolania.append(offset)
            w_oknie = 2000 if limit == 1 else {1800: 2200}.get(offset, okno_na_koncu)
            ile = max(0, min(limit, okno_na_koncu - offset)) if limit > 1 else 1
            return {"razem": razem, "w_oknie": w_oknie, "obcieto": True,
                    "pozycje": _wpisy(ile, od=start + offset)}

        wpisy, sciezki = self._ogon(dziennik, 3)
        self.assertEqual(wpisy[-1]["id"], f"w{razem - 1}", "najnowszy wpis (dopisany w trakcie) jest w ogonie")
        self.assertEqual(wolania, [0, 1800, 2000, 2200])

    def test_okno_krotsze_przez_ukryte_cofa_sie(self):
        k, siec = _klient([(f"tickets/{TID}/entries", self._dziennik_z_oknem(6417, 1700)),
                           (f"tickets/{TID}", {"id": TID, "entries": [], "wpisy_strona": {
                               "razem": 6430, "zwrocono": 0, "kursor_wczesniej": "k"}})])
        karta = kontekst.karta(k, TID, ostatnie=50)
        self.assertEqual(karta["entries"][-1]["id"], "w6416")
        self.assertEqual(siec.sciezki[-1], f"tickets/{TID}/entries?limit=200&offset=1600")

    def test_pusty_ogon_to_ostrzezenie_nie_cisza(self):
        okno_serwera = {"id": TID, "entries": _wpisy(50, od=150),
                        "wpisy_strona": {"razem": 6430, "zwrocono": 50, "kursor_wczesniej": "k"}}
        k, _ = _klient([(f"tickets/{TID}/entries", {"razem": 6417, "pozycje": []}), (f"tickets/{TID}", okno_serwera)])
        karta = kontekst.karta(k, TID, ostatnie=50)
        self.assertIn("NIE udało się odczytać", karta["wpisy_strona"]["ostrzezenie"])
        self.assertIn("NIE udało się odczytać", kontekst._tekst(karta, kontekst.Pakiet(), Path.cwd()))

    def test_krotka_sprawa_bez_dziennika(self):
        k, siec = _klient([(f"tickets/{TID}", {"id": TID, "entries": _wpisy(40),
                                               "wpisy_strona": {"razem": 40, "zwrocono": 40,
                                                                "kursor_wczesniej": None}})])
        karta = kontekst.karta(k, TID, ostatnie=50)
        self.assertEqual(len(karta["entries"]), 40)
        self.assertEqual(len(siec.sciezki), 1)

    def test_karta_bez_wpisow_nie_czyta_dziennika(self):
        k, siec = _klient([(f"tickets/{TID}", {"id": TID, "entries": _wpisy(1),
                                               "wpisy_strona": {"razem": 1082, "zwrocono": 1,
                                                                "kursor_wczesniej": "k"}})])
        cli._karta_bez_wpisow(k, TID)
        self.assertEqual(siec.sciezki, [f"tickets/{TID}?wpisy=ostatnie&limit=1"])

    def test_atrapa_bez_parametru_ostatnie(self):
        class Atrapa:
            def sprawa(self, ticket_id):
                return {"id": ticket_id, "entries": []}
        self.assertEqual(kontekst.karta(Atrapa(), TID, ostatnie=5)["id"], TID)

    def test_zalaczniki_calej_sprawy_przy_niepelnym_oknie(self):
        karta = {"id": TID, "entries": [], "wpisy_strona": {"razem": 300, "zwrocono": 50, "kursor_wczesniej": "k"}}
        k, siec = _klient([(f"tickets/{TID}/zalaczniki", {"razem": 2, "pozycje": [
            {"id": "z2", "filename": "b", "entry_created_at": "2026-12-02"},
            {"id": "z1", "filename": "a", "entry_created_at": "2026-12-01"}]})])
        self.assertEqual([z["id"] for z in kontekst.zalaczniki_sprawy(k, karta)], ["z1", "z2"])
        karta["wpisy_strona"]["kursor_wczesniej"] = None
        kontekst.zalaczniki_sprawy(k, karta)
        self.assertEqual(len(siec.sciezki), 1, "pełne okno = pliki z karty, bez trasy")


class TestNumer(unittest.TestCase):
    def setUp(self):
        self.dom = tempfile.TemporaryDirectory()
        self.stare = os.environ.get("SF_KIT_HOME")
        os.environ["SF_KIT_HOME"] = self.dom.name

    def tearDown(self):
        if self.stare is None:
            os.environ.pop("SF_KIT_HOME", None)
        else:
            os.environ["SF_KIT_HOME"] = self.stare
        self.dom.cleanup()

    def test_numer_z_listy_bez_by_number_i_zapamietany(self):
        k, siec = _klient([("tickets?", {"items": [
            {"id": "inna", "ticket_prefix": "ADVERTPR", "ticket_number": 16010},
            {"id": TID, "ticket_prefix": "ADVERTPR", "ticket_number": 1601}]})])
        self.assertEqual(asystent.znajdz_sprawe(k, "ADVERTPR-1601")["id"], TID)
        self.assertTrue(siec.sciezki[0].startswith("tickets?"))
        self.assertNotIn("by-number", " ".join(siec.sciezki))
        # nowy proces = nowy klient; para z dysku, zero żądań
        k2, siec2 = _klient([])
        wynik = asystent.znajdz_sprawe(k2, "advertpr-1601")
        self.assertEqual((wynik["id"], wynik["_numer_z_pamieci"]), (TID, "advertpr-1601"))
        self.assertEqual(siec2.sciezki, [])

    def test_dwie_pozycje_o_tym_numerze_na_liscie_to_by_number(self):
        """Mutant watchera: `len(trafione) == 1` → przy dwóch trafieniach nie zgadujemy, pytamy `by-number`."""
        k, siec = _klient([("tickets?", {"items": [{"id": "a", "ticket_prefix": "FM", "ticket_number": 7},
                                                   {"id": "b", "ticket_prefix": "FM", "ticket_number": 7}]}),
                           ("tickets/by-number/", {"id": "b"})])
        self.assertEqual(asystent.znajdz_sprawe(k, "FM-7")["id"], "b")
        self.assertIn("tickets/by-number/FM-7", siec.sciezki)

    def test_404_przy_zapisie_zapomina_nieaktualny_numer(self):
        """Bramka f0f7a476: `wpis` pod stare id z pamięci — 404 zdejmuje parę, ponowienie pyta serwer od nowa."""
        numery_spraw.zapamietaj("https://sf.test", "org-1", "FM-9", TID)
        k = Klient(baza="https://sf.test", klucz="x" * 20, organizacja="org-1")
        self.assertEqual(asystent.znajdz_sprawe(k, "FM-9")["id"], TID)
        blad = urllib.error.HTTPError(f"https://sf.test/api/v1/tickets/{TID}/entries", 404, "nf", {}, io.BytesIO(b""))
        with mock.patch.object(api.urllib.request, "urlopen", side_effect=blad):
            with self.assertRaises(api.BladAPI) as ctx:
                k._wywolaj("POST", f"tickets/{TID}/entries", cialo={"content": "x"})
        self.assertIn("ponów polecenie", str(ctx.exception))
        self.assertIsNone(numery_spraw.znajdz("https://sf.test", "org-1", "FM-9"))
        self.assertNotIn("FM-9", k.numery)

    def test_sprawa_po_404_z_pamieci_pyta_od_nowa(self):
        """Mutant watchera: odzysk `sprawa` po nieaktualnym numerze."""
        numery_spraw.zapamietaj("https://sf.test", "org-1", "FM-5", "stare-id")
        k, siec = _klient([("tickets/stare-id", api.BladAPI("nf", kod=404)),
                           ("tickets?", {"items": [{"id": TID, "ticket_prefix": "FM", "ticket_number": 5}]}),
                           (f"tickets/{TID}", {"id": TID, "entries": []})])

        def siec_404(metoda, sciezka, **kw):
            if sciezka.startswith("tickets/stare-id"):
                siec.sciezki.append(sciezka)
                raise api.BladAPI("nf", kod=404)
            return _Siec.__call__(siec, metoda, sciezka)
        k._wywolaj = siec_404
        args = SimpleNamespace(sprawa="FM-5", org=None, status=None, kind=None, wpis=None, tylko_id=False,
                               wszystkie=False, ostatnie=None, json=False)
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                mock.patch.object(cli, "_klient", return_value=k), mock.patch.object(cli, "_pokaz_do_ciebie"), \
                mock.patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(cli.polecenie_sprawa(args), 0)
        self.assertIn(f"tickets/{TID}?wpisy=ostatnie&limit=50", siec.sciezki)

    def test_lista_bez_trafienia_idzie_do_by_number(self):
        k, siec = _klient([("tickets?", {"items": []}), ("tickets/by-number/", {"id": "L1", "kind": "lead"})])
        self.assertEqual(asystent.znajdz_sprawe(k, "FM-55")["id"], "L1")
        self.assertEqual(numery_spraw.znajdz("https://sf.test", "org-1", "FM-55"), "L1")

    def test_pamiec_rozdziela_organizacje(self):
        numery_spraw.zapamietaj("https://sf.test", "org-1", "SF-7", "a")
        self.assertIsNone(numery_spraw.znajdz("https://sf.test", "org-2", "SF-7"))
        numery_spraw.zapomnij("https://sf.test", "org-1", "SF-7")
        self.assertIsNone(numery_spraw.znajdz("https://sf.test", "org-1", "SF-7"))


class TestGzip(unittest.TestCase):
    def test_wywolaj_prosi_o_gzip_i_rozpakowuje(self):
        tresc = gzip.compress(json.dumps({"ok": "żółw"}).encode())
        odp = mock.MagicMock()
        odp.__enter__.return_value = odp
        odp.read.return_value = tresc
        odp.headers = {"Content-Encoding": "gzip"}
        odp.status = 200
        k = Klient(baza="https://sf.test", klucz="x" * 20)
        with mock.patch.object(api.urllib.request, "urlopen", return_value=odp) as uo:
            self.assertEqual(k._wywolaj("GET", "me"), {"ok": "żółw"})
        self.assertEqual(uo.call_args[0][0].get_header("Accept-encoding"), "gzip")

    def test_bez_gzip_tez_dziala(self):
        odp = SimpleNamespace(read=lambda: b'{"a": 1}', headers={})
        self.assertEqual(api._tresc(odp), '{"a": 1}')

    def test_naglowki_zalacznika_bez_gzip(self):
        """Pobranie pliku nie może dostać skompresowanych bajtów zamiast PDF-a."""
        k = Klient(baza="https://sf.test", klucz="x" * 20)
        self.assertNotIn("Accept-Encoding", k._naglowki())


class TestZadania(unittest.TestCase):
    def test_zaleznosci_po_kodach_nie_cala_lista(self):
        k, siec = _klient([("tasks?", {"items": [{"id": "1", "title": "W4 · coś", "status": "completed"}],
                                       "total": 1})])
        wynik = k.zadania_sprawy_dla_kodow(TID, ["W4", "W5"])
        self.assertTrue(wynik["kompletne"])
        self.assertEqual(len(siec.sciezki), 2)
        self.assertIn("q=W4", siec.sciezki[0])
        self.assertIn(f"ticket_id={TID}", siec.sciezki[0])

    def test_przepelnienie_wraca_do_pelnej_listy(self):
        k, siec = _klient([("tasks?", lambda s: {"items": [{"id": "1"}], "total": 999 if "q=" in s else 1})])
        k.zadania_sprawy_dla_kodow(TID, ["W4"])
        self.assertNotIn("q=", siec.sciezki[-1])

    def test_za_duzo_kodow_pelna_lista(self):
        k, siec = _klient([("tasks?", {"items": [], "total": 0})])
        k.zadania_sprawy_dla_kodow(TID, [f"W{i}" for i in range(9)])
        self.assertTrue(all("q=" not in s for s in siec.sciezki))

    def test_kolejka_bierze_kody_z_zadania(self):
        k = mock.Mock(spec=["zadania_sprawy_dla_kodow", "zadania_sprawy_stronami"])
        kolejka.zadania_z_kodami(k, TID, {"title": "[czeka: W4] coś", "body_md": ""})
        k.zadania_sprawy_dla_kodow.assert_called_once_with(TID, ["W4"])

    def test_pamiec_po_sprawie_i_kodach_nie_po_samej_sprawie(self):
        """0.25.33 (PROD 25.12, kolejka cezarego): P11 i P15 w tej samej sprawie, różne kody. Pamięć po samej sprawie
        dawała P15 zadania pobrane dla kodów P11 → fałszywe „nie ma w sprawie”."""
        p11 = {"id": "a", "ticket_id": TID, "status": "queued", "title": "P11", "body_md": "zależy od: E192\n"}
        p15 = {"id": "b", "ticket_id": TID, "status": "queued", "title": "P15", "body_md": "zależy od: P2\n"}
        rodz = {"E192": {"id": "e", "title": "E192 · x", "status": "completed"},
                "P2": {"id": "p", "title": "P2 · y", "status": "completed"}}
        wolane = []

        def sprawy(z):
            kody = kolejka.zaleznosci(z)[0]
            wolane.append(kody)
            return [rodz[k] for k in kody], None
        brac, pominiete = kolejka.odsiej_zaleznosci([p11, p15], sprawy)
        self.assertEqual([z["id"] for z in brac], ["a", "b"], pominiete)
        self.assertEqual(wolane, [["E192"], ["P2"]])
        pamiec: dict = {}
        self.assertIsNone(kolejka.powod_niebrania(p11, sprawy, pamiec))
        self.assertIsNone(kolejka.powod_niebrania(p15, sprawy, pamiec))

    def test_worker_strona_kandydatow_50(self):
        k, siec = _klient([("tasks?", {"items": [], "total": 0})])
        k.moje_zadania(slug="ja", ile_najwyzej=20)
        self.assertIn("limit=50", siec.sciezki[0])


class TestPolecenieSprawa(unittest.TestCase):
    def _uruchom(self, *flagi):
        k, siec = _klient([(f"tickets/{TID}/bloki", []), (f"tickets/{TID}", {"id": TID, "entries": _wpisy(3),
                                                                              "ticket_prefix": "SF",
                                                                              "ticket_number": 1})])
        args = SimpleNamespace(sprawa=TID, org=None, status=None, kind=None, wpis=None, tylko_id="--id" in flagi,
                               wszystkie="--wszystkie" in flagi, ostatnie=None, json=False)
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                mock.patch.object(cli, "_klient", return_value=k), \
                mock.patch.object(cli, "_pokaz_do_ciebie"), \
                mock.patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(cli.polecenie_sprawa(args), 0)
        return siec.sciezki

    def test_domyslnie_okno(self):
        self.assertEqual(self._uruchom()[0], f"tickets/{TID}?wpisy=ostatnie&limit=50")

    def test_wszystkie_pelna_karta(self):
        self.assertEqual(self._uruchom("--wszystkie")[0], f"tickets/{TID}")

    def test_id_okno_jednego_wpisu(self):
        self.assertEqual(self._uruchom("--id"), [f"tickets/{TID}?wpisy=ostatnie&limit=1"])


if __name__ == "__main__":
    unittest.main()

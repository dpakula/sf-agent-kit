"""ADVERTPR-1573 — `odpowiedz --zalacz` (pliki przy WIADOMOŚCI do klienta) + `zalacznik --do .`.

v1.0.0 (08.12.2026) - APro Agents / borys-sf

CZEGO PILNUJĘ
═════════════
1. `odpowiedz` bez `--wewn` zapisuje WIADOMOŚĆ (`entry_type=message`), nie notatkę publiczną. Tylko wiadomość
   klient dostaje mailem; 30.11 listy do potwierdzenia na FIRMA-286 poszły notatką publiczną z plikami
   (wpis 5b56a16a) i klient ich nie dostał.
2. `odpowiedz --zalacz PLIK…` = JEDNA wiadomość z plikami (trasa `with-attachments`, `entry_type=message`,
   `is_internal=false`); z `--wewn` notatka wewnętrzna z plikami.
3. `--zalacz` z `--w-odpowiedzi` albo `--blok` = kod 2 i ZERO zapisów (trasa z plikami nie zna wątków).
4. Sukces z odpowiedzi SF, nie z argumentu: notatka, poziom ≠ `public` albo brak plików = ✗ i kod 3.
5. Pomoc `zalacz`/`odpowiedz` mówi wprost, czy klient widzi pliki.
6. `zalacznik <id> --do .` zapisuje do bieżącego katalogu (Kit 0.23.0: `ValueError` z `with_name`);
   katalog podany wprost do `Klient.pobierz_zalacznik` = `BladAPI` ze zdaniem, nie traceback.
"""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli  # noqa: E402
from sf_kit.api import BladAPI, BrakTrasy, Klient  # noqa: E402

TICKET = "f372127f-8d12-4fbb-81ba-7297a9dba875"
LINK = f"https://sf.dpakula.pl/tickets/{TICKET}?org=firma"
ID = "4b02a624-4cac-40c4-bc2a-2784ec57b967"


class _Klient:
    """Atrapa: zapisuje wołania i oddaje to, co oddałby SF (EntryOut)."""

    def __init__(self, odpowiedz=None):
        self.wolania = []
        self.odpowiedz = odpowiedz

    def wpis(self, ticket_id, tresc, *, widocznosc="internal", rodzaj="note", w_odpowiedzi_do=None):
        self.wolania.append(("wpis", ticket_id, tresc, widocznosc, rodzaj, None))
        return self.odpowiedz if self.odpowiedz is not None else {
            "id": "w1", "entry_type": rodzaj, "visibility": "public" if widocznosc == "external" else widocznosc}

    def wpis_z_plikami(self, ticket_id, tresc, pliki, *, widocznosc="internal", rodzaj="note"):
        self.wolania.append(("pliki", ticket_id, tresc, widocznosc, rodzaj, [Path(p).name for p in pliki]))
        return self.odpowiedz if self.odpowiedz is not None else {
            "id": "w2", "entry_type": rodzaj, "visibility": "public" if widocznosc == "external" else "team",
            "attachments": [{"id": str(i)} for i, _ in enumerate(pliki)]}

    def sprawa(self, ticket_id):
        return {"id": TICKET, "status": "in_progress", "entries": []}

    # SF-622 E7: SF jak dziś na PROD — trasy sprawdzania formy jeszcze nie ma (wdrożenie E13).
    def obserwujacy(self, ticket_id):
        return []

    def profil_sprawdz(self, tresc, odbiorcy, *, kanal=None, sprawa=None):
        raise BrakTrasy("ten serwer SF nie ma jeszcze sprawdzania profilu (POST …/sprawdz, 405)", kod=404)


class ZOdpowiedzia(unittest.TestCase):
    def setUp(self):
        self.kat = tempfile.TemporaryDirectory()
        self.addCleanup(self.kat.cleanup)
        self.tresc = Path(self.kat.name) / "odp.md"
        self.tresc.write_text("Dzień dobry, w załączeniu listy do potwierdzenia.", encoding="utf-8")
        self.lista = Path(self.kat.name) / "lista-1.xlsx"
        self.lista.write_bytes(b"PK\x03\x04lista")
        self.lista2 = Path(self.kat.name) / "lista-2.pdf"
        self.lista2.write_bytes(b"%PDF-1.4 lista")

    def uruchom(self, argv, klient):
        wyj, bl = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(adres="https://x")), \
                mock.patch.object(cli, "_klient_dla_zapisu", return_value=(klient, None)), \
                mock.patch.object(cli, "_ostrzez_o_szkicu"), \
                contextlib.redirect_stdout(wyj), contextlib.redirect_stderr(bl):
            kod = cli.main(argv)
        return kod, wyj.getvalue(), bl.getvalue()


class TestOdpowiedzToWiadomosc(ZOdpowiedzia):
    def test_bez_plikow_wiadomosc_a_nie_notatka(self):
        k = _Klient()
        kod, wyj, bl = self.uruchom(["odpowiedz", LINK, "--opis", str(self.tresc)], k)
        self.assertEqual(kod, 0, bl)
        self.assertEqual([(w[0], w[3], w[4]) for w in k.wolania], [("wpis", "external", "message")])
        self.assertIn("Wiadomość wysłana do klienta", wyj)

    def test_zalacz_jedna_wiadomosc_z_plikami(self):
        k = _Klient()
        kod, wyj, bl = self.uruchom(["odpowiedz", LINK, "--opis", str(self.tresc),
                                     "--zalacz", str(self.lista), str(self.lista2)], k)
        self.assertEqual(kod, 0, bl)
        self.assertEqual(k.wolania, [("pliki", TICKET, "Dzień dobry, w załączeniu listy do potwierdzenia.",
                                      "external", "message", ["lista-1.xlsx", "lista-2.pdf"])])
        self.assertIn("pliki: 2", wyj)
        self.assertIn("id wpisu: w2", bl)

    def test_wewn_z_plikami_to_notatka(self):
        k = _Klient()
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", str(self.tresc), "--wewn",
                                   "--zalacz", str(self.lista)], k)
        self.assertEqual(kod, 0, bl)
        self.assertEqual([(w[0], w[3], w[4]) for w in k.wolania], [("pliki", "internal", "note")])

    def test_zalacz_z_watkiem_albo_blokiem_bez_zapisu(self):
        for dodatek in (["--w-odpowiedzi", "40b86129"], ["--blok", "#1094"]):
            k = _Klient()
            kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", str(self.tresc),
                                       "--zalacz", str(self.lista), *dodatek], k)
            self.assertEqual(kod, 2, dodatek)
            self.assertIn("--zalacz", bl)
            self.assertEqual(k.wolania, [], dodatek)

    def test_brak_pliku_kod_2(self):
        k = _Klient()
        k.wpis_z_plikami = mock.Mock(side_effect=FileNotFoundError("nie ma pliku: brak.pdf"))
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", str(self.tresc), "--zalacz", "brak.pdf"], k)
        self.assertEqual(kod, 2)
        self.assertIn("brak.pdf", bl)


class TestSukcesZOdpowiedziSerwera(ZOdpowiedzia):
    def test_notatka_zamiast_wiadomosci_kod_3(self):
        k = _Klient(odpowiedz={"id": "w9", "entry_type": "note", "visibility": "public"})
        kod, wyj, bl = self.uruchom(["odpowiedz", LINK, "--opis", str(self.tresc)], k)
        self.assertEqual(kod, 3)
        self.assertIn("✗", bl)
        self.assertIn("„note”", bl)
        self.assertNotIn("wysłana", wyj)

    def test_poziom_konsola_kod_3(self):
        k = _Klient(odpowiedz={"id": "w9", "entry_type": "message", "visibility": "konsola"})
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", str(self.tresc)], k)
        self.assertEqual(kod, 3)
        self.assertIn("„konsola”", bl)

    def test_brak_plikow_w_odpowiedzi_kod_3(self):
        k = _Klient(odpowiedz={"id": "w9", "entry_type": "message", "visibility": "public", "attachments": []})
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", str(self.tresc), "--zalacz", str(self.lista)], k)
        self.assertEqual(kod, 3)
        self.assertIn("plików 0 zamiast 1", bl)

    def test_pusta_odpowiedz_starego_sf_to_nie_porazka(self):
        self.assertIsNone(cli.rozjazd_wiadomosci({}))
        self.assertIsNone(cli.rozjazd_wiadomosci(None))
        self.assertIsNone(cli.rozjazd_wiadomosci({"id": "x", "entry_type": "message", "visibility": "public",
                                                  "attachments": [{}]}, 1))


class TestKlientWysylaWiadomosc(unittest.TestCase):
    def test_wpis_z_plikami_message_jako_pole_formularza(self):
        zlapane = {}

        class Atrapa(Klient):
            def _wywolaj_surowo(self, metoda, sciezka, *, dane, typ_tresci):
                zlapane.update(sciezka=sciezka, dane=dane)
                return {}

        k = Atrapa(baza="https://x", klucz="sk_live_x", organizacja="org")
        with tempfile.TemporaryDirectory() as kat:
            plik = Path(kat) / "lista.xlsx"
            plik.write_bytes(b"PK\x03\x04")
            k.wpis_z_plikami("s", "t", [plik], widocznosc="external", rodzaj="message")
        self.assertIn("entries/with-attachments", zlapane["sciezka"])
        dane = zlapane["dane"]
        self.assertRegex(dane, rb'name="entry_type"\r\n\r\nmessage\r\n')
        self.assertRegex(dane, rb'name="is_internal"\r\n\r\nfalse\r\n')

    def test_domyslnie_dalej_notatka(self):
        zlapane = {}

        class Atrapa(Klient):
            def _wywolaj(self, metoda, sciezka, *, cialo=None):
                zlapane.update(cialo=cialo)
                return {}

        k = Atrapa(baza="https://x", klucz="sk_live_x", organizacja="org")
        k.wpis("s", "t")
        self.assertEqual(zlapane["cialo"]["entry_type"], "note")
        k.wpis("s", "t", widocznosc="external", rodzaj="message")
        self.assertEqual((zlapane["cialo"]["entry_type"], zlapane["cialo"]["visibility"]), ("message", "external"))


class TestPomoc(unittest.TestCase):
    def _pomoc(self, polecenie):
        wyj = io.StringIO()
        with contextlib.redirect_stdout(wyj), self.assertRaises(SystemExit):
            cli.zbuduj_parser().parse_args([polecenie, "--help"])
        return " ".join(wyj.getvalue().split())

    def test_zalacz_mowi_ze_klient_nie_widzi(self):
        tekst = self._pomoc("zalacz")
        self.assertIn("klient ich nie widzi", tekst)
        self.assertIn("odpowiedz <sprawa> --opis tresc.md --zalacz", tekst)

    def test_odpowiedz_ma_zalacz(self):
        self.assertIn("--zalacz", self._pomoc("odpowiedz"))
        args = cli.zbuduj_parser().parse_args(["odpowiedz", LINK, "--opis", "x.md", "--zalacz", "a.pdf", "b.xlsx"])
        self.assertEqual(args.zalacz, ["a.pdf", "b.xlsx"])


class _Odp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestZalacznikDoBiezacego(unittest.TestCase):
    def test_cel_kropka(self):
        self.assertEqual(cli.cel_zalacznika(".", None, ID), Path(f"zalacznik-{ID}"))
        self.assertEqual(cli.cel_zalacznika(".", "lista.xlsx", ID), Path("lista.xlsx"))
        self.assertEqual(cli.cel_zalacznika("./", "lista.xlsx", ID), Path("lista.xlsx"))

    def test_zgloszenie_z_08_12_do_kropka_zapisuje_w_biezacym(self):
        """`sf-kit --org firma zalacznik <id> --do .` — prawdziwy Klient, podmieniona tylko sieć."""
        klient = Klient(baza="https://sf.example", klucz="sk_live_x", organizacja="org")
        stary = os.getcwd()
        with tempfile.TemporaryDirectory() as kat:
            os.chdir(kat)
            self.addCleanup(os.chdir, stary)
            wyj, bl = io.StringIO(), io.StringIO()
            with mock.patch.object(cli.konfiguracja, "wczytaj", return_value={}), \
                    mock.patch.object(cli, "_klient", return_value=klient), \
                    mock.patch("sf_kit.api.urllib.request.urlopen", return_value=_Odp(b"lista")), \
                    contextlib.redirect_stdout(wyj), contextlib.redirect_stderr(bl):
                kod = cli.polecenie_zalacznik(SimpleNamespace(id=ID, nazwa=None, do="."))
            self.assertEqual(kod, 0, bl.getvalue())
            self.assertEqual((Path(kat) / f"zalacznik-{ID}").read_bytes(), b"lista")
            self.assertEqual(sorted(p.name for p in Path(kat).iterdir()), [f"zalacznik-{ID}"])

    def test_katalog_wprost_do_klienta_to_blad_api(self):
        klient = Klient(baza="https://sf.example", klucz="sk_live_x", organizacja="org")
        with tempfile.TemporaryDirectory() as kat, \
                mock.patch("sf_kit.api.urllib.request.urlopen") as siec:
            for cel in (Path("."), Path(kat)):
                with self.assertRaises(BladAPI) as k:
                    klient.pobierz_zalacznik(ID, cel, limit_bajtow=10)
                self.assertIn("to katalog", str(k.exception))
            siec.assert_not_called()


if __name__ == "__main__":
    unittest.main()

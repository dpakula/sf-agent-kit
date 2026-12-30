"""Powtórzone `--zalacz` dokłada pliki; Kit mówi, które pliki SF przyjął (zgłoszenie seweryn-watchera 30.12).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. `--zalacz A --zalacz B C` = A, B, C (dotąd po cichu tylko ostatnia opcja) — w każdym poleceniu z tą opcją:
   wpis, odpowiedz, nowa-sprawa/zglos, uwaga --plik, krok nowy. `--zalacz A B` jak dotąd.
2. `wpis_z_plikami` oddaje `dolaczone` = nazwy plików przyjętych przez SF ze WSZYSTKICH paczek; odpowiedź bez
   `attachments` (starszy SF) — bez tego pola.
3. `potwierdzenie_plikow`: komplet / brak / nazwy w NFD (macOS) / brak listy z SF (nic nie twierdzimy).
4. `wpis` i `odpowiedz` z 2–3 plikami: linia „dołączone (N): …”; plik niepotwierdzony = BŁĄD i kod 1.
"""
import contextlib
import io
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, multipart  # noqa: E402
from sf_kit.api import BrakTrasy, Klient  # noqa: E402

TICKET = "f372127f-8d12-4fbb-81ba-7297a9dba875"
LINK = f"https://sf.dpakula.pl/tickets/{TICKET}?org=firma"


class TestParser(unittest.TestCase):
    POLECENIA = (
        (["wpis", "ABC-1", "--tresc", "x"], "--zalacz", "zalacz"),
        (["odpowiedz", "ABC-1"], "--zalacz", "zalacz"),
        (["nowa-sprawa", "--tytul", "t"], "--zalacz", "zalacz"),
        (["zglos", "--tytul", "t"], "--zalacz", "zalacz"),
        (["uwaga", "coś nie działa"], "--plik", "plik"),
        (["krok", "nowy", "--tytul", "KROK V"], "--zalacz", "zalacz"),
    )

    def test_powtorzona_opcja_doklada(self):
        p = cli.zbuduj_parser()
        for argv, opcja, pole in self.POLECENIA:
            args = p.parse_args(argv + [opcja, "a.patch", opcja, "b.png", "c.zip"])
            self.assertEqual(getattr(args, pole), ["a.patch", "b.png", "c.zip"], argv)
            args = p.parse_args(argv + [opcja, "a.patch", "b.png"])
            self.assertEqual(getattr(args, pole), ["a.patch", "b.png"], argv)

    def test_bez_opcji_pusto_i_bez_wycieku_miedzy_wywolaniami(self):
        p = cli.zbuduj_parser()
        for argv, opcja, pole in self.POLECENIA:
            p.parse_args(argv + [opcja, "a.patch"])
            self.assertFalse(getattr(p.parse_args(argv), pole), argv)


class _Pliki(unittest.TestCase):
    def setUp(self):
        self.kat = tempfile.TemporaryDirectory()
        self.addCleanup(self.kat.cleanup)
        self.pliki = []
        for nazwa in ("latka.patch.txt", "zrzut.png", "paczka.zip"):
            f = Path(self.kat.name) / nazwa
            f.write_bytes(b"x" * 10)
            self.pliki.append(str(f))
        self.odp = Path(self.kat.name) / "odp.md"
        self.odp.write_text("Dzień dobry, w załączeniu pliki.", encoding="utf-8")


class TestWpisZPlikami(_Pliki):
    def _klient(self, odpowiedzi):
        k = Klient(baza="https://sf.example", klucz="K")
        k.bramka = None
        k._wywolaj_surowo = mock.Mock(side_effect=odpowiedzi)
        return k

    def test_dolaczone_ze_wszystkich_paczek(self):
        k = self._klient([{"id": "w1", "attachments": [{"original_filename": "latka.patch.txt"}]},
                          {"id": "w2", "attachments": [{"original_filename": "zrzut.png"},
                                                       {"original_filename": "paczka.zip"}]}])
        with mock.patch.object(multipart, "podziel_na_paczki", side_effect=lambda g: [g[:1], g[1:]]):
            wynik = k.wpis_z_plikami(TICKET, "łatka", self.pliki)
        self.assertEqual(wynik["dolaczone"], ["latka.patch.txt", "zrzut.png", "paczka.zip"])
        self.assertEqual(wynik["paczki"], ["w1", "w2"])

    def test_bez_attachments_bez_pola(self):
        k = self._klient([{"id": "w1"}])
        self.assertNotIn("dolaczone", k.wpis_z_plikami(TICKET, "łatka", self.pliki))


class TestPotwierdzenie(unittest.TestCase):
    def test_komplet_brak_nfd_i_brak_listy(self):
        p = Klient.potwierdzenie_plikow
        linia, brak = p({"dolaczone": ["a.txt", "b.png"]}, ["/x/a.txt", "b.png"])
        self.assertEqual((linia, brak), ("dołączone (2): a.txt, b.png", []))
        self.assertEqual(p({"dolaczone": ["b.png"]}, ["a.txt", "b.png"])[1], ["a.txt"])
        self.assertEqual(p({"dolaczone": ["a.txt"]}, ["a.txt", "a.txt"])[1], ["a.txt"])
        nfd = unicodedata.normalize("NFD", "łatka-źródło.txt")
        self.assertEqual(p({"dolaczone": ["łatka-źródło.txt"]}, [f"/tmp/{nfd}"])[1], [])
        linia, brak = p({"id": "w1"}, ["a.txt"])
        self.assertEqual(brak, [])
        self.assertIn("SF nie podał listy przyjętych", linia)
        self.assertEqual(p({"dolaczone": []}, ["a.txt"]), ("dołączone (0): —", ["a.txt"]))


class _Atrapa:
    def __init__(self, dolaczone):
        self.dolaczone, self.wyslane = dolaczone, []

    def wpis_z_plikami(self, ticket_id, tresc, pliki, *, widocznosc="internal", rodzaj="note"):
        self.wyslane.append([Path(p).name for p in pliki])
        nazwy = self.dolaczone if self.dolaczone is not None else [Path(p).name for p in pliki]
        return {"id": "w2", "entry_type": rodzaj, "visibility": "public" if widocznosc == "external" else "team",
                "attachments": [{"id": str(i), "original_filename": n} for i, n in enumerate(nazwy)],
                "dolaczone": nazwy}

    def wpis(self, *a, **kw):
        raise AssertionError("bez plików nie wołamy")

    def sprawa(self, ticket_id):
        return {"id": TICKET, "status": "in_progress", "entries": []}

    def obserwujacy(self, ticket_id):
        return []

    def profil_sprawdz(self, *a, **kw):
        raise BrakTrasy("brak", kod=404)


class TestPolecenia(_Pliki):
    def uruchom(self, argv, klient):
        wyj, bl = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(adres="https://x")), \
                mock.patch.object(cli, "_klient_dla_zapisu", return_value=(klient, None)), \
                mock.patch.object(cli, "_ostrzez_o_szkicu"), \
                contextlib.redirect_stdout(wyj), contextlib.redirect_stderr(bl):
            kod = cli.main(argv)
        return kod, bl.getvalue()

    def test_wpis_dwa_razy_zalacz_wysyla_wszystkie(self):
        k = _Atrapa(None)
        kod, bl = self.uruchom(["wpis", LINK, "--tresc", "Werdykt z łatką", "--zalacz", self.pliki[0],
                                "--zalacz", self.pliki[1], self.pliki[2]], k)
        self.assertEqual(kod, 0, bl)
        self.assertEqual(k.wyslane, [["latka.patch.txt", "zrzut.png", "paczka.zip"]])
        self.assertIn("dołączone (3): latka.patch.txt, zrzut.png, paczka.zip", bl)

    def test_wpis_niepotwierdzony_plik_to_blad(self):
        k = _Atrapa(["zrzut.png"])
        kod, bl = self.uruchom(["wpis", LINK, "--tresc", "Werdykt", "--zalacz", self.pliki[0], "--zalacz", self.pliki[1]], k)
        self.assertEqual(kod, 1, bl)
        self.assertIn("BŁĄD: SF nie potwierdził plików: latka.patch.txt", bl)
        self.assertIn("sf-kit zalacz", bl)

    def test_odpowiedz_dwa_razy_zalacz(self):
        k = _Atrapa(None)
        kod, bl = self.uruchom(["odpowiedz", LINK, "--opis", str(self.odp),
                                "--zalacz", self.pliki[0], "--zalacz", self.pliki[1]], k)
        self.assertEqual(kod, 0, bl)
        self.assertEqual(k.wyslane, [["latka.patch.txt", "zrzut.png"]])
        self.assertIn("dołączone (2)", bl)

    def test_odpowiedz_niepotwierdzony_plik_to_blad(self):
        kod, bl = self.uruchom(["odpowiedz", LINK, "--opis", str(self.odp),
                                "--zalacz", self.pliki[0], self.pliki[1]], _Atrapa(["latka.patch.txt"]))
        self.assertEqual(kod, 1, bl)
        self.assertIn("zrzut.png", bl)


if __name__ == "__main__":
    unittest.main()

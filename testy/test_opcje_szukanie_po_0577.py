"""Po 0.25.77 — dwie propozycje z werdyktu f561c863 (po powtórzonym `--zalacz`).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. Żadna opcja z listą wartości (`nargs` "*", "+" albo liczba) nie zastępuje po cichu poprzedniego wystąpienia:
   każda dokłada (`extend`/`append`). Test chodzi po CAŁYM drzewie parsera, więc nowa opcja bez `extend` go zatrzyma.
   Siedem opcji poprawionych tą zmianą sprawdzam też wprost.
2. Opcja z jedną wartością podana drugi raz z INNĄ wartością = błąd użycia (kod 2) z nazwą opcji, bez wartości
   (może być sekretem). Ta sama wartość dwa razy, flagi i kolejne parsowania tym samym parserem przechodzą.
3. `sprawa --wpis <id wiadomości>`: dziennik sprawy czytany RAZ (było: dwa razy), oś nie jest czytana, gdy id
   to wiadomość ze skrzynki. Id bloku osi i nieznane id działają jak dotąd (oś czytana raz, ten sam komunikat).
4. `wpisy.Dziennik`: kolejne przejścia z pamięci; błąd strony zapamiętany i podniesiony znowu bez nowego żądania;
   błąd odczytu samego wpisu (500) nie chowa się za „nie ma wpisu”.
"""
import argparse
import io
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, wpisy  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402

SPRAWA = "e4dfb4a0-d4e9-450c-95a7-f355f9b8c5eb"
WPIS = "f561c863-c4e6-45b4-9d49-31c0dfb8cb5f"
TRESC = "**Kit, załączniki i odczyt wpisów `f83a9035..bb75dd09`: DO POPRAWKI, łatka gotowa; z nią ZIELONE**"
POZYCJA = {"id": WPIS, "content": TRESC, "author_name": "api:seweryn-watcher@dpakula.pl", "author_email": None}
WIAD = {"id": "95abfd78-1111-4000-8000-000000000000", "message_id": "aaaa0000-1111-4000-8000-000000000000",
        "body": TRESC + " (reszta treści)", "nadawca": "seweryn-watcher@dpakula.pl"}


def _parse(*argv):
    return cli.zbuduj_parser().parse_args(list(argv))


def _blad_uzycia(*argv) -> str:
    err = io.StringIO()
    with redirect_stderr(err), _LapWyjscie() as kod:
        _parse(*argv)
    assert kod["kod"] == 2, kod
    return err.getvalue()


class _LapWyjscie:
    """Łapie SystemExit parsera i zapamiętuje kod."""
    def __enter__(self):
        self.wynik = {"kod": None}
        return self.wynik

    def __exit__(self, typ, wyjatek, _tb):
        if typ is SystemExit:
            self.wynik["kod"] = wyjatek.code
            return True
        raise AssertionError("oczekiwany błąd użycia (SystemExit), a parser przyjął argumenty")


def _parsery(parser: argparse.ArgumentParser, sciezka=("sf-kit",)):
    yield sciezka, parser
    for akcja in parser._actions:
        if isinstance(akcja, argparse._SubParsersAction):
            for nazwa, pod in akcja.choices.items():
                yield from _parsery(pod, sciezka + (nazwa,))


class TestOpcjeListoweDokladaja(unittest.TestCase):
    def test_zadna_opcja_listowa_nie_zastepuje(self):
        zle = []
        for sciezka, p in _parsery(cli.zbuduj_parser()):
            for a in p._actions:
                if not a.option_strings or a.nargs in (None, 0, "?", argparse.SUPPRESS):
                    continue
                if not isinstance(a, (argparse._ExtendAction, argparse._AppendAction)):
                    zle.append(f"{' '.join(sciezka)} {a.option_strings[0]}")
        self.assertEqual(zle, [], "opcje z listą bez action=\"extend\" — powtórzenie po cichu zastąpi poprzednie")

    def test_siedem_poprawionych_opcji(self):
        przypadki = [
            (("zglos", "--tytul", "T", "--obserwujacy", "a", "--obserwujacy", "b", "c"), "obserwujacy", ["a", "b", "c"]),
            (("nowa-sprawa", "--tytul", "T", "--obserwujacy", "a", "--obserwujacy", "b"), "obserwujacy", ["a", "b"]),
            (("inbox", "--odebrane", "11111111", "--odebrane", "22222222"), "odebrane", ["11111111", "22222222"]),
            (("konsola", "odpowiedzi", "--odebrane", "#1", "--odebrane", "#2"), "odebrane", ["#1", "#2"]),
            (("konsola", "odpowiedzi", "--osoba", "a@x", "--osoba", "b@x"), "osoba", ["a@x", "b@x"]),
            (("obserwujacy", "FM-1", "--dodaj", "a", "--dodaj", "b"), "dodaj", ["a", "b"]),
            (("obserwujacy", "FM-1", "--usun", "a", "--usun", "b"), "usun", ["a", "b"]),
            (("przypisz", "FM-1", "--zdejmij", "a", "--zdejmij", "b"), "zdejmij", ["a", "b"]),
            (("krok", "nowy", "--obserwujacy", "a", "--obserwujacy", "b"), "obserwujacy", ["a", "b"]),
        ]
        for argv, pole, oczekiwane in przypadki:
            with self.subTest(argv=argv):
                self.assertEqual(getattr(_parse(*argv), pole), oczekiwane)

    def test_domyslne_bez_zmian(self):
        self.assertIsNone(_parse("inbox").odebrane)
        self.assertIsNone(_parse("konsola", "odpowiedzi").osoba)
        self.assertEqual(_parse("konsola", "odpowiedzi", "--osoba").osoba, [])
        self.assertEqual(_parse("obserwujacy", "FM-1").dodaj, [])
        # domyślna lista nie przecieka między parsowaniami
        _parse("obserwujacy", "FM-1", "--dodaj", "a")
        self.assertEqual(_parse("obserwujacy", "FM-1").dodaj, [])


class TestJednaWartosc(unittest.TestCase):
    def test_inna_wartosc_drugi_raz_to_blad_z_nazwa_opcji(self):
        for argv, opcja in ((("krok", "nowy", "--tag", "A", "--tag", "B"), "--tag"),
                            (("konsola", "blok", "--do", "a@x", "--do", "b@x"), "--do"),
                            (("--org", "a", "--org", "b", "whoami"), "--org"),
                            (("zglos", "--tytul", "T", "--prio", "high", "--priorytet", "low"), "--priorytet"),
                            (("inbox", "--limit", "5", "--limit", "7"), "--limit")):
            with self.subTest(argv=argv):
                tekst = _blad_uzycia(*argv)
                self.assertIn(f"{opcja} podane dwa razy z różnymi wartościami", tekst)

    def test_komunikat_bez_wartosci(self):
        tekst = _blad_uzycia("zglos", "--tytul", "T", "--tresc", "Hasło: tajne-123", "--tresc", "Hasło: inne-456")
        self.assertNotIn("tajne-123", tekst)
        self.assertNotIn("inne-456", tekst)

    def test_ta_sama_wartosc_i_flagi_przechodza(self):
        self.assertEqual(_parse("krok", "nowy", "--tag", "A", "--tag", "A").tag, "A")
        self.assertTrue(_parse("zglos", "--tytul", "T", "--json", "--json").json)
        self.assertEqual(_parse("zglos", "--tytul", "T", "--tag", "a", "--tag", "b").tag, ["a", "b"])   # append

    def test_kolejne_parsowania_tym_samym_parserem(self):
        p = cli.zbuduj_parser()
        self.assertEqual(p.parse_args(["krok", "nowy", "--tag", "A"]).tag, "A")
        self.assertEqual(p.parse_args(["krok", "nowy", "--tag", "B"]).tag, "B")

    def test_podparsery_maja_straznika(self):
        for sciezka, p in _parsery(cli.zbuduj_parser()):
            with self.subTest(sciezka=sciezka):
                self.assertIs(p._registry_get("action", None), cli._JednaWartosc)


def _klient(pozycje, wiadomosci=()):
    k = mock.Mock()

    def strona(_sid, *, limit, offset):
        return {"pozycje": pozycje[offset:offset + limit]}

    k.wpisy_sprawy.side_effect = strona
    k.wpis_sprawy.side_effect = lambda _s, wid: next(p for p in pozycje if p["id"] == wid)
    k.os_obiektu.return_value = {"entries": [], "next_cursor": None}
    k.skrzynka.return_value = {"wiadomosci": list(wiadomosci)}
    return k


def _dziennik_stronami(n=5):
    inne = [{"id": f"0000000{i}-0000-4000-8000-{i:012d}", "content": f"wpis {i}", "author_name": "x"} for i in range(n)]
    return inne[:2] + [POZYCJA] + inne[2:]


class TestSzukaniePoNumerzeWiadomosci(unittest.TestCase):
    def setUp(self):
        self.strona = mock.patch.object(wpisy, "NA_STRONE", 2)
        self.strona.start()
        self.addCleanup(self.strona.stop)

    def test_dziennik_raz_i_bez_osi(self):
        pozycje = _dziennik_stronami()                     # 6 pozycji po 2 = 3 strony + pusta 4.
        k = _klient(pozycje, [WIAD])
        err = io.StringIO()
        with redirect_stderr(err):
            wpis_id, wpis = cli._wpis_albo_blok(k, SPRAWA, "95abfd78")
        self.assertEqual(wpis_id, WPIS)
        self.assertEqual(wpis["content"], TRESC)
        self.assertEqual(k.wpisy_sprawy.call_count, 4)    # było 8: drugie przejście dziennika po treść
        k.os_obiektu.assert_not_called()
        self.assertIn("to wiadomość ze skrzynki", err.getvalue())

    def test_nieznane_id_dziennik_raz_os_raz_ten_sam_komunikat(self):
        k = _klient(_dziennik_stronami(), [WIAD])
        with self.assertRaises(wpisy.BrakWpisu):
            cli._wpis_albo_blok(k, SPRAWA, "deadbeef")
        self.assertEqual(k.wpisy_sprawy.call_count, 4)
        self.assertEqual(k.os_obiektu.call_count, 1)

    def test_id_bloku_osi_dalej_dziala(self):
        k = _klient(_dziennik_stronami(), [WIAD])
        k.os_obiektu.return_value = {"entries": [{"id": "5d122e78-0000-4000-8000-000000000000",
                                                  "native_entry_id": WPIS}], "next_cursor": None}
        self.assertEqual(cli._wpis_albo_blok(k, SPRAWA, "5d122e78")[0], WPIS)
        self.assertEqual(k.wpisy_sprawy.call_count, 4)

    def test_wpis_po_id_bez_skrzynki(self):
        k = _klient(_dziennik_stronami(), [WIAD])
        self.assertEqual(cli._wpis_albo_blok(k, SPRAWA, WPIS[:8])[0], WPIS)
        k.skrzynka.assert_not_called()
        k.os_obiektu.assert_not_called()

    def test_wpis_z_dziennika_po_404_bez_ponownego_czytania(self):
        k = _klient(_dziennik_stronami(), [WIAD])
        k.wpis_sprawy.side_effect = BladAPI("Nie ma takiego wpisu w tej sprawie", kod=404)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(cli._wpis_albo_blok(k, SPRAWA, "95abfd78")[1]["content"], TRESC)
        self.assertEqual(k.wpisy_sprawy.call_count, 4)

    def test_blad_500_wpisu_nie_chowa_sie(self):
        k = _klient(_dziennik_stronami(), [WIAD])
        k.wpis_sprawy.side_effect = BladAPI("awaria", kod=500)
        with self.assertRaises(BladAPI) as cm, redirect_stderr(io.StringIO()):
            cli._wpis_albo_blok(k, SPRAWA, "95abfd78")
        self.assertEqual(cm.exception.kod, 500)

    def test_dziennik_404_zostaje_os(self):
        k = _klient([], [WIAD])
        k.wpisy_sprawy.side_effect = BladAPI("brak sprawy", kod=404)
        k.os_obiektu.return_value = {"entries": [{"id": "5d122e78-0000-4000-8000-000000000000",
                                                  "native_entry_id": WPIS}], "next_cursor": None}
        k.wpis_sprawy.side_effect = lambda _s, wid: {"id": wid, "content": "z serwera"}
        self.assertEqual(cli._wpis_albo_blok(k, SPRAWA, "5d122e78")[0], WPIS)
        self.assertEqual(k.wpisy_sprawy.call_count, 1)

    def test_dziennik_404_przy_wiadomosci_dalej_os(self):
        # numer pasuje do wiadomości, ale dziennik niedostępny — błąd dziennika nie zamyka drogi przez oś
        k = _klient([], [WIAD])
        k.wpisy_sprawy.side_effect = BladAPI("brak sprawy", kod=404)
        k.os_obiektu.return_value = {"entries": [{"id": "95abfd78-0000-4000-8000-000000000000",
                                                  "native_entry_id": WPIS}], "next_cursor": None}
        k.wpis_sprawy.side_effect = lambda _s, wid: {"id": wid, "content": "z serwera"}
        self.assertEqual(cli._wpis_albo_blok(k, SPRAWA, "95abfd78")[0], WPIS)
        self.assertEqual(k.os_obiektu.call_count, 1)


class TestDziennik(unittest.TestCase):
    def test_drugie_przejscie_z_pamieci_takze_po_czesciowym(self):
        with mock.patch.object(wpisy, "NA_STRONE", 2):
            k = _klient(_dziennik_stronami())
            d = wpisy.Dziennik(k, SPRAWA)
            pierwsza = next(iter(d))
            self.assertEqual(k.wpisy_sprawy.call_count, 1)
            self.assertEqual(list(d)[0], pierwsza)
            self.assertEqual(len(list(d)), 6)
            self.assertEqual(k.wpisy_sprawy.call_count, 4)

    def test_blad_strony_zapamietany(self):
        with mock.patch.object(wpisy, "NA_STRONE", 2):
            k = _klient(_dziennik_stronami())
            k.wpisy_sprawy.side_effect = [{"pozycje": _dziennik_stronami()[:2]}, BladAPI("awaria", kod=502)]
            d = wpisy.Dziennik(k, SPRAWA)
            for _ in range(2):
                with self.assertRaises(BladAPI):
                    list(d)
            self.assertEqual(k.wpisy_sprawy.call_count, 2)
            self.assertIsNotNone(d.blad)

    def test_funkcje_bez_dziennika_jak_dotad(self):
        k = _klient(_dziennik_stronami())
        self.assertEqual(wpisy.rozwin_wpis(k, SPRAWA, WPIS[:8]), WPIS)
        self.assertEqual(wpisy.pozycja_dziennika(k, SPRAWA, WPIS)["content"], TRESC)


if __name__ == "__main__":
    unittest.main()

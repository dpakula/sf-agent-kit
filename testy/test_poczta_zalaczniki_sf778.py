"""Kit: załączniki maila z Poczty SF — `poczta wiadomosci` z plikami, `poczta zalacznik` (SF-778).

v1.0.0 (30.12.2026) - APro Agents / ireneusz

CZEGO PILNUJĄ
· `poczta wiadomosci`: pod wiadomością pliki z numerem części (`part`), nazwą i rozmiarem; osadzone (cid) tylko licznik;
· `poczta zalacznik <wiadomosc>` bez numeru = lista (nic nie pobiera); z numerem = jeden plik; `--wszystkie` = pliki
  bez osadzonych; numer spoza wiadomości = kod 1 bez pobrania; zły numer/id = kod 2 bez żądania;
· nazwa pliku z maila nie wychodzi z katalogu (`../../.bashrc`), bez znaków sterujących; dwa „scan.pdf” → drugi
  z numerem; `--wszystkie` z `--do` na plik przy wielu plikach = kod 2;
· na terminal idzie nazwa, rozmiar i ścieżka — NIGDY treść pliku;
· odmowa SF (`detail: {kod, komunikat}`) = komunikat serwera, kod 1, pozostałe pliki dalej się pobierają;
· `Klient.pobierz_zalacznik_maila`: trasa `poczta/wiadomosci/{id}/zalaczniki/{part}`, plik przez `.czesc`, ciało błędu
  czytane (komunikat SF), stara trasa załącznika sprawy bez zmian.

Uruchomienie: `bash uruchamianie/testy.sh` (albo `python3 -m unittest testy.test_poczta_zalaczniki_sf778`).
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import api, cli, poczta  # noqa: E402
from sf_kit.api import BladAPI, Klient  # noqa: E402

WID = "f86fe520-0000-4000-8000-000000000001"
TRESC_PDF = b"%PDF-1.7 dane osobowe klienta PESEL 00000000000"
WIADOMOSC = {
    "id": WID, "ticket_id": "t1", "kierunek": "in", "od": "Klient <k@firma.pl>", "temat": "Dokumenty",
    "stan": "odebrana", "odebrana_at": "2026-12-28T10:00:00",
    "zalaczniki": [
        {"part": "2", "nazwa": "umowa.pdf", "rozmiar": 120_000, "typ_naglowek": "application/pdf", "osadzony": False,
         "stan": "czeka"},
        {"part": "3", "nazwa": "../../.bashrc", "rozmiar": 10, "osadzony": False, "stan": "czeka"},
        {"part": "4", "nazwa": "scan.pdf", "rozmiar": 2_500_000, "osadzony": False, "stan": "pobrany"},
        {"part": "5", "nazwa": "scan.pdf", "rozmiar": 2_400_000, "osadzony": False, "stan": "czeka"},
        {"part": "1.2", "nazwa": "logo.png", "rozmiar": 900, "osadzony": True, "cid": "logo@x"},
    ],
}


class _Klient:
    def __init__(self, *, odmowy=None):
        self.pobrania: list[tuple[str, str, Path]] = []
        self.odmowy = odmowy or {}

    def wiadomosc_poczty(self, wid):
        if wid != WID:
            raise BladAPI("Nie ma takiej wiadomości", kod=404)
        return WIADOMOSC

    def pobierz_zalacznik_maila(self, wid, part, cel, *, limit_bajtow):
        self.pobrania.append((wid, part, Path(cel)))
        if part in self.odmowy:
            kod, detail = self.odmowy[part]
            raise BladAPI(f"nieoczekiwana odpowiedź ({kod})", kod=kod, szczegoly=json.dumps({"detail": detail}))
        Path(cel).write_bytes(TRESC_PDF)
        return len(TRESC_PDF)


class TestLogika(unittest.TestCase):
    def test_wiersz_z_plikami_i_licznikiem_osadzonych(self):
        w = poczta.wiersz(WIADOMOSC)
        self.assertIn("plik [2] umowa.pdf · 117 KB · application/pdf", w)
        self.assertIn("plik [4] scan.pdf · 2.4 MB", w)
        self.assertNotIn("logo.png", w)
        self.assertIn("+1 osadzonych", w)

    def test_wiersz_bez_zalacznikow_jak_dotad(self):
        w = poczta.wiersz({**WIADOMOSC, "zalaczniki": []})
        self.assertEqual(len(w.splitlines()), 2)

    def test_nazwa_pliku_nie_wychodzi_z_katalogu(self):
        self.assertEqual(poczta.nazwa_pliku({"part": "3", "nazwa": "../../.bashrc"}), "bashrc")
        self.assertEqual(poczta.nazwa_pliku({"part": "3", "nazwa": "..\\..\\x.exe"}), "x.exe")
        self.assertEqual(poczta.nazwa_pliku({"part": "7", "nazwa": "\x1b[31m.."}), "[31m")
        self.assertEqual(poczta.nazwa_pliku({"part": "7", "nazwa": ""}), "zalacznik-7")
        zajete: set[str] = set()
        self.assertEqual([poczta.nazwa_pliku(z, zajete) for z in WIADOMOSC["zalaczniki"][2:4]],
                         ["scan.pdf", "5-scan.pdf"])

    def test_numer_czesci(self):
        for dobry in ("2", "1.2", "10.3.1"):
            self.assertTrue(poczta.to_part(dobry), dobry)
        for zly in ("", "a", "2/../x", "1.", "uuid-1"):
            self.assertFalse(poczta.to_part(zly), zly)

    def test_komunikat_odmowy(self):
        self.assertEqual(poczta.komunikat_odmowy_pliku(json.dumps({"detail": {"kod": "odrzucony", "komunikat": "Typ"}})),
                         "Typ")
        self.assertEqual(poczta.komunikat_odmowy_pliku(json.dumps({"detail": "Skrzynka jest odpięta"})),
                         "Skrzynka jest odpięta")
        self.assertEqual(poczta.komunikat_odmowy_pliku("<html>"), "")


class TestPolecenie(unittest.TestCase):
    def setUp(self):
        self.kat = Path(tempfile.mkdtemp())

    def _uruchom(self, klient, *argv):
        args = cli.zbuduj_parser().parse_args(["poczta", "zalacznik", *argv])
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(adres="https://x")), \
                mock.patch.object(cli, "_klient", return_value=klient), redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_poczta_zalacznik(args)
        return kod, out.getvalue(), err.getvalue()

    def test_bez_numeru_lista_bez_pobierania(self):
        k = _Klient()
        kod, out, _ = self._uruchom(k, WID)
        self.assertEqual((kod, k.pobrania), (0, []))
        self.assertIn("[2] umowa.pdf", out)
        self.assertNotIn("logo.png", out)
        kod, out, _ = self._uruchom(k, WID, "--osadzone")
        self.assertIn("[1.2] logo.png", out)

    def test_lista_json(self):
        kod, out, _ = self._uruchom(_Klient(), WID, "--json")
        wynik = json.loads(out)
        self.assertEqual([z["part"] for z in wynik["zalaczniki"]], ["2", "3", "4", "5"])
        self.assertEqual(wynik["osadzone_pominiete"], 1)

    def test_jeden_plik_do_katalogu_bez_tresci_na_terminalu(self):
        k = _Klient()
        kod, out, err = self._uruchom(k, WID, "2", "--do", f"{self.kat}/")
        self.assertEqual(kod, 0)
        self.assertEqual(k.pobrania, [(WID, "2", self.kat / "umowa.pdf")])
        self.assertEqual((self.kat / "umowa.pdf").read_bytes(), TRESC_PDF)
        self.assertIn(f"Zapisano {self.kat / 'umowa.pdf'}", out)
        self.assertNotIn("PESEL", out + err)

    def test_osadzony_po_numerze_tez_do_pobrania(self):
        k = _Klient()
        self.assertEqual(self._uruchom(k, WID, "1.2", "--do", f"{self.kat}/")[0], 0)
        self.assertEqual(k.pobrania[0][1], "1.2")

    def test_wszystkie_bez_osadzonych_z_rozroznieniem_nazw(self):
        k = _Klient()
        kod, out, _ = self._uruchom(k, WID, "--wszystkie", "--do", f"{self.kat}/")
        self.assertEqual(kod, 0)
        self.assertEqual([p for _, p, _ in k.pobrania], ["2", "3", "4", "5"])
        self.assertEqual(sorted(p.name for p in self.kat.iterdir()), ["5-scan.pdf", "bashrc", "scan.pdf", "umowa.pdf"])
        self.assertTrue(all(c.parent == self.kat for _, _, c in k.pobrania), "nic poza wskazanym katalogiem")

    def test_odmowa_jednego_nie_zatrzymuje_reszty(self):
        k = _Klient(odmowy={"3": (422, {"kod": "odrzucony", "komunikat": "Plik wykonywalny — odrzucony"})})
        kod, out, err = self._uruchom(k, WID, "--wszystkie", "--do", f"{self.kat}/", "--json")
        self.assertEqual(kod, 1)
        self.assertEqual(len(k.pobrania), 4)
        wynik = {p["part"]: p for p in json.loads(out)["pobrane"]}
        # 31.12 (zadanie a7822d8a): zdanie dla kodu po ludzku + komunikat serwera jako szczegół
        self.assertEqual(wynik["3"]["http"], 422)
        self.assertTrue(wynik["3"]["blad"].startswith("SF odrzucił plik przy kontroli typu"), wynik["3"]["blad"])
        self.assertTrue(wynik["3"]["blad"].endswith("(422). SF: Plik wykonywalny — odrzucony"), wynik["3"]["blad"])
        self.assertEqual(wynik["2"]["bajty"], len(TRESC_PDF))

    def test_wszystkie_z_do_na_plik_kod_2(self):
        k = _Klient()
        self.assertEqual(self._uruchom(k, WID, "--wszystkie", "--do", str(self.kat / "x.pdf"))[0], 2)
        self.assertEqual(k.pobrania, [])

    def test_bez_do_osobny_katalog_a_nie_katalog_pracy(self):
        """Bramka f51af472: nazwę pliku wybiera nadawca maila — `CLAUDE.md` nie może wylądować w katalogu pracy agenta."""
        import os
        stary = os.getcwd()
        self.addCleanup(os.chdir, stary)
        os.chdir(self.kat)
        k = _Klient()
        self.assertEqual(self._uruchom(k, WID, "2")[0], 0)
        self.assertEqual([p.name for p in self.kat.iterdir()], [f"zalaczniki-maila-{WID[:8]}"])
        self.assertEqual(self._uruchom(k, WID, "--wszystkie")[0], 1, "umowa.pdf już jest")
        self.assertEqual(len(list((self.kat / f"zalaczniki-maila-{WID[:8]}").iterdir())), 4)

    def test_istniejacego_pliku_nie_nadpisuje(self):
        (self.kat / "umowa.pdf").write_text("moje")
        for do in (f"{self.kat}/", str(self.kat / "umowa.pdf")):
            k = _Klient()
            kod, _, err = self._uruchom(k, WID, "2", "--do", do)
            self.assertEqual((kod, k.pobrania), (1, []))
            self.assertIn("już istnieje", err)
        self.assertEqual((self.kat / "umowa.pdf").read_text(), "moje")

    def test_nazwy_rozne_tylko_wielkoscia_liter_i_przedrostek_zajety(self):
        zajete: set[str] = set()
        nazwy = [poczta.nazwa_pliku({"part": p, "nazwa": n}, zajete)
                 for p, n in (("2", "Scan.pdf"), ("3", "4-scan.pdf"), ("4", "scan.pdf"), ("5", "\u017c.pdf"), ("6", "z\u0307.pdf"))]
        self.assertEqual(nazwy, ["Scan.pdf", "4-scan.pdf", "4-4-scan.pdf", "\u017c.pdf", "6-z\u0307.pdf"])

    def test_nazwa_z_maila_nie_steruje_terminalem(self):
        w = poczta.wiersz_pliku({"part": "2", "nazwa": "a\x1b[2J\n    plik [9] b\u202e.pdf", "rozmiar": 1})
        self.assertNotIn("\x1b", w)
        self.assertEqual(len(w.splitlines()), 1)
        self.assertNotIn("\u202e", w)

    def test_zle_wejscie_bez_zadania(self):
        k = _Klient()
        self.assertEqual(self._uruchom(k, "f86fe520")[0], 2)
        self.assertEqual(self._uruchom(k, WID, "../x")[0], 2)
        self.assertEqual(self._uruchom(k, WID, "2", "--wszystkie")[0], 2)
        kod, _, err = self._uruchom(k, WID, "9")
        self.assertEqual(kod, 1)
        self.assertIn("nie ma pliku [9]", err)
        self.assertEqual(k.pobrania, [])

    def test_polecenie_w_parserze(self):
        args = cli.zbuduj_parser().parse_args(["poczta", "zalacznik", WID, "2", "--do", "x/"])
        self.assertIs(args.funkcja, cli.polecenie_poczta_zalacznik)
        self.assertEqual((args.part, args.do), ("2", "x/"))


class _Odp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class TestKlient(unittest.TestCase):
    def setUp(self):
        self.kat = Path(tempfile.mkdtemp())
        self.k = Klient(baza="https://sf.test", klucz="k", organizacja="advertpro-co")

    def test_trasa_i_zapis_przez_czesc(self):
        adresy = []

        def otworz(zadanie, timeout=None):
            adresy.append(zadanie.full_url)
            return _Odp(TRESC_PDF)

        with mock.patch.object(api.urllib.request, "urlopen", side_effect=otworz):
            ile = self.k.pobierz_zalacznik_maila(WID, "1.2", self.kat / "a.pdf", limit_bajtow=1 << 20)
        self.assertEqual(ile, len(TRESC_PDF))
        self.assertEqual(adresy, [f"https://sf.test/api/v1/poczta/wiadomosci/{WID}/zalaczniki/1.2"])
        self.assertEqual(sorted(p.name for p in self.kat.iterdir()), ["a.pdf"])

    def test_odmowa_niesie_tresc_serwera(self):
        cialo = json.dumps({"detail": {"kod": "nie_ma_na_serwerze", "komunikat": "Wiadomość usunięta ze skrzynki"}})
        blad = urllib.error.HTTPError("u", 410, "Gone", {}, io.BytesIO(cialo.encode()))
        self.addCleanup(blad.close)
        with mock.patch.object(api.urllib.request, "urlopen", side_effect=blad):
            with self.assertRaises(BladAPI) as e:
                self.k.pobierz_zalacznik_maila(WID, "2", self.kat / "a.pdf", limit_bajtow=1 << 20)
        self.assertEqual(e.exception.kod, 410)
        self.assertEqual(poczta.komunikat_odmowy_pliku(e.exception.szczegoly), "Wiadomość usunięta ze skrzynki")
        self.assertEqual(list(self.kat.iterdir()), [], "bez połowy pliku")

    def test_za_duzy_bez_pliku(self):
        with mock.patch.object(api.urllib.request, "urlopen", return_value=_Odp(b"x" * 100)):
            with self.assertRaises(BladAPI):
                self.k.pobierz_zalacznik_maila(WID, "2", self.kat / "a.pdf", limit_bajtow=10)
        self.assertEqual(list(self.kat.iterdir()), [])

    def test_stara_trasa_zalacznika_sprawy_bez_zmian(self):
        adresy = []
        with mock.patch.object(api.urllib.request, "urlopen",
                               side_effect=lambda z, timeout=None: adresy.append(z.full_url) or _Odp(b"abc")):
            self.assertEqual(self.k.pobierz_zalacznik("abc-1", self.kat / "b.bin", limit_bajtow=100), 3)
        self.assertEqual(adresy, ["https://sf.test/api/v1/tickets/attachments/abc-1"])


if __name__ == "__main__":
    unittest.main()

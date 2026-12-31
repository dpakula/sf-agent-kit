"""Kit: `sf-kit poczta wiadomosc <id>` i odmowy pliku maila po ludzku (SF-778, zadanie a7822d8a, 31.12.2026).

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
═════════════
1. `poczta wiadomosc <id>`: nagłówki (temat, od, do, DW, data, kierunek, stan, sprawa, id) i pliki z numerami;
   osadzone tylko licznikiem (z `--osadzone` na liście); NIGDY treść maila (`tresc_text`, `tresc_html`), także w `--json`.
2. Zły id = kod 2 bez żądania; 404 = zdanie „nie ma albo klucz nie widzi” (kod 1); inny błąd = zdanie dla kodu.
3. `opis_odmowy_pliku`: każdy kod trasy pliku (404, 409, 410, 413, 422, 502) ma własne zdanie z kodem w nawiasie
   i komunikatem serwera jako szczegółem; kod spoza słownika = komunikat serwera albo tekst błędu Kita.
4. `poczta zalacznik` z nieznanym id: to samo zdanie 404 co `poczta wiadomosc`; odmowa 410 przy pobraniu = zdanie.
Tylko atrapy — bez sieci i bez pęku kluczy.
"""
from __future__ import annotations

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

from sf_kit import cli, poczta  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402

WID = "f86fe520-0000-4000-8000-0000000000aa"
TAJNE = "PESEL 00000000000 — treść maila klienta"
WIAD = {
    "id": WID, "ticket_id": "t-778", "kierunek": "in", "od": "Klient <k@firma.test>",
    "adresaci": ["biuro@agencja.test"], "dw": ["szef@firma.test"], "temat": "Faktury",
    "stan": "przypieta", "odebrana_at": "2026-12-30T09:15:00", "message_id": "<m@x>",
    "tresc_text": TAJNE, "tresc_html": f"<p>{TAJNE}</p>",
    "zalaczniki": [
        {"part": "2", "nazwa": "fv-1.pdf", "rozmiar": 51_200, "typ_naglowek": "application/pdf", "osadzony": False},
        {"part": "3", "nazwa": "fv-2.pdf", "rozmiar": 2_200_000, "osadzony": False},
        {"part": "1.2", "nazwa": "logo.png", "rozmiar": 900, "osadzony": True, "cid": "logo@x"},
    ],
}


class _Klient:
    def __init__(self, blad=None, odmowa=None):
        self.blad, self.odmowa, self.czytane, self.pobrania = blad, odmowa, [], []

    def wiadomosc_poczty(self, wid):
        self.czytane.append(wid)
        if self.blad:
            raise self.blad
        if wid != WID:
            raise BladAPI("Nie ma takiej wiadomości", kod=404, szczegoly=json.dumps({"detail": "Nie ma"}))
        return WIAD

    def pobierz_zalacznik_maila(self, wid, part, cel, *, limit_bajtow):
        self.pobrania.append(part)
        if self.odmowa:
            kod, detail = self.odmowa
            raise BladAPI(f"nieoczekiwana odpowiedź ({kod})", kod=kod, szczegoly=json.dumps({"detail": detail}))
        Path(cel).write_bytes(b"x")
        return 1


def _uruchom(klient, polecenie, *argv):
    args = cli.zbuduj_parser().parse_args(["poczta", polecenie, *argv])
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(adres="https://x")), \
            mock.patch.object(cli, "_klient", return_value=klient), redirect_stdout(out), redirect_stderr(err):
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


class TestWiadomosc(unittest.TestCase):
    def test_naglowki_i_pliki_bez_tresci(self):
        kod, out, err = _uruchom(_Klient(), "wiadomosc", WID)
        self.assertEqual(kod, 0, err)
        for t in ("Temat:  Faktury", "Od:     Klient <k@firma.test>", "Do:     biuro@agencja.test",
                  "DW:     szef@firma.test", "2026-12-30 09:15 · przychodząca · stan przypieta", "Sprawa: t-778",
                  f"id:     {WID}", "[2] fv-1.pdf · 50 KB", "[3] fv-2.pdf", "+1 osadzonych",
                  f"sf-kit poczta zalacznik {WID} <numer>"):
            self.assertIn(t, out)
        self.assertNotIn("logo.png", out)
        self.assertNotIn("PESEL", out + err)

    def test_osadzone_na_liscie(self):
        _, out, _ = _uruchom(_Klient(), "wiadomosc", WID, "--osadzone")
        self.assertIn("[1.2] logo.png", out)

    def test_json_bez_tresci(self):
        kod, out, _ = _uruchom(_Klient(), "wiadomosc", WID, "--json")
        dane = json.loads(out)
        self.assertEqual(kod, 0)
        self.assertEqual((dane["temat"], dane["dw"], dane["ticket_id"]), ("Faktury", ["szef@firma.test"], "t-778"))
        self.assertEqual([z["part"] for z in dane["zalaczniki"]], ["2", "3"])
        self.assertEqual(dane["osadzone_pominiete"], 1)
        self.assertNotIn("PESEL", out)
        self.assertNotIn("tresc_text", dane)

    def test_bez_dw_bez_linii(self):
        k = _Klient()
        with mock.patch.dict(WIAD, {"dw": [], "zalaczniki": []}):
            _, out, _ = _uruchom(k, "wiadomosc", WID)
        self.assertNotIn("DW:", out)
        self.assertIn("(brak plików)", out)

    def test_naglowki_z_obcego_maila_bez_sterujacych(self):
        """Łatka bramki: temat i nadawca pochodzą z obcego maila — bez ESC i bez dopisanych wierszy nagłówków."""
        zly = {"temat": "Faktura\nSprawa: t-podrobiona\x1b[2J\x1b]0;x\x07", "od": "K\r\nid:     inny <k@firma.test>",
               "adresaci": ["a@b.test\nDW: c@d.test"], "dw": ["e@f.test\x1b[31m"]}
        with mock.patch.dict(WIAD, zly):
            for polecenie in ("wiadomosc", "zalacznik"):
                _, out, _ = _uruchom(_Klient(), polecenie, WID)
                self.assertNotIn("\x1b", out)
                self.assertNotIn("\x07", out)
                self.assertEqual([w for w in out.splitlines() if w.startswith("Sprawa:")],
                                 ["Sprawa: t-778"] if polecenie == "wiadomosc" else [], out)
            self.assertNotIn("\x1b", poczta.wiersz(WIAD))
            self.assertEqual(sum(1 for w in poczta.wiersz(WIAD).splitlines() if w.startswith("Sprawa:")), 0)

    def test_zly_id_bez_zadania(self):
        k = _Klient()
        kod, _, err = _uruchom(k, "wiadomosc", "f86fe520")
        self.assertEqual((kod, k.czytane), (2, []))
        self.assertIn("nie jest id wiadomości", err)

    def test_404_i_inne_bledy(self):
        kod, _, err = _uruchom(_Klient(), "wiadomosc", WID.replace("aa", "bb"))
        self.assertEqual(kod, 1)
        self.assertIn("Nie ma takiej wiadomości albo Twój klucz jej nie widzi", err)
        kod, _, err = _uruchom(_Klient(blad=BladAPI("x", kod=502, szczegoly=json.dumps(
            {"detail": {"kod": "serwer_poczty", "komunikat": "spróbuj ponownie"}}))), "wiadomosc", WID)
        self.assertEqual(kod, 1)
        self.assertIn("serwer poczty nie oddał pliku", err)
        kod, _, err = _uruchom(_Klient(blad=BladAPI("Błąd sieci: timeout")), "wiadomosc", WID)
        self.assertIn("Błąd sieci: timeout", err)


class TestOdmowyPliku(unittest.TestCase):
    def test_kazdy_kod_ma_zdanie(self):
        for kod, fragment in ((404, "nie ma takiego pliku"), (409, "skrzynka tej wiadomości jest odpięta"),
                              (410, "pliku nie ma już na serwerze poczty"), (413, "przekracza limit Organizacji"),
                              (422, "odrzucił plik przy kontroli typu"), (502, "serwer poczty nie oddał pliku")):
            with self.subTest(kod=kod):
                t = poczta.opis_odmowy_pliku(kod, json.dumps({"detail": {"kod": "k", "komunikat": "z serwera"}}))
                self.assertIn(fragment, t)
                self.assertIn(f"({kod}). SF: z serwera", t)
                self.assertTrue(poczta.opis_odmowy_pliku(kod, None).endswith(f"({kod})"))

    def test_kod_spoza_slownika(self):
        self.assertEqual(poczta.opis_odmowy_pliku(500, json.dumps({"detail": "awaria"})), "awaria")
        self.assertEqual(poczta.opis_odmowy_pliku(None, None, rezerwa="Błąd sieci"), "Błąd sieci")
        self.assertEqual(poczta.opis_odmowy_pliku(418, None), "SF odmówił (418)")


class TestZalacznik(unittest.TestCase):
    def test_nieznany_id_to_samo_zdanie(self):
        kod, _, err = _uruchom(_Klient(), "zalacznik", WID.replace("aa", "bb"))
        self.assertEqual(kod, 1)
        self.assertIn("Nie ma takiej wiadomości albo Twój klucz jej nie widzi", err)

    def test_410_przy_pobraniu(self):
        kat = tempfile.mkdtemp()
        k = _Klient(odmowa=(410, {"kod": "nie_ma_na_serwerze", "komunikat": "UID zmieniony"}))
        kod, _, err = _uruchom(k, "zalacznik", WID, "2", "--do", f"{kat}/")
        self.assertEqual((kod, k.pobrania), (1, ["2"]))
        self.assertIn("pliku nie ma już na serwerze poczty", err)
        self.assertIn("(410). SF: UID zmieniony", err)


if __name__ == "__main__":
    unittest.main()

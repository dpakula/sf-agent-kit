"""Kit: rodzaje dokumentów Bazy wiedzy z SF — `kb rodzaje`, `--rodzaj` według listy SF (ADVERTPR-1777 #7).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. `rodzaje_do_zapisu`: z `GET /knowledge/rodzaje` bez systemowych; zła odpowiedź = ().
2. `sprawdz_rodzaj`: znany Kitowi = w porządku; spoza listy SF = odmowa; z listy SF, ale nieznany Kitowi (np. `strona`
   z bazy — sonda PROD 30.12) = uwaga, nie odmowa; pusta lista = rozstrzyga SF.
3. `kb dodaj|edytuj`: znany rodzaj = BEZ żądania o listę (nie dokładamy ruchu do każdego zapisu); nieznany = jedno
   żądanie, odmowa = kod 2 bez zapisu; lista nie odpowiada = zapas: lista Kita (odmowa nieznanego) + uwaga.
4. `kb rodzaje`: tekst z liczbami i oznaczeniem systemowego / nieznanego; `--json`; parser.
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

from sf_kit import baza_wiedzy as bw, cli  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402

#: Kształt z PROD 30.12 (`status=wszystkie`): ludzkie, systemowy, „nieznany z bazy”.
ODP = {"status": "wszystkie", "razem": 40, "rodzaje": [
    *({"kind": k, "liczba": 1, "systemowy": False} for k in bw.RODZAJE),
    {"kind": "instrukcja_modulu", "liczba": 1, "systemowy": True},
    {"kind": "strona", "liczba": 2, "systemowy": False}]}


class TestLogika(unittest.TestCase):
    def test_rodzaje_do_zapisu(self):
        self.assertEqual(bw.rodzaje_do_zapisu(ODP), (*bw.RODZAJE, "strona"))
        for zle in (None, [], {"rodzaje": None}, {"rodzaje": [{"liczba": 3}]}):
            self.assertEqual(bw.rodzaje_do_zapisu(zle), ())

    def test_sprawdz_rodzaj(self):
        dozw = bw.rodzaje_do_zapisu(ODP)
        self.assertEqual(bw.sprawdz_rodzaj("faq", dozw), (None, None))
        odmowa, uwaga = bw.sprawdz_rodzaj("instrukcja_modulu", dozw)
        self.assertIn("spoza listy SF", odmowa)
        self.assertIsNone(uwaga)
        odmowa, uwaga = bw.sprawdz_rodzaj("strona", dozw)
        self.assertIsNone(odmowa)
        self.assertIn("422", uwaga)
        self.assertEqual(bw.sprawdz_rodzaj("cokolwiek", ()), (None, None))

    def test_linie(self):
        tekst = "\n".join(bw.linie_rodzajow(ODP))
        self.assertIn("razem 40", tekst)
        self.assertIn("instrukcja_modulu        1  (systemowy", tekst)
        self.assertIn("strona                   2  (nieznany Kitowi", tekst)
        self.assertNotIn("faq                      1  (", tekst)
        self.assertIn("(brak)", "\n".join(bw.linie_rodzajow({"rodzaje": []})))


class _Klient:
    def __init__(self, odp=ODP, blad=None):
        self.odp, self.blad, self.pytania = odp, blad, []

    def rodzaje_kb(self, *, status="published"):
        self.pytania.append(status)
        if self.blad:
            raise self.blad
        return self.odp


class TestPolecenia(unittest.TestCase):
    def test_znany_rodzaj_bez_zadania(self):
        k = _Klient()
        self.assertIsNone(cli._kb_rodzaj_poza_lista(k, "tech_spec"))
        self.assertIsNone(cli._kb_rodzaj_poza_lista(k, None))
        self.assertEqual(k.pytania, [])

    def test_nieznany_pyta_sf(self):
        k = _Klient()
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertIn("spoza listy SF", cli._kb_rodzaj_poza_lista(k, "instrukcja_modulu"))
            self.assertIsNone(cli._kb_rodzaj_poza_lista(k, "strona"))
        self.assertEqual(k.pytania, ["wszystkie", "wszystkie"])
        self.assertIn("Uwaga: rodzaj „strona”", err.getvalue())

    def test_lista_nie_odpowiada_zapas(self):
        k = _Klient(blad=BladAPI("x", kod=503))
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertIn("spoza listy SF", cli._kb_rodzaj_poza_lista(k, "strona"))
        self.assertIn("listy rodzajów z SF nie odczytałem", err.getvalue())

    def test_dodaj_z_odmowa_bez_zapisu(self):
        kat = Path(tempfile.mkdtemp())
        (kat / "t.md").write_text("treść", encoding="utf-8")
        k = _Klient()
        k.utworz_dokument_kb = mock.Mock()
        args = SimpleNamespace(tytul="Tytuł", plik=str(kat / "t.md"), rodzaj="dokumentacja_strony", sprawa=None,
                               opublikuj=False, sucho=False, json=False)
        err = io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                mock.patch.object(cli, "_klient", return_value=k), \
                mock.patch.object(cli, "_kb_dokumenty_o_tytule") as dubel, redirect_stderr(err):
            kod = cli.polecenie_kb_dodaj(args)
        self.assertEqual(kod, 2)
        dubel.assert_not_called()
        self.assertIn("Nic nie zapisałem", err.getvalue())

    def test_kb_rodzaje_polecenie(self):
        for json_, sprawdz in ((False, lambda o: self.assertIn("razem 40", o)),
                               (True, lambda o: self.assertEqual(json.loads(o)["razem"], 40))):
            out = io.StringIO()
            k = _Klient()
            with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                    mock.patch.object(cli, "_klient", return_value=k), redirect_stdout(out):
                kod = cli.polecenie_kb_rodzaje(SimpleNamespace(status="wszystkie", json=json_))
            self.assertEqual((kod, k.pytania), (0, ["wszystkie"]))
            sprawdz(out.getvalue())

    def test_parser(self):
        a = cli.zbuduj_parser().parse_args(["kb", "rodzaje", "--status", "draft"])
        self.assertIs(a.funkcja, cli.polecenie_kb_rodzaje)
        a = cli.zbuduj_parser().parse_args(["kb", "dodaj", "T", "--plik", "x.md", "--rodzaj", "nowy_rodzaj_sf"])
        self.assertEqual(a.rodzaj, "nowy_rodzaj_sf", "rodzaj spoza listy Kita przechodzi przez parser — sprawdza SF")


if __name__ == "__main__":
    unittest.main()

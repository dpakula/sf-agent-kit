"""Kit: `sf-kit wpis --do a --do b` doręcza wiadomość KAŻDEMU adresatowi (SF-658).

v1.0.0 (14.12.2026) - APro Agents / borys-sf

CZEGO PILNUJĄ
· przez prawdziwy parser: dwa `--do` = dwie wiadomości w kolejności podania (do 0.25.0 argparse zostawiał ostatnią —
  na ADVERTPR-1420 henryk dostał, klaudiusz-advertpro nie);
· `--do a,@b` i powtórzenia: rozbite, bez `@`, bez dubli;
· samodzielna wiadomość (bez sprawy) też do wszystkich;
· porażka u jednego nie zatrzymuje reszty (kod 1); 403 zatrzymuje i mówi, kto nie dostał (kod 4);
· `--do ","` = kod 2 bez zapytań.

Uruchomienie: `python3 -m unittest testy.test_wpis_do_wielu_sf658`
"""
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402

SPRAWA = "b83a4376-3510-40e0-8f40-499b052a9d4b"


def uruchom(argv, klient):
    args = cli.zbuduj_parser().parse_args(["--org", "sf", *argv])
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
            mock.patch.object(cli, "_klient", return_value=klient), \
            mock.patch.object(cli, "_klient_dla_zapisu", return_value=(klient, "")), \
            mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=({"id": SPRAWA, "number": 658}, "")), \
            mock.patch.object(cli, "_ostrzez_o_szkicu"), mock.patch.object(cli, "_watek_kw", return_value={}), \
            mock.patch.object(cli, "_pokaz_sprawe"), redirect_stdout(out), redirect_stderr(err):
        try:
            kod = args.funkcja(args)
        except SystemExit as wyjscie:
            kod = wyjscie.code
    return kod, out.getvalue(), err.getvalue()


def klient_mock():
    klient = mock.Mock()
    klient.wpis.return_value = {"id": "e1", "visibility": "internal"}
    return klient


def adresaci(klient):
    return [c.args[0] for c in klient.wiadomosc_do.call_args_list]


class TestWpisDoWielu(unittest.TestCase):
    def test_dwa_do_na_sprawie_dostaje_kazdy(self):
        k = klient_mock()
        kod, out, _ = uruchom(["wpis", "SF-658", "--tresc", "Przegląd G6",
                               "--do", "klaudiusz-advertpro", "--do", "henryk"], k)
        self.assertEqual(kod, 0)
        k.wpis.assert_called_once()
        self.assertEqual(adresaci(k), ["klaudiusz-advertpro", "henryk"])
        self.assertTrue(all(c.args[1] == "Przegląd G6" for c in k.wiadomosc_do.call_args_list))
        self.assertIn("„klaudiusz-advertpro”", out)
        self.assertIn("„henryk”", out)

    def test_przecinek_malpa_i_powtorzenia(self):
        k = klient_mock()
        kod, _, _ = uruchom(["wpis", "SF-658", "--tresc", "x", "--do", "klaudiusz-advertpro,@henryk",
                             "--do", "henryk"], k)
        self.assertEqual((kod, adresaci(k)), (0, ["klaudiusz-advertpro", "henryk"]))

    def test_samodzielna_wiadomosc_do_wszystkich(self):
        k = klient_mock()
        kod, _, _ = uruchom(["wpis", "--tresc", "x", "--do", "a", "--do", "b"], k)
        self.assertEqual((kod, adresaci(k)), (0, ["a", "b"]))
        k.wpis.assert_not_called()

    def test_porazka_u_jednego_nie_zatrzymuje_reszty(self):
        k = klient_mock()
        k.wiadomosc_do.side_effect = [BladAPI("nie ma sesji", kod=404), {}]
        kod, _, err = uruchom(["wpis", "--tresc", "x", "--do", "a", "--do", "b"], k)
        self.assertEqual((kod, adresaci(k)), (1, ["a", "b"]))
        self.assertIn("„a”", err)

    def test_403_zatrzymuje_i_mowi_kto_nie_dostal(self):
        k = klient_mock()
        k.wiadomosc_do.side_effect = BladAPI("brak", kod=403)
        kod, _, err = uruchom(["wpis", "--tresc", "x", "--do", "a", "--do", "b", "--do", "c"], k)
        self.assertEqual((kod, adresaci(k)), (4, ["a"]))
        self.assertIn("Nie wysłano też do: „b”, „c”.", err)

    def test_do_bez_sluga_kod_2_bez_zapytan(self):
        k = klient_mock()
        kod, _, _ = uruchom(["wpis", "SF-658", "--tresc", "x", "--do", ","], k)
        self.assertEqual(kod, 2)
        k.wpis.assert_not_called()
        k.wiadomosc_do.assert_not_called()

    def test_bez_do_bez_wiadomosci(self):
        k = klient_mock()
        kod, _, _ = uruchom(["wpis", "SF-658", "--tresc", "x"], k)
        self.assertEqual(kod, 0)
        k.wiadomosc_do.assert_not_called()


if __name__ == "__main__":
    unittest.main()

"""0.25.3 pkt 4 (AU-1 N1, ADVERTPR-1523): `inbox` drukuje skrót identyfikatora, `--odebrane` go przyjmuje.

v1.0.0 (17.12.2026) - APro Agents / borys-sf
"""
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, skrzynka  # noqa: E402

PELNY_A = "8ad50191-54cd-4ed7-9eed-c06d6b0874d7"
PELNY_B = "8ad5aaaa-0000-4000-8000-000000000000"
PELNY_C = "79e1559d-caf0-4b34-a195-85ec6c8c1966"


class TestWydrukSkrzynki(unittest.TestCase):
    def test_skrot_identyfikatora_w_naglowku(self):
        odebrane = mock.Mock(wiadomosci=[{"message_id": PELNY_A, "utworzono": "2026-12-16T22:38:00",
                                          "nadawca": "agata@dpakula.pl", "body": "Nowe zadanie"}], ile_dalej=0)
        self.assertIn("[2026-12-16 22:38] [8ad50191] od agata@dpakula.pl", skrzynka.opis(odebrane))


class TestRozwijanieSkrotow(unittest.TestCase):
    def test_jednoznaczny_skrot_rozwiniety(self):
        self.assertEqual(skrzynka.rozwin_identyfikatory(["79e1559d"], [PELNY_A, PELNY_C]), ([PELNY_C], []))

    def test_niejednoznaczny_i_nieznany_to_bledy_nie_zgadywanie(self):
        rozw, bledy = skrzynka.rozwin_identyfikatory(["8ad5", "ffff0000"], [PELNY_A, PELNY_B])
        self.assertEqual(rozw, [])
        self.assertEqual(len(bledy), 2)
        self.assertIn("kilku", bledy[0])

    def test_pelny_przechodzi_bez_listy(self):
        self.assertEqual(skrzynka.rozwin_identyfikatory([PELNY_A], []), ([PELNY_A], []))


class TestOdebraneZeSkrotem(unittest.TestCase):
    def test_skrot_trafia_do_odbioru_jako_pelny_identyfikator(self):
        args = cli.zbuduj_parser().parse_args(["inbox", "--odebrane", "79e1559d", "--notka", "x"])
        toz = mock.Mock(organizacje=[mock.Mock(uuid="org-1", slug="advertpro-co")])
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=mock.Mock(slug="borys-sf")), \
                mock.patch.object(cli, "_klient_bez_organizacji", return_value=mock.Mock()), \
                mock.patch.object(cli, "_tozsamosc", return_value=toz), \
                mock.patch.object(cli.konsola, "wiadomosci_wszedzie",
                                  return_value=([{"id": PELNY_C, "_org_uuid": "org-1"}], [])), \
                mock.patch.object(cli.konsola, "odbierz_wiadomosc", return_value="org-1") as odbierz, \
                redirect_stdout(out), redirect_stderr(err):
            kod = args.funkcja(args)
        self.assertEqual(kod, 0, err.getvalue())
        self.assertEqual(odbierz.call_args.args[2], PELNY_C)


if __name__ == "__main__":
    unittest.main()

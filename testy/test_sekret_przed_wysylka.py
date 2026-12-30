"""Ostrzeżenie przed wysłaniem wpisu z sekretem (po 0.25.77; akcept koordynatora 30.12).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ (wartości zmyślone)
1. Treść do klienta (`external`/`public`, poczta) z czymś, co wygląda na sekret → NIC nie wychodzi (`SekretWTresci`),
   komunikat pokazuje fragment JUŻ zamaskowany (nie powtarza sekretu) i podpowiada `--mimo-sekretu`.
2. Z `--mimo-sekretu` → wychodzi, z ostrzeżeniem. Wpis wewnętrzny → wychodzi, z ostrzeżeniem.
3. Zwykła treść (także zdania o haśle bez wartości) → bez ostrzeżenia, wychodzi.
4. CLI: `wpis --widocznosc external` z sekretem = kod 2 i zero żądań zapisu; flaga `--mimo-sekretu` jest w parserze.
"""
import io
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, sekrety  # noqa: E402
from sf_kit.api import Klient  # noqa: E402

TID = "77b54e21-205f-47d8-9ceb-85b63ae22fc4"
SEKRET = "Dostęp do panelu: login jan / Zielony123, hasło do Wi-Fi to Kot2026x."


class TestSprawdz(unittest.TestCase):
    def setUp(self):
        sekrety.OPCJE["mimo_sekretu"] = False

    def tearDown(self):
        sekrety.OPCJE["mimo_sekretu"] = False

    def test_do_klienta_stop_bez_powtorzenia_sekretu(self):
        with self.assertRaises(sekrety.SekretWTresci) as ctx:
            sekrety.sprawdz_przed_wysylka(SEKRET, "external", "wpis")
        tekst = str(ctx.exception)
        self.assertIn("NIC NIE WYSŁAŁEM", tekst)
        self.assertIn("--mimo-sekretu", tekst)
        self.assertNotIn("Zielony123", tekst)
        self.assertNotIn("Kot2026x", tekst)
        self.assertIn("[sekret]", tekst)

    def test_mimo_sekretu_i_wewnetrzny_ostrzegaja(self):
        linie = []
        self.assertTrue(sekrety.sprawdz_przed_wysylka(SEKRET, "internal", "wpis", wypisz=linie.append))
        sekrety.OPCJE["mimo_sekretu"] = True
        self.assertTrue(sekrety.sprawdz_przed_wysylka(SEKRET, "public", "wpis", wypisz=linie.append))
        self.assertEqual(len(linie), 2)
        self.assertIn("to wpis wewnętrzny", linie[0])
        self.assertIn("użyto --mimo-sekretu", linie[1])
        self.assertNotIn("Zielony123", "".join(linie))

    def test_zwykla_tresc_bez_ostrzezenia(self):
        linie = []
        for tresc in ("Hasło jest w sejfie, zmienię je jutro.", "Wyślę ofertę do pt 16:00.", "Klucz do biura odbierz w recepcji.", ""):
            self.assertEqual(sekrety.sprawdz_przed_wysylka(tresc, "external", "wpis", wypisz=linie.append), [], tresc)
        self.assertEqual(linie, [])


class TestPoBramce(unittest.TestCase):
    """Bramka 30.12: zwykłe zdania i adresy nie zatrzymują wysyłki, wartość w następnej linii zatrzymuje."""

    def setUp(self):
        sekrety.OPCJE["mimo_sekretu"] = False

    def test_zwykle_zdania_i_adresy_wychodza(self):
        for tresc in ("Hasło jest dostępne w panelu.", "Hasło jest generowane automatycznie.", "Login i hasło: wyślę osobno SMS-em.",
                      "Hasło: min. 12 znaków, jedna cyfra.", "Słowa kluczowe: tort, urodziny", "PIN jest 4-cyfrowy.", "Hasło – proszę zmienić po zalogowaniu.",
                      "Hasłem przewodnim jest rodzina.", "password is optional", "token is used by the worker",
                      "Oferta: https://example.com/oferta-2026-12-kampania-noworoczna-v2",
                      "Plik: raport-sprzedazy-grudzien-2026-wersja-ostateczna.pdf"):
            self.assertEqual(sekrety.sprawdz_przed_wysylka(tresc, "external", "wpis"), [], tresc)

    def test_wartosc_w_nastepnej_linii_i_ciag_losowy_zatrzymuja(self):
        for tresc in ("Hasło:\nZielony123", "**Hasło:** Zielony123", "<b>Hasło:</b> Zielony123", "**Hasło**: Zielony123", "Hasło – Zielony123",
                      "| Hasło | Zielony123 |", "Login: jan\n**Hasło:**\n\nZielony123", "klucz-x7Kq2mP9vL4tR8wZ1nB6cY3dF5gH0jS",
                      "a3f8c1d9e2b74f60a3f8c1d9e2b74f60"):
            with self.assertRaises(sekrety.SekretWTresci, msg=tresc) as ctx:
                sekrety.sprawdz_przed_wysylka(tresc, "external", "wpis")
            self.assertNotIn("Zielony123", str(ctx.exception))


class TestDrogiDoKlienta(unittest.TestCase):
    """Bramka 30.12: kontrola działa także bez bramki obietnic (Kit poza flotą) i przy poprawce widocznego wpisu."""

    def setUp(self):
        sekrety.OPCJE["mimo_sekretu"] = False
        self.k = Klient(baza="https://sf.example", klucz="K")
        self.k.bramka = None

    def test_odsloniecie_wpisu(self):
        with mock.patch.object(self.k, "wpis_sprawy", return_value={"content": SEKRET}), \
                mock.patch.object(self.k, "_wywolaj", return_value={}) as w:
            with self.assertRaises(sekrety.SekretWTresci):
                self.k.zmien_widocznosc("t1", "external", ticket_id=TID, entry_id="w1")
        w.assert_not_called()

    def test_poprawka_wpisu_widocznego_dla_klienta(self):
        from types import SimpleNamespace
        k = mock.Mock()
        k.wpis_sprawy.return_value = {"visibility": "public", "content": "stara"}
        args = SimpleNamespace(tresc=SEKRET, plik=None, powod=None, json=False)
        with mock.patch.object(cli, "_klient", return_value=k), mock.patch.object(cli.konfiguracja, "wczytaj", return_value={}), \
                mock.patch.object(cli, "_sprawa_i_wpis", return_value=({"id": TID}, "w1-abcdef")), \
                mock.patch.object(cli, "_forma_przed_wysylka", return_value=SimpleNamespace(wolno=True)):
            with self.assertRaises(sekrety.SekretWTresci):
                cli.polecenie_wpis_edytuj(args)
        k.edytuj_wpis.assert_not_called()
        self.assertTrue(cli.zbuduj_parser().parse_args(["wpis-edytuj", "ABC-1", "w1", "--tresc", "x", "--mimo-sekretu"]).mimo_sekretu)


class TestKlient(unittest.TestCase):
    def setUp(self):
        sekrety.OPCJE["mimo_sekretu"] = False
        self.k = Klient(baza="https://sf.example", klucz="K")
        self.k.bramka = None

    def tearDown(self):
        sekrety.OPCJE["mimo_sekretu"] = False

    def test_wpis_do_klienta_nic_nie_wysyla(self):
        with mock.patch.object(self.k, "_wywolaj", return_value={"id": "w1"}) as w:
            with self.assertRaises(sekrety.SekretWTresci):
                self.k.wpis(TID, SEKRET, widocznosc="external")
        w.assert_not_called()

    def test_wpis_wewnetrzny_wychodzi_z_ostrzezeniem(self):
        err = io.StringIO()
        with mock.patch.object(self.k, "_wywolaj", return_value={"id": "w1"}) as w, redirect_stderr(err):
            self.k.wpis(TID, SEKRET, widocznosc="internal")
        w.assert_called_once()
        self.assertIn("UWAGA: wpis wygląda, jakby zawierał sekret", err.getvalue())


class TestCli(unittest.TestCase):
    def test_flaga_w_parserze(self):
        p = cli.zbuduj_parser()
        for argv in (["wpis", "ABC-1", "--tresc", "x", "--mimo-sekretu"], ["odpowiedz", "ABC-1", "--mimo-sekretu"],
                     ["wpis-widocznosc", "ABC-1", "w1", "external", "--mimo-sekretu"]):
            self.assertTrue(p.parse_args(argv).mimo_sekretu, argv)

    def test_uruchom_zamienia_wyjatek_na_kod_2(self):
        args = mock.Mock()
        args.funkcja.side_effect = sekrety.SekretWTresci("NIC NIE WYSŁAŁEM: test")
        err = io.StringIO()
        with mock.patch.object(cli.flow, "rozwin_link_numeru"), redirect_stderr(err):
            self.assertEqual(cli._uruchom(args), 2)
        self.assertIn("NIC NIE WYSŁAŁEM", err.getvalue())


if __name__ == "__main__":
    unittest.main()

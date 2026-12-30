"""Maskowanie sekretów w zapisach Kita (`sf_kit.sekrety.maskuj`) — luki z przeglądu 27.12 i fałszywe trafienia (0.25.78).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ (wartości zmyślone; żadnych prawdziwych sekretów)
1. „password is X”, „the PIN was X”, „api key is X”, „token is X” po angielsku — wartość ukryta.
2. „hasło do Wi-Fi to X”, „PIN do bramy jest X”, „Hasło do sieci gości brzmi X” — opis przed „to/jest/brzmi”, ukryte.
3. Fałszywe trafienia: zwykłe zdania o haśle (gdzie leży, jaki ma stan, że jest wymagane) zostają bez zmian — także
   „Hasło jest w sejfie”, które dotąd maskowało przyimek.
4. Wszystko, co ukrywała poprzednia wersja, dalej ukryte (`bramka.maskuj` = `sekrety.maskuj`).
5. Dziennik audytu maskuje opis akcji; trasa bez zmian.
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import audyt, bramka, sekrety  # noqa: E402


class TestLuki(unittest.TestCase):
    def test_angielskie(self):
        for tekst, wartosc in (("password is Xk9vq2", "Xk9vq2"), ("the password is zielonykot", "zielonykot"),
                               ("The PIN was 4821", "4821"), ("api key is Abc123Xyz", "Abc123Xyz"),
                               ("token is tok_przyklad_123", "tok_przyklad_123"), ("the passcode was Sezam", "Sezam")):
            self.assertNotIn(wartosc, sekrety.maskuj(tekst), tekst)

    def test_polskie_z_opisem(self):
        for tekst, wartosc in (("hasło do Wi-Fi to Zielony123", "Zielony123"), ("PIN do bramy jest 1234", "1234"),
                               ("Hasło do sieci gości brzmi Sezam", "Sezam"), ("hasło do panelu klienta to kot2026", "kot2026")):
            self.assertNotIn(wartosc, sekrety.maskuj(tekst), tekst)


class TestFalszyweTrafienia(unittest.TestCase):
    ZWYKLE = (
        "Hasło jest w sejfie", "Hasło do wifi jest u recepcji.", "the password is in the vault", "password is required",
        "The token was expired yesterday", "hasło jest nieaktualne", "hasło to ADVERTPR-1601",
        "Mówiłem, że hasło do panelu jest już zmienione.", "pin jest wymagane przy logowaniu",
        "Podaj hasło do logowania jutro", "hasło do panelu to jest proste", "Ta rzecz to jest ważne.",
        "password is not set", "Hasło jest takie samo jak wczoraj.", "token jest w pęku kluczy",
        "Wyślę ofertę jutro do 12:00, sprawa ADVERTPR-1601.", "hasło nie działa", "klucz do sukcesu",
    )

    def test_zwykle_zdania_bez_zmian(self):
        for tekst in self.ZWYKLE:
            self.assertEqual(sekrety.maskuj(tekst), tekst, tekst)


class TestRegresja(unittest.TestCase):
    def test_wszystko_co_ukrywala_poprzednia_wersja(self):
        for tekst, wartosc in (("hasło to zielonykot", "zielonykot"), ("hasło jest tajemnica", "tajemnica"),
                               ("Hasłem zielonykot otworzysz", "zielonykot"), ("hasło brzmi Sezam", "Sezam"),
                               ("PIN to 4829", "4829"), ("Hasło Tajne123", "Tajne123"), ("hasło: zielonykot", "zielonykot"),
                               ("PIN 4821", "4821"), ("login jan / Tajne7", "Tajne7"), ("token sesji = Tajne11", "Tajne11"),
                               ("klucz sfk_abcdEFGH1234", "sfk_abcd"), ("Bearer abc.def.ghi", "abc.def.ghi"),
                               ("DB_PASSWORD=Tajne5", "Tajne5"), ("hasło do panelu klienta: Tajne10", "Tajne10")):
            self.assertNotIn(wartosc, sekrety.maskuj(tekst), tekst)

    def test_haslo_zaczynajace_sie_od_zwyklego_slowa(self):
        """Bramka 30.12: „Nowe!23x” zaczyna się od słowa z NIE_WARTOSC, ale jest hasłem (0.25.77 je ukrywała)."""
        for tekst, wartosc in (("hasło to Nowe!23x", "23x"), ("hasło to stare.Zima24", "Zima24"), ("Hasło jest ok.Kot77", "Kot77"),
                               ("hasłem Dobre!2026 zalogujesz się", "2026"), ("hasło to Bez?Sensu8", "Sensu8"),
                               ("password is the.Cat99", "Cat99")):
            self.assertNotIn(wartosc, sekrety.maskuj(tekst), tekst)

    def test_bramka_uzywa_tych_samych_regul(self):
        self.assertIs(bramka.maskuj, sekrety.maskuj)


class TestDziennikAudytu(unittest.TestCase):
    def test_opis_akcji_zamaskowany_trasa_bez_zmian(self):
        with tempfile.TemporaryDirectory() as d:
            plik = Path(d) / "sf_audit.log"
            dz = audyt.Dziennik(plik, aktor="ag")
            dz.zapisz("POST", "tickets/77b54e21-205f-47d8-9ceb-85b63ae22fc4/entries", cialo={}, organizacja="org", kod=201,
                      akcja="wpis: hasło do Wi-Fi to Zielony123")
            dz.zapisz("POST", "tickets/77b54e21-205f-47d8-9ceb-85b63ae22fc4/entries", cialo={}, organizacja="org", kod=201)
            linie = plik.read_text(encoding="utf-8").splitlines()
        self.assertNotIn("Zielony123", linie[0])
        self.assertIn("action=wpis: hasło do Wi-Fi to [sekret]", linie[0])
        self.assertIn("action=POST tickets/77b54e21-205f-47d8-9ceb-85b63ae22fc4/entries", linie[1])


if __name__ == "__main__":
    unittest.main()

"""Maskowanie: pozostałe luki z przeglądu dd006581 i fałszywe trafienia (sekrety 1.3.0).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost · akcept koordynatora 30.12 (zadanie 1)

CZEGO PILNUJĘ (wartości zmyślone)
1. „hasło będzie/było X”, opis do 7 słów bez przecinka, „klucz/token to X” (wartość wygląda na sekret),
   „passphrase is X”, wartość po adresie e-mail po „/” albo „:” (wygląda na sekret, nie telefon) — ukryte; stopka zostaje.
2. Fałszywe trafienia: „klucz to podstawa sukcesu”, „jan@firma.pl: dziękuję”, adres w zwykłym zdaniu, „hasło będzie
   zmienione jutro”, „passphrase is correct” (stan, nie wartość) — bez zmian.
3. Świadomie jawne: wartość po zdaniu podrzędnym z przecinkiem („hasło do konta, które…, to X”) — żeby nie łapać
   przypadkowych zdań.
4. Sprawdzenie przed wysyłką korzysta z tych samych reguł (treść do klienta z „klucz to Ab12cd” — STOP).
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import sekrety  # noqa: E402


class TestLuki(unittest.TestCase):
    UKRYTE = (("hasło będzie Zima2026", "Zima2026"), ("hasło bedzie zielonykot", "zielonykot"), ("hasło było Kot12", "Kot12"),
              ("hasło do starego konta pocztowego naszego klienta to Kot77x", "Kot77x"), ("klucz to Ab12cd", "Ab12cd"),
              ("token to tok_9x8", "tok_9x8"), ("klucz do API będzie sk9_abc", "sk9_abc"), ("the passphrase is Kot99", "Kot99"),
              ("jan@firma.pl / Tajne1", "Tajne1"), ("jan@firma.pl:Tajne1", "Tajne1"), ("dane: jan@firma.pl: Tajne1x", "Tajne1x"))

    def test_ukryte(self):
        for tekst, wartosc in self.UKRYTE:
            wynik = sekrety.maskuj(tekst)
            self.assertNotIn(wartosc, wynik, tekst)
            self.assertIn("[sekret]", wynik, tekst)


class TestFalszyweTrafienia(unittest.TestCase):
    ZWYKLE = ("klucz to podstawa sukcesu", "token to coś, co dostajesz z panelu", "jan@firma.pl: dziękuję",
              "Napisz na jan@firma.pl jutro", "token był wymagany przy logowaniu", "klucz jest w szufladzie",
              "Kontakt: jan@firma.pl, tel. 500600700", "hasło będzie zmienione jutro", "jan@firma.pl Jan Kowalski",
              "hasło było takie samo", "passphrase is correct", "Hasło będzie w sejfie od poniedziałku.",
              "jan@firma.pl +48 600 100 200", "biuro@firma.pl – odpowiemy", "kontakt: biuro@firma.pl: +48 600 100 200",
              "Pisz na jan@firma.pl Tajne1x to nie hasło",
              # bramka 30.12: zwykła korespondencja z klientem
              "jan@firma.pl / anna@firma.pl", "Od jan@firma.pl: RE: oferta 12/2026", "jan@firma.pl: „Proszę o ofertę”",
              "Token to e-mail", "Token jest 24-godzinny", "Token to 0,5 zł za sztukę", "Hasło było zmieniane wczoraj",
              "Hasło do konta w nowym panelu będzie gotowe jutro")

    def test_bez_zmian(self):
        for tekst in self.ZWYKLE:
            self.assertEqual(sekrety.maskuj(tekst), tekst, tekst)

    def test_swiadomie_jawne_po_przecinku(self):
        tekst = "hasło do konta, które założyliśmy wczoraj, to Zima2026"
        self.assertEqual(sekrety.maskuj(tekst), tekst)


class TestPrzedWysylka(unittest.TestCase):
    def test_klucz_to_do_klienta_stop(self):
        sekrety.OPCJE["mimo_sekretu"] = False
        with self.assertRaises(sekrety.SekretWTresci) as ctx:
            sekrety.sprawdz_przed_wysylka("Wasz klucz to Ab12cd, proszę go nie udostępniać.", "external")
        self.assertNotIn("Ab12cd", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()

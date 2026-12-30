"""Maskowanie: słowo Klucz/Hasło + zwykłe zdanie nie zatrzymuje wiadomości do klienta (sekrety 1.4.0, ADVERTPR-1601).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost · zadanie koordynatora 30.12 (po łatce 5ccb3e25)

CZEGO PILNUJĘ (wartości zmyślone)
1. Zwykłe zdania do klienta (czas, rzeczownik, czasownik po słowie Klucz/Hasło/Token/PIN) — bez zmian, wysyłka bez STOP:
   „Klucz będzie o 8:00”, „Klucz API to osobna umowa” (zgłoszone obejście `--mimo-sekretu`) i pokrewne.
2. Prawdziwa wartość dalej STOP: cyfra, `_`, znak, „zielonyKot”, kod z myślnikami, ostatnie słowo zdania, „Hasłem X”,
   hasło w nowej linii pod „Hasło:” — także cała lista z bramek 67bcd159 i 12022cdd (bez regresji).
3. Komunikat STOP nie powtarza wartości.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sf_kit import sekrety  # noqa: E402
import test_sekrety_luki2 as luki2  # noqa: E402  (moduł, nie klasy — discover nie uruchomi ich drugi raz)

ZWYKLE = (
    "Klucz będzie o 8:00", "Klucz API to osobna umowa", "Hasło będzie o 8:00", "Klucz będzie gotowy o 8:00.",
    "Hasło SMS przyjdzie po 10:00", "Token JWT wygasa po 24h", "Hasło Wi-Fi zmienimy jutro", "Klucz SSH dodamy w poniedziałek",
    "Hasło to osobna sprawa", "Hasło jest ustalane z administratorem", "Hasło będzie jutro", "Hasło będzie dziś wieczorem",
    "Klucz: odbiór w recepcji o 8:30", "Hasło: proszę zmienić po zalogowaniu", "Hasło SMS-em, login e-mailem.",
    "Klucz do biura będzie o 7:45 w recepcji", "Klucz API dostaną Państwo w umowie", "password is reset daily",
    "Token OAuth odnowimy w piątek", "Hasło Wi-Fi jest na recepcji", "PIN do bramy podamy o 8:00", "Hasło 2FA włączymy jutro",
    "Klucz B2B to osobny produkt", "Hasło będzie gotowe około 8:00", "Klucz licencyjny to osobna pozycja na fakturze",
    "Hasło będzie 8:30.", "Hasło będzie 2.01.2027", "Klucz 24h przed startem dostaną Państwo mailem.",
    "Dzień dobry,\nklucz będzie o 8:00 w recepcji, a klucz API to osobna umowa.\nPozdrawiam",
)
# bramka 67bcd159 (wysyłka): zwykłe zdania i adresy wychodzą
ZWYKLE_67 = ("Hasło jest dostępne w panelu.", "Hasło jest generowane automatycznie.", "Login i hasło: wyślę osobno SMS-em.",
             "Hasło: min. 12 znaków, jedna cyfra.", "Słowa kluczowe: tort, urodziny", "PIN jest 4-cyfrowy.",
             "Hasło – proszę zmienić po zalogowaniu.", "Hasłem przewodnim jest rodzina.", "password is optional",
             "token is used by the worker", "Oferta: https://example.com/oferta-2026-12-kampania-noworoczna-v2",
             "Plik: raport-sprzedazy-grudzien-2026-wersja-ostateczna.pdf")
SEKRETY = (
    ("PIN 4821", "4821"), ("Hasło Zima2026", "Zima2026"), ("Hasło: zielonykot", "zielonykot"), ("Klucz: Ab12cd34", "Ab12cd34"),
    ("hasło to tajemnica", "tajemnica"), ("Hasło zielonyKot", "zielonyKot"), ("Token: tok_9x8", "tok_9x8"),
    ("Klucz ABCD-EFGH-1234", "ABCD-EFGH-1234"), ("password is hunter2", "hunter2"), ("Hasło będzie Zima2026 od jutra", "Zima2026"),
    ("Klucz: sk9_abc do API", "sk9_abc"), ("Hasło jest kot12 od dziś", "kot12"), ("Hasłem zielonykot otworzysz", "zielonykot"),
    ("Klucz będzie o 8:00, a hasło to Kot2026x.", "Kot2026x"), ("Klucz API: Ab12Cd34Ef", "Ab12Cd34Ef"),
    ("Hasło: zielony kot", "zielony"), ("Klucz ABCD-EFGH-IJKL", "ABCD-EFGH-IJKL"),
    # bramka 67bcd159: wartość w następnej linii, pogrubienie, tabela, ciąg losowy
    ("Hasło:\nZielony123", "Zielony123"), ("**Hasło:** Zielony123", "Zielony123"), ("<b>Hasło:</b> Zielony123", "Zielony123"),
    ("Hasło – Zielony123", "Zielony123"), ("| Hasło | Zielony123 |", "Zielony123"), ("Login: jan\n**Hasło:**\n\nZielony123", "Zielony123"),
    ("a3f8c1d9e2b74f60a3f8c1d9e2b74f60", "a3f8c1d9e2b74f60a3f8c1d9e2b74f60"),
    # bramka 30.12: hasło zaczynające się jak godzina/skrót, wielkie litery, trzy słowa z myślnikami, hasło w środku zdania
    ("hasło to K7!mnbvcx", "mnbvcx"), ("hasło to ABC!zima26", "zima26"), ("hasło to 8:00!Kotek7", "Kotek7"), ("hasło to 24h!Zima", "Zima"),
    ("PIN to 482", "482"), ("Hasło ZIELONYKOT", "ZIELONYKOT"), ("Klucz QWERTYUIOP", "QWERTYUIOP"), ("Hasło kot-pies-dom", "kot-pies-dom"),
    ("hasło to zielonykot i proszę je zmienić", "zielonykot"), ("hasło to zielonykot a login to jan", "zielonykot"),
    ("password is greencat and login is jan", "greencat"), ("Klucz: zielonykot do panelu", "zielonykot"),
    ("hasło to Zielonykot wielką literą", "Zielonykot"),
)


class TestZwykleZdania(unittest.TestCase):
    def setUp(self):
        sekrety.OPCJE["mimo_sekretu"] = False

    def test_bez_zmian_i_bez_stopu(self):
        for tresc in ZWYKLE + ZWYKLE_67 + luki2.TestFalszyweTrafienia.ZWYKLE:
            self.assertEqual(sekrety.maskuj(tresc), tresc, tresc)
            self.assertEqual(sekrety.sprawdz_przed_wysylka(tresc, "external", "wiadomość"), [], tresc)


class TestPrawdziweWartosci(unittest.TestCase):
    def setUp(self):
        sekrety.OPCJE["mimo_sekretu"] = False

    def test_stop_bez_powtorzenia(self):
        for tresc, wartosc in SEKRETY + luki2.TestLuki.UKRYTE:
            with self.assertRaises(sekrety.SekretWTresci, msg=tresc) as ctx:
                sekrety.sprawdz_przed_wysylka(tresc, "external", "wiadomość")
            self.assertNotIn(wartosc, str(ctx.exception), tresc)


if __name__ == "__main__":
    unittest.main()

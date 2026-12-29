"""0.25.62 (watcher bfd139ba): ślad bramki obietnic bez sekretów — `zapisz_slad` maskuje każde pole tekstowe."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import bramka  # noqa: E402

ADRES = "https://u" + ":p4ss" + "@host"        # zmyślone; składane, żeby strażnik commitów nie brał za prawdziwe


class TestMaskowanie(unittest.TestCase):
    def test_wzorce(self):
        tekst = (f"Wyślę jutro do 12:00 hasło: Tajne123 i klucz sfk_abcdEFGH1234, sk-ant-xyz1234567890, sk_live_abcd1234, "
                 f"eyJhbGciOi.eyJzdWIiOi.SflKxwRJ, Bearer abc.def, {ADRES}, token=zzz, "
                 f"a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7")
        m = bramka.maskuj(tekst)
        for sekret in ("Tajne123", "sfk_abcd", "sk-ant", "sk_live_abcd", "eyJhbGci", "abc.def", "p4ss", "zzz", "a1B2c3"):
            self.assertNotIn(sekret, m, sekret)
        self.assertIn("Wyślę jutro do 12:00", m)
        self.assertIn("ADVERTPR-1601", bramka.maskuj("sprawa ADVERTPR-1601"))
        self.assertEqual(bramka.maskuj(None), None)

    def test_zapisz_slad_maskuje_wszystkie_pola_tekstowe(self):
        with tempfile.TemporaryDirectory() as d:
            plik = Path(d) / "slad.jsonl"
            bramka.zapisz_slad({"etap": "wykryto", "zdanie": "Wyślę jutro hasło: Tajne123",
                                "uwaga": "klucz sfk_abcdEFGH1234", "pewnosc": 0.6}, plik=plik)
            surowy = plik.read_text(encoding="utf-8")
            self.assertNotIn("Tajne123", surowy)
            self.assertNotIn("sfk_abcd", surowy)
            self.assertEqual(json.loads(surowy)["pewnosc"], 0.6)

    def test_identyfikatory_bez_zmian_nowe_formy_zamaskowane(self):
        """Watcher 14959bb9: UUID-y (sprawa, zrodlo_id, zadanie, obietnica_id) nie mogą stać się [sekret]."""
        uid = "77b54e21-205f-47d8-9ceb-85b63ae22fc4"
        with tempfile.TemporaryDirectory() as d:
            plik = Path(d) / "s.jsonl"
            bramka.zapisz_slad({"etap": "wykryto", "sprawa": uid, "zrodlo_id": "0b6f3e2a-1111-4222-8333-944445555666",
                    "zadanie": "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8", "obietnica_id": uid,
                    "zdanie": "hasło to Tajne1, DB_PASSWORD=Tajne5, PIN 4821, AKIAIOSFODNN7EXAMPLE, hasło dostępu: Tajne4",
                    "uwaga": "hasłem Tajne2", "powod": "hasła: Tajne3"}, plik=plik)
            w = json.loads(plik.read_text(encoding="utf-8"))
        self.assertEqual((w["sprawa"], w["obietnica_id"]), (uid, uid))
        self.assertEqual(w["zrodlo_id"], "0b6f3e2a-1111-4222-8333-944445555666")
        self.assertEqual(w["zadanie"], "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6e7f8")
        surowy = json.dumps(w, ensure_ascii=False)
        for sekret in ("Tajne1", "Tajne2", "Tajne3", "Tajne4", "Tajne5", "4821", "AKIAIOSFODNN7EXAMPLE"):
            self.assertNotIn(sekret, surowy, sekret)

    def test_nowe_luki_i_numery_spraw(self):
        """0.25.64: „login jan / X”, hasło po kilku słowach opisu; numer sprawy i UUID jako wartość zostają."""
        for tekst, sekret in (("login jan / Tajne7", "Tajne7"), ("użytkownik: jan / Tajne8 do panelu", "Tajne8"),
                              ("user jan/Tajne9", "Tajne9"), ("hasło do panelu klienta: Tajne10", "Tajne10")):
            self.assertNotIn(sekret, bramka.maskuj(tekst), tekst)
        for tekst in ("hasło do panelu w sprawie: ADVERTPR-1601", "hasło nie działa, zobacz sprawę: ADVERTPR-1601",
                      "klucz dla sprawy: 77b54e21-205f-47d8-9ceb-85b63ae22fc4", "login do panelu w sprawie ADVERTPR-1601/2"):
            self.assertEqual(bramka.maskuj(tekst), tekst, tekst)

    def test_bez_dwukropka_pin_i_haslo(self):
        """0.25.66 (watcher c6113b36): „PIN to 4829”, „Hasło Tajne123” — wartość ukryta; zwykłe zdania nietknięte."""
        for tekst, sekret in (("PIN to 4829", "4829"), ("Hasło Tajne123", "Tajne123"), ("PIN 4821", "4821"),
                              ("password S3cret!", "S3cret"), ("klucz Ab9xQ", "Ab9xQ"), ("hasłem Tajne2 się", "Tajne2")):
            self.assertNotIn(sekret, bramka.maskuj(tekst), tekst)
        for tekst in ("hasło nie działa", "klucz do sukcesu", "Hasło do wifi jest u recepcji.", "PIN zmieniony wczoraj.",
                      "hasło do panelu w sprawie ADVERTPR-1601", "klucz 77b54e21-205f-47d8-9ceb-85b63ae22fc4",
                      "Wyślę ofertę jutro do 12:00, sprawa ADVERTPR-1601."):
            self.assertEqual(bramka.maskuj(tekst), tekst, tekst)

    def test_regresja_tabela_watchera_95685904(self):
        """0.25.66 b: „hasło to/jest/brzmi X”, „hasłem X” — ZAWSZE ukryte (jak 0.25.65), także wartość z małych liter;
        warunek „wygląda na sekret” tylko dla „Hasło X”, „PIN 4821”, „klucz X”, „token X”."""
        ukryte = (("hasło to zielonykot", "zielonykot"), ("hasło jest tajemnica", "tajemnica"),
                  ("Hasłem zielonykot otworzysz", "zielonykot"), ("hasło brzmi Sezam", "Sezam"), ("PIN to 4829", "4829"),
                  ("Hasło Tajne123", "Tajne123"), ("hasło Damian1", "Damian1"), ("hasło: zielonykot", "zielonykot"),
                  ("PIN 4821", "4821"), ("login jan / Tajne7", "Tajne7"), ("hasło do panelu klienta: Tajne10", "Tajne10"),
                  ("token sesji = Tajne11", "Tajne11"))
        for tekst, sekret in ukryte:
            self.assertNotIn(sekret, bramka.maskuj(tekst), tekst)
        for tekst in ("hasło nie działa", "klucz do sukcesu", "hasło do panelu w sprawie ADVERTPR-1601",
                      "klucz 77b54e21-205f-47d8-9ceb-85b63ae22fc4", "hasło to ADVERTPR-1601", "PIN zmieniony wczoraj."):
            self.assertEqual(bramka.maskuj(tekst), tekst, tekst)


if __name__ == "__main__":
    unittest.main()

"""SF-760 (uwaga dariusza): `sf-kit strony <serwis>` przyjmuje slug albo domenę; przy chybieniu podpowiedź.

v1.0.0 (26.12.2026) - APro Agents / ireneusz-localhost · Przykład: slug `przykladsalonik`, domena pusta.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import strony_modul as m  # noqa: E402

S = [{"id": "1", "slug": "przykladsalonik", "domena": None, "publikacja_base": None, "nazwa": "Przykład Salonik"},
     {"id": "2", "slug": "inna", "domena": "inna.pl", "publikacja_base": "https://podglad.dpakula.pl/inna/"}]


class TestDomena(unittest.TestCase):
    def test_domena_z_sluga_przy_pustym_polu_domena(self):
        for w in ("przykladsalonik.pl", "https://www.przykladsalonik.pl/", "przykladsalonik"):
            with self.subTest(w=w):
                self.assertEqual(m.znajdz_serwis(S, w)["slug"], "przykladsalonik")

    def test_domena_i_adres_publikacji(self):
        self.assertEqual(m.znajdz_serwis(S, "inna.pl")["id"], "2")
        self.assertEqual(m.znajdz_serwis(S, "https://podglad.dpakula.pl/")["id"], "2")

    def test_chybienie_z_podpowiedzia(self):
        with self.assertRaises(m.ZleWejscie) as ctx:
            m.znajdz_serwis(S, "przykladsaloni.pl")
        self.assertIn("Czy chodzi o „przykladsalonik”", str(ctx.exception))

    def test_chybienie_bez_podobnego(self):
        with self.assertRaises(m.ZleWejscie) as ctx:
            m.znajdz_serwis(S, "zupelnieinny.com")
        self.assertNotIn("Czy chodzi", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()

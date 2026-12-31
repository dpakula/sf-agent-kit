"""Zgoda na wydanie porównywana PO ADRESIE konta, także gdy SF podaje etykietę klucza z przecinkiem (po 0.25.79).

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost

Przy wydaniu 0.25.79 SF zwrócił `decyzja.odpowiedzial` = „api:agata klucz osobisty (okno koordynatora, rozmowy)”,
a `wydania_konta_go` (lista po przecinku) rozbijał tę etykietę — zgoda przeszła tylko z listą JSON w jednym profilu.

CZEGO PILNUJĘ
1. Etykieta klucza z przecinkiem + decyzja do samej siebie + etykieta od tej samej nazwy → adres z `created_by`
   liczy się jak odpowiadający; lista = adresy po przecinku.
2. Adresu twórcy NIE bierzemy, gdy blok był do kogoś innego albo etykieta należy do innego klucza (inna nazwa).
3. `odpowiedzial` z adresem → ten adres (jak dotąd), nawet gdy `created_by` wskazuje kogoś innego.
4. Autor wydania nie zatwierdza się sam także przez etykietę; lista uprawnień też po adresie.
5. Lista z etykietą jako JSON (obejście z 31.12) dalej działa.
"""
import unittest

from sf_kit import wydania
from testy.test_wydania_0551 import DZIENNIK, SHA, decyzja

ADRES = "koordynator@firma.pl"
ETYKIETA = "api:koordynator klucz osobisty (okno koordynatora, rozmowy)"


def z_etykieta(kto=ETYKIETA, tworca=ADRES, adresat="koordynator", **kw):
    z = decyzja(kto=kto, **kw)
    z["created_by"] = tworca
    z["assigned_agent_slug"] = adresat
    return z


class TestZgodaPoAdresie(unittest.TestCase):
    R = wydania.czytaj(DZIENNIK)

    def go(self, zadania, **kw):
        return wydania.sprawdz_go(SHA, zadania, self.R, **kw)

    # 1.
    def test_etykieta_z_przecinkiem_i_lista_adresow(self):
        kod, opis, _ = self.go([z_etykieta()], konta_go=f"{ADRES}, szef@firma.pl")
        self.assertEqual(kod, 0, opis)
        self.assertIn(ADRES, opis)
        self.assertIn("klucz osobisty", opis, "w opisie widać też, którym kluczem")

    def test_przed_poprawka_rozbita_etykieta_nie_przechodzi_jako_tekst(self):
        tekst = "koordynator klucz osobisty (okno koordynatora, rozmowy)"
        kod, _, _ = self.go([z_etykieta(tworca="ktos@firma.pl", adresat="ktos")], konta_go=tekst)
        self.assertEqual(kod, 2, "etykieta w liście po przecinku dalej się rozpada — lista ma mieć adresy")

    def test_tozsamosci(self):
        kim, kto = wydania.tozsamosci_odpowiadajacego(z_etykieta())
        self.assertIn(ADRES, kim)
        self.assertTrue(kto.startswith(ADRES))

    # 2.
    def test_blok_do_kogos_innego_nie_daje_adresu_tworcy(self):
        z = z_etykieta(kto="api:agent-x klucz osobisty (1, 2)", adresat="agent-x")
        self.assertEqual(self.go([z], konta_go=ADRES)[0], 2)

    def test_cudzy_klucz_zamyka_blok_tworcy(self):
        z = z_etykieta(kto="api:agent-x klucz osobisty (okno, rozmowy)")          # adresat = twórca, inny klucz
        kod, opis, _ = self.go([z], konta_go=ADRES)
        self.assertEqual(kod, 2, opis)
        self.assertNotIn(ADRES, wydania.tozsamosci_odpowiadajacego(z)[0])

    def test_nazwa_tylko_poczatkiem_slowa_nie_wystarcza(self):
        z = z_etykieta(kto="api:koordynatorka klucz (a, b)")
        self.assertEqual(self.go([z], konta_go=ADRES)[0], 2, "„koordynatorka” ≠ „koordynator”")

    def test_brak_tworcy_albo_adresata(self):
        for tworca, adresat in (("", "koordynator"), (ADRES, ""), ("koordynator", "koordynator")):
            with self.subTest(tworca=tworca, adresat=adresat):
                self.assertEqual(self.go([z_etykieta(tworca=tworca, adresat=adresat)], konta_go=ADRES)[0], 2)

    # 3.
    def test_adres_w_odpowiedzial_wygrywa(self):
        z = z_etykieta(kto="api:szef@firma.pl", tworca=ADRES)
        self.assertEqual(self.go([z], konta_go=ADRES)[0], 2, "odpowiedział szef, nie twórca")
        self.assertEqual(self.go([z], konta_go="szef@firma.pl")[0], 0)

    def test_adres_wewnatrz_opisu_osoby(self):
        z = z_etykieta(kto="user:Szef Firmy <szef@firma.pl>", tworca=ADRES)
        self.assertEqual(self.go([z], konta_go="szef@firma.pl")[0], 0, "adres wyjęty z opisu osoby")
        self.assertEqual(self.go([z], konta_go=ADRES)[0], 2)

    def test_adres_koordynatora_w_etykiecie_cudzego_klucza_to_nie_zgoda(self):
        for kto in ("api:agent-x klucz (kopia dla koordynator@firma.pl)", "api:koordynator@firma.pl zastępstwo agent-x"):
            with self.subTest(kto=kto):
                z = z_etykieta(kto=kto, tworca="agent-x@firma.pl", adresat="agent-x")
                self.assertEqual(self.go([z], konta_go=ADRES)[0], 2)
                self.assertNotIn(ADRES, wydania.tozsamosci_odpowiadajacego(z)[0])

    # 4.
    def test_autor_przez_etykiete(self):
        kod, opis, _ = self.go([z_etykieta()], konta_go=ADRES, autor=ADRES)
        self.assertEqual(kod, 2)
        self.assertIn("autor", opis)

    def test_lista_uprawnien_po_adresie(self):
        r = wydania.czytaj(DZIENNIK.replace("- uprawnienia agentów w SF: nie", "- uprawnienia agentów w SF: tak", 1))
        self.assertEqual(wydania.sprawdz_go(SHA, [z_etykieta()], r, konta_go=ADRES, konta_uprawnien="szef@firma.pl")[0], 3)
        self.assertEqual(wydania.sprawdz_go(SHA, [z_etykieta()], r, konta_go=ADRES, konta_uprawnien=ADRES)[0], 0)

    # 5.
    def test_lista_json_z_etykieta(self):
        lista = ["koordynator klucz osobisty (okno koordynatora, rozmowy)"]
        self.assertEqual(self.go([z_etykieta(tworca="", adresat="")], konta_go=lista)[0], 0)


if __name__ == "__main__":
    unittest.main()

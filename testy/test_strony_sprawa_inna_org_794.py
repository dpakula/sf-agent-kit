"""SF-794 — `sf-kit strony <serwis> … --sprawa` znajduje sprawę także w INNEJ Organizacji agenta niż serwis.

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost · Przykład: serwis w `salon-org`, sprawa w `agencja-org`

CZEGO PILNUJĘ
═════════════
1. Numer w Organizacji serwisu → wpis kluczem tej Organizacji (bez dopisku o Organizacji).
2. Numeru nie ma w Organizacji serwisu, jest w JEDNEJ innej → wpis kluczem tamtej, wydruk „(Organizacja …)” i podpowiedź.
3. Pasuje w kilku innych → kod 1, ZERO zapisów (zmiana serwisu nie rusza bez sprawy), lista Organizacji.
4. Link z uuid i `?org=` → Organizacja z linku (członkostwo przez `wybierz_dla_zapisu`), karta stamtąd, wpis tam.
5. Link po numerze z `?org=` przechodzi przez `_uruchom` NIETKNIĘTY w `strony` (inaczej `--org` serwisu zostałby
   przestawiony na Organizację sprawy); w innych poleceniach rozwinięcie działa jak dotąd.
6. Link do Organizacji bez członkostwa / brak sprawy wszędzie → kod 1, zero zapisów.
"""
import contextlib
import io
import os
import tempfile
import unittest
from types import SimpleNamespace

from sf_kit import cli, tozsamosc
from sf_kit.api import BladAPI

SID = "56860bd2-8bab-480a-92ea-484abfd6b16a"
UUID_SPRAWY = "aed22648-a282-42dd-9631-93d3f4622e71"
ORG_SERWISU = SimpleNamespace(uuid="org-salon", slug="salon-org")
ORG_SPRAWY = SimpleNamespace(uuid="org-agencja", slug="agencja-org")
KARTA = {"id": SID, "slug": "salon-przyklad", "nazwa": "Salon", "domena": None, "publikacja_base": "https://a.example/",
         "moje_uprawnienia": {"czytanie": True, "redagowanie": True, "administrowanie": True}}


class Klient:
    """Atrapa klienta jednej Organizacji; `w_organizacji` daje klienta innej (wspólny rejestr zapisów)."""

    def __init__(self, organizacja, rejestr, sprawy):
        self.organizacja, self.rejestr, self.sprawy = organizacja, rejestr, sprawy

    def w_organizacji(self, uuid):
        return Klient(uuid, self.rejestr, self.sprawy)

    def strony(self):
        return [dict(KARTA)]

    def odczyt_serwisu(self, site_id, pod=""):
        return dict(KARTA)

    def zmien_pola_serwisu(self, site_id, zmiany):
        self.rejestr.append(("PATCH", self.organizacja, dict(zmiany)))
        return {}

    def wpis(self, ticket_id, tresc, **kw):
        self.rejestr.append(("WPIS", self.organizacja, ticket_id))


class ZAtrapa(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._cwd = os.getcwd()
        os.chdir(self._tmp.name)
        self.rejestr = []
        #: numer → {uuid Organizacji: karta sprawy}
        self.sprawy = {"ABC-24": {"org-agencja": {"id": "t-24", "ticket_prefix": "ABC", "ticket_number": 24}}}
        self.kl = Klient("org-salon", self.rejestr, self.sprawy)
        self.inne = [ORG_SPRAWY]
        stare = (cli.konfiguracja.wczytaj, cli._klient_i_organizacja, cli.asystent.znajdz_sprawe, cli._tozsamosc,
                 cli._karta_bez_wpisow, tozsamosc.wybierz_dla_zapisu)
        self.addCleanup(self._przywroc, stare)
        cli.konfiguracja.wczytaj = lambda: SimpleNamespace(adres="https://sf.test")
        cli._klient_i_organizacja = lambda konf, args: (self.kl, ORG_SERWISU)

        def znajdz(kl, nr):
            if cli.asystent.WZORZEC_UUID.match(nr):
                return {"id": nr}            # jak prawdziwe `znajdz_sprawe`: uuid bez pytania SF
            karta = self.sprawy.get(nr, {}).get(kl.organizacja)
            if not karta:
                raise ValueError(f"nie znalazłem sprawy {nr} w tej Organizacji")
            return dict(karta)
        cli.asystent.znajdz_sprawe = znajdz
        cli._tozsamosc = lambda kl: SimpleNamespace(z_nadaniami=[ORG_SERWISU, *self.inne])

        def karta_sprawy(kl, sid):
            if kl.organizacja != "org-agencja" or sid != UUID_SPRAWY:
                raise BladAPI("nie ma", kod=404)
            return {"id": sid, "ticket_prefix": "ABC", "ticket_number": 24}
        cli._karta_bez_wpisow = karta_sprawy

        def wybierz(toz, *, wskazana="", z_linku=""):
            if z_linku in ("agencja-org", "org-agencja"):
                return ORG_SPRAWY
            raise tozsamosc.BrakWyboru(f"Link wskazuje Organizację „{z_linku}”, ale nie masz w niej członkostwa")
        tozsamosc.wybierz_dla_zapisu = wybierz

    def _przywroc(self, stare):
        (cli.konfiguracja.wczytaj, cli._klient_i_organizacja, cli.asystent.znajdz_sprawe, cli._tozsamosc,
         cli._karta_bez_wpisow, tozsamosc.wybierz_dla_zapisu) = stare
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def wolaj(self, sprawa):
        a = SimpleNamespace(serwis="salon-przyklad", akcja="pola", cel=None, statystyki=False, do=None, json=False,
                            org="salon-org", z=None, notatka=None, wersja=None, sprawa=sprawa, o=None,
                            potwierdzam=False, sucho=False, czekaj_s=60, ustaw=["domena=salon.example"], alt=None)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = cli.polecenie_strony(a)
        return kod, out.getvalue(), err.getvalue()


class TestSprawaWInnejOrg(ZAtrapa):
    def test_numer_w_organizacji_serwisu(self):
        self.sprawy["ABC-24"] = {"org-salon": {"id": "t-24", "ticket_prefix": "ABC", "ticket_number": 24}}
        kod, out, _ = self.wolaj("ABC-24")
        self.assertEqual(kod, 0)
        self.assertEqual(self.rejestr[-1], ("WPIS", "org-salon", "t-24"))
        self.assertIn("Ślad na sprawie ABC-24.", out)

    def test_numer_w_jednej_innej_organizacji(self):
        kod, out, err = self.wolaj("ABC-24")
        self.assertEqual(kod, 0, err)
        self.assertEqual(self.rejestr, [("PATCH", "org-salon", {"domena": "salon.example"}),
                                        ("WPIS", "org-agencja", "t-24")])
        self.assertIn("Ślad na sprawie ABC-24 (Organizacja agencja-org).", out)
        self.assertIn("jest w Organizacji agencja-org", err)

    def test_kilka_organizacji_odmowa_bez_zapisu(self):
        trzecia = SimpleNamespace(uuid="org-trzecia", slug="trzecia-org")
        self.inne = [ORG_SPRAWY, trzecia]
        self.sprawy["ABC-24"]["org-trzecia"] = {"id": "t-99", "ticket_prefix": "ABC", "ticket_number": 24}
        kod, _, err = self.wolaj("ABC-24")
        self.assertEqual((kod, self.rejestr), (1, []))
        self.assertIn("agencja-org", err)
        self.assertIn("trzecia-org", err)
        self.assertIn("?org=", err)

    def test_sam_numer_nie_szuka_w_innych(self):
        self.sprawy["24"] = {"org-agencja": {"id": "t-24", "ticket_prefix": "ABC", "ticket_number": 24}}
        for nr in ("24", "#24"):
            with self.subTest(nr=nr):
                self.sprawy[nr] = self.sprawy["24"]
                kod, _, err = self.wolaj(nr)
                self.assertEqual((kod, self.rejestr), (1, []))
                self.assertIn("z prefiksem", err)
        self.sprawy["24"]["org-salon"] = {"id": "s-24", "ticket_prefix": "SAL", "ticket_number": 24}
        self.assertEqual(self.wolaj("24")[0], 0)
        self.assertEqual(self.rejestr[-1], ("WPIS", "org-salon", "s-24"))

    def test_nieodczytana_organizacja_to_odmowa(self):
        self.inne = [ORG_SPRAWY, SimpleNamespace(uuid="org-trzecia", slug="trzecia-org")]
        zwykle = cli.asystent.znajdz_sprawe
        for kod_bledu, oczekiwany in ((504, 1), (None, 1), (403, 0)):
            with self.subTest(kod=kod_bledu):
                self.rejestr.clear()

                def znajdz(kl, nr, k=kod_bledu):
                    if kl.organizacja == "org-trzecia":
                        raise BladAPI("nie odpowiada", kod=k)
                    return zwykle(kl, nr)
                cli.asystent.znajdz_sprawe = znajdz
                kod, _, err = self.wolaj("ABC-24")
                self.assertEqual(kod, oczekiwany, err)
                if oczekiwany:
                    self.assertEqual(self.rejestr, [])
                    self.assertIn("nie udało się sprawdzić: trzecia-org", err)

    def test_brak_wszedzie(self):
        kod, _, err = self.wolaj("ABC-7")
        self.assertEqual((kod, self.rejestr), (1, []))
        self.assertIn("nie znalazłem sprawy ABC-7", err)

    def test_link_uuid_z_org(self):
        kod, out, err = self.wolaj(f"https://sf.example/tickets/{UUID_SPRAWY}?org=agencja-org")
        self.assertEqual(kod, 0, err)
        self.assertEqual(self.rejestr[-1], ("WPIS", "org-agencja", UUID_SPRAWY))
        self.assertIn("ABC-24 (Organizacja agencja-org)", out)

    def test_uuid_bez_linku_szuka_w_innych(self):
        kod, out, err = self.wolaj(UUID_SPRAWY)
        self.assertEqual(kod, 0, err)
        self.assertEqual(self.rejestr[-1], ("WPIS", "org-agencja", UUID_SPRAWY))

    def test_link_numeru_z_org(self):
        kod, out, err = self.wolaj("https://sf.example/tickets/numer/ABC-24?org=agencja-org")
        self.assertEqual(kod, 0, err)
        self.assertEqual(self.rejestr[-1], ("WPIS", "org-agencja", "t-24"))

    def test_link_do_obcej_organizacji(self):
        kod, _, err = self.wolaj("https://sf.example/tickets/numer/ABC-24?org=obca")
        self.assertEqual((kod, self.rejestr), (1, []))
        self.assertIn("nie masz w niej członkostwa", err)


class TestUruchom(unittest.TestCase):
    def test_strony_nie_rozwija_linku_sprawy(self):
        stara = cli.polecenie_strony
        widziane = []
        cli.polecenie_strony = lambda a: widziane.append((a.sprawa, a.org)) or 0
        try:
            link = "https://sf.example/tickets/numer/ABC-24?org=agencja-org"
            cli._uruchom(SimpleNamespace(funkcja=cli.polecenie_strony, sprawa=link, org=None, lead=None))
            self.assertEqual(widziane, [(link, None)])
        finally:
            cli.polecenie_strony = stara

    def test_inne_polecenie_rozwija_jak_dotad(self):
        widziane = []
        cli._uruchom(SimpleNamespace(funkcja=lambda a: widziane.append((a.sprawa, a.org)) or 0,
                                     sprawa="https://sf.example/tickets/numer/ABC-24?org=agencja-org", org=None, lead=None))
        self.assertEqual(widziane, [("ABC-24", "agencja-org")])


class TestPomoc(unittest.TestCase):
    def test_temat_w_pomocy(self):
        from pathlib import Path
        from sf_kit import przeglad
        agent_md = przeglad.czytaj_agent_md(Path(cli.__file__).resolve().parents[1] / "AGENT.md")
        tresc = "\n".join(t for _, t in przeglad.temat(agent_md, "Sprawa ze śladem w innej Organizacji"))
        self.assertIn("?org=", tresc)
        self.assertIn("Kilka trafień", tresc)


if __name__ == "__main__":
    unittest.main()

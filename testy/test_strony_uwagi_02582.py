"""Uwagi bramki SF-792–795 (po 0.25.82): prawo wpisu przed zmianą serwisu, podpowiedź `--org`, token w podglądzie,
koniec nazwy pliku stanu w maskowaniu.

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost · Przykład: serwis `salon-przyklad`, Organizacje zmyślone

CZEGO PILNUJĘ
═════════════
1. `strony … pola --sprawa`: w Organizacji sprawy klucz bez `tickets:comment` albo `context:read` (wpis `internal`) → kod 1,
   ZERO zapisów, także przy roli admin (SF wlicza prawa roli do listy); z kompletem, przy nadaniach nieznanych albo błędzie odczytu tożsamości → jak dotąd.
2. Serwisu nie ma w Organizacji → komunikat mówi, gdzie szukałem, i podpowiada `--org` (z dopiskiem „domyślnej”, gdy
   `--org` nie podano).
3. Pomoc i wydruk `podglad`: pliku nie przekazywać dalej przez 2 h.
4. Maskowanie: nazwa pliku stanu Kita zwolniona tylko do końca znacznika czasu; znak tuż po „…Z” (litera, cyfra, `_`,
   `-`) albo brak „Z” = cały ciąg to sekret (zamaskowany w całości, nie od „przed-”).
"""
import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from sf_kit import cli, przeglad, sekrety, tozsamosc

SID = "56860bd2-8bab-480a-92ea-484abfd6b16a"
KARTA = {"id": SID, "slug": "salon-przyklad", "nazwa": "Salon", "domena": None, "publikacja_base": "https://a.example/",
         "moje_uprawnienia": {"czytanie": True, "redagowanie": True, "administrowanie": True}}


class Klient:
    organizacja = "org-salon"

    def __init__(self):
        self.zapisy = []

    def strony(self):
        return [dict(KARTA)]

    def odczyt_serwisu(self, site_id, pod=""):
        return dict(KARTA)

    def zmien_pola_serwisu(self, site_id, zmiany):
        self.zapisy.append(("PATCH", dict(zmiany)))
        return {}

    def wpis(self, ticket_id, tresc, **kw):
        self.zapisy.append(("WPIS", ticket_id))


def org(slug, uprawnienia, rola=None):
    return tozsamosc.Organizacja(uuid=f"u-{slug}", slug=slug, nazwa=slug, rola=rola, uprawnienia=list(uprawnienia))


class ZAtrapa(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._cwd = os.getcwd()
        os.chdir(self._tmp.name)
        self.kl = Klient()
        self.toz = SimpleNamespace(organizacje=[org("salon-org", ["tickets:read", "tickets:comment", "context:read", "pages:admin"])])
        stare = (cli.konfiguracja.wczytaj, cli._klient_i_organizacja, cli.asystent.znajdz_sprawe, cli._tozsamosc)
        self.addCleanup(self._przywroc, stare)
        cli.konfiguracja.wczytaj = lambda: SimpleNamespace(adres="https://sf.test")
        cli._klient_i_organizacja = lambda konf, args: (self.kl, SimpleNamespace(slug="salon-org", uuid="u-salon-org"))
        cli.asystent.znajdz_sprawe = lambda kl, nr: {"id": "t-9", "ticket_prefix": "ABC", "ticket_number": 9}
        cli._tozsamosc = lambda kl: self.toz

    def _przywroc(self, stare):
        cli.konfiguracja.wczytaj, cli._klient_i_organizacja, cli.asystent.znajdz_sprawe, cli._tozsamosc = stare
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def wolaj(self, serwis="salon-przyklad", **kw):
        a = dict(serwis=serwis, akcja="pola", cel=None, statystyki=False, do=None, json=False, org=None, z=None,
                 notatka=None, wersja=None, sprawa="ABC-9", o=None, potwierdzam=False, sucho=False, czekaj_s=60,
                 ustaw=["domena=salon.example"], alt=None, telefon=False)
        a.update(kw)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = cli.polecenie_strony(SimpleNamespace(**a))
        return kod, out.getvalue(), err.getvalue()


class TestPrawoWpisu(ZAtrapa):
    def test_bez_prawa_wpisu_nic_nie_zmienia(self):
        for prawa, rola, brak in ((["tickets:read", "context:read"], None, "brak nadania `tickets:comment`."),
                                  (["tickets:comment"], None, "brak nadania `context:read`."),
                                  (["pages:admin"], None, "`tickets:comment` i `context:read`"),
                                  (["context:read", "pages:admin"], "admin", "brak nadania `tickets:comment`.")):
            with self.subTest(prawa=prawa, rola=rola):
                self.toz.organizacje = [org("salon-org", prawa, rola=rola)]
                kod, _, err = self.wolaj()
                self.assertEqual((kod, self.kl.zapisy), (1, []))
                for t in (brak, "ABC-9", "salon-org"):
                    self.assertIn(t, err)

    def test_z_prawem_albo_nieznane_jak_dotad(self):
        for opis, organizacje in (("nadanie", [org("salon-org", ["tickets:comment", "context:read"])]),
                                  ("owner", [org("salon-org", ["tickets:comment", "context:read"], rola="owner")]),
                                  ("bez nadań", [org("salon-org", [])]),
                                  ("inna Organizacja", [org("inna-org", ["tickets:read"])])):
            with self.subTest(opis=opis):
                self.kl.zapisy.clear()
                self.toz.organizacje = organizacje
                kod, _, err = self.wolaj()
                self.assertEqual(kod, 0, err)
                self.assertEqual([z[0] for z in self.kl.zapisy], ["PATCH", "WPIS"])

    def test_blad_tozsamosci_nie_blokuje(self):
        def pada(kl):
            raise SystemExit("brak sieci")
        cli._tozsamosc = pada
        kod, _, err = self.wolaj()
        self.assertEqual(kod, 0, err)

    def test_sprawa_w_innej_organizacji_sprawdzana_tam(self):
        self.toz.organizacje = [org("salon-org", ["tickets:comment", "context:read", "pages:admin"]),
                                org("agencja-org", ["tickets:read"])]
        stara = cli._sprawa_dla_stron
        self.addCleanup(setattr, cli, "_sprawa_dla_stron", stara)
        cli._sprawa_dla_stron = lambda kl, w: {"id": "t-24", "ticket_prefix": "ABC", "ticket_number": 24,
                                               "_klient": kl, "_org_slug": "agencja-org"}
        kod, _, err = self.wolaj(sprawa="ABC-24")
        self.assertEqual((kod, self.kl.zapisy), (1, []))
        self.assertIn("agencja-org", err)


class TestPodpowiedzOrg(ZAtrapa):
    def test_brak_serwisu_podpowiada_org(self):
        kod, _, err = self.wolaj(serwis="nie-ma-takiego")
        self.assertEqual(kod, 1)
        self.assertIn("sf-kit strony. Serwisy czytam w Organizacji salon-org (domyślnej", err)
        self.assertIn("sf-kit --org <slug> strony nie-ma-takiego", err)
        kod, _, err = self.wolaj(serwis="nie-ma-takiego", org="salon-org")
        self.assertNotIn("domyślnej", err)
        self.assertIn("--org", err)


class TestPomocPodgladu(unittest.TestCase):
    def test_pomoc_i_wydruk(self):
        agent = przeglad.czytaj_agent_md(Path(cli.__file__).resolve().parents[1] / "AGENT.md")
        tresc = "\n".join(t for _, t in przeglad.temat(agent, "Podgląd wersji roboczej"))
        self.assertIn("nie przekazuj dalej", tresc)
        self.assertIn("Pliku nie przekazuj dalej przez te 2 h", Path(cli.__file__).read_text(encoding="utf-8"))


class TestKoniecPlikuStanu(unittest.TestCase):
    TOKEN = "A8f3k2L9q0Zx7Yt5Wm1Np4Rs6Uv8Bc2D"

    def test_zwolniona_tylko_cala_nazwa(self):
        for nazwa in ("strony-a-przed-pola-20261231T101010Z", "strony-salon4-cofnij-zgody-teksty-20261231T101010Z"):
            with self.subTest(nazwa=nazwa):
                self.assertEqual(sekrety.maskuj(f"plik {nazwa}.json"), f"plik {nazwa}.json")

    def test_znak_po_z_albo_brak_z_to_sekret_w_calosci(self):
        for po in ("_" + self.TOKEN, "-" + self.TOKEN, self.TOKEN, "9" + self.TOKEN):
            with self.subTest(po=po[:2]):
                self.assertEqual(sekrety.maskuj(f"x strony-a-przed-pola-20261231T101010Z{po} y"), "x [sekret] y")
        self.assertEqual(sekrety.maskuj("x strony-a-przed-pola-20261231T101010 y"), "x [sekret] y")


if __name__ == "__main__":
    unittest.main()

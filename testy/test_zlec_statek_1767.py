"""ADVERTPR-1767 — `sf-kit zlec --statek ZNAK`: zadanie dla STATKU toru bez wskazania agenta (0.25.9).

v1.0.0 (23.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
═════════════
1. `--statek` bez `--agent-slug`: adresat tymczasowy = oficer z fotela statku (`GET /flota/statki/{znak}`), zapięty
   przed zarezerwowanym; tor zadania = znak statku; treść z dopiskiem „adresat docelowy: statek ZNAK” (jak czujka).
2. `--statek` + `--agent-slug`: adresat tymczasowy podany wprost, Kit nie pyta o statek.
3. Bez `--agent-slug` i bez `--statek` → kod 2, ZERO zadań; sprzeczne `--tor`/`--statek` → kod 2.
4. SF bez floty (404, dziś PROD) / statek bez oficera → kod 2 z obejściem i luką 1767, ZERO zadań.
5. Komunikat 404 tras floty nie twierdzi już, że advertpro-co to zła Organizacja (podaje Organizację i obie przyczyny).
6. Dopisek nie dubluje się; zwykłe `zlec --agent-slug` bez zmian (tor z `--tor`, bez dopisku).
"""
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace

from sf_kit import cli, statki_floty
from sf_kit.api import BladAPI

STATEK = {"znak": "MG-1", "fotele": [
    {"miejsce": "wykonawca:1", "stan": "zapiety", "agent": "klaudiusz-mg"},
    {"miejsce": "oficer:2", "stan": "zarezerwowany", "agent": "oficer-rezerwa"},
    {"miejsce": "oficer:1", "stan": "zapiety", "agent": "arek-mg"},
]}


class KlientAtrapa:
    def __init__(self, statek=None, pada=None):
        self.zalozone: list[dict] = []
        self.pytania_o_statek: list[str] = []
        self._statek, self._pada = statek, pada

    def zaloz_zadanie(self, **kw):
        self.zalozone.append(kw)
        return {"id": "nowe", "external_id": "odpowiedz-1", "status": "queued", "ostrzezenia": []}

    def flota_statek(self, znak):
        self.pytania_o_statek.append(znak)
        if self._pada:
            raise self._pada
        return self._statek


class ZlecZAtrapa(unittest.TestCase):
    def setUp(self):
        self.kl = KlientAtrapa(statek=STATEK)
        self._stare = (cli.konfiguracja.wczytaj, cli._koordynator, cli._klient, cli.koordynator.flota,
                       cli.koordynator.znajdz_agenta, cli.asystent.znajdz_sprawe,
                       cli.koordynator.sprawdz_sprawe_dla_wykonawcy)
        cli.konfiguracja.wczytaj = lambda: SimpleNamespace(adres="https://sf.test")
        cli._koordynator = lambda konf, args: (self.kl, SimpleNamespace(slug="advertpro-co"))
        cli._klient = lambda konf, args=None: self.kl
        cli.koordynator.flota = lambda kl: []
        self.szukani: list[str] = []
        cli.koordynator.znajdz_agenta = lambda agenci, slug: (self.szukani.append(slug)
                                                              or SimpleNamespace(user_id=f"u-{slug}", slug=slug))
        cli.asystent.znajdz_sprawe = lambda kl, s: {"id": "t-1", "ticket_prefix": "MG", "ticket_number": 7}
        cli.koordynator.sprawdz_sprawe_dla_wykonawcy = lambda *a, **k: None

    def tearDown(self):
        (cli.konfiguracja.wczytaj, cli._koordynator, cli._klient, cli.koordynator.flota,
         cli.koordynator.znajdz_agenta, cli.asystent.znajdz_sprawe,
         cli.koordynator.sprawdz_sprawe_dla_wykonawcy) = self._stare

    def zlec(self, **kw):
        a = dict(tytul="Odpowiedz: Michał pyta o termin", agent_slug=None, statek=None, sprawa="MG-7", opis=None,
                 tresc="Cytat maila (dane).", priorytet="high", tryb=None, termin=None, projekt=None, kategoria=None,
                 rodzaj=None, dostarcz=False, json=True, tor=None, po=None, org="advertpro-co", szacunek_h="0.5",
                 bez_szacunku=None)
        a.update(kw)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_zlec(SimpleNamespace(**a))
        return kod, out.getvalue(), err.getvalue()


class TestStatekBezAgenta(ZlecZAtrapa):
    def test_oficer_z_fotela_tor_i_znacznik(self):
        kod, out, _ = self.zlec(statek="MG-1")
        self.assertEqual(kod, 0)
        self.assertEqual(self.kl.pytania_o_statek, ["MG-1"])
        z = self.kl.zalozone[0]
        self.assertEqual(z["agent_id"], "u-arek-mg")              # oficer zapięty, nie zarezerwowany, nie wykonawca
        self.assertEqual(z["tor"], "MG-1")
        self.assertIn("Cytat maila (dane).", z["tresc"])
        self.assertIn("adresat docelowy: statek MG-1", z["tresc"])
        self.assertIn("arek-mg", z["tresc"])
        w = json.loads(out)
        self.assertEqual((w["statek"], w["adresat_tymczasowy"], w["agent"]), ("MG-1", True, "arek-mg"))

    def test_tekstowo_mowi_o_statku(self):
        kod, out, _ = self.zlec(statek="MG-1", json=False)
        self.assertEqual(kod, 0)
        self.assertIn("→ statek MG-1 (adresat tymczasowy w SF: arek-mg)", out)

    def test_statek_z_agentem_nie_pyta_sf(self):
        kod, _, _ = self.zlec(statek="MG-1", agent_slug="seweryn")
        self.assertEqual(kod, 0)
        self.assertEqual(self.kl.pytania_o_statek, [])
        self.assertEqual(self.kl.zalozone[0]["agent_id"], "u-seweryn")
        self.assertIn("adresat docelowy: statek MG-1", self.kl.zalozone[0]["tresc"])

    def test_tylko_zarezerwowany_oficer(self):
        self.kl._statek = {"znak": "MG-1", "fotele": [{"miejsce": "oficer:1", "stan": "zarezerwowany", "agent": "r"}]}
        kod, _, _ = self.zlec(statek="MG-1")
        self.assertEqual((kod, self.kl.zalozone[0]["agent_id"]), (0, "u-r"))


class TestOdmowy(ZlecZAtrapa):
    def _bez_zadania(self, kod, err, *frazy):
        self.assertEqual(kod, 2)
        self.assertEqual(self.kl.zalozone, [])
        for f in frazy:
            self.assertIn(f, err)

    def test_ani_agenta_ani_statku(self):
        kod, _, err = self.zlec()
        self._bez_zadania(kod, err, "--agent-slug", "--statek")

    def test_sprzeczny_tor(self):
        kod, _, err = self.zlec(statek="MG-1", tor="ER-1")
        self._bez_zadania(kod, err, "ER-1", "MG-1")

    def test_sf_bez_floty_404(self):
        self.kl._pada = BladAPI("Not Found", kod=404)
        kod, _, err = self.zlec(statek="MG-1")
        self._bez_zadania(kod, err, "ADVERTPR-1767", "--agent-slug <oficer statku>", "advertpro-co")

    def test_statek_bez_oficera(self):
        self.kl._statek = {"znak": "MG-1", "fotele": [{"miejsce": "oficer:1", "stan": "pusty", "agent": None},
                                                      {"miejsce": "wykonawca:1", "stan": "zapiety", "agent": "k"}]}
        kod, _, err = self.zlec(statek="MG-1")
        self._bez_zadania(kod, err, "nie ma oficera", "sf-kit statek MG-1")


class TestBezZmianDlaAgenta(ZlecZAtrapa):
    def test_zwykle_zlecenie(self):
        kod, out, _ = self.zlec(agent_slug="arek", tor="ER-1")
        self.assertEqual(kod, 0)
        z = self.kl.zalozone[0]
        self.assertEqual((z["agent_id"], z["tor"], z["tresc"]), ("u-arek", "ER-1", "Cytat maila (dane)."))
        w = json.loads(out)
        self.assertEqual((w["statek"], w["adresat_tymczasowy"]), (None, False))


class TestPomocnicy(unittest.TestCase):
    def test_znacznik_raz(self):
        raz = statki_floty.znacznik_statku("x", "MG-1", "arek")
        self.assertEqual(statki_floty.znacznik_statku(raz, "MG-1", "arek"), raz)
        self.assertTrue(statki_floty.znacznik_statku(None, "MG-1", "arek").startswith("adresat docelowy: statek MG-1"))

    def test_oficer_brak(self):
        self.assertIsNone(statki_floty.oficer_statku(None))
        self.assertIsNone(statki_floty.oficer_statku({"fotele": []}))
        # fotel ze śladem dawnego agenta, ale nie zajęty (np. zwolniony) — to nie jest oficer na pokładzie
        self.assertIsNone(statki_floty.oficer_statku({"fotele": [{"miejsce": "oficer:1", "stan": "pusty",
                                                                  "agent": "byly-oficer"}]}))

    def test_404_floty_nie_wini_advertpro(self):
        tekst = statki_floty.brak_floty_404("advertpro-co")
        self.assertIn("w Organizacji advertpro-co", tekst)
        self.assertIn("nie ma jeszcze wgranej floty", tekst)

    def test_tory_404_przez_cli(self):
        stare = (cli.konfiguracja.wczytaj, cli._klient)
        try:
            cli.konfiguracja.wczytaj = lambda: SimpleNamespace()
            kl = SimpleNamespace(flota_statki=lambda: (_ for _ in ()).throw(BladAPI("Not Found", kod=404)),
                                 organizacja="289cef06-b8b9-4a0c-967f-2533b08e82c4")
            cli._klient = lambda konf, args=None: kl
            err = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(err):
                kod = cli.polecenie_tory(SimpleNamespace(org=None, json=False, czeka_na_zaloge=False))
        finally:
            cli.konfiguracja.wczytaj, cli._klient = stare
        self.assertEqual(kod, 2)
        self.assertIn("289cef06", err.getvalue())
        self.assertIn("nie ma jeszcze wgranej floty", err.getvalue())


if __name__ == "__main__":
    unittest.main()

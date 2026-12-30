"""Reguła „jeden H1” generatora SF w Kicie: stan w manifeście, ślad w publikacjach (ADVERTPR-1762, 30.12.2026).

v1.1.0 (30.12.2026) - APro Agents / ireneusz-localhost · SF af3d63eb: `brak_kandydata` w śladzie = „BEZ H1”, osobno od zmienionych
v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

Generator SF (`arek/strony-jeden-h1` @ b08cf312) włącza regułę tylko przy `strona.naglowki.jeden_h1 is True` w manifeście
szablonu (repo szablonu → `manifest-import`). Ślad: `wynik.naglowki` wydania (strony, które reguła zmieniła) i wpis
w `wynik.ostrzezenia` przy `wyglad: bez_stylu`. Kit niczego tu nie zapisuje poza istniejącym `manifest-import`.

CZEGO PILNUJĘ
═════════════
1. `stan_jeden_h1`: `true` (bool) = włączona; brak / `false` / `null` = wyłączona; napis "true", 1, obiekt zamiast
   słownika, nieznany klucz (literówka) = ZŁA WARTOŚĆ („SF zignoruje”).
2. `strony <s> manifest` pokazuje linię reguły; `publikacje` dokłada skrót „H1: N stron (bez stylu M) · ostrzeżeń K”
   tylko tam, gdzie jest ślad; `publikacje <id>` = szczegóły jednego wydania (strony, akcja, wygląd, braki, ostrzeżenia).
3. `publikacje <id>`: za krótki początek / brak / kilka trafień = kod 1, bez zgadywania.
4. `manifest-import`: stan reguły przed (także `--sucho`, z poleceniem cofnięcia) i po imporcie; zła wartość po imporcie
   = podpowiedź „popraw manifest w repo”. Żadnych nowych tras SF (tylko istniejące odczyty i import).
Tylko atrapy — żadnego prawdziwego klienta ani pęku kluczy.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from types import SimpleNamespace

from sf_kit import cli, strony_modul as sm

SID = "56860bd2-8bab-480a-92ea-484abfd6b16a"
SERWIS = {"id": SID, "slug": "test-kita", "nazwa": "Test Kita", "domena": None}
P1 = "4f2a9c01-0000-4000-8000-000000000001"
P2 = "4f2a9c02-0000-4000-8000-000000000002"
NAG = [{"sciezka": "/kontakt/", "akcja": "zdegradowano", "h1": "Kontakt", "h1_przed": 4, "zdegradowane": 3,
        "awans_z": None, "znaczniki_nadmiarowe": 0, "podmiana": False, "wyglad": "zachowany", "braki": []},
       {"sciezka": "/o-nas/", "akcja": "awans", "h1": "O nas", "h1_przed": 0, "zdegradowane": 0, "awans_z": "h2",
        "znaczniki_nadmiarowe": 0, "podmiana": False, "wyglad": "bez_stylu", "braki": ["brak arkusza /assets/a.css"]}]
PUBLIKACJE = [
    {"id": P1, "status": "gotowa", "zakres": "serwis", "stron": 12, "zlecil": "Ktoś", "aktualne": True,
     "wynik": {"naglowki": NAG, "ostrzezenia": ["/o-nas/: jeden H1 bez arkusza wyglądu — brak arkusza /assets/a.css"]}},
    {"id": P2, "status": "gotowa", "zakres": "serwis", "stron": 12, "zlecil": "Ktoś", "wynik": {"stron": 12}},
]


def _manifest(naglowki=None, wersja=4, bez_naglowkow=False):
    strona = {"base_url": "https://x.pl"}
    if not bez_naglowkow:
        strona["naglowki"] = naglowki
    return {"manifest_id": f"man-{wersja}", "wersja": wersja, "git_sha": "abc", "strona": strona,
            "typy_stron": [], "typy_blokow": []}


class Atrapa:
    def __init__(self, manifesty):
        self.manifesty = list(manifesty)          # kolejne odczyty manifestu (przed, po)
        self.wolania: list = []
        self.wpisy: list = []

    def strony(self):
        return [SERWIS]

    def odczyt_serwisu(self, site_id, pod=""):
        self.wolania.append(("GET", pod))
        if pod == "manifest":
            return json.loads(json.dumps(self.manifesty.pop(0) if len(self.manifesty) > 1 else self.manifesty[0]))
        if pod == "publications":
            return json.loads(json.dumps(PUBLIKACJE))
        raise AssertionError(pod)

    def zapis_ustawien_serwisu(self, site_id, metoda, pod, *, cialo=None, zapytanie=None):
        self.wolania.append((metoda, pod, cialo, zapytanie))
        return {}

    def wpis(self, ticket_id, tresc, **kw):
        self.wpisy.append((ticket_id, tresc))


class ZAtrapa(unittest.TestCase):
    manifesty = (_manifest({"jeden_h1": True}),)

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._cwd = os.getcwd()
        os.chdir(self._tmp.name)
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_i_organizacja, cli.asystent.znajdz_sprawe)
        cli.konfiguracja.wczytaj = lambda: SimpleNamespace(adres="https://sf.test")
        self.kl = Atrapa(self.manifesty)
        cli._klient_i_organizacja = lambda konf, args: (self.kl, SimpleNamespace(slug="moja-org"))
        cli.asystent.znajdz_sprawe = lambda kl, nr: {"id": "t-9", "ticket_prefix": "ABC", "ticket_number": 9}

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient_i_organizacja, cli.asystent.znajdz_sprawe = self._stare
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def wolaj(self, *poz, **kw):
        a = dict(serwis="test-kita", akcja=None, cel=None, statystyki=False, do=None, json=False, org=None, z=None,
                 notatka=None, wersja=None, sprawa=None, o=None, potwierdzam=False, sucho=False, czekaj_s=60)
        a.update(dict(zip(("akcja", "cel"), poz)))
        a.update(kw)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = cli.polecenie_strony(SimpleNamespace(**a))
        return kod, out.getvalue(), err.getvalue()


class StanReguly(unittest.TestCase):
    def test_pola_dodatkowe_pokazane_tak_jak_uzyje_ich_sf(self):
        """Bramka 32b02f31: `awans_z` z `h1`/`p` SF pomija i bierze h2 — Kit nie może obiecywać innych poziomów."""
        for awans, widac in ((["h1", "p"], "awans z h2 "), (["p", "h3"], "awans z h3 "), ("h2", "awans z h2 ")):
            stan, zdanie = sm.stan_jeden_h1({"naglowki": {"jeden_h1": True, "awans_z": awans}})
            self.assertEqual(stan, "wlaczona")
            self.assertIn(widac, zdanie)
            self.assertIn("zła wartość awans_z", zdanie)
        for pole, w in (("podmiana_tekstu", "tak"), ("css", 5)):
            self.assertIn(f"zła wartość {pole}", sm.stan_jeden_h1({"naglowki": {"jeden_h1": True, pole: w}})[1])
        dobre = sm.stan_jeden_h1({"naglowki": {"jeden_h1": True, "awans_z": ["h3", "h2"], "css": "a{}"}})[1]
        self.assertNotIn("zła wartość", dobre)

    def test_stany(self):
        przypadki = [
            ({"naglowki": {"jeden_h1": True}}, "wlaczona",
             "WŁĄCZONA · awans z h2 · podmiana tekstu nie · CSS ręczny nie"),
            ({"naglowki": {"jeden_h1": True, "awans_z": ["h2", "h3"], "podmiana_tekstu": True, "css": "h1{}"}},
             "wlaczona", "awans z h2, h3 · podmiana tekstu tak · CSS ręczny tak"),
            ({}, "wylaczona", "brak `strona.naglowki`"),
            (None, "wylaczona", "brak"),
            ({"naglowki": {"jeden_h1": False}}, "wylaczona", "false"),
            ({"naglowki": {}}, "wylaczona", "null"),
            ({"naglowki": {"jeden_h1": "true"}}, "zla_wartosc", "\"true\" (str)"),
            ({"naglowki": {"jeden_h1": 1}}, "zla_wartosc", "1 (int)"),
            ({"naglowki": True}, "zla_wartosc", "ma być obiekt"),
            ({"naglowki": {"jeden_H1": True}}, "zla_wartosc", "nieznane klucze jeden_H1"),
            ({"naglowki": {"jeden_h1": True, "awans": ["h3"]}}, "wlaczona", "nieznane klucze awans"),
        ]
        for strona, stan, fraza in przypadki:
            with self.subTest(strona=strona):
                s, zdanie = sm.stan_jeden_h1(strona)
                self.assertEqual(s, stan, zdanie)
                self.assertIn(fraza, zdanie)
        self.assertIn("zignoruje", sm.stan_jeden_h1({"naglowki": {"jeden_h1": "tak"}})[1])

    def test_linia_w_manifescie(self):
        linie = sm.linie_manifestu(_manifest({"jeden_h1": True}))
        self.assertTrue(linie[-1].startswith("  jeden H1 (strona.naglowki.jeden_h1): WŁĄCZONA"))
        self.assertIn("wyłączona", sm.linie_manifestu(_manifest(bez_naglowkow=True))[-1])


class Publikacje(unittest.TestCase):
    def test_skrot_tylko_przy_sladzie(self):
        linie = sm.linie_publikacji(PUBLIKACJE)
        self.assertIn(" · H1: 2 stron (bez stylu 1) · ostrzeżeń 1", linie[0])
        self.assertNotIn("H1:", linie[1])
        self.assertIn("publikacje <id>", linie[-1])
        bez = sm.linie_publikacji([PUBLIKACJE[1]])
        self.assertEqual(len(bez), 1)                      # bez śladu: bez dopisku i bez podpowiedzi
        self.assertEqual(sm._skrot_wyniku({"naglowki": NAG[:1]}), " · H1: 1 stron")
        self.assertEqual(sm._skrot_wyniku(None), "")

    def test_szczegoly(self):
        t = "\n".join(sm.linie_publikacji_szczegoly(PUBLIKACJE[0]))
        self.assertIn("Reguła „jeden H1” zmieniła 2 stron:", t)
        self.assertIn("/kontakt/", t)
        self.assertIn("H1 4 → 1 · nadmiarowe H1 → H2, 3× H1 → H2 · wygląd zachowany · „Kontakt”", t)
        self.assertIn("H1 0 → 1 · awans z h2 · BEZ STYLU", t)
        self.assertIn("brak: brak arkusza /assets/a.css", t)
        self.assertIn("Ostrzeżenia wydania (1):", t)
        t2 = "\n".join(sm.linie_publikacji_szczegoly(PUBLIKACJE[1]))
        self.assertIn("brak śladu", t2)
        self.assertIn("Ostrzeżenia wydania: brak.", t2)
        brak = {"id": P1, "wynik": {"naglowki": [*NAG, {"sciezka": "/x/", "akcja": "brak_kandydata", "h1_przed": 0,
                                                       "wyglad": "nie_dotyczy"}]}}
        t3 = "\n".join(sm.linie_publikacji_szczegoly(brak))
        self.assertIn("H1 0 → 0 · BRAK KANDYDATA na H1 · wygląd bez zmian", t3)
        self.assertIn("zmieniła 2 stron, na 1 bez H1 (brak nagłówka do awansu", t3)
        self.assertEqual(sm._skrot_wyniku(brak["wynik"]), " · H1: 2 stron (bez stylu 1) · BEZ H1 1")
        self.assertEqual(sm._skrot_wyniku({"naglowki": brak["wynik"]["naglowki"][2:]}), " · BEZ H1 1")

    def test_znajdz_publikacje(self):
        self.assertEqual(sm.znajdz_publikacje(PUBLIKACJE, P1[:8])["id"], P1)
        self.assertEqual(sm.znajdz_publikacje(PUBLIKACJE, P2.upper())["id"], P2)
        for zle, fraza in (("4f2a9", "6 jego pierwszych"), ("4f2a9c", "pasuje do 2"), ("ffffffff", "nie ma wydania")):
            with self.subTest(zle=zle), self.assertRaises(sm.ZleWejscie) as ctx:
                sm.znajdz_publikacje(PUBLIKACJE, zle)
            self.assertIn(fraza, str(ctx.exception))


class Polecenie(ZAtrapa):
    def test_manifest_i_publikacje(self):
        kod, out, _ = self.wolaj("manifest")
        self.assertEqual(kod, 0)
        self.assertIn("jeden H1 (strona.naglowki.jeden_h1): WŁĄCZONA", out)
        kod, out, _ = self.wolaj("publikacje")
        self.assertEqual(kod, 0)
        self.assertIn("H1: 2 stron (bez stylu 1)", out)
        kod, out, _ = self.wolaj("publikacje", P1[:8])
        self.assertEqual(kod, 0)
        self.assertIn("Reguła „jeden H1” zmieniła 2 stron:", out)
        self.assertNotIn(P2[:8], out)
        kod, _, err = self.wolaj("publikacje", "4f2a9c")
        self.assertEqual(kod, 1)
        self.assertIn("pasuje do 2", err)
        kod, out, _ = self.wolaj("publikacje", P1[:8], json=True)
        self.assertEqual(json.loads(out)["id"], P1)
        self.assertEqual([w for w in self.kl.wolania if w[0] != "GET"], [])     # same odczyty


class ImportManifestu(ZAtrapa):
    manifesty = (_manifest(bez_naglowkow=True, wersja=4), _manifest({"jeden_h1": True}, wersja=5))

    def test_przed_i_po(self):
        kod, out, _ = self.wolaj("manifest-import", sprawa="A-9", notatka="jeden H1")
        self.assertEqual(kod, 0)
        self.assertIn("jeden H1 teraz: wyłączona", out)
        self.assertIn("jeden H1 po zmianie: WŁĄCZONA", out)
        self.assertNotIn("popraw manifest", out)
        self.assertIn(("POST", "manifest/import", {"notatka": "jeden H1"}, None), self.kl.wolania)

    def test_sucho_bez_zapisu_z_cofnieciem(self):
        kod, out, _ = self.wolaj("manifest-import", sprawa="A-9", sucho=True)
        self.assertEqual(kod, 0)
        self.assertIn("jeden H1 teraz: wyłączona", out)
        self.assertIn("SF nie sprawdza importu na sucho", out)
        self.assertIn("manifest-aktywuj man-4", out)
        self.assertEqual([w for w in self.kl.wolania if w[0] != "GET"], [])
        self.assertEqual(self.kl.wpisy, [])


class ImportZlaWartosc(ZAtrapa):
    manifesty = (_manifest(bez_naglowkow=True), _manifest({"jeden_h1": "true"}, wersja=5))

    def test_podpowiedz_po_imporcie(self):
        kod, out, _ = self.wolaj("manifest-import", sprawa="A-9")
        self.assertEqual(kod, 0)
        self.assertIn("jeden H1 po zmianie: ZŁA WARTOŚĆ", out)
        self.assertIn("popraw manifest w repo szablonu", out)


class AktywujPokazujeStan(ZAtrapa):
    manifesty = (_manifest({"jeden_h1": True}, wersja=5), _manifest(bez_naglowkow=True, wersja=4))

    def test_cofniecie(self):
        kod, out, _ = self.wolaj("manifest-aktywuj", "man-4", sprawa="A-9")
        self.assertEqual(kod, 0)
        self.assertIn("jeden H1 teraz: WŁĄCZONA", out)
        self.assertIn("jeden H1 po zmianie: wyłączona", out)


class InneUstawieniaBezLiniiH1(ZAtrapa):
    def test_nawigacja_nie_mowi_o_h1(self):
        self.kl.odczyt_serwisu = lambda sid, pod="": {"manifest_id": "man-4", "wersja": 4, "nawigacja": {}}
        p = os.path.join(self._tmp.name, "n.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"menu": []}, f)
        kod, out, _ = self.wolaj("nawigacja", sprawa="A-9", z=p, sucho=True)
        self.assertEqual(kod, 0)
        self.assertNotIn("jeden H1", out)


if __name__ == "__main__":
    unittest.main()

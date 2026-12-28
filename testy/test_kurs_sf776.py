"""SF-776 — `sf-kit kurs <id|tytuł> [--slajdy] [--json]`: kurs szkoleniowy, tylko odczyt.

v1.0.0 (28.12.2026) - APro Agents / cezary-dpakula

CZEGO PILNUJĘ
═════════════
1. Trasy: lista `GET admin/training/courses?status=all` (tylko przy tytule), kurs `GET admin/training/courses/{id}`;
   UUID idzie wprost (bez listy); nigdy `/play` (odtwarzacz zapisuje wołającego na kurs).
2. Slajdy w kolejności `order_index`, numer 1 = pierwszy; `--slajdy 9,53,54` / `1-3`; numer spoza kursu = zdanie, nie błąd.
3. Tekst bloków: markdown `content`, hero, obraz z alt; tekst lektora albo „brak”.
4. Obraz `data:` (base64) NIGDY na wyjściu — ani w tekście, ani w --json, ani w bloku nieznanego typu.
5. Tytuł niejednoznaczny / zła lista slajdów → kod 2 bez zapytania o kurs; brak kursu → 1; 403 → zdanie o `training:manage`.
"""
import contextlib
import io
import json
import unittest
from types import SimpleNamespace

from sf_kit import cli, kurs_szkolenia as ks
from sf_kit.api import BladAPI

KID = "bcdc5c71-1111-4a6a-9c55-2b8f1d2e3a4b"
OBRAZ = "data:image/png;base64," + "A" * 40000
SLAJDY = [  # celowo nie po kolei: numer bierze się z order_index
    {"id": "s3", "order_index": 2, "type": "content", "title": "Pierwsza pomoc",
     "blocks": [{"type": "image", "props": {"url": OBRAZ, "alt": "slajd 3"}},
                {"type": "markdown", "props": {"content": "- Sprawdź bezpieczeństwo\n- Zbadaj ofiarę\n- Krwotok"}}],
     "tekst_lektora": "Najpierw sprawdź, czy możesz bezpiecznie pomóc."},
    {"id": "s1", "order_index": 0, "type": "content", "title": "Wstęp",
     "blocks": [{"type": "hero", "props": {"title": "Szkolenie BHP", "subtitle": "wstępne"}}], "tekst_lektora": None},
    {"id": "s2", "order_index": 1, "type": "content", "title": "Nieznany blok",
     "blocks": [{"type": "nowy_typ", "props": {"opis": "tekst", "tlo": OBRAZ}}], "tekst_lektora": ""},
]
KURS = {"id": KID, "title": "Szkolenie wstępne BHP (Ergonomica)", "status": "published", "created_at": "2026-11-10T00:10:00Z",
        "updated_at": "2026-11-25T10:00:00Z", "zrodlo": {"typ": "plik", "nazwa": "bhp.pptx", "magic_ai": True},
        "slides": SLAJDY}


class Atrapa:
    def __init__(self):
        self.wolania: list = []
        self.pada = None
        self.lista = [{"id": KID, "title": KURS["title"], "status": "published"},
                      {"id": "212dcc22-2222-4a6a-9c55-2b8f1d2e3a4b", "title": "Prezentacja programu PowerPoint", "status": "draft"}]

    def kursy_szkolen(self):
        self.wolania.append(("lista",))
        if self.pada:
            raise self.pada
        return self.lista

    def kurs_szkolenia(self, kid):
        self.wolania.append(("kurs", kid))
        if self.pada:
            raise self.pada
        return KURS


class ZAtrapa(unittest.TestCase):
    def setUp(self):
        self._stare = (cli.konfiguracja.wczytaj, cli._klient)
        cli.konfiguracja.wczytaj = lambda: {}
        self.kl = Atrapa()
        cli._klient = lambda konf, args: self.kl

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient = self._stare

    def wolaj(self, kurs=KID, slajdy=None, json_=False):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = cli.polecenie_kurs(SimpleNamespace(kurs=kurs, slajdy=slajdy, json=json_))
        return kod, out.getvalue(), err.getvalue()


class TestKurs(ZAtrapa):
    def test_uuid_wprost_spis_w_kolejnosci(self):
        kod, out, _ = self.wolaj()
        self.assertEqual(kod, 0)
        self.assertEqual(self.kl.wolania, [("kurs", KID)], "UUID bez listy kursów")
        self.assertIn("slajdów: 3", out)
        self.assertIn("z pliku: bhp.pptx · Magic AI", out)
        self.assertLess(out.index("1. Wstęp"), out.index("2. Nieznany blok"))
        self.assertLess(out.index("2. Nieznany blok"), out.index("3. Pierwsza pomoc"))
        self.assertIn("3. Pierwsza pomoc  [content]  · lektor", out)

    def test_tytul_przez_liste_i_slajdy_z_tekstem(self):
        kod, out, _ = self.wolaj(kurs="wstępne bhp", slajdy="3,1,9")
        self.assertEqual(kod, 0)
        self.assertEqual(self.kl.wolania, [("lista",), ("kurs", KID)])
        self.assertIn("- Sprawdź bezpieczeństwo\n- Zbadaj ofiarę\n- Krwotok", out)
        self.assertIn("[tekst lektora]\nNajpierw sprawdź", out)
        self.assertIn("Szkolenie BHP\nwstępne", out)
        self.assertIn("[tekst lektora] brak", out)
        self.assertIn("slajd 9: NIE MA (kurs ma 3 slajdów)", out)
        self.assertLess(out.index("slajd 3:"), out.index("slajd 1:"), "kolejność z --slajdy")

    def test_nigdy_base64(self):
        for slajdy, j in ((None, False), ("1-3", False), (None, True), ("2,3", True)):
            with self.subTest(slajdy=slajdy, json=j):
                kod, out, _ = self.wolaj(slajdy=slajdy, json_=j)
                self.assertEqual(kod, 0)
                self.assertNotIn("base64", out)
                self.assertNotIn("AAAAAAAA", out)
        _, out, _ = self.wolaj(slajdy="2,3")
        self.assertIn("<obraz data: 39 KB>", out)
        self.assertIn("alt: slajd 3", out)

    def test_json_ksztalt(self):
        kod, out, _ = self.wolaj(slajdy="3,7", json_=True)
        d = json.loads(out)
        self.assertEqual((kod, d["liczba_slajdow"], d["poza_zakresem"]), (0, 3, [7]))
        self.assertEqual([s["numer"] for s in d["slajdy"]], [3])
        self.assertEqual(d["slajdy"][0]["tekst_lektora"], "Najpierw sprawdź, czy możesz bezpiecznie pomóc.")
        self.assertEqual(d["slajdy"][0]["bloki"][1], {"typ": "markdown", "tekst": "- Sprawdź bezpieczeństwo\n- Zbadaj ofiarę\n- Krwotok"})
        kod, out, _ = self.wolaj(json_=True)
        self.assertEqual(len(json.loads(out)["slajdy"]), 3, "bez --slajdy JSON ma wszystkie slajdy")

    def test_zle_wejscia_bez_zapytania_o_kurs(self):
        for slajdy in ("9;53", "0", "5-2", "a"):
            with self.subTest(slajdy=slajdy):
                self.kl.wolania.clear()
                kod, _, err = self.wolaj(slajdy=slajdy)
                self.assertEqual((kod, self.kl.wolania), (2, []))
        self.kl.lista.append({"id": "aaaaaaaa-3333-4a6a-9c55-2b8f1d2e3a4b", "title": "Szkolenie wstępne BHP (kopia)"})
        self.kl.wolania.clear()
        kod, _, err = self.wolaj(kurs="szkolenie wstępne")
        self.assertEqual((kod, self.kl.wolania), (2, [("lista",)]))
        self.assertIn("pasuje do 2 kursów", err)

    def test_brak_kursu_i_odmowy(self):
        kod, _, err = self.wolaj(kurs="nie ma takiego")
        self.assertEqual(kod, 1)
        self.assertIn("Nie ma kursu", err)
        kod, _, _ = self.wolaj(kurs="212dcc22")
        self.assertEqual((kod, self.kl.wolania[-1]), (0, ("kurs", "212dcc22-2222-4a6a-9c55-2b8f1d2e3a4b")), "początek id ≥ 8")
        self.kl.pada = BladAPI("Brak uprawnień", kod=403)
        kod, _, err = self.wolaj()
        self.assertEqual(kod, 1)
        self.assertIn("training:manage", err)
        self.kl.pada = BladAPI("Nie znaleziono", kod=404)
        kod, _, err = self.wolaj()
        self.assertEqual(kod, 1)
        self.assertIn("404", err)

    def test_klient_trasy_tylko_get_bez_play(self):
        from sf_kit.api import Klient
        wolania = []
        k = Klient.__new__(Klient)
        k._wywolaj = lambda metoda, sciezka, **kw: wolania.append((metoda, sciezka)) or ([] if "?" in sciezka else {})
        k.kursy_szkolen()
        k.kurs_szkolenia(KID)
        self.assertEqual(wolania, [("GET", "admin/training/courses?status=all"), ("GET", f"admin/training/courses/{KID}")])
        self.assertFalse(any("play" in s for _, s in wolania))

    def test_numery_slajdow(self):
        self.assertEqual(ks.numery_slajdow("9,53,54"), [9, 53, 54])
        self.assertEqual(ks.numery_slajdow("1-3, 2, 7"), [1, 2, 3, 7])
        self.assertIsNone(ks.numery_slajdow(None))
        with self.assertRaises(ks.ZleWejscie):
            ks.numery_slajdow("1-9999")


class ObrazWSrodkuTekstu(unittest.TestCase):
    """Bramka SF-776: base64 nie wychodzi też wtedy, gdy obraz siedzi w środku tekstu, a nie w polu `url`."""

    def test_markdown_html_i_nieznany_typ(self):
        from sf_kit import kurs_szkolenia as k
        d = "data:image/png;base64," + "QUJD" * 5000
        bloki = [{"type": "markdown", "props": {"content": f"Przed\n![x]({d})\npo"}},
                 {"type": "markdown", "props": {"content": f'<img src="{d}"> dalej'}},
                 {"type": "image", "props": {"url": d.replace("data:", "DATA:")}},
                 {"type": "nowy", "props": {"html": f'<p>a</p><img src="{d}">'}}]
        kurs = {"id": "x", "title": "T", "slides": [{"title": "s", "order_index": None, "blocks": bloki}]}
        for wyjscie in ("\n".join(k.linie(kurs, [1])), str(k.do_json(kurs, None))):
            self.assertNotIn("QUJDQUJD", wyjscie)
            self.assertEqual(wyjscie.count("<obraz data: 19 KB>"), 4)
        self.assertIn("po", k.tekst_bloku(bloki[0]))
        self.assertIn("dalej", k.tekst_bloku(bloki[1]))
        self.assertEqual(k.tekst_bloku({"type": "markdown", "props": {"content": "metadata: a, b"}}), "metadata: a, b")

    def test_tekst_lektora_w_wydruku_tez_bez_base64(self):
        from sf_kit import kurs_szkolenia as k
        d = "data:image/png;base64," + "QUJD" * 5000
        kurs = {"id": "x", "title": "T", "slides": [{"title": "s", "order_index": 0, "blocks": [],
                                                     "tekst_lektora": f"Zobacz ![x]({d}) i dalej"}]}
        wyjscie = "\n".join(k.linie(kurs, [1]))
        self.assertNotIn("QUJDQUJD", wyjscie)
        self.assertIn("Zobacz ![x](<obraz data: 19 KB>) i dalej", wyjscie)


if __name__ == "__main__":
    unittest.main()

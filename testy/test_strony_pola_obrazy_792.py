"""SF-792 / SF-793 — `sf-kit strony <serwis> pola --ustaw …` (PATCH /sites/{id}) i `obrazy` / `obraz-wgraj` (assets).

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost · Przykład: serwis `test-kita`, domeny zmyślone (przyklad.pl)

CZEGO PILNUJĘ
═════════════
1. pola: bez `--sprawa`, nieznane / podwójne pole, `publikacja_base` bez https://, `domena` ze ścieżką, zły UUID,
   `--ustaw` przy innej akcji → kod 2, ZERO żądań. `pola` bez `--ustaw` = odczyt.
2. pola: te same wartości (także ukośnik na końcu adresu, puste == null) → nic nie wysłane, kod 0, brak wpisu.
3. pola: brak prawa `administrowanie` w karcie → kod 1 bez PATCH, zdanie z `pages:admin`; 403 z SF → to samo zdanie.
4. pola: `--sucho` → bez PATCH i bez wpisu; zapis → plik „przed”, PATCH tylko z polami, które się zmieniają, odczyt po,
   wpis ze starą i nową wartością, „kiedy działa” i poleceniem cofnięcia (stara wartość, puste dla null); wpis pada → 3.
5. obraz-wgraj: brak pliku / nie obraz / SVG / > 10 MB / alt > 300 → kod 2, zero żądań. `--sucho` liczy id (sha256[:32])
   i mówi, czy plik już jest. Brak prawa `redagowanie` → 1 bez POST. 413/503/403 → kod 1 i zdanie.
6. obraz-wgraj: POST multipart na `sites/{id}/assets` z polem pliku `plik` i `alt`; wynik z `asset:<id>`;
   `--sprawa` opcjonalne (z nim wpis, bez — żaden).
7. Wpis w `sf-kit pomoc` dla obu tematów.
"""
import contextlib
import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from sf_kit import cli, przeglad, strony_modul as sm
from sf_kit.api import BladAPI, Klient

SID = "56860bd2-8bab-480a-92ea-484abfd6b16a"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 40
SVG = b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg"></svg>'


def karta(**kw):
    k = {"id": SID, "slug": "test-kita", "nazwa": "Test Kita", "domena": None, "tryb": "kompozytor",
         "publikacja_base": "https://strony.example.test/test-kita/", "repo_url": None, "repo_ref": None,
         "status": "aktywny", "deck_id": None, "project_id": None, "style_version_id": None,
         "moje_uprawnienia": {"czytanie": True, "redagowanie": True, "administrowanie": True}}
    k.update(kw)
    return k


class Atrapa:
    def __init__(self):
        self.karta = karta()
        self.obrazy: list = []
        self.wolania: list = []
        self.wpisy: list = []
        self.pada = None
        self.wpis_pada = None

    def strony(self):
        return [{"id": SID, "slug": "test-kita", "nazwa": "Test Kita", "domena": None}]

    def odczyt_serwisu(self, site_id, pod=""):
        self.wolania.append(("GET", pod))
        if pod == "assets":
            return {"razem": len(self.obrazy), "assets": json.loads(json.dumps(self.obrazy))}
        return json.loads(json.dumps(self.karta))

    def zmien_pola_serwisu(self, site_id, zmiany):
        self.wolania.append(("PATCH", dict(zmiany)))
        if self.pada:
            raise self.pada
        self.karta.update(zmiany)
        return dict(self.karta)

    def wgraj_obraz_serwisu(self, site_id, plik, *, alt=""):
        self.wolania.append(("POST", Path(plik).name, alt))
        if self.pada:
            raise self.pada
        aid = hashlib.sha256(Path(plik).read_bytes()).hexdigest()[:32]
        a = {"id": aid, "url": f"/api/v1/sites/{SID}/assets/{aid}/file", "alt": alt, "width": 2172, "height": 724,
             "bytes": 242000, "mime": "image/webp", "nazwa_pliku": Path(plik).name,
             "sciezka_publikacji": f"/assets/img/{aid}.webp",
             "warianty": [{"szerokosc": 480, "szerokosc_pliku": 480, "sciezka_publikacji": f"/assets/img/w480/{aid}.webp"}]}
        byl = next((o for o in self.obrazy if o["id"] == aid), None)
        if byl:
            return dict(byl)          # jak SF: ten sam plik = ten sam obraz, opis bez zmian (200)
        self.obrazy.append(a)
        return a

    def wpis(self, ticket_id, tresc, **kw):
        if self.wpis_pada:
            raise self.wpis_pada
        self.wpisy.append((ticket_id, tresc))


class ZAtrapa(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._cwd = os.getcwd()
        os.chdir(self._tmp.name)
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_i_organizacja, cli.asystent.znajdz_sprawe)
        cli.konfiguracja.wczytaj = lambda: SimpleNamespace(adres="https://sf.test")
        self.kl = Atrapa()
        cli._klient_i_organizacja = lambda konf, args: (self.kl, SimpleNamespace(slug="advertpro-co"))
        cli.asystent.znajdz_sprawe = lambda kl, nr: {"id": "t-9", "ticket_prefix": "ABC", "ticket_number": 9}

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient_i_organizacja, cli.asystent.znajdz_sprawe = self._stare
        os.chdir(self._cwd)
        self._tmp.cleanup()

    def plik(self, nazwa, bajty) -> str:
        p = Path(self._tmp.name) / nazwa
        p.write_bytes(bajty)
        return str(p)

    def wolaj(self, *poz, **kw):
        a = dict(serwis="test-kita", akcja=None, cel=None, statystyki=False, do=None, json=False, org=None, z=None,
                 notatka=None, wersja=None, sprawa=None, o=None, potwierdzam=False, sucho=False, czekaj_s=60,
                 ustaw=None, alt=None)
        a.update(dict(zip(("akcja", "cel"), poz)))
        a.update(kw)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = cli.polecenie_strony(SimpleNamespace(**a))
        return kod, out.getvalue(), err.getvalue()

    def zapisy(self):
        return [w for w in self.kl.wolania if w[0] in ("PATCH", "POST")]


class TestPolaWejscie(ZAtrapa):
    def test_zle_wejscie_zero_zadan(self):
        przypadki = (
            ({"ustaw": ["domena=przyklad.pl"]}, "--sprawa"),
            ({"ustaw": ["kolor=zielony"], "sprawa": "A-9"}, "nie znam pola"),
            ({"ustaw": ["domena=a.pl", "domena=b.pl"], "sprawa": "A-9"}, "dwa razy"),
            ({"ustaw": ["domena"], "sprawa": "A-9"}, "pole=wartość"),
            ({"ustaw": ["publikacja_base=przyklad.pl"], "sprawa": "A-9"}, "https://"),
            ({"ustaw": ["domena=https://przyklad.pl/sklep/"], "sprawa": "A-9"}, "bez ścieżki"),
            ({"ustaw": ["deck_id=abc"], "sprawa": "A-9"}, "UUID"),
        )
        for kw, fraza in przypadki:
            with self.subTest(kw=kw):
                self.kl.wolania.clear()
                kod, _, err = self.wolaj("pola", **kw)
                self.assertEqual(kod, 2, err)
                self.assertIn(fraza, err)
                self.assertEqual(self.kl.wolania, [])

    def test_ustaw_przy_innej_akcji_i_alt_przy_innej(self):
        kod, _, err = self.wolaj("manifest", ustaw=["domena=przyklad.pl"])
        self.assertEqual((kod, self.kl.wolania), (2, []))
        self.assertIn("--ustaw tylko z akcją pola", err)
        kod, _, err = self.wolaj("obrazy", alt="opis")
        self.assertEqual((kod, self.kl.wolania), (2, []))
        self.assertIn("--alt tylko z akcją obraz-wgraj", err)

    def test_pola_bez_ustaw_to_odczyt(self):
        kod, out, _ = self.wolaj("pola")
        self.assertEqual((kod, self.zapisy()), (0, []))
        self.assertIn("publikacja_base", out)
        self.assertIn("https://strony.example.test/test-kita/", out)
        self.assertIn("pages:admin — Twoje: tak", out)


class TestPolaLatkaBramki(unittest.TestCase):
    """Bramka 31.12 na prawdziwym SF: pusta nazwa kasowała nazwę, zły tryb/status dawał 500 z radą „odczekaj”."""

    def test_pusta_nazwa_i_zly_tryb_albo_status_odrzucone_przed_zadaniem(self):
        from sf_kit import strony_modul as sm
        for zle in ("nazwa=", "nazwa=  ", "tryb=", "tryb=podpieta", "status=", "status=xyz"):
            with self.subTest(zle), self.assertRaises(sm.ZleWejscie):
                sm.wczytaj_ustawienia_pol([zle])
        for ok in ("tryb=obca", "status=wstrzymana", "nazwa=Nowa"):
            self.assertEqual(len(sm.wczytaj_ustawienia_pol([ok])), 1)

    def test_canonical_nie_zalezy_od_publikacja_base(self):
        from pathlib import Path
        from sf_kit import strony_modul as sm
        self.assertIn("idą z manifestu, nie stąd", sm.POLA_SERWISU["publikacja_base"])
        agent = (Path(__file__).resolve().parents[1] / "AGENT.md").read_text(encoding="utf-8")
        self.assertIn("`canonical`, `og:url` i mapa strony NIE zależą od tego pola", agent)


class TestPolaZapis(ZAtrapa):
    def test_bez_zmian_nic_nie_wysyla(self):
        self.kl.karta["domena"] = "przyklad.pl"
        kod, out, _ = self.wolaj("pola", ustaw=["publikacja_base=https://strony.example.test/test-kita",
                                                "domena=PRZYKLAD.pl", "repo_ref="], sprawa="A-9")
        self.assertEqual((kod, self.zapisy(), self.kl.wpisy), (0, [], []))
        self.assertIn("nic nie wysyłam", out)

    def test_brak_prawa_administrowania_bez_zadania(self):
        self.kl.karta["moje_uprawnienia"] = {"czytanie": True, "redagowanie": True, "administrowanie": False}
        kod, _, err = self.wolaj("pola", ustaw=["domena=przyklad.pl"], sprawa="A-9")
        self.assertEqual((kod, self.zapisy(), self.kl.wpisy), (1, [], []))
        self.assertIn("pages:admin", err)
        self.assertIn("advertpro-co", err)
        self.assertIn("właściciel Organizacji", err)

    def test_403_z_sf_to_samo_zdanie(self):
        self.kl.karta.pop("moje_uprawnienia")         # starszy SF bez pola: Kit pyta SF i tłumaczy 403
        self.kl.pada = BladAPI("forbidden", kod=403)
        kod, _, err = self.wolaj("pola", ustaw=["domena=przyklad.pl"], sprawa="A-9")
        self.assertEqual((kod, self.kl.wpisy), (1, []))
        self.assertIn("Brak uprawnienia pages:admin", err)

    def test_422_kod_1(self):
        self.kl.pada = BladAPI("zła wartość", kod=422)
        kod, _, err = self.wolaj("pola", ustaw=["repo_url=xyz"], sprawa="A-9")
        self.assertEqual((kod, self.kl.wpisy), (1, []))
        self.assertIn("SF odrzucił wartość (422)", err)

    def test_sucho(self):
        kod, out, _ = self.wolaj("pola", ustaw=["domena=przyklad.pl"], sprawa="A-9", sucho=True)
        self.assertEqual((kod, self.zapisy(), self.kl.wpisy), (0, [], []))
        self.assertIn('"domena": "przyklad.pl"', out)
        self.assertIn("Na sucho — nic nie zapisałem", out)
        self.assertEqual(list(Path(self._tmp.name).glob("strony-*")), [])

    def test_zapis_tylko_zmienione_slad_i_cofniecie(self):
        kod, out, _ = self.wolaj("pola", ustaw=["publikacja_base=https://przyklad.pl/", "domena=przyklad.pl",
                                                "nazwa=Test Kita"], sprawa="A-9")
        self.assertEqual(kod, 0)
        self.assertEqual(self.zapisy(), [("PATCH", {"publikacja_base": "https://przyklad.pl/",
                                                     "domena": "przyklad.pl"})])
        self.assertEqual(self.kl.wolania[-1], ("GET", ""))          # odczyt skutku po zapisie
        przed = list(Path(self._tmp.name).glob("strony-test-kita-przed-pola-*.json"))
        self.assertEqual(len(przed), 1)
        self.assertEqual(json.loads(przed[0].read_text())["publikacja_base"], "https://strony.example.test/test-kita/")
        (_, tresc), = self.kl.wpisy
        self.assertIn("`publikacja_base`: `https://strony.example.test/test-kita/` → `https://przyklad.pl/`", tresc)
        self.assertIn("`domena`: (puste) → `przyklad.pl`", tresc)
        self.assertIn("robots.txt", tresc)
        self.assertIn("--ustaw publikacja_base=https://strony.example.test/test-kita/ --ustaw domena=", tresc)
        self.assertNotIn("nazwa", tresc.split("**Jak cofnąć**")[1])
        self.assertIn("Jak cofnąć:", out)

    def test_cofniecie_cytuje_wartosc_ze_spacja(self):
        self.kl.karta["nazwa"] = "Stara Nazwa"
        self.wolaj("pola", ustaw=["nazwa=Nowa"], sprawa="A-9")
        (_, tresc), = self.kl.wpisy
        self.assertIn("--ustaw 'nazwa=Stara Nazwa'", tresc)

    def test_uuid_puste_to_null(self):
        self.kl.karta["deck_id"] = "11111111-2222-3333-4444-555555555555"
        kod, _, _ = self.wolaj("pola", ustaw=["deck_id="], sprawa="A-9")
        self.assertEqual((kod, self.zapisy()), (0, [("PATCH", {"deck_id": None})]))

    def test_wpis_pada_kod_3(self):
        self.kl.wpis_pada = BladAPI("brak", kod=500)
        kod, _, err = self.wolaj("pola", ustaw=["domena=przyklad.pl"], sprawa="A-9")
        self.assertEqual(kod, 3)
        self.assertIn("zmiana JEST", err)


class TestObrazy(ZAtrapa):
    def test_zle_wejscie_zero_zadan(self):
        duzy = self.plik("duzy.png", PNG + b"\x00" * (10 * 1024 * 1024))
        przypadki = ((("obraz-wgraj",), {}, "podaj plik"),
                     (("obraz-wgraj", "nie-ma.webp"), {}, "Nie ma pliku"),
                     (("obraz-wgraj", self.plik("a.webp", b"to nie obraz")), {}, "JPEG, PNG, WEBP albo GIF"),
                     (("obraz-wgraj", self.plik("a.svg", SVG)), {}, "SVG"),
                     (("obraz-wgraj", duzy), {}, "10 MB"),
                     (("obraz-wgraj", self.plik("b.webp", WEBP)), {"alt": "x" * 301}, "300"))
        for poz, kw, fraza in przypadki:
            with self.subTest(poz=poz[-1]):
                self.kl.wolania.clear()
                kod, _, err = self.wolaj(*poz, **kw)
                self.assertEqual(kod, 2, err)
                self.assertIn(fraza, err)
                self.assertEqual(self.kl.wolania, [])

    def test_sucho_liczy_id_i_mowi_czy_jest(self):
        p = self.plik("baner.webp", WEBP)
        aid = hashlib.sha256(WEBP).hexdigest()[:32]
        kod, out, _ = self.wolaj("obraz-wgraj", p, alt="Baner", sucho=True)
        self.assertEqual((kod, self.zapisy()), (0, []))
        self.assertIn(f"asset:{aid}", out)
        self.assertNotIn("JUŻ jest", out)
        self.kl.obrazy.append({"id": aid, "alt": "Baner"})
        kod, out, _ = self.wolaj("obraz-wgraj", p, alt="Baner", sucho=True)
        self.assertIn("JUŻ jest", out)

    def test_brak_prawa_redagowania(self):
        self.kl.karta["moje_uprawnienia"] = {"czytanie": True, "redagowanie": False, "administrowanie": False}
        kod, _, err = self.wolaj("obraz-wgraj", self.plik("b.webp", WEBP), alt="Baner")
        self.assertEqual((kod, self.zapisy()), (1, []))
        self.assertIn("pages:write", err)

    def test_bledy_sf(self):
        for kod_sf, fraza in ((403, "pages:write"), (413, "za duży"), (503, "składowisko"), (500, "SF odmówił (500)")):
            with self.subTest(kod=kod_sf):
                self.kl.pada = BladAPI("x", kod=kod_sf)
                kod, _, err = self.wolaj("obraz-wgraj", self.plik("b.webp", WEBP), alt="Baner")
                self.assertEqual(kod, 1)
                self.assertIn(fraza, err)

    def test_wgranie_bez_sprawy_bez_wpisu(self):
        kod, out, err = self.wolaj("obraz-wgraj", self.plik("baner.webp", WEBP), alt="Nowy salon")
        aid = hashlib.sha256(WEBP).hexdigest()[:32]
        self.assertEqual(kod, 0, err)
        self.assertEqual(self.zapisy(), [("POST", "baner.webp", "Nowy salon")])
        self.assertIn(f"asset:{aid}", out)
        self.assertIn(f"/assets/img/w480/{aid}.webp", out)
        self.assertIn("✓ Wgrany.", out)
        self.assertEqual(self.kl.wpisy, [])

    def test_wgranie_ze_sprawa_i_powtorka(self):
        p = self.plik("baner.webp", WEBP)
        kod, _, _ = self.wolaj("obraz-wgraj", p, alt="Nowy salon", sprawa="A-9")
        self.assertEqual(kod, 0)
        (_, tresc), = self.kl.wpisy
        self.assertIn("wgrany nowy obraz", tresc)
        self.assertIn("asset:", tresc)
        kod, out, _ = self.wolaj("obraz-wgraj", p, alt="Nowy salon")
        self.assertIn("już był", out)
        self.assertEqual(len(self.kl.obrazy), 1)

    def test_bez_alt_ostrzezenie(self):
        kod, _, err = self.wolaj("obraz-wgraj", self.plik("b.png", PNG))
        self.assertEqual(kod, 0)
        self.assertIn("bez opisu", err)

    def test_lista(self):
        self.wolaj("obraz-wgraj", self.plik("baner.webp", WEBP), alt="Nowy salon")
        kod, out, _ = self.wolaj("obrazy")
        self.assertEqual(kod, 0)
        self.assertIn("Nowy salon", out)
        self.assertIn("Obrazów: 1", out)
        self.kl.obrazy.clear()
        kod, out, _ = self.wolaj("obrazy")
        self.assertIn("nie ma wgranych obrazów", out)


class TestKlient(unittest.TestCase):
    def test_trasy_i_multipart(self):
        kl = Klient.__new__(Klient)
        wolania = []
        kl._wywolaj = lambda metoda, sciezka, **kw: wolania.append((metoda, sciezka, kw.get("cialo"))) or {"id": SID}
        kl._wywolaj_surowo = lambda metoda, sciezka, *, dane, typ_tresci: (
            wolania.append((metoda, sciezka, dane, typ_tresci)) or {"id": "x"})
        kl._sites = lambda sid, pod: Klient._sites(kl, sid, pod)
        kl.zmien_pola_serwisu(SID, {"domena": "przyklad.pl"})
        self.assertEqual(wolania[0], ("PATCH", f"sites/{SID}", {"domena": "przyklad.pl"}))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "baner.webp"
            p.write_bytes(WEBP)
            kl.wgraj_obraz_serwisu(SID, p, alt="Opis ąę")
        metoda, sciezka, dane, typ = wolania[1]
        self.assertEqual((metoda, sciezka), ("POST", f"sites/{SID}/assets"))
        self.assertTrue(typ.startswith("multipart/form-data; boundary="))
        self.assertIn(b'name="plik"; filename="baner.webp"', dane)
        self.assertIn('name="alt"\r\n\r\nOpis ąę'.encode("utf-8"), dane)
        self.assertIn(WEBP, dane)


class TestUwagiBramki(ZAtrapa):
    """Uwagi bramki 31.12 (nie warunki): fałszywy alarm sekretu w śladzie Stron i pominięty po cichu nowy --alt."""

    def test_slad_obrazu_i_pol_bez_falszywego_alarmu(self):
        from sf_kit import sekrety
        p = self.plik("baner.webp", WEBP)
        self.wolaj("obraz-wgraj", p, alt="Nowy salon", sprawa="A-9")
        self.wolaj("pola", ustaw=["domena=przyklad.pl"], sprawa="A-9")
        self.assertEqual(len(self.kl.wpisy), 2)
        for _, tresc in self.kl.wpisy:
            self.assertEqual(sekrety.fragmenty_z_sekretem(tresc), [], tresc)
        self.assertEqual(sekrety.fragmenty_z_sekretem(
            "Stan: `/Users/jan/strony-salon-przyklad-przed-pola-20261231T101010Z.json`"), [])
        for nazwa in ("strony-mg4-lodz-przed-pola-20261231T101010Z.json",
                      "strony-k5a1b2c3-cofnij-zgody-teksty-20261231T101010Z.json"):
            with self.subTest(nazwa=nazwa):
                self.assertEqual(sekrety.maskuj(f"Stan: `/tmp/{nazwa}`"), f"Stan: `/tmp/{nazwa}`")
        for sciezka in ("katalog Users/jan/plik.txt", "plik /home/user/docs/plik.txt", r"C:\Users\jan\plik.txt"):
            with self.subTest(sciezka=sciezka):
                self.assertEqual(sekrety.maskuj(sciezka), sciezka)

    def test_prawdziwe_sekrety_dalej_maskowane(self):
        from sf_kit import sekrety
        h = hashlib.sha256(b"x").hexdigest()[:32]
        for t in (f"token {h}", f"asset:{h}0", "asset:A8f3k2L9q0Zx7Yt5Wm1Np4Rs6Uv8Bc2D", f"wartość {h}",
                  f"/assets/img/{hashlib.sha256(b'y').hexdigest()[:40]}", "login jan / Tajne123", "user jan/Tajne1",
                  "https://sklep.example/login jan / Tajne123", "panel /user: jan / Tajne123", f"https://x.example/img/w320/{h}",
                  "strony-A8f3k2L9q0Zx7Yt5Wm1Np4Rs6Uv8Bc2D-przed-pola-20261231T101010Z",
                  f"wynik:{h}", f"start:{h}",
                  f"strony-{h}-przed-pola-20261231T101010Z",
                  "strony-mg4-przed-pola-20261231T101010Z-A8f3k2L9q0Zx7Yt5"):
            with self.subTest(t=t):
                self.assertIn("[sekret]", sekrety.maskuj(t))

    def test_alt_pominiety_mowi_wprost(self):
        p = self.plik("baner.webp", WEBP)
        self.wolaj("obraz-wgraj", p, alt="Stary opis")
        kod, _, err = self.wolaj("obraz-wgraj", p, alt="Nowy opis")
        self.assertEqual(kod, 0)
        self.assertIn("nowy --alt pominięty", err)
        self.assertIn("Stary opis", err)
        kod, _, err = self.wolaj("obraz-wgraj", p, alt="Stary opis")
        self.assertNotIn("pominięty", err)


class TestModul(unittest.TestCase):
    def test_id_jak_w_sf(self):
        self.assertEqual(sm.id_obrazu(b"abc"), hashlib.sha256(b"abc").hexdigest()[:32])

    def test_rozpoznanie_formatow(self):
        self.assertEqual(sm.rozpoznaj_obraz(b"\xff\xd8\xff\xe0" + b"\x00" * 8), "JPEG")
        self.assertEqual(sm.rozpoznaj_obraz(PNG), "PNG")
        self.assertEqual(sm.rozpoznaj_obraz(WEBP), "WEBP")
        self.assertEqual(sm.rozpoznaj_obraz(b"GIF89a" + b"\x00" * 8), "GIF")
        with self.assertRaises(sm.ZleWejscie):
            sm.rozpoznaj_obraz(b"RIFF\x00\x00\x00\x00WAVE")

    def test_pomoc_ma_oba_tematy(self):
        agent_md = przeglad.czytaj_agent_md(Path(cli.__file__).resolve().parents[1] / "AGENT.md")
        for temat, fraza in (("Pola serwisu", "--ustaw publikacja_base="), ("Obrazy w zasobach", "obraz-wgraj")):
            with self.subTest(temat=temat):
                self.assertIn(fraza, "\n".join(tresc for _, tresc in przeglad.temat(agent_md, temat)))


if __name__ == "__main__":
    unittest.main()

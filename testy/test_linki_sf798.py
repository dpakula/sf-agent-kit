"""SF-798 (objaw) / SF-580 (zasada): Kit SPRAWDZA linki do SalesForge i nie składa adresów ze wzoru.

v1.0.0 (02.01.2027) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
═════════════
1. `linki.adresy`: wyłapuje adresy `…/tickets/…` bazy i hostów z „forge”, bez interpunkcji na końcu, bez dubli.
2. `linki.sprawdz`: dobry link = ok; kotwica z id bloku osi = błąd + właściwe id wpisu; brak/zła `?org=`, obca domena,
   `?q=`, niepełny uuid = błąd; SF nie odpowiada = `sprawdzone: False`, bez blokady. W wyniku nie ma złożonego adresu.
3. `_wpis_do_linku`: pełny uuid = jedno żądanie do rdzenia bloków (id wpisu z id bloku osi), inna sprawa / zdarzenie
   bez wpisu / 404 = błąd bez przejścia osi.
4. `sf-kit link --sprawdz`: kod 1 przy złym linku, 0 przy dobrych i bez linków, 5 gdy SF milczy.
5. `sf-kit link <sprawa> [--wpis|--blok]`: adres WYŁĄCZNIE z API linków SF (`GET linki/<rodzaj>/<id>`, pole `link`);
   trasy nie ma (404) = kod 3 z identyfikatorami i bez adresu.
"""
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, linki  # noqa: E402
from sf_kit.api import BladAPI, BrakOdpowiedzi  # noqa: E402

BAZA = "https://sales-forge.pl"
S = "33aa8bee-d519-48d7-9213-0f61dfc58da6"
ORG = "289cef06-b8b9-4a0c-967f-2533b08e82c4"
WPIS = "a6af4891-1336-4c05-81e7-92be2e60e799"
BLOK_OSI = "1555b1b6-d077-4747-a54d-84874a666e78"
BLOK = "ee524a02-b6d8-4731-9c9d-06318be4ffcf"
BOX = "0b0c5f6e-1111-4222-8333-444455556666"


def karta_ok(kl, sid, org):
    return {"id": sid, "tenant_id": ORG, "ticket_prefix": "ADVERTPR", "ticket_number": 1775}


def wpis_natywny(kl, sid, w):
    if w in (WPIS, BLOK_OSI):
        return WPIS
    raise ValueError("nie ma wpisu")


def sprawdz(adres, karta=karta_ok, wpis=wpis_natywny):
    return linki.sprawdz(SimpleNamespace(tozsamosc_odpowiedz={}), adres, baza=BAZA, karta_sprawy=karta, wpis_natywny=wpis)


class TestAdresy(unittest.TestCase):
    def test_wylapywanie(self):
        t = (f"Zobacz {BAZA}/tickets/{S}?org={ORG}#wpis-{WPIS}. I jeszcze ({BAZA}/tickets/{S}?org={ORG}#wpis-{WPIS}) "
             f"oraz https://salesforge.dpakula.pl/tickets/x?q=1, a https://example.com/tickets/1 nie.")
        self.assertEqual(linki.adresy(t, BAZA), [f"{BAZA}/tickets/{S}?org={ORG}#wpis-{WPIS}",
                                                 "https://salesforge.dpakula.pl/tickets/x?q=1"])


class TestSprawdz(unittest.TestCase):
    def test_dobry(self):
        w = sprawdz(f"{BAZA}/tickets/{S}?org={ORG}#wpis-{WPIS}")
        self.assertTrue(w["ok"])
        self.assertEqual(w["bledy"], [])

    def test_id_bloku_osi_zamiast_wpisu(self):
        w = sprawdz(f"{BAZA}/tickets/{S}?org={ORG}#wpis-{BLOK_OSI}")
        self.assertFalse(w["ok"])
        self.assertIn("to nie id WPISU", w["bledy"][0])
        self.assertEqual(w["wlasciwe"], {"org_sprawy": ORG, "wpis_id": WPIS})
        self.assertNotIn("poprawny", w, "Kit nie składa adresu (SF-580)")

    def test_kotwica_bez_wpisu(self):
        w = sprawdz(f"{BAZA}/tickets/{S}?org={ORG}#wpis-{'0' * 8}-0000-4000-8000-{'0' * 12}")
        self.assertFalse(w["ok"])
        self.assertIn("nie wskazuje wpisu", w["bledy"][0])

    def test_brak_i_zla_org(self):
        w = sprawdz(f"{BAZA}/tickets/{S}")
        self.assertIn("brak ?org=", w["bledy"][0])
        self.assertEqual(w["wlasciwe"], {"org_sprawy": ORG})
        inna = "11111111-1111-4111-8111-111111111111"
        self.assertTrue(any("to nie Organizacja" in b for b in sprawdz(f"{BAZA}/tickets/{S}?org={inna}")["bledy"]))

    def test_domena_q_i_uuid(self):
        w = sprawdz("https://salesforge.dpakula.pl/tickets/1775?q=abc")
        self.assertFalse(w["ok"])
        self.assertEqual(len(w["bledy"]), 4)

    def test_sf_milczy_nie_blokuje(self):
        def milczy(*a):
            raise BrakOdpowiedzi("brak sieci")
        w = sprawdz(f"{BAZA}/tickets/{S}?org={ORG}#wpis-{WPIS}", karta=milczy)
        self.assertTrue(w["ok"])
        self.assertFalse(w["sprawdzone"])

    def test_sprawa_niedostepna(self):
        def brak(*a):
            raise BladAPI("nie ma", kod=404)
        self.assertFalse(sprawdz(f"{BAZA}/tickets/{S}?org={ORG}", karta=brak)["ok"])


    def test_awaria_sf_to_nie_zly_link(self):
        """502 przy restarcie SF, limit albo brak połączenia: nie sprawdzono, a nie „sprawy nie ma” (hak by zablokował)."""
        adres = f"{BAZA}/tickets/{S}?org={ORG}#wpis-{WPIS}"
        for kod in (401, 429, 500, 502, 503, None):
            def awaria(*a, kod=kod):
                raise BladAPI("awaria", kod=kod)
            for gdzie in ({"karta": awaria}, {"wpis": awaria}):
                with self.subTest(kod=kod, gdzie=list(gdzie)):
                    w = sprawdz(adres, **gdzie)
                    self.assertEqual((w["ok"], w["sprawdzone"]), (True, False), w)

    def test_kotwice_i_numer_bloku_obslugiwane_przez_sf(self):
        for koniec in ("#zalaczniki", "#pelny-opis", f"#zalacznik-{WPIS}", f"#box-{BLOK}", "#blok-142", "&blok=142", f"&blok={BLOK}"):
            with self.subTest(koniec=koniec):
                w = sprawdz(f"{BAZA}/tickets/{S}?org={ORG}{koniec}")
                self.assertTrue(w["ok"], w)
        for zly in ("#cokolwiek", "&blok=abc", "#zalacznik-1"):
            self.assertFalse(sprawdz(f"{BAZA}/tickets/{S}?org={ORG}{zly}")["ok"], zly)


class TestRdzen(unittest.TestCase):
    def test_organizacja_sprawy_jedna_lekka_trasa(self):
        kl = mock.Mock(organizacja="inna-org")
        kl._wywolaj.return_value = {"tenant_id": ORG, "name": "x"}
        k = cli._karta_do_linku(kl, S, None)
        kl._wywolaj.assert_called_once_with("GET", f"tickets/{S}/tenant")
        kl.w_organizacji.assert_called_once_with(ORG)
        self.assertEqual((k["tenant_id"], k["_klient"]), (ORG, kl.w_organizacji.return_value))
        kl = mock.Mock(organizacja="inna-org")                 # `?org=` z linku: pytamy w TEJ Organizacji
        kl.w_organizacji.return_value._wywolaj.return_value = {"tenant_id": ORG}
        k = cli._karta_do_linku(kl, S, ORG)
        kl._wywolaj.assert_not_called()
        kl.w_organizacji.assert_called_once_with(ORG)
        self.assertIs(k["_klient"], kl.w_organizacji.return_value)

    def _kl(self, **b):
        kl = mock.Mock()
        kl.blok.return_value = b
        return kl

    def test_id_bloku_osi_daje_id_wpisu(self):
        kl = self._kl(natywny_id=WPIS, kotwica_id=S)
        self.assertEqual(cli._wpis_do_linku(kl, S, BLOK_OSI), WPIS)
        kl.blok.assert_called_once_with(BLOK_OSI)

    def test_inna_sprawa_i_zdarzenie(self):
        with self.assertRaisesRegex(ValueError, "INNEJ sprawy"):
            cli._wpis_do_linku(self._kl(natywny_id=WPIS, kotwica_id=BLOK), S, BLOK_OSI)
        with self.assertRaisesRegex(ValueError, "bez własnego wpisu"):
            cli._wpis_do_linku(self._kl(natywny_id=None, kotwica_id=S), S, BLOK_OSI)

    def test_404_to_brak_bez_przejscia_osi(self):
        kl = mock.Mock()
        kl.blok.side_effect = BladAPI("nie ma", kod=404)
        with mock.patch.object(cli, "_wpis_albo_blok") as wolne, self.assertRaises(ValueError):
            cli._wpis_do_linku(kl, S, BLOK_OSI)
        wolne.assert_not_called()


class TestPolecenie(unittest.TestCase):
    def _wolaj(self, argv, stdin="", trasa=None):
        klient = mock.Mock(organizacja=ORG)
        klient.w_organizacji.return_value = klient
        klient.bloki_konsoli.return_value = {"pozycje": [{"numer": "#3933", "blok_id": BLOK, "box_id": BOX}]}
        klient._wywolaj.side_effect = trasa or BladAPI("Not Found", kod=404)
        out, err = io.StringIO(), io.StringIO()
        args = cli.zbuduj_parser().parse_args(argv)
        with mock.patch.object(cli, "_klient", return_value=klient), \
                mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(adres=BAZA)), \
                mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=({"id": S}, "")), \
                mock.patch.object(cli, "_karta_do_linku", side_effect=lambda kl, sid, org: {**karta_ok(kl, sid, org), "_klient": kl}), \
                mock.patch.object(cli, "_wpis_do_linku", side_effect=wpis_natywny), \
                mock.patch("sys.stdin", io.StringIO(stdin)), redirect_stdout(out), redirect_stderr(err):
            kod = args.funkcja(args)
        return kod, out.getvalue().strip(), err.getvalue(), klient

    def test_bez_trasy_kod_3_i_bez_adresu(self):
        kod, out, err, _ = self._wolaj(["link", "ADVERTPR-1775", "--wpis", BLOK_OSI])
        self.assertEqual((kod, out), (3, ""))
        self.assertIn("linku nie składam", err)
        self.assertIn(WPIS, err)
        self.assertNotIn("http", err)

    def test_adres_tylko_z_api_linkow(self):
        def trasa(metoda, sciezka, **kw):
            return {"link": f"{BAZA}/l/w/{WPIS}"}
        kod, out, _, kl = self._wolaj(["link", "ADVERTPR-1775", "--wpis", BLOK_OSI], trasa=trasa)
        self.assertEqual((kod, out), (0, f"{BAZA}/l/w/{WPIS}"))
        kl._wywolaj.assert_called_once_with("GET", f"linki/w/{WPIS}")
        kod, out, _, kl = self._wolaj(["link", "ADVERTPR-1775", "--blok", "#3933"], trasa=trasa)
        kl._wywolaj.assert_called_once_with("GET", f"linki/b/{BOX}")

    def test_stan_inny_niz_ok_nie_daje_linku(self):
        for stan in ("niedostepne", "wpis_niewidoczny", "nie_na_tej_sprawie"):
            kod, out, err, _ = self._wolaj(["link", "ADVERTPR-1775", "--wpis", BLOK_OSI],
                                           trasa=lambda *a, stan=stan, **k: {"stan": stan, "link": f"{BAZA}/l/w/{WPIS}"})
            self.assertEqual((kod, out), (1, ""))
            self.assertIn(stan, err)

    def test_api_bez_pola_link_to_blad(self):
        kod, out, err, _ = self._wolaj(["link", "ADVERTPR-1775"], trasa=lambda *a, **k: {})
        self.assertEqual((kod, out), (1, ""))

    def test_sprawdz_kody(self):
        zly = f"{BAZA}/tickets/{S}?org={ORG}#wpis-{BLOK_OSI}"
        dobry = f"{BAZA}/tickets/{S}?org={ORG}#wpis-{WPIS}"
        kod, out, _, _ = self._wolaj(["link", "--sprawdz", "-", "--json"], stdin=f"a {zly} b {dobry}")
        self.assertEqual(kod, 1)
        self.assertEqual([a["ok"] for a in json.loads(out)["adresy"]], [False, True])
        self.assertEqual(self._wolaj(["link", "--sprawdz", "-"], stdin=dobry)[0], 0)
        self.assertEqual(self._wolaj(["link", "--sprawdz", "-"], stdin="bez linków")[0], 0)


if __name__ == "__main__":
    unittest.main()

"""SF-7 E2 (0.25.59): bramka obietnic w trybie OSTRZEGANIA — przed wysłaniem, `--bez-obietnicy`, wymienne reguły.

Decyzja progów (wpis 9df72de7 na sprawie toru): blokada obietnicy bez terminu nie przechodzi progu fałszywych < 5 %,
więc E2 ostrzega i niczego nie zatrzymuje. Te testy pilnują, że:
1. flota domyślnie `cien` (od 0.25.90; do 0.25.89 `ostrzegaj`), asystent klienta `wylaczona`;
2. ostrzeżenie pada PRZED wysłaniem i tylko dla obietnicy bez terminu; wiadomość wychodzi zawsze;
3. `--bez-obietnicy` zapisuje fałszywe alarmy w śladzie i nie zakłada zadań-bramek;
4. reguły wczytuje się z pliku (interfejs `wykryj` + `terminy`), błąd = wbudowane (od 0.25.90 v16.1).
Mechanizm E2 sprawdzamy na v14 (zdanie bez terminu v14 uznaje za obietnicę, v16.1 z definicji nie).
"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import bramka, cli  # noqa: E402
from sf_kit.api import Klient  # noqa: E402

BEZ_TERMINU = "Wyślę poprawioną ofertę."
Z_TERMINEM = "Wyślę poprawioną ofertę jutro do 12:00."
TERAZ = datetime(2026, 12, 28, 9, 0, tzinfo=timezone.utc)


def wiersze(plik):
    return [json.loads(l) for l in Path(plik).read_text(encoding="utf-8").splitlines()] if Path(plik).exists() else []


class Baza(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.slad = Path(self.d.name) / "slad.jsonl"
        self.komunikaty = []
        bramka.OPCJE["bez_obietnicy"] = False
        self.zegar = mock.patch.object(bramka, "analizuj", wraps=lambda t, **kw: ORYG(t, teraz=TERAZ, **kw))
        self.zegar.start()
        bramka.ustaw_reguly(SimpleNamespace(bramka_reguly="v14"))

    def tearDown(self):
        self.zegar.stop()
        bramka.OPCJE["bez_obietnicy"] = False
        bramka.ustaw_reguly(None)
        self.d.cleanup()

    def bramka(self, tryb="ostrzegaj"):
        return bramka.Bramka(plik_sladu=self.slad, wypisz=self.komunikaty.append, tryb=tryb)


ORYG = bramka.analizuj


class TestTryb(unittest.TestCase):
    def test_domyslnie_flota_cien_asystent_wylaczony(self):
        with mock.patch.dict(os.environ, {"SF_KIT_BRAMKA": ""}):
            self.assertEqual(bramka.tryb(SimpleNamespace(profil="worker", bramka_tryb="")), "cien")
            self.assertEqual(bramka.tryb(SimpleNamespace(profil="koordynator", bramka_tryb="")), "cien")
            self.assertEqual(bramka.tryb(SimpleNamespace(profil="worker", bramka_tryb="ostrzegaj")), "ostrzegaj")
            self.assertEqual(bramka.tryb(SimpleNamespace(profil="asystent", bramka_tryb="")), "wylaczona")
            self.assertEqual(bramka.tryb(SimpleNamespace(profil="worker", bramka_tryb="cien")), "cien")
        with mock.patch.dict(os.environ, {"SF_KIT_BRAMKA": "cien"}):
            self.assertEqual(bramka.tryb(SimpleNamespace(profil="worker", bramka_tryb="ostrzegaj")), "cien")

    def test_z_ustawien_przekazuje_tryb(self):
        with mock.patch.dict(os.environ, {"SF_KIT_BRAMKA": "", "SF_KIT_BRAMKA_REGULY": ""}):
            b = bramka.z_ustawien(SimpleNamespace(profil="worker", bramka_tryb="", koordynator_skrzynka="",
                                                  bramka_organizacje="", bramka_reguly=""))
            self.assertEqual(b.tryb, "cien")


class TestPrzedWyjsciem(Baza):
    def test_obietnica_bez_terminu_ostrzezenie_i_slad(self):
        w = self.bramka().przed_wyjsciem(rodzaj="odpowiedź", ticket_id="S1", tresc=BEZ_TERMINU)
        self.assertEqual([x["etap"] for x in w], ["ostrzezenie"])
        self.assertEqual(len(self.komunikaty), 1)
        self.assertIn("BEZ TERMINU", self.komunikaty[0])
        self.assertIn("--bez-obietnicy", self.komunikaty[0])
        self.assertEqual([r["etap"] for r in wiersze(self.slad)], ["ostrzezenie"])
        self.assertEqual(wiersze(self.slad)[0]["reguly"], bramka.WERSJA_REGUL)

    def test_obietnica_z_terminem_bez_ostrzezenia(self):
        self.assertEqual(self.bramka().przed_wyjsciem(rodzaj="wpis", ticket_id="S1", tresc=Z_TERMINEM), [])
        self.assertEqual(self.komunikaty, [])
        self.assertEqual(wiersze(self.slad), [])

    def test_cien_nie_ostrzega(self):
        self.assertEqual(self.bramka("cien").przed_wyjsciem(rodzaj="wpis", ticket_id="S1", tresc=BEZ_TERMINU), [])
        self.assertEqual(self.komunikaty, [])

    def test_bez_obietnicy_oznacza_falszywe_i_nie_zaklada_zadan(self):
        bramka.OPCJE["bez_obietnicy"] = True
        b = self.bramka()
        w = b.przed_wyjsciem(rodzaj="wpis", ticket_id="S1", tresc=BEZ_TERMINU + " " + Z_TERMINEM)
        self.assertEqual([x["etap"] for x in w], ["oznaczone_falszywe", "oznaczone_falszywe"])
        self.assertEqual(self.komunikaty, [])
        klient = mock.Mock()
        self.assertEqual(b.po_wyjsciu(klient, rodzaj="wpis", ticket_id="S1", tresc=Z_TERMINEM), [])
        klient.zaloz_zadanie.assert_not_called()

    def test_bez_obietnicy_dziala_tez_w_cieniu(self):
        bramka.OPCJE["bez_obietnicy"] = True
        w = self.bramka("cien").przed_wyjsciem(rodzaj="wpis", ticket_id="S1", tresc=BEZ_TERMINU)
        self.assertEqual([x["etap"] for x in w], ["oznaczone_falszywe"])


class TestKlient(unittest.TestCase):
    """Kolejność w api.Klient: ostrzeżenie przed POST; wewnętrzne bez bramki; błąd bramki nie psuje wysyłki."""

    def _klient(self, bramka_):
        k = Klient(baza="https://sf.example.com", klucz="sk_test_x")
        k.bramka, k.bramka_w_tle = bramka_, False
        return k

    def test_przed_post_i_tylko_na_zewnatrz(self):
        kolejnosc = []
        b = mock.Mock()
        b.przed_wyjsciem.side_effect = lambda **kw: kolejnosc.append("przed")
        b.po_wyjsciu.side_effect = lambda *a, **kw: kolejnosc.append("po")
        k = self._klient(b)
        with mock.patch.object(Klient, "_wywolaj", side_effect=lambda *a, **kw: kolejnosc.append("POST") or {"id": "w1"}), \
             mock.patch.object(Klient, "w_organizacji", return_value=mock.Mock()):
            k.wpis("S1", BEZ_TERMINU, widocznosc="public")
            self.assertEqual(kolejnosc, ["przed", "POST", "po"])
            kolejnosc.clear()
            k.wpis("S1", BEZ_TERMINU, widocznosc="internal")
            self.assertEqual(kolejnosc, ["POST"])
            kolejnosc.clear()
            k.raport("S1", BEZ_TERMINU, widocznosc="external")
            self.assertEqual(kolejnosc, ["przed", "POST", "po"])

    def test_blad_bramki_nie_zatrzymuje_wysylki(self):
        b = mock.Mock()
        b.przed_wyjsciem.side_effect = RuntimeError("zepsute reguły")
        k = self._klient(b)
        err = io.StringIO()
        with redirect_stderr(err), mock.patch.object(Klient, "_wywolaj", return_value={"id": "w1"}) as post, \
                mock.patch.object(Klient, "w_organizacji", return_value=mock.Mock()):
            self.assertEqual(k.wpis("S1", BEZ_TERMINU, widocznosc="public")["id"], "w1")
        post.assert_called_once()
        self.assertIn("nie wyszła", err.getvalue())


class TestWymienneReguly(unittest.TestCase):
    def tearDown(self):
        bramka.ustaw_reguly(None)

    def _plik(self, d, tresc):
        p = Path(d) / "wykrywacz-v99.py"
        p.write_text(tresc, encoding="utf-8")
        return str(p)

    def test_wbudowane(self):
        self.assertEqual(bramka.WBUDOWANE_REGULY, "henryk-v16.1+k1")
        for z in ("", None, "v16.1", "wbudowane", "henryk-v16.1+k1"):
            modul, wersja = bramka.wczytaj_reguly(z)
            self.assertEqual(wersja, bramka.WBUDOWANE_REGULY)
        for z in ("v14", "henryk-v14", "henryk-v14+k1"):
            self.assertEqual(bramka.wczytaj_reguly(z)[1], "henryk-v14+k1")

    def test_plik_z_interfejsem_wersja_do_sladu(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._plik(d, "WERSJA_REGUL = 'henryk-v99'\n"
                              "def wykryj(tekst, data_wpisu, autor_zewnetrzny=False, tryb='reguly', **kw):\n"
                              "    return {'zdania': [{'etykieta': 'obietnica', 'strona': 'nasza', 'tekst': tekst,\n"
                              "                        'termin_obietnicy': None, 'pewnosc': 0.9}]}\n"
                              "def terminy(tekst, wpis_utc):\n    return []\n")
            with mock.patch.dict(os.environ, {"SF_KIT_BRAMKA_REGULY": p}):
                self.assertEqual(bramka.ustaw_reguly(SimpleNamespace(bramka_reguly="")), "henryk-v99")
            self.assertEqual(len(bramka.analizuj("cokolwiek", sprawa="S")), 1)
            with tempfile.TemporaryDirectory() as d2:
                slad = Path(d2) / "s.jsonl"
                bramka.Bramka(plik_sladu=slad, wypisz=lambda s: None, tryb="ostrzegaj").przed_wyjsciem(
                    rodzaj="wpis", ticket_id="S", tresc="cokolwiek")
                self.assertEqual(wiersze(slad)[0]["reguly"], "henryk-v99")

    def test_wersja_z_nazwy_pliku_gdy_brak_stalej(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._plik(d, "def wykryj(*a, **k):\n    return {'zdania': []}\ndef terminy(*a):\n    return []\n")
            self.assertEqual(bramka.wczytaj_reguly(p)[1], "wykrywacz-v99")

    def test_bledy_wracaja_do_wbudowanych(self):
        with tempfile.TemporaryDirectory() as d:
            for tresc in ("def wykryj(*a, **k):\n    return {}\n",        # brak `terminy`
                          "raise RuntimeError('import pada')\n"):
                err = io.StringIO()
                with redirect_stderr(err):
                    self.assertEqual(bramka.wczytaj_reguly(self._plik(d, tresc))[1], bramka.WBUDOWANE_REGULY)
                self.assertIn("nie wczytałem", err.getvalue())
            err = io.StringIO()
            with redirect_stderr(err):
                self.assertEqual(bramka.wczytaj_reguly(str(Path(d) / "nie-ma.py"))[1], bramka.WBUDOWANE_REGULY)


class TestCli(unittest.TestCase):
    def test_flaga_bez_obietnicy(self):
        p = cli.zbuduj_parser()
        for argv in (["wpis", "S1", "--tresc", "x", "--bez-obietnicy"], ["raport", "S1", "plik.md", "--bez-obietnicy"],
                     ["odpowiedz", "S1", "--tresc", "x", "--bez-obietnicy"]):
            self.assertTrue(p.parse_args(argv).bez_obietnicy, argv)
        self.assertFalse(p.parse_args(["wpis", "S1", "--tresc", "x"]).bez_obietnicy)

    def test_wykonaj_ustawia_opcje(self):
        src = Path(cli.__file__).read_text(encoding="utf-8")
        self.assertIn('bramka_wyjscia.OPCJE["bez_obietnicy"] = bool(getattr(args, "bez_obietnicy", False))', src)


if __name__ == "__main__":
    unittest.main()

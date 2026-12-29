"""Kit: `sf-kit pomiar-stron` — zachowanie na stronie (SF-670): ekrany, czas, elementy, ścieżki, odsyłacze.

v1.0.0 (15.12.2026) - APro Agents / borys-sf

CZEGO PILNUJĄ
· piąta trasa `pomiar-stron/{id}/zachowanie` z tym samym oknem co szereg;
· podsumowanie w terminalu ma linię zachowania (top ekrany ze średnim czasem, top elementy, najczęstsza ścieżka);
· `--zachowanie` drukuje pełne tabele;
· SF bez trasy (404) = uwaga „ta wersja SalesForge jeszcze nie ma trasy”, kod 0 — reszta pomiaru jest kompletna;
  inny błąd części (500) = kod 3 jak dotąd;
· temat pomocy „Co mierzy pomiar własny” istnieje i mówi, czego NIE zbieramy.

Uruchomienie: `PYTHONPATH=testy python3 -m unittest testy.test_pomiar_zachowanie_sf670 </dev/null`
"""
import json
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import pomiar_stron, przeglad  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402
from test_pomiar_stron_sf608 import K, klient_z, odpowiedzi, uruchom  # noqa: E402

ZACHOWANIE = {
    "od": "2026-11-01", "do": "2026-11-30", "zbieranie_od": "2026-11-16", "pomiar_wlasny": True,
    "razem": {"wejscia": 10, "odslony": 12, "czas_s": 400, "klikniecia": 9, "formularze": 2, "czas_sredni_s": 33.3,
              "wejscia_ze_zgoda": 5, "udzial_ze_zgoda": 50.0, "odslony_na_wejscie_ze_zgoda": 2.4},
    "ekrany": [{"ekran": "model:x55", "odslony": 6, "wejscia_na_ekran": 0, "czas_s": 300, "klikniecia": 3,
                "formularze": 0, "czas_sredni_s": 50.0},
               {"ekran": "glowna", "odslony": 5, "wejscia_na_ekran": 4, "czas_s": 100, "klikniecia": 1,
                "formularze": 0, "czas_sredni_s": 20.0}],
    "elementy": [{"cel": "telefon", "klikniecia": 6, "na_ekranach": [{"ekran": "glowna", "klikniecia": 1}]},
                 {"cel": "jazda-probna", "klikniecia": 3, "na_ekranach": [{"ekran": "model:x55", "klikniecia": 3}]}],
    "sciezki": [{"sciezka": ["glowna", "model:x55", "jazda"], "cel": "jazda", "ile": 2}],
    "urzadzenia": [{"urzadzenie": "komputer", "odslony": 7}, {"urzadzenie": "telefon", "odslony": 5}],
    "odsylacze": [{"odsylacz": "wyszukiwarka", "wejscia": 4}, {"odsylacz": "otomoto.pl", "wejscia": 1}],
    "czat": {"domena": "auto-kielce.test", "rozmowy": 7, "wiadomosci": 40, "leady": 2, "zgloszenia": 0, "eskalacje": 1,
             "ostatnia_at": None},
    "co_mierzy": {"bez_zgody": [], "po_zgodzie_analityka": [], "nigdy": []},
}
ARGS = ["pomiar-stron", "auto-kielce.test", "--od", "2026-11-01", "--do", "2026-11-30"]


class TestZachowanie(unittest.TestCase):
    def test_trasa_w_sciezkach(self):
        s = pomiar_stron.sciezki(K, date(2026, 11, 1), date(2026, 11, 30), 31)
        self.assertEqual(s["zachowanie"], f"pomiar-stron/{K}/zachowanie?od=2026-11-01&do=2026-11-30")

    def test_podsumowanie_ma_linie_zachowania(self):
        kod, out, _ = uruchom(ARGS, klient_z(odpowiedzi(**{"/zachowanie": ZACHOWANIE}), []))
        self.assertEqual(kod, 0)
        self.assertIn("zachowanie (po zgodzie analitycznej, od 2026-11-16): odsłony 12 · średni czas na ekranie 33 s "
                      "· wejścia ze zgodą 5 (50.0 % wejść)", out)
        self.assertIn("top ekrany: model:x55 (6, 50 s), glowna (5, 20 s)", out)
        self.assertIn("top elementy: telefon (6), jazda-probna (3)", out)
        self.assertIn("najczęstsza ścieżka do formularza: glowna → model:x55 → jazda → jazda (2)", out)
        self.assertIn("czat (auto-kielce.test): rozmowy 7 · wiadomości 40 · leady z czatu 2 · zgłoszenia 0 · do człowieka 1", out)

    def test_flaga_zachowanie_drukuje_tabele(self):
        kod, out, _ = uruchom([*ARGS, "--zachowanie"], klient_z(odpowiedzi(**{"/zachowanie": ZACHOWANIE}), []))
        self.assertEqual(kod, 0)
        self.assertIn("EKRANY", out)
        self.assertIn("    model:x55\t6\t0\t50 s\t3\t0", out)
        self.assertIn("    jazda-probna\t3\tmodel:x55 3", out)
        self.assertIn("    otomoto.pl\t1", out)
        self.assertIn("    komputer\t7", out)

    def test_json_niesie_czesc_zachowanie(self):
        kod, out, _ = uruchom([*ARGS, "--json"], klient_z(odpowiedzi(**{"/zachowanie": ZACHOWANIE}), []))
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(out)["serwisy"][0]["zachowanie"]["ekrany"][0]["ekran"], "model:x55")

    def test_stary_sf_bez_trasy_to_uwaga_nie_blad(self):
        kod, out, _ = uruchom([*ARGS, "--json"], klient_z(odpowiedzi(), []))      # brak /zachowanie = 404
        self.assertEqual(kod, 0)
        dane = json.loads(out)
        self.assertEqual(dane["serwisy"][0]["zachowanie"], {"_blad": 404})
        self.assertTrue(any("jeszcze nie ma trasy (SF-670)" in u for u in dane["uwagi"]))

    def test_inny_blad_zachowania_kod_3(self):
        kod, _, _ = uruchom([*ARGS, "--json"], klient_z(odpowiedzi(**{"/zachowanie": BladAPI("x", kod=500)}), []))
        self.assertEqual(kod, 3)

    def test_brak_danych_mowi_od_czego_zalezy(self):
        pusty = {**ZACHOWANIE, "zbieranie_od": None, "razem": {"odslony": 0}, "ekrany": [], "elementy": [],
                 "sciezki": []}
        _, out, _ = uruchom(ARGS, klient_z(odpowiedzi(**{"/zachowanie": pusty}), []))
        self.assertIn("brak danych — ekrany liczy widget zgód ≥ 1.14.0", out)

    def test_czat_bez_danych(self):
        self.assertIn("czat nie idzie mostem", pomiar_stron.linia_czatu(None))

    def test_sekundy_po_ludzku(self):
        self.assertEqual([pomiar_stron._sekundy(v) for v in (None, 42.4, 125)], ["—", "42 s", "2 min 5 s"])


class TestTematPomocy(unittest.TestCase):
    def test_temat_co_mierzy_pomiar(self):
        agent_md = (Path(__file__).resolve().parents[1] / "AGENT.md").read_text(encoding="utf-8")
        trafione = przeglad.temat(agent_md, "co mierzy pomiar")
        self.assertEqual(len(trafione), 1)
        tresc = trafione[0][1]
        for fraza in ("data-sf-cel", "SFZgody.ekran", "zgod", "IP", "--zachowanie", "pomiar-stron/{id}/zachowanie"):
            self.assertIn(fraza, tresc)


if __name__ == "__main__":
    unittest.main()

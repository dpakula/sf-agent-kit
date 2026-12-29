"""SF-622 E7+ — `--sucho` = próba formy bez wysyłki w `odpowiedz`, `wpis --widocznosc external`, `poczta odpowiedz`.

v1.0.0 (29.12.2026) - APro Agents / klaudiusz-general

Czego te testy pilnują:
  · `--sucho` pyta `/sprawdz`, wypisuje uwagi i NIC nie zapisuje (ani wpisu, ani szkicu, akceptu, wysyłki, wiadomości `--do`);
  · kod jak przy prawdziwej wysyłce: ostrzeż / ok / nie sprawdzono (przed E13) = 0, odmów = 4 (`forma.KOD_ODMOWY`);
  · `--json` = werdykt maszynowy (`akcja: sucho`, `kod`, `forma.wolno`, `forma.wyslano: false`);
  · `--sucho` przy notatce (`wpis` bez external, `odpowiedz --wewn`) i bez treści = kod 2, nic nie wysłane.

Uruchomienie: `python3 -m unittest discover -s testy </dev/null`
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sf_kit import forma  # noqa: E402
from atrapa_profili_seco import AtrapaSF  # noqa: E402
import test_forma_sf622_e7 as e7  # noqa: E402
from test_forma_sf622_e7 import EMIL, LINK, ZTrescia, _klient  # noqa: E402

ZLA = "Dzień dobry,\n\nprzesyłam raport."
DOBRA = "Cześć Emil,\n\nprzesyłam raport."


class TestSuchoSprawa(ZTrescia):

    def test_odpowiedz_sucho_ostrzez_kod_0_nic_nie_zapisane(self):
        a = AtrapaSF(obserwujacy=EMIL)
        k = _klient(a)
        kod, out, bl = self.uruchom(["odpowiedz", LINK, "--sucho", "--opis", self.plik(ZLA)], k)
        self.assertEqual((kod, k.zapisane, len(a.sprawdzenia)), (0, [], 1), bl)
        self.assertIn("[naglowek · osoba]", bl)
        self.assertIn("(--sucho: nic nie zapisałem) Forma: uwagi wyżej, tryb „ostrzeż”", out)

    def test_odpowiedz_sucho_odmow_kod_4(self):
        k = _klient(AtrapaSF(obserwujacy=EMIL, tryb="odmow"))
        kod, out, _ = self.uruchom(["odpowiedz", LINK, "--sucho", "--opis", self.plik(ZLA)], k)
        self.assertEqual((kod, k.zapisane), (forma.KOD_ODMOWY, []))
        self.assertIn("wysyłka by NIE przeszła (kod 4)", out)

    def test_odpowiedz_sucho_poprawna_forma_w_odmow_kod_0(self):
        k = _klient(AtrapaSF(obserwujacy=EMIL, tryb="odmow"))
        kod, out, _ = self.uruchom(["odpowiedz", LINK, "--sucho", "--opis", self.plik(DOBRA)], k)
        self.assertEqual((kod, k.zapisane), (0, []))
        self.assertIn("zgodna z profilem", out)

    def test_wpis_external_sucho_bez_zapisu_i_bez_wiadomosci_do(self):
        for tryb, kod_oczekiwany in (("ostrzez", 0), ("odmow", forma.KOD_ODMOWY)):
            k = _klient(AtrapaSF(obserwujacy=EMIL, tryb=tryb))
            k.wiadomosci = []
            k.wyslij_wiadomosc = lambda *a, **kw: k.wiadomosci.append(a) or {}
            kod, _, bl = self.uruchom(["wpis", LINK, "--widocznosc", "external", "--sucho", "--do", "agata",
                                       "--tresc", ZLA], k)
            self.assertEqual((kod, k.zapisane, k.wiadomosci), (kod_oczekiwany, [], []), bl)

    def test_wpis_sucho_json(self):
        k = _klient(AtrapaSF(obserwujacy=EMIL, tryb="odmow"))
        kod, out, _ = self.uruchom(["wpis", LINK, "--widocznosc", "external", "--sucho", "--json", "--tresc", ZLA], k)
        d = json.loads(out)
        self.assertEqual((kod, d["akcja"], d["kod"], d["forma"]["wynik"], d["forma"]["wolno"], d["forma"]["wyslano"]),
                         (forma.KOD_ODMOWY, "sucho", 4, "odmowa", False, False))

    def test_przed_e13_sucho_kod_0_z_powodem(self):
        k = _klient(AtrapaSF(przed_e13=True, obserwujacy=EMIL))
        kod, out, bl = self.uruchom(["odpowiedz", LINK, "--sucho", "--opis", self.plik(ZLA)], k)
        self.assertEqual((kod, k.zapisane), (0, []))
        self.assertIn("nie sprawdzona (przed_e13)", out)
        self.assertIn("Formy nie sprawdziłem", bl)

    def test_sucho_przy_notatce_i_bez_tresci_kod_2(self):
        for argv in (["wpis", LINK, "--sucho", "--tresc", ZLA],
                     ["odpowiedz", LINK, "--wewn", "--sucho", "--opis", None],
                     ["wpis", LINK, "--widocznosc", "external", "--sucho", "--zalacz", None]):
            with self.subTest(argv[:2]):
                a = AtrapaSF(obserwujacy=EMIL)
                k = _klient(a)
                argv = [self.plik(ZLA) if x is None else x for x in argv]
                kod, _, _ = self.uruchom(argv, k)
                self.assertEqual((kod, k.zapisane, a.sprawdzenia), (2, [], []))


class TestSuchoPoczta(ZTrescia):
    uruchom_poczte = e7.TestPoczta.uruchom_poczte

    def test_poczta_sucho_bez_szkicu_akceptu_wysylki(self):
        for tryb, kod_oczekiwany in (("ostrzez", 0), ("odmow", forma.KOD_ODMOWY)):
            kod, out, err, k = self.uruchom_poczte(AtrapaSF(tryb=tryb), ZLA, wyslij=True, sucho=True)
            self.assertEqual((kod, k.zapisy, k.wysylki), (kod_oczekiwany, [], []), err)
            d = json.loads(out)
            self.assertEqual((d["akcja"], d["do"], d["forma"]["wyslano"]), ("sucho", ["emil@seco.test"], False))


if __name__ == "__main__":
    unittest.main()

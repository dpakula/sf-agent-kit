"""SF-622 E7 r2 — luki z bramki E7 (seweryn-watcher, wpis c0902608) i uwagi z bramki E6 (4f4c5fbc).

v1.1.0 (29.12.2026) - APro Agents / klaudiusz-general · luka z odbioru E12: partia z jednym adresem odrzucona (422)
        = adres pominięty, reszta oceniona (mutant „przerwij” ginie)
v1.0.0 (29.12.2026) - APro Agents / klaudiusz-general

Czego te testy pilnują (warunek trybu „odmów”, B3):
  · 422 to nie awaria: błędny adres wśród obserwujących NIE wyłącza sprawdzenia — odpada sam, reszta jest sprawdzona,
    a odmowa dalej działa (kod 4, nic nie wyszło); adres odrzucony przez SF w partii = ponowienie adres po adresie;
  · ponad 20 adresatów = partie po 20; treść ponad 50 000 znaków = sprawdzenie początku, w „odmów” czytelna odmowa;
  · nic nie sprawdzone przez 422 = tryb Organizacji z `rozstrzygnij`: „odmów” → kod 4, „ostrzeż” → zdanie i wysyłka;
  · drogi do klienta, które omijały sprawdzenie: `raport --widocznosc external`, `wpis-widocznosc … public`,
    `wpis-edytuj` na publicznym wpisie, `krok zamknij --widocznosc external`; wewnętrzne — bez sprawdzania;
  · `--json` poczty przy braku sprawdzenia ma `powod` (było samo `wynik: null`);
  · E6: ta sama reguła `--regula` włącza wyłączoną; `--naglowek … --sucho` przed E13 ostrzega o odrzuceniu zapisu.

Uruchomienie: `python3 -m unittest discover -s testy </dev/null`
"""
import argparse
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sf_kit import api, cli, forma  # noqa: E402
from atrapa_profili import AtrapaSF  # noqa: E402
import test_forma_sf622_e7 as e7  # noqa: E402
from test_forma_sf622_e7 import JAN, LINK, TICKET, ZTrescia, _klient  # noqa: E402

ZLY = {"email": "jan(at)przyklad", "kind": "client", "notify_on": "all"}
ZLA_TRESC = "Dzień dobry,\n\nprzesyłam raport."
DOBRA_TRESC = "Cześć Jan,\n\nprzesyłam raport."
WPIS = "e0000000-0000-4000-8000-00000000e7e7"


class TestOdrzuconeSprawdzenie(ZTrescia):
    """Bramka c0902608 pkt 1: „jeden błędny adres wśród obserwujących wyłącza całe sprawdzenie i wiadomość wychodzi”."""

    def test_bledny_adres_nie_wylacza_odmowy(self):
        a = AtrapaSF(obserwujacy=[ZLY, *JAN], tryb="odmow")
        k = _klient(a)
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", self.plik(ZLA_TRESC)], k)
        self.assertEqual((kod, k.zapisane), (forma.KOD_ODMOWY, []))          # odmowa DZIAŁA mimo złego adresu
        self.assertEqual(a.sprawdzenia[0]["odbiorcy"], ["jan@przyklad.test"])   # zły adres nie poszedł do SF
        self.assertEqual(a.odrzucone, [])
        self.assertIn("pominąłem w sprawdzeniu 1 adres", bl)
        self.assertIn("jan(at)przyklad", bl)

    def test_bledny_adres_poprawna_forma_wychodzi_z_uwaga(self):
        k = _klient(AtrapaSF(obserwujacy=[ZLY, *JAN], tryb="odmow"))
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", self.plik(DOBRA_TRESC)], k)
        self.assertEqual((kod, len(k.zapisane)), (0, 1))
        self.assertIn("wobec nich formy nie sprawdziłem", bl)

    def test_adres_odrzucony_przez_sf_partia_adres_po_adresie(self):
        a = AtrapaSF(obserwujacy=[{"email": "stary@przyklad.test", "kind": "client"}, *JAN], tryb="odmow",
                     odrzuc=("stary@przyklad.test",))
        k = _klient(a)
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", self.plik(ZLA_TRESC)], k)
        self.assertEqual((kod, k.zapisane), (forma.KOD_ODMOWY, []))
        self.assertEqual([c["odbiorcy"] for c in a.odrzucone], [["stary@przyklad.test", "jan@przyklad.test"],
                                                                ["stary@przyklad.test"]])
        self.assertEqual([c["odbiorcy"] for c in a.sprawdzenia], [["jan@przyklad.test"]])
        self.assertIn("stary@przyklad.test", bl)

    def test_ponad_20_adresatow_partiami(self):
        obs = [{"email": f"osoba{i:02d}@przyklad.test", "kind": "client"} for i in range(25)]
        a = AtrapaSF(obserwujacy=obs)
        k = _klient(a)
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", self.plik(ZLA_TRESC)], k)
        self.assertEqual(kod, 0, bl)
        self.assertEqual([len(c["odbiorcy"]) for c in a.sprawdzenia], [20, 5])
        self.assertEqual(a.odrzucone, [])
        self.assertIn("UWAGA: forma niezgodna", bl)

    def test_partia_z_jednym_adresem_odrzucona_pomija_adres(self):
        """Odbiór E12 (29.12): 21 adresatów, druga partia = jeden adres, SF go odrzuca (422).
        Kod POMIJA ten adres i ocenia resztę; „przerwij” dałoby „nie sprawdzono” = w „odmów” blokada dobrej formy,
        w „ostrzeż” wysyłkę bez uwag o formie z pierwszej partii."""
        obs = [{"email": f"osoba{i:02d}@przyklad.test", "kind": "client"} for i in range(21)]
        dobra_org = "Cześć,\n\nprzesyłam raport."          # osoby bez profilu = nagłówek warstwy Organizacji
        for tryb, tresc, tekst in (("odmow", dobra_org, "pominąłem w sprawdzeniu 1 adres"),
                                   ("ostrzez", ZLA_TRESC, "UWAGA: forma niezgodna")):
            a = AtrapaSF(obserwujacy=obs, tryb=tryb, odrzuc=("osoba20@przyklad.test",))
            k = _klient(a)
            kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", self.plik(tresc)], k)
            self.assertEqual((kod, len(k.zapisane)), (0, 1), bl)
            self.assertEqual([len(c["odbiorcy"]) for c in a.sprawdzenia], [20])               # pierwsza partia oceniona
            self.assertEqual([c["odbiorcy"] for c in a.odrzucone], [["osoba20@przyklad.test"]])  # bez ponowienia
            self.assertIn(tekst, bl)
            self.assertIn("osoba20@przyklad.test", bl)

    def test_dluga_tresc_odmow_czytelna_odmowa(self):
        a = AtrapaSF(obserwujacy=JAN, tryb="odmow")
        k = _klient(a)
        dluga = DOBRA_TRESC + "\n" + "x" * forma.LIMIT_TRESCI
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", self.plik(dluga)], k)
        self.assertEqual((kod, k.zapisane), (forma.KOD_ODMOWY, []))
        self.assertEqual(len(a.sprawdzenia[0]["tresc"]), forma.LIMIT_TRESCI)
        self.assertIn("sprawdzenie formy przyjmuje do 50000", bl)
        self.assertIn("Skróć wiadomość albo podziel ją", bl)

    def test_dluga_tresc_ostrzez_wychodzi_z_uwaga(self):
        k = _klient(AtrapaSF(obserwujacy=JAN))
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", self.plik(DOBRA_TRESC + "x" * forma.LIMIT_TRESCI)], k)
        self.assertEqual((kod, len(k.zapisane)), (0, 1))
        self.assertIn("formę sprawdziłem w pierwszych 50000", bl)

    def test_422_bez_winnego_adresu_tryb_organizacji(self):
        for tryb, kod_oczekiwany, zapisow in (("odmow", forma.KOD_ODMOWY, 0), ("ostrzez", 0, 1)):
            a = AtrapaSF(obserwujacy=JAN, tryb=tryb)
            prawdziwe = a.__call__

            def zly_ksztalt(metoda, sciezka, _p=prawdziwe, **kw):
                if sciezka.endswith("/sprawdz"):
                    raise api.BladAPI("wysłałem coś w złym kształcie (422)", kod=422, szczegoly='{"detail":"kanal"}')
                return _p(metoda, sciezka, **kw)
            k = _klient(a)
            k._wywolaj = zly_ksztalt
            kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", self.plik(ZLA_TRESC)], k)
            self.assertEqual((kod, len(k.zapisane)), (kod_oczekiwany, zapisow), bl)
            self.assertIn("Formy nie sprawdziłem" if tryb == "odmow" else "formy nie sprawdziłem", bl)


class TestInneDrogi(ZTrescia):
    """Bramka c0902608 pkt 2: `raport --widocznosc external`, `wpis-widocznosc` na publiczny, `wpis-edytuj` publicznego."""

    def test_raport_external_odmowa_internal_bez_sprawdzania(self):
        a = AtrapaSF(obserwujacy=JAN, tryb="odmow")
        k = _klient(a)
        k.raporty = []
        k.raport = lambda sid, tresc, **kw: k.raporty.append(kw) or {}
        p = self.plik(ZLA_TRESC)
        self.assertEqual(self.uruchom(["raport", LINK, p, "--widocznosc", "external"], k)[0], forma.KOD_ODMOWY)
        self.assertEqual(k.raporty, [])
        self.assertEqual(self.uruchom(["raport", LINK, p], k)[0], 0)
        self.assertEqual((len(k.raporty), len(a.sprawdzenia)), (1, 1))      # internal: bez drugiego sprawdzenia

    def _os(self, k, poziom):
        k.os_obiektu = lambda *a, **kw: {"entries": [{"id": "t1", "native_entry_id": WPIS, "visibility": poziom}]}
        k.wpis_sprawy = lambda sid, eid: {"id": eid, "content": ZLA_TRESC, "visibility": poziom}
        k.zmiany = []
        k.zmien_widocznosc = lambda tid, poziom, **kw: k.zmiany.append(poziom) or {"visibility": poziom}

    def test_wpis_widocznosc_na_public_sprawdza_tresc_wpisu(self):
        for poziom in ("public", "external"):
            a = AtrapaSF(obserwujacy=JAN, tryb="odmow")
            k = _klient(a)
            self._os(k, "team")
            kod, _, bl = self.uruchom(["wpis-widocznosc", LINK, WPIS, poziom], k)
            self.assertEqual((kod, k.zmiany), (forma.KOD_ODMOWY, []), bl)
            self.assertEqual(a.sprawdzenia[0]["tresc"], ZLA_TRESC)

    def test_wpis_widocznosc_ostrzez_zmienia_a_internal_bez_sprawdzania(self):
        a = AtrapaSF(obserwujacy=JAN)
        k = _klient(a)
        self._os(k, "team")
        kod, _, bl = self.uruchom(["wpis-widocznosc", LINK, WPIS, "public"], k)
        self.assertEqual((kod, k.zmiany), (0, ["public"]), bl)
        self.assertIn("UWAGA: forma niezgodna", bl)
        a2 = AtrapaSF(obserwujacy=JAN, tryb="odmow")
        k2 = _klient(a2)
        self._os(k2, "public")
        self.assertEqual(self.uruchom(["wpis-widocznosc", LINK, WPIS, "internal"], k2)[0], 0)
        self.assertEqual(a2.sprawdzenia, [])

    def test_wpis_widocznosc_nieczytelny_wpis_w_odmow_odmowa(self):
        a = AtrapaSF(obserwujacy=JAN, tryb="odmow")
        k = _klient(a)
        self._os(k, "team")
        k.wpis_sprawy = mock.Mock(side_effect=api.BladAPI("nie ma takiego obiektu (404)", kod=404))
        kod, _, bl = self.uruchom(["wpis-widocznosc", LINK, WPIS, "public"], k)
        self.assertEqual((kod, k.zmiany), (forma.KOD_ODMOWY, []))
        self.assertIn("nie odczytałem treści wpisu", bl)

    def _edycja(self, a, poziom):
        k = _klient(a)
        k.edycje = []
        k.wpis_sprawy = lambda sid, eid: {"id": eid, "content": "stara treść", "visibility": poziom, "edited_count": 0}
        k.edytuj_wpis = lambda sid, eid, cialo: (k.edycje.append(cialo) or
                                                 {"content": cialo["content"], "edited_count": 1})
        return k

    def uruchom_edycje(self, k, tresc):
        with mock.patch.object(cli, "_klient", return_value=k), \
                mock.patch.object(cli, "_sprawa_i_wpis", return_value=({"id": TICKET}, WPIS)):
            return self.uruchom(["wpis-edytuj", LINK, WPIS, "--tresc", tresc], k)

    def test_wpis_edytuj_publiczny_odmowa_bez_edycji(self):
        a = AtrapaSF(obserwujacy=JAN, tryb="odmow")
        k = self._edycja(a, "public")
        kod, _, bl = self.uruchom_edycje(k, ZLA_TRESC)
        self.assertEqual((kod, k.edycje), (forma.KOD_ODMOWY, []), bl)
        self.assertEqual(a.sprawdzenia[0]["odbiorcy"], ["jan@przyklad.test"])

    def test_wpis_edytuj_wewnetrzny_bez_sprawdzania(self):
        a = AtrapaSF(obserwujacy=JAN, tryb="odmow")
        k = self._edycja(a, "team")
        kod, _, bl = self.uruchom_edycje(k, ZLA_TRESC)
        self.assertEqual((kod, len(k.edycje), a.sprawdzenia), (0, 1, []), bl)

    def test_krok_zamknij_external_odmowa_przed_wpisem_i_statusem(self):
        a = AtrapaSF(obserwujacy=JAN, tryb="odmow")
        k = _klient(a)
        k.sprawa = lambda sid: {"id": sid, "status": "open"}
        with mock.patch.object(cli.koordynacja, "zmien_status") as status:
            kod, _, _ = self.uruchom(["krok", "zamknij", LINK, "--tresc", ZLA_TRESC, "--widocznosc", "external"], k)
        self.assertEqual((kod, k.zapisane), (forma.KOD_ODMOWY, []))
        status.assert_not_called()


class TestJsonPowod(ZTrescia):
    """Bramka c0902608 pkt 3: program czytający `--json` poczty widzi, DLACZEGO formy nie sprawdzono."""
    uruchom_poczte = e7.TestPoczta.uruchom_poczte

    def test_przed_e13_powod_w_json(self):
        kod, out, err, _ = self.uruchom_poczte(AtrapaSF(przed_e13=True), ZLA_TRESC)
        self.assertEqual(kod, 0, err)
        f = json.loads(out)["forma"]
        self.assertEqual((f["wynik"], f["powod"], f["wyslano"]), (None, "przed_e13", True))

    def test_sprawdzone_powod_pusty(self):
        _, out, _, _ = self.uruchom_poczte(AtrapaSF(), ZLA_TRESC)
        f = json.loads(out)["forma"]
        self.assertEqual((f["wynik"], f["powod"], f["pominiete"]), ("ostrzezenie", None, []))


class TestFunkcjeCzysteR2(unittest.TestCase):

    def test_poprawny_adres_jak_e5(self):
        for a, ok in (("jan@przyklad.test", True), ("jan(at)przyklad", False), ("a@b", False), ("a b@c.pl", False),
                      ("x" * 195 + "@a.pl", True), ("x" * 196 + "@a.pl", False), ("", False)):
            self.assertEqual(forma.poprawny_adres(a), ok, a)

    def test_polacz_najgorszy_wynik_i_dostep(self):
        o = forma.polacz([{"wynik": "ok", "tryb": "odmow", "dostep": "pelny", "uwagi": [], "profil": {"odbiorcy": [{"email": "a@x.pl"}]}},
                          {"wynik": "odmowa", "dostep": "brak", "uwagi": [{"kod": "zakaz"}], "profil": {"odbiorcy": [{"email": "b@x.pl"}]}}])
        self.assertEqual((o["wynik"], o["tryb"], o["dostep"], len(o["uwagi"])), ("odmowa", "odmow", "brak", 1))
        self.assertEqual([p["email"] for p in o["profil"]["odbiorcy"]], ["a@x.pl", "b@x.pl"])


# ── uwagi bramki E6 (4f4c5fbc) ─────────────────────────────────────────────────────────────────────────────

PUSTE = {o: None for o in cli._OPCJE_USTAW_PROFIL}
PUSTE.update(zastap_reguly=False, zastap_zakazy=False, zastap_przyklady=False)


def _profil(atrapa: AtrapaSF, cel: str, **opcje):
    k = api.Klient.__new__(api.Klient)
    k._wywolaj = atrapa
    args = argparse.Namespace(**{**PUSTE, "cel": cel, "jako": None, "json": False, "warstwa": False, "sucho": False,
                                 "org": "przyklad", **opcje})
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="agata")), \
            mock.patch.object(cli, "_klient", return_value=k), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        kod = cli.polecenie_profil(args)
    return kod, out.getvalue(), err.getvalue()


class TestUwagiE6(unittest.TestCase):

    def test_regula_jeszcze_raz_wlacza_wylaczona(self):
        a = AtrapaSF()
        jan = a._warstwa("osoba", "jan@przyklad.test")
        jan["reguly"] = [{"warunek": "termin", "dzialanie": "podaj datę", "aktywna": False}]
        kod, out, err = _profil(a, "jan@przyklad.test", regula=["termin => podaj datę"])
        self.assertEqual(kod, 0, err)
        self.assertNotIn("nic do zmiany", out)
        self.assertIn("reguła włączona: Gdy: termin → podaj datę", out)
        self.assertEqual(a.zapisy[-1][2]["reguly"], [{"warunek": "termin", "dzialanie": "podaj datę", "aktywna": True}])

    def test_regula_aktywna_jeszcze_raz_nic_do_zmiany(self):
        a = AtrapaSF()
        a._warstwa("osoba", "jan@przyklad.test")["reguly"] = [{"warunek": "termin", "dzialanie": "podaj datę", "aktywna": True}]
        kod, out, _ = _profil(a, "jan@przyklad.test", regula=["termin => podaj datę"])
        self.assertEqual(kod, 0)
        self.assertIn("nic do zmiany", out)
        self.assertEqual(a.zapisy, [])

    def test_naglowek_sucho_przed_e13_ostrzega(self):
        a = AtrapaSF(przed_e13=True)
        kod, out, err = _profil(a, "jan@przyklad.test", naglowek="Cześć Jan!", sucho=True)
        self.assertEqual(kod, 0, err)
        self.assertIn("(--sucho: nic nie zapisałem)", out)
        self.assertIn("prawdziwy zapis zostanie ODRZUCONY", err)
        self.assertIn("naglowek", err)
        self.assertEqual(a.zapisy, [])

    def test_naglowek_sucho_po_e13_bez_ostrzezenia(self):
        kod, _, err = _profil(AtrapaSF(), "jan@przyklad.test", naglowek="Cześć Jan!", sucho=True)
        self.assertEqual(kod, 0)
        self.assertNotIn("ODRZUCONY", err)

    def test_sucho_przed_e13_tylko_pola_612_bez_ostrzezenia(self):
        kod, _, err = _profil(AtrapaSF(przed_e13=True), "jan@przyklad.test", ton="L2", sucho=True)
        self.assertEqual(kod, 0)
        self.assertNotIn("ODRZUCONY", err)


if __name__ == "__main__":
    unittest.main()

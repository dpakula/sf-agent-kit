"""SF-622 E7 r3 — `nowa-sprawa` / `zglos` jako droga do klienta (bramka 87c51a2c) i `tura zamknij --widocznosc external`.

v1.0.0 (29.12.2026) - APro Agents / klaudiusz-general

Czego te testy pilnują:
  · mail „Nowe zgłoszenie” z opisem dostają obserwujący dopisani PRZED `ticket.created` — przy kluczu API to domyślni
    obserwujący Organizacji (`domyslni_obserwujacy_api`, ADVERTPR-791). Adres spoza zespołu wśród nich albo
    w `--obserwujacy` = opis sprawdzany jak `wpis --widocznosc external`: „ostrzeż” = uwagi i sprawa powstaje,
    „odmów” = kod 4 i sprawa NIE powstaje; `--szkic` (bez poczty) i sam zespół = bez sprawdzania;
  · `zglos` to ta sama droga co `nowa-sprawa`;
  · `tura zamknij --widocznosc external` w „odmów” = kod 4 przed wpisem, statusem i nowym krokiem.

Uruchomienie: `python3 -m unittest discover -s testy </dev/null`
"""
import contextlib
import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sf_kit import api, cli, forma  # noqa: E402
from atrapa_profili import AtrapaSF  # noqa: E402
import test_tura_sf574 as tura_t  # noqa: E402

ZLY_OPIS = "Dzień dobry,\n\nzakładam sprawę o raport."
DOBRY_OPIS = "Cześć Jan,\n\nzakładam sprawę o raport."


def _klient(atrapa: AtrapaSF):
    k = api.Klient.__new__(api.Klient)
    k._wywolaj = atrapa
    k.zalozone = []
    k.zaloz_sprawe = lambda **kw: (k.zalozone.append(kw) or {"ticket_id": "t-622", "ticket_prefix": "PRZ",
                                                              "ticket_number": 1})
    k.organizacja = "org-przyklad"
    return k


def _nowa(klient, opis, *argv, polecenie="nowa-sprawa"):
    konf = SimpleNamespace(obserwatorzy_domyslni=[], adres="https://sf")
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=konf), \
            mock.patch.object(cli.konfiguracja, "wczytaj_jesli_jest", return_value=None), \
            mock.patch.object(cli, "_klient_dla_zapisu", return_value=(klient, None)), \
            mock.patch.object(cli, "_opis_z_wejscia", return_value=opis), \
            mock.patch.object(cli, "_dodaj_obserwujacych", return_value=[]), \
            mock.patch.object(cli, "_pokaz_sprawe"), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        kod = cli.main(["--org", "przyklad", polecenie, "--tytul", "Raport", *argv])
    return kod, out.getvalue(), err.getvalue()


class TestNowaSprawa(unittest.TestCase):

    def test_domyslny_obserwujacy_klient_odmow_sprawa_nie_powstaje(self):
        for polecenie in ("nowa-sprawa", "zglos"):
            a = AtrapaSF(tryb="odmow", domyslni=["jan@przyklad.test", "agata@zespol.test"])
            k = _klient(a)
            kod, _, bl = _nowa(k, ZLY_OPIS, polecenie=polecenie)
            self.assertEqual((kod, k.zalozone), (forma.KOD_ODMOWY, []), bl)
            self.assertEqual(a.sprawdzenia[0]["odbiorcy"], ["jan@przyklad.test"])   # zespół odsiany
            self.assertEqual(a.sprawdzenia[0]["kanal"], "email")
            self.assertIn("NIC NIE WYSŁAŁEM", bl)

    def test_ostrzez_sprawa_powstaje_z_uwaga(self):
        k = _klient(AtrapaSF(domyslni=["jan@przyklad.test"]))
        kod, _, bl = _nowa(k, ZLY_OPIS)
        self.assertEqual((kod, len(k.zalozone)), (0, 1), bl)
        self.assertIn("UWAGA: forma niezgodna", bl)

    def test_poprawny_opis_w_odmow_przechodzi(self):
        k = _klient(AtrapaSF(tryb="odmow", domyslni=["jan@przyklad.test"]))
        kod, _, bl = _nowa(k, DOBRY_OPIS)
        self.assertEqual((kod, len(k.zalozone)), (0, 1), bl)

    def test_obserwujacy_spoza_zespolu_tez_sprawdzany(self):
        a = AtrapaSF(tryb="odmow")
        k = _klient(a)
        kod, _, _ = _nowa(k, ZLY_OPIS, "--obserwujacy", "jan@przyklad.test")
        self.assertEqual((kod, k.zalozone), (forma.KOD_ODMOWY, []))
        self.assertEqual(a.sprawdzenia[0]["odbiorcy"], ["jan@przyklad.test"])

    def test_szkic_i_sam_zespol_bez_sprawdzania(self):
        a = AtrapaSF(tryb="odmow", domyslni=["jan@przyklad.test"])
        k = _klient(a)
        self.assertEqual(_nowa(k, ZLY_OPIS, "--szkic")[0], 0)
        a2 = AtrapaSF(tryb="odmow")                     # domyślni nieustawieni = koordynator (zespół)
        k2 = _klient(a2)
        self.assertEqual(_nowa(k2, ZLY_OPIS, "--obserwujacy", "agata@zespol.test")[0], 0)
        self.assertEqual((a.sprawdzenia, a2.sprawdzenia, len(k.zalozone), len(k2.zalozone)), ([], [], 1, 1))

    def test_nieczytelna_konfiguracja_sprawdza_obserwujacych(self):
        a = AtrapaSF(tryb="odmow")
        prawdziwe = a.__call__

        def bez_konfiguracji(metoda, sciezka, **kw):
            if sciezka.startswith("engagement/"):
                raise api.BladAPI("nie ma takiego obiektu (404)", kod=404)
            return prawdziwe(metoda, sciezka, **kw)
        k = _klient(a)
        k._wywolaj = bez_konfiguracji
        kod, _, bl = _nowa(k, ZLY_OPIS, "--obserwujacy", "jan@przyklad.test")
        self.assertEqual((kod, k.zalozone), (forma.KOD_ODMOWY, []))
        self.assertIn("nie odczytałem domyślnych obserwujących", bl)

    def test_przed_e13_sprawa_powstaje(self):
        k = _klient(AtrapaSF(przed_e13=True, domyslni=["jan@przyklad.test"]))
        kod, _, bl = _nowa(k, ZLY_OPIS)
        self.assertEqual((kod, len(k.zalozone)), (0, 1), bl)
        self.assertIn("Formy nie sprawdziłem", bl)


class AtrapaTury(tura_t.Atrapa):
    """Klient `tura zamknij` z testów SF-574 + sprawdzenie formy przez atrapę przykładu."""

    def __init__(self, sf: AtrapaSF, **kw):
        super().__init__(**kw)
        self._wywolaj = sf

    def obserwujacy(self, sid):
        return [{"email": "jan@przyklad.test", "kind": "client"}]

    profil_sprawdz = api.Klient.profil_sprawdz
    profil_rozstrzygnij = api.Klient.profil_rozstrzygnij
    _profil_trasa_622 = api.Klient._profil_trasa_622


class TestTuraZamknij(tura_t.TestPolecenie):
    """Bramka 87c51a2c: test `tura zamknij --widocznosc external` (ta sama funkcja co pozostałe drogi)."""

    def test_external_odmow_nic_nie_zapisane(self):
        k = AtrapaTury(AtrapaSF(tryb="odmow"))
        kod, _, err = self.uruchom(k, "--tresc", "Dzień dobry, zrobione X.", "--nastepny", "Y", "--bez-decyzji",
                                   "--widocznosc", "external")
        self.assertEqual(kod, forma.KOD_ODMOWY, err)
        self.assertEqual((k.wpisy, k.patche, k.nowe_kroki), ([], [], []))
        self.assertIn("NIC NIE WYSŁAŁEM", err)

    def test_external_ostrzez_zapisane_internal_bez_sprawdzania(self):
        sf = AtrapaSF()
        k = AtrapaTury(sf)
        kod, _, err = self.uruchom(k, "--tresc", "Dzień dobry, zrobione X.", "--nastepny", "Y", "--bez-decyzji",
                                   "--widocznosc", "external")
        self.assertEqual((kod, len(k.wpisy), k.wpisy[0][2]), (0, 1, "external"), err)
        self.assertEqual(sf.sprawdzenia[0]["odbiorcy"], ["jan@przyklad.test"])
        sf2 = AtrapaSF(tryb="odmow")
        k2 = AtrapaTury(sf2)
        kod, _, _ = self.uruchom(k2, "--tresc", "Dzień dobry, zrobione X.", "--nastepny", "Y", "--bez-decyzji")
        self.assertEqual((kod, len(k2.wpisy), sf2.sprawdzenia), (0, 1, []))


# Testy bazowe SF-574 biegną w swoim module — tu tylko nowe (odziedziczone = None, loader je pomija).
for _nazwa in [n for n in dir(tura_t.TestPolecenie) if n.startswith("test_") and n not in TestTuraZamknij.__dict__]:
    setattr(TestTuraZamknij, _nazwa, None)

if __name__ == "__main__":
    unittest.main()

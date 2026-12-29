"""SF-622 E7 (tor SF-4) — sprawdzenie formy wiadomości do klienta w `odpowiedz`, `wpis --widocznosc external`
i `poczta odpowiedz` wobec profilu komunikacji (przykład z kontraktu §9 (osoby zmyślone) na atrapie).

v1.0.0 (29.12.2026) - APro Agents / klaudiusz-general · dowód odbioru E7 (model v1.1 §5)

Czego te testy pilnują:
  · DOWÓD ODBIORU: szkic „Dzień dobry” do Jana = OSTRZEŻENIE (uwaga `naglowek` z podpowiedzią „Cześć Jan,”, wiadomość
    wychodzi, kod 0); w trybie „odmów” Organizacji = kod 4 (≠ 0) i NIC nie wychodzi (zero zapisów);
  · te same reguły w trzech drogach do klienta: `odpowiedz`, `wpis --widocznosc external`, `poczta odpowiedz`
    (odmowa = bez szkicu, akceptu i wysyłki); notatka (`--wewn`, `wpis` internal) — bez sprawdzania;
  · adresaci: `--adresat` > Do + DW (poczta) > obserwujący po stronie klienta; zespół się nie liczy;
  · osoba bez własnego profilu = podpowiedź „zapytaj koordynatora” (model §2.4); para agent-przyklad × Anna = zakaz „Dzień dobry”;
  · SF bez trasy `/sprawdz` (dziś PROD, 405) = jawna uwaga i wysyłka (fail-open), inny błąd SF też nie blokuje;
  · treść szkicu idzie tylko w ciele `POST /sprawdz` (nie w adresie), z `sprawa` i `kanal`.

Uruchomienie: `python3 -m unittest discover -s testy </dev/null`
"""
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
from atrapa_profili import U_AGENT, AtrapaSF  # noqa: E402

TICKET = "f0f0f0f0-0000-4000-8000-000000000622"
LINK = f"https://sf.dpakula.pl/tickets/{TICKET}?org=przyklad"
JAN = [{"email": "jan@przyklad.test", "kind": "client", "notify_on": "all"},
        {"email": "agata@zespol.test", "kind": "team", "notify_on": "all"}]


def _klient(atrapa: AtrapaSF):
    """Prawdziwy `Klient` (trasy profilu przez atrapę), a zapisy wpisów zbierane obok — nic nie idzie do sieci."""
    k = api.Klient.__new__(api.Klient)
    k._wywolaj = atrapa
    k.zapisane = []
    k.wpis = lambda sid, tresc, **kw: (k.zapisane.append(("wpis", tresc, kw)) or
                                       {"id": "w1", "entry_type": kw.get("rodzaj", "note"),
                                        "visibility": "public" if kw.get("widocznosc") == "external" else "team"})
    k.wpis_z_plikami = lambda sid, tresc, pliki, **kw: (k.zapisane.append(("pliki", tresc, kw)) or
                                                       {"id": "w2", "entry_type": kw.get("rodzaj", "note"),
                                                        "visibility": "public", "attachments": [{} for _ in pliki]})
    return k


class ZTrescia(unittest.TestCase):
    def setUp(self):
        self.kat = tempfile.TemporaryDirectory()
        self.addCleanup(self.kat.cleanup)

    def plik(self, tresc: str) -> str:
        p = Path(self.kat.name) / "szkic.md"
        p.write_text(tresc, encoding="utf-8")
        return str(p)

    def uruchom(self, argv, klient):
        wyj, bl = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(adres="https://x")), \
                mock.patch.object(cli, "_klient_dla_zapisu", return_value=(klient, None)), \
                mock.patch.object(cli, "_ostrzez_o_szkicu"), mock.patch.object(cli, "_pokaz_sprawe"), \
                contextlib.redirect_stdout(wyj), contextlib.redirect_stderr(bl):
            kod = cli.main(argv)
        return kod, wyj.getvalue(), bl.getvalue()


class TestDowodOdbioruE7(ZTrescia):
    """Model v1.1 §5, E7: „szkic »Dzień dobry« do Jana = ostrzeżenie, w trybie odmów = kod ≠ 0 bez wysyłki”."""

    def test_dzien_dobry_do_jana_ostrzezenie_i_wysylka(self):
        a = AtrapaSF(obserwujacy=JAN)
        k = _klient(a)
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", self.plik("Dzień dobry,\n\nprzesyłam raport.")], k)
        self.assertEqual(kod, 0, bl)
        self.assertIn("UWAGA: forma niezgodna z profilem komunikacji (tryb „ostrzeż” — wysyłam mimo to)", bl)
        self.assertIn("[naglowek · osoba] Szkic zaczyna się od „Dzień dobry,”, profil: „Cześć Jan,” → Cześć Jan,", bl)
        self.assertEqual(len(k.zapisane), 1)                          # wiadomość WYSZŁA
        self.assertEqual(a.sprawdzenia[0]["odbiorcy"], ["jan@przyklad.test"])   # zespół (team) się nie liczy

    def test_tryb_odmow_kod_4_bez_wysylki(self):
        k = _klient(AtrapaSF(obserwujacy=JAN, tryb="odmow"))
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", self.plik("Dzień dobry,\n\nprzesyłam raport.")], k)
        self.assertEqual(kod, forma.KOD_ODMOWY)
        self.assertNotEqual(kod, 0)
        self.assertEqual(k.zapisane, [])                              # NIC nie wyszło
        self.assertIn("NIC NIE WYSŁAŁEM", bl)
        self.assertIn("zacznij od „Cześć Jan,”", bl)

    def test_poprawny_naglowek_ok_bez_uwag(self):
        k = _klient(AtrapaSF(obserwujacy=JAN, tryb="odmow"))
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", self.plik("Cześć Jan,\n\nprzesyłam raport.")], k)
        self.assertEqual(kod, 0, bl)
        self.assertEqual(len(k.zapisane), 1)
        self.assertNotIn("forma niezgodna", bl)


class TestDrogiDoKlienta(ZTrescia):

    def test_wpis_external_ostrzega_a_odmow_blokuje(self):
        k = _klient(AtrapaSF(obserwujacy=JAN))
        kod, _, bl = self.uruchom(["wpis", LINK, "--widocznosc", "external", "--tresc", "Szanowni Państwo, raport."], k)
        self.assertEqual(kod, 0, bl)
        self.assertIn("[zakaz · organizacja] Fraza „Państwo”", bl)
        self.assertIn("[forma · organizacja]", bl)
        self.assertEqual(len(k.zapisane), 1)
        k = _klient(AtrapaSF(obserwujacy=JAN, tryb="odmow"))
        kod, _, _ = self.uruchom(["wpis", LINK, "--widocznosc", "external", "--tresc", "Szanowni Państwo, raport."], k)
        self.assertEqual((kod, k.zapisane), (forma.KOD_ODMOWY, []))

    def test_notatki_bez_sprawdzania(self):
        a = AtrapaSF(obserwujacy=JAN, tryb="odmow")
        k = _klient(a)
        self.assertEqual(self.uruchom(["wpis", LINK, "--tresc", "Dzień dobry — notatka zespołu"], k)[0], 0)
        self.assertEqual(self.uruchom(["odpowiedz", LINK, "--wewn", "--opis", self.plik("Dzień dobry")], k)[0], 0)
        self.assertEqual((len(k.zapisane), a.sprawdzenia), (2, []))

    def test_adresat_z_opcji_para_agent_anna(self):
        a = AtrapaSF(obserwujacy=JAN, ja=U_AGENT)
        k = _klient(a)
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--adresat", "Anna@PRZYKLAD.test",
                                   "--opis", self.plik("Dzień dobry Anna,\n\nkroki poniżej.")], k)
        self.assertEqual(kod, 0, bl)
        self.assertEqual(a.sprawdzenia[0]["odbiorcy"], ["anna@przyklad.test"])   # --adresat wygrywa z obserwującymi
        self.assertIn("profil: „Hej Anna,” → Hej Anna,", bl)
        self.assertIn("[zakaz · para] Fraza „Dzień dobry”", bl)

    def test_osoba_bez_profilu_pytanie_do_koordynatora(self):
        k = _klient(AtrapaSF(obserwujacy=[{"email": "nowy@przyklad.test", "kind": "client"}]))
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", self.plik("Cześć,\n\nraport.")], k)
        self.assertEqual(kod, 0, bl)
        self.assertIn("Osoba nowy@przyklad.test nie ma własnego profilu komunikacji — piszesz wg warstwy organizacja. "
                      "Zapytaj koordynatora o profil", bl)

    def test_bez_adresata_sprawdza_wg_organizacji(self):
        a = AtrapaSF(obserwujacy=[{"email": "agata@zespol.test", "kind": "team"}])
        k = _klient(a)
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", self.plik("Dzień dobry,\nraport.")], k)
        self.assertEqual(kod, 0, bl)
        self.assertEqual(a.sprawdzenia[0]["odbiorcy"], [])
        self.assertIn("profil: „Cześć,”", bl)
        self.assertIn("Wskaż go: `--adresat ADRES`", bl)

    def test_cialo_sprawdzenia_tresc_sprawa_kanal(self):
        a = AtrapaSF(obserwujacy=JAN)
        k = _klient(a)
        self.uruchom(["odpowiedz", LINK, "--opis", self.plik("Cześć Jan,\nok")], k)
        self.assertEqual(a.sprawdzenia, [{"odbiorcy": ["jan@przyklad.test"], "tresc": "Cześć Jan,\nok",
                                          "kanal": "sf", "sprawa": TICKET}])


class TestPrzedE13(ZTrescia):

    def test_brak_trasy_405_uwaga_i_wysylka(self):
        k = _klient(AtrapaSF(przed_e13=True, obserwujacy=JAN))
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", self.plik("Dzień dobry,\nraport.")], k)
        self.assertEqual(kod, 0, bl)
        self.assertEqual(len(k.zapisane), 1)
        self.assertIn("Formy nie sprawdziłem: ten SF nie ma jeszcze sprawdzania profilu (SF-622, wdrożenie E13)", bl)

    def test_inny_blad_sf_nie_blokuje(self):
        a = AtrapaSF(obserwujacy=JAN)
        prawdziwe = a.__call__

        def awaria(metoda, sciezka, **kw):
            if sciezka.endswith("/sprawdz"):
                raise api.BladAPI("serwer SF się wyłożył (500)", kod=500)
            return prawdziwe(metoda, sciezka, **kw)
        k = _klient(a)
        k._wywolaj = awaria
        kod, _, bl = self.uruchom(["odpowiedz", LINK, "--opis", self.plik("Dzień dobry,\nraport.")], k)
        self.assertEqual((kod, len(k.zapisane)), (0, 1))
        self.assertIn("UWAGA: nie sprawdziłem formy wiadomości", bl)

    def test_api_mapuje_405_i_503_na_brak_trasy(self):
        for kod, szczeg in ((405, '{"detail":"Method Not Allowed"}'), (503, '{"detail":"profile_komunikacji_622 brak"}')):
            k = api.Klient.__new__(api.Klient)
            k._wywolaj = mock.Mock(side_effect=api.BladAPI("x", kod=kod, szczegoly=szczeg))
            with self.assertRaises(api.BrakTrasy):
                k.profil_sprawdz("t", [])
        k._wywolaj = mock.Mock(side_effect=api.BladAPI("x", kod=422, szczegoly='{"detail":"tresc za długa"}'))
        with self.assertRaises(api.BladAPI) as e:
            k.profil_sprawdz("t", [])
        self.assertNotIsInstance(e.exception, api.BrakTrasy)


PRZYCHODZACA = {"id": "aaaaaaaa-0000-4000-8000-000000000001", "ticket_id": TICKET, "kierunek": "in",
                "konto_id": "k1", "od": "Jan <jan@przyklad.test>", "adresaci": ["biuro@dpakula.test"], "dw": [],
                "temat": "Raport", "message_id": "<a@przyklad.test>", "stan": "odebrana"}


class TestPoczta(ZTrescia):
    def uruchom_poczte(self, atrapa, tresc, **flagi):
        k = _klient(atrapa)
        k.zapisy, k.wysylki = [], []
        k.wiadomosci_sprawy = lambda sid: [PRZYCHODZACA]
        k.wiadomosc_poczty = lambda wid: PRZYCHODZACA
        k.konta_poczty = lambda: [{"id": "k1", "adres": "biuro@dpakula.test"}]
        k.szkic_poczty = lambda sid: None
        k.zapisz_szkic_poczty = lambda sid, cialo: (k.zapisy.append(cialo) or {"wiadomosc_id": "g1", "wersja": {"nr": 1}})
        k.wyslij_szkic_poczty = lambda sid, **kw: (k.wysylki.append(kw) or {"stan": "wyslana"})
        args = SimpleNamespace(sprawa=LINK, org="przyklad", na=None, opis=self.plik(tresc), do_akceptu=False,
                               akceptujacy=None, wyslij=False, json=True, adresat=None)
        for n, v in flagi.items():
            setattr(args, n, v)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "_sprawa_poczty", return_value=(k, TICKET)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = cli.polecenie_poczta_odpowiedz(args)
        return kod, out.getvalue(), err.getvalue(), k

    def test_ostrzezenie_szkic_zapisany_z_wynikiem_formy(self):
        a = AtrapaSF()
        kod, out, err, k = self.uruchom_poczte(a, "Dzień dobry,\n\nw załączeniu raport.", wyslij=True)
        self.assertEqual(kod, 0, err)
        self.assertEqual((len(k.zapisy), len(k.wysylki)), (1, 1))
        self.assertEqual(a.sprawdzenia[0]["odbiorcy"], ["jan@przyklad.test"])      # Do z wątku (bez własnej skrzynki)
        self.assertEqual(a.sprawdzenia[0]["kanal"], "email")
        self.assertEqual(json.loads(out)["forma"]["wynik"], "ostrzezenie")

    def test_odmowa_bez_szkicu_i_wysylki(self):
        kod, out, err, k = self.uruchom_poczte(AtrapaSF(tryb="odmow"), "Dzień dobry,\n\nraport.", wyslij=True)
        self.assertEqual(kod, forma.KOD_ODMOWY)
        self.assertEqual((k.zapisy, k.wysylki), ([], []))
        self.assertEqual(json.loads(out)["akcja"], "odmowa_formy")
        self.assertFalse(json.loads(out)["forma"]["wyslano"])


class TestFunkcjeCzyste(unittest.TestCase):

    def test_adresaci_sprawy(self):
        self.assertEqual(forma.adresaci_sprawy([
            {"email": "Jan@PRZYKLAD.test", "kind": "client"}, {"email": "jan@przyklad.test", "kind": "client"},
            {"email": "zespol@x.test", "kind": "team"}, {"email": "cichy@x.test", "kind": "client", "notify_on": "none"},
            {"email": "", "kind": "client"}, "śmieć"]), ["jan@przyklad.test"])

    def test_brak_dostepu_bez_podpowiedzi_o_braku_profilu(self):
        w = forma.ocen({"wynik": "ok", "dostep": "brak", "uwagi": [],
                        "profil": {"odbiorcy": [{"email": "jan@przyklad.test", "warstwa": "platforma", "dostep": "brak"}]}},
                       ["jan@przyklad.test"])
        self.assertTrue(w.wolno)
        self.assertEqual(w.bez_profilu, [])
        self.assertIn("brak dostępu do profili", " ".join(w.linie))

    def test_uwagi_terminowe_nie_blokuja_bez_odmowy(self):
        w = forma.ocen({"wynik": "ostrzezenie", "tryb": "odmow", "dostep": "pelny",
                        "uwagi": [{"kod": "termin_pozniejszy", "warstwa": "organizacja", "opis": "termin", "podpowiedz": "19.12.2026"}],
                        "profil": {"odbiorcy": []}}, [])
        self.assertTrue(w.wolno)                  # decyduje `wynik` z SF, nie tryb — polityka terminów nigdy nie odmawia


if __name__ == "__main__":
    unittest.main()

"""Kit: `sf-kit poczta wiadomosci|odpowiedz` — odpowiedź e-mailem w wątku wiadomości sprawy (SF-491 1b).

v1.0.0 (01.12.2026) - APro Agents / borys-sf

CZEGO PILNUJĄ
· „odpowiedz wszystkim”: Do = nadawca, DW = reszta adresatów i DW bez własnych skrzynek (wielkość liter bez znaczenia);
  odpowiedź na własną wychodzącą = jej Do/DW; temat „Re: …” bez podwajania (Re/RE/Odp/AW zostają);
· bez `--na` = ostatnia PRZYCHODZĄCA tej sprawy — także gdy serwer (sprzed 1b) zignoruje `?sprawa=` i odda całą skrzynkę;
· wiadomość obcej sprawy albo bez Message-ID = odmowa PRZED zapisem szkicu;
· domyślnie tylko szkic (żadnego akceptu ani wysyłki); istniejący szkic → `oczekiwany_nr` (bez cichego nadpisania);
· `--wyslij` niesie Idempotency-Key zależny od (sprawa, szkic, wersja) — ponowienie nie wyśle drugi raz;
· `--do-akceptu` z `--wyslij` = kod 2 bez zapytania; błąd wysyłki = kod 1, szkic zostaje;
· treść z pliku jako escapowany HTML (bez wstrzyknięcia znaczników).

Uruchomienie: `python3 -m unittest testy.test_poczta_sf491` (stdin z /dev/null).
"""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, poczta  # noqa: E402
from sf_kit.api import BladAPI, BrakTrasy, Klient  # noqa: E402

SPRAWA = "11111111-1111-4111-8111-111111111111"
OBCA = "22222222-2222-4222-8222-222222222222"
KONTO = "33333333-3333-4333-8333-333333333333"
PRZYCHODZACA = {"id": "aaaaaaaa-0000-4000-8000-000000000001", "ticket_id": SPRAWA, "kierunek": "in",
                "konto_id": KONTO, "od": "Klient <klient@firma.pl>", "adresaci": ["biuro@dpakula.pl", "kolega@firma.pl"],
                "dw": ["szef@firma.pl", "BIURO@dpakula.pl"], "temat": "Oferta na stronę",
                "message_id": "<abc@firma.pl>", "stan": "odebrana"}
WYCHODZACA = {**PRZYCHODZACA, "id": "aaaaaaaa-0000-4000-8000-000000000002", "kierunek": "out",
              "od": "biuro@dpakula.pl", "adresaci": ["klient@firma.pl"], "dw": ["biuro@dpakula.pl", "szef@firma.pl"],
              "message_id": "<out@dpakula.pl>", "stan": "wyslana"}


class TestLogika(unittest.TestCase):
    def test_temat_bez_podwajania_przedrostka(self):
        self.assertEqual(poczta.temat_odpowiedzi("Oferta"), "Re: Oferta")
        for t in ("Re: Oferta", "RE: Oferta", "Odp: Oferta", "AW: Oferta", "Re[2]: Oferta"):
            self.assertEqual(poczta.temat_odpowiedzi(t), t)
        self.assertEqual(poczta.temat_odpowiedzi(None), "Re:")
        self.assertEqual(poczta.temat_odpowiedzi("Rekrutacja"), "Re: Rekrutacja")

    def test_odpowiedz_wszystkim_na_przychodzaca_bez_wlasnej_skrzynki(self):
        do, dw = poczta.adresaci_odpowiedzi(PRZYCHODZACA, wlasne={"Biuro@DPAKULA.pl"})
        self.assertEqual(do, ["klient@firma.pl"])
        self.assertEqual(dw, ["kolega@firma.pl", "szef@firma.pl"])

    def test_odpowiedz_na_wlasna_wychodzaca_powtarza_jej_adresatow(self):
        do, dw = poczta.adresaci_odpowiedzi(WYCHODZACA, wlasne={"biuro@dpakula.pl"})
        self.assertEqual((do, dw), (["klient@firma.pl"], ["szef@firma.pl"]))

    def test_nadawca_to_wlasna_skrzynka_odpowiada_reszcie(self):
        w = {**PRZYCHODZACA, "od": "biuro@dpakula.pl"}
        do, dw = poczta.adresaci_odpowiedzi(w, wlasne={"biuro@dpakula.pl"})
        self.assertEqual((do, dw), (["kolega@firma.pl"], ["szef@firma.pl"]))

    def test_wybor_ostatniej_przychodzacej_tej_sprawy(self):
        pozycje = [WYCHODZACA, {**PRZYCHODZACA, "id": "x-obca", "ticket_id": OBCA}, PRZYCHODZACA]
        self.assertEqual(poczta.wybierz(pozycje, SPRAWA)["id"], PRZYCHODZACA["id"])
        with self.assertRaises(poczta.ZlaWiadomosc):
            poczta.wybierz([WYCHODZACA], SPRAWA)

    def test_obca_sprawa_i_brak_message_id_to_odmowa(self):
        with self.assertRaises(poczta.ZlaWiadomosc):
            poczta.sprawdz({**PRZYCHODZACA, "ticket_id": OBCA}, SPRAWA)
        with self.assertRaises(poczta.ZlaWiadomosc):
            poczta.sprawdz({**PRZYCHODZACA, "message_id": None}, SPRAWA)

    def test_tresc_escapowana_w_akapitach(self):
        h = poczta.html_z_tekstu("Dzień dobry,\n<script>x</script>\n\nPozdrawiam")
        self.assertEqual(h, "<p>Dzień dobry,<br>&lt;script&gt;x&lt;/script&gt;</p><p>Pozdrawiam</p>")

    def test_klucz_wysylki_staly_dla_wersji(self):
        a = poczta.klucz_wysylki(SPRAWA, "g", 3)
        self.assertEqual(a, poczta.klucz_wysylki(SPRAWA, "g", 3))
        self.assertNotEqual(a, poczta.klucz_wysylki(SPRAWA, "g", 4))


class _Klient:
    def __init__(self, *, lista=None, karty=None, szkic=None, blad_wysylki=None):
        self.lista = lista if lista is not None else [PRZYCHODZACA]
        self.karty = karty or {PRZYCHODZACA["id"]: PRZYCHODZACA, WYCHODZACA["id"]: WYCHODZACA}
        self.szkic, self.blad_wysylki = szkic, blad_wysylki
        self.zapisy, self.akcepty, self.wysylki = [], [], []

    def wiadomosci_sprawy(self, sid):
        return self.lista

    def wiadomosc_poczty(self, wid):
        if wid not in self.karty:
            raise BladAPI("Nie ma takiej wiadomości", kod=404)
        return self.karty[wid]

    def konta_poczty(self):
        return [{"id": KONTO, "adres": "biuro@dpakula.pl"}]

    def szkic_poczty(self, sid):
        return self.szkic

    def profil_sprawdz(self, tresc, odbiorcy, *, kanal=None, sprawa=None):
        # SF-622 E7: SF jak dziś na PROD — trasy sprawdzania formy jeszcze nie ma (wdrożenie E13).
        raise BrakTrasy("ten serwer SF nie ma jeszcze sprawdzania profilu (POST …/sprawdz, 405)", kod=404)

    def zapisz_szkic_poczty(self, sid, cialo):
        self.zapisy.append(cialo)
        return {"wiadomosc_id": "glowa-1", "nowa": True, "wersja": {"nr": (cialo.get("oczekiwany_nr") or 0) + 1}}

    def akcept_szkicu_poczty(self, sid, *, nr, akceptujacy=None):
        self.akcepty.append((nr, akceptujacy))
        return {"blok_id": "b1", "nr": nr, "numer": 1501, "istnial": False}

    def wyslij_szkic_poczty(self, sid, *, nr, klucz, tresc=None):
        self.wysylki.append((nr, klucz))
        self.tresc_wysylki = tresc                  # 0.25.60: treść dla bramki obietnic
        if self.blad_wysylki:
            raise self.blad_wysylki
        return {"stan": "wyslana"}


class TestPolecenie(unittest.TestCase):
    def setUp(self):
        self.kat = Path(tempfile.mkdtemp())
        self.plik = self.kat / "odp.md"
        self.plik.write_text("Dzień dobry,\n\nprzesyłam ofertę.", encoding="utf-8")

    def _uruchom(self, klient, **flagi):
        args = SimpleNamespace(sprawa="SF-491", org="sf", na=None, opis=str(self.plik), do_akceptu=False,
                               akceptujacy=None, wyslij=False, json=True)
        for k, v in flagi.items():
            setattr(args, k, v)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "_sprawa_poczty", return_value=(klient, SPRAWA)), \
                redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_poczta_odpowiedz(args)
        return kod, out.getvalue(), err.getvalue()

    def test_domyslnie_tylko_szkic_w_watku_ostatniej_przychodzacej(self):
        k = _Klient(lista=[WYCHODZACA, PRZYCHODZACA])
        kod, out, _ = self._uruchom(k)
        self.assertEqual(kod, 0)
        cialo = k.zapisy[0]
        self.assertEqual(cialo["w_odpowiedzi_na"], PRZYCHODZACA["id"])
        self.assertEqual((cialo["konto_id"], cialo["do"], cialo["temat"]), (KONTO, ["klient@firma.pl"],
                                                                            "Re: Oferta na stronę"))
        self.assertNotIn("oczekiwany_nr", cialo)
        self.assertEqual((k.akcepty, k.wysylki), ([], []))
        self.assertEqual(json.loads(out)["akcja"], "szkic")

    def test_istniejacy_szkic_daje_oczekiwany_nr(self):
        k = _Klient(szkic={"wersja": {"nr": 4}})
        self.assertEqual(self._uruchom(k)[0], 0)
        self.assertEqual(k.zapisy[0]["oczekiwany_nr"], 4)
        self.assertTrue(k.zapisy[0]["checkpoint"])

    def test_na_wiadomosc_obcej_sprawy_bez_zapisu(self):
        obca = {**PRZYCHODZACA, "id": "obca", "ticket_id": OBCA}
        k = _Klient(karty={"obca": obca})
        kod, _, err = self._uruchom(k, na="obca")
        self.assertEqual((kod, k.zapisy), (1, []))
        self.assertIn("nie należy do wskazanej sprawy", err)

    def test_brak_przychodzacych_bez_zapisu(self):
        k = _Klient(lista=[WYCHODZACA])
        self.assertEqual(self._uruchom(k)[0], 1)
        self.assertEqual(k.zapisy, [])

    def test_wyslij_niesie_staly_klucz_idempotencji(self):
        k = _Klient()
        self.assertEqual(self._uruchom(k, wyslij=True)[0], 0)
        self.assertEqual(self._uruchom(k, wyslij=True)[0], 0)
        self.assertEqual(k.wysylki[0], k.wysylki[1])
        self.assertEqual(k.wysylki[0][1], poczta.klucz_wysylki(SPRAWA, "glowa-1", 1))
        self.assertTrue(k.tresc_wysylki, "0.25.60: CLI podaje treść maila bramce obietnic (bez drugiego odczytu szkicu)")

    def test_blad_wysylki_to_kod_1_a_szkic_zostaje(self):
        k = _Klient(blad_wysylki=BladAPI("wymaga akceptu", kod=409))
        kod, out, _ = self._uruchom(k, wyslij=True)
        self.assertEqual(kod, 1)
        self.assertEqual(len(k.zapisy), 1)
        self.assertIn("wymaga akceptu", json.loads(out)["blad"])

    def test_do_akceptu_z_akceptujacym(self):
        k = _Klient()
        self.assertEqual(self._uruchom(k, do_akceptu=True, akceptujacy="u-1")[0], 0)
        self.assertEqual((k.akcepty, k.wysylki), ([(1, "u-1")], []))

    def test_sprzeczne_flagi_kod_2_bez_zapytania(self):
        k = _Klient()
        self.assertEqual(self._uruchom(k, do_akceptu=True, wyslij=True)[0], 2)
        self.assertEqual(self._uruchom(k, akceptujacy="u-1")[0], 2)
        self.assertEqual(k.zapisy, [])


class TestKlient(unittest.TestCase):
    def test_wysylka_z_naglowkiem_idempotencji(self):
        k = Klient(baza="https://sf.test", klucz="sfk_x", organizacja="org")
        with mock.patch.object(k, "_wywolaj", return_value={"stan": "wyslana"}) as w:
            k.wyslij_szkic_poczty(SPRAWA, nr=2, klucz="sf-kit-abc")
        w.assert_called_once_with("POST", f"poczta/sprawy/{SPRAWA}/szkic/wyslij", cialo={"nr": 2},
                                  dodatkowe={"Idempotency-Key": "sf-kit-abc"})

    def test_brak_szkicu_to_none(self):
        k = Klient(baza="https://sf.test", klucz="sfk_x", organizacja="org")
        with mock.patch.object(k, "_wywolaj", side_effect=BladAPI("brak", kod=404)):
            self.assertIsNone(k.szkic_poczty(SPRAWA))

    def test_lista_pyta_o_sprawe(self):
        k = Klient(baza="https://sf.test", klucz="sfk_x", organizacja="org")
        with mock.patch.object(k, "_wywolaj", return_value={"pozycje": [PRZYCHODZACA]}) as w:
            self.assertEqual(k.wiadomosci_sprawy(SPRAWA), [PRZYCHODZACA])
        self.assertIn(f"sprawa={SPRAWA}", w.call_args.args[1])


if __name__ == "__main__":
    unittest.main()

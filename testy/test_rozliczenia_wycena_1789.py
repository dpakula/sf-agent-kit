"""ADVERTPR-1789: wycena za sprawę w Kicie — `rozliczenia wycena | nalicz | sprawa` (30.12.2026).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

Trasy SF są na PROD (`/openapi.json` 30.12): `POST /billing/quotes` (superadmin; `QuoteCreate`: customer_id, ticket_id,
billing_type wymagane; amount albo amount_net + vat_rate; title ≤ 120), `POST /billing/quotes/{id}/nalicz`,
`GET /billing/tickets/{id}/settlement`. Kit nie dodaje tras ani uprawnień.

CZEGO PILNUJĘ
═════════════
1. Kwoty jako napisy Decimal („1230,5” → „1230.50”), `--netto` tylko z `--vat`, nie wszystko naraz, VAT 0–100,
   tytuł ≤ 120 — zła wartość = kod 2 i ZERO zapisu.
2. Podmiot rozliczany: id, początek id (≥ 6), nazwa; bez `--klient` jedyny podmiot; kilka/zero = kod 2 z listą.
3. `wycena --sucho` = ciało na ekranie, bez POST; zwykła = POST z ciałem dla sprawy z Organizacji klienta.
4. 403 „superadmin only” = zdanie TYLKO_SUPERADMIN, kod 1. `nalicz` powtórzone = „już naliczone” (SF idempotentne).
5. `sprawa` = wyceny + link płatności albo zdanie, że linku jeszcze nie ma.
Tylko atrapy — bez sieci i bez pęku kluczy.
"""
from __future__ import annotations

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, rozliczenia  # noqa: E402
from sf_kit.api import BladAPI, BrakOdpowiedzi  # noqa: E402

SPRAWA = {"id": "t-1366", "ticket_prefix": "ABC", "ticket_number": 1366}
KL = {"id": "c1c1c1c1-0000-4000-8000-000000000001", "name": "Klient A", "kind": "tenant_portal"}
KL2 = {"id": "c2c2c2c2-0000-4000-8000-000000000002", "name": "Projekt B", "kind": "project"}


class Atrapa:
    def __init__(self, klienci=None, blad=None, nowa=True):
        self.klienci = [KL] if klienci is None else klienci
        self.blad, self.nowa = blad, nowa
        self.zapisy = []

    def rozl_klienci(self):
        return self.klienci

    def rozl_wycena(self, cialo):
        if self.blad:
            raise self.blad
        self.zapisy.append(("wycena", cialo))
        return {"id": "q1", "amount": "1230.00", "amount_net": cialo.get("amount_net"), "vat_rate": cialo.get("vat_rate"),
                "status": "pending_acceptance" if cialo["requires_acceptance"] else "accepted",
                "billing_type": cialo["billing_type"], "title": cialo.get("title")}

    def rozl_nalicz(self, wid):
        self.zapisy.append(("nalicz", wid))
        return {"item_id": "i1", "period": "2026-12", "amount": "1230.00", "status": "pending", "nowa": self.nowa}

    def rozl_rozliczenie_sprawy(self, tid):
        return {"quotes": [{"id": "q1", "amount": "1230.00", "status": "accepted", "billing_type": "billable"}],
                "pay_by_link": None, "statement_status": None}


class TestCialo(unittest.TestCase):
    def test_kwoty_i_pola(self):
        c = rozliczenia.cialo_wyceny(klient_id="k", sprawa_id="t", netto="1 000", vat="23", kwota=None,
                                     tytul="  Project  English, Start ", notatka=" n ")
        self.assertEqual(c, {"customer_id": "k", "ticket_id": "t", "billing_type": "billable",
                             "requires_acceptance": False, "currency": "PLN", "amount_net": "1000.00",
                             "vat_rate": "23.00", "title": "Project English, Start", "notes": "n"})
        self.assertEqual(rozliczenia.cialo_wyceny(klient_id="k", sprawa_id="t", netto=None, vat=None, kwota="1230,5",
                                                  tytul=None)["amount"], "1230.50")

    def test_zle_wejscie(self):
        przypadki = [dict(netto="100", vat=None, kwota=None), dict(netto=None, vat=None, kwota=None),
                     dict(netto="100", vat="23", kwota="123"), dict(netto="100", vat="123", kwota=None),
                     dict(netto=None, vat=None, kwota="12,345"), dict(netto=None, vat=None, kwota="-5"),
                     dict(netto=None, vat=None, kwota="1e3")]
        for p in przypadki:
            with self.subTest(p=p), self.assertRaises(ValueError):
                rozliczenia.cialo_wyceny(klient_id="k", sprawa_id="t", tytul=None, **p)
        with self.assertRaises(ValueError):
            rozliczenia.cialo_wyceny(klient_id="k", sprawa_id="t", netto=None, vat=None, kwota="1", tytul="x" * 121)
        self.assertEqual(rozliczenia.cialo_wyceny(klient_id="k", sprawa_id="t", netto=None, vat=None, kwota="1",
                                                  tytul="x" * 120)["title"], "x" * 120)

    def test_netto_bez_vat_mowi_dlaczego(self):
        for p in (dict(netto="100", vat=None), dict(netto=None, vat="23")):
            with self.subTest(p=p), self.assertRaises(ValueError) as ctx:
                rozliczenia.cialo_wyceny(klient_id="k", sprawa_id="t", kwota=None, tytul=None, **p)
            self.assertIn("podaje się razem", str(ctx.exception))

    def test_klient(self):
        self.assertIs(rozliczenia.znajdz_klienta([KL], None), KL)
        self.assertIs(rozliczenia.znajdz_klienta([KL, KL2], "projekt b"), KL2)
        self.assertIs(rozliczenia.znajdz_klienta([KL, KL2], "c2c2c2"), KL2)
        self.assertIs(rozliczenia.znajdz_klienta([KL, KL2], KL["id"]), KL)
        for zle, fraza in ((None, "podaj --klient"), ("c2c2c", "nie ma takiego"), ("nikt", "nie ma takiego")):
            with self.subTest(zle=zle), self.assertRaises(ValueError) as ctx:
                rozliczenia.znajdz_klienta([KL, KL2], zle)
            self.assertIn(fraza, str(ctx.exception))
        with self.assertRaises(ValueError) as ctx:
            rozliczenia.znajdz_klienta([], None)
        self.assertIn("klient --dodaj", str(ctx.exception))


class TestPolecenie(unittest.TestCase):
    def _uruchom(self, argv, k):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(adres="https://sf.test")), \
                mock.patch.object(cli, "_klient_dla_zapisu", return_value=(k, None)), \
                mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=(SPRAWA, None)), \
                redirect_stdout(out), redirect_stderr(err):
            kod = cli.main(argv)
        return kod, out.getvalue(), err.getvalue()

    def test_wycena_zapis(self):
        k = Atrapa()
        kod, out, err = self._uruchom(["--org", "klient-a", "rozliczenia", "wycena", "ABC-1366", "--netto", "1000",
                                       "--vat", "23", "--tytul", "Start"], k)
        self.assertEqual(kod, 0, err)
        [(rodzaj, cialo)] = k.zapisy
        self.assertEqual((rodzaj, cialo["ticket_id"], cialo["customer_id"]), ("wycena", "t-1366", KL["id"]))
        self.assertIn("✓ wycena na ABC-1366", out)
        self.assertIn("sf-kit rozliczenia nalicz q1", out)

    def test_wycena_z_akceptacja_mowi_o_czekaniu(self):
        _, out, _ = self._uruchom(["rozliczenia", "wycena", "ABC-1366", "--kwota", "1230", "--akceptacja"], Atrapa())
        self.assertIn("Czeka na akceptację klienta", out)

    def test_sucho_bez_zapisu(self):
        k = Atrapa()
        kod, out, _ = self._uruchom(["rozliczenia", "wycena", "ABC-1366", "--kwota", "1230", "--sucho"], k)
        self.assertEqual((kod, k.zapisy), (0, []))
        self.assertIn('"amount": "1230.00"', out)

    def test_zle_dane_kod_2_bez_zapisu(self):
        for argv in (["--netto", "1000"], ["--kwota", "abc"], ["--kwota", "1", "--klient", "nikt"]):
            with self.subTest(argv=argv):
                k = Atrapa()
                kod, _, _ = self._uruchom(["rozliczenia", "wycena", "ABC-1366", *argv], k)
                self.assertEqual((kod, k.zapisy), (2, []))

    def test_superadmin_only(self):
        k = Atrapa(blad=BladAPI("nie wolno (403)", kod=403, szczegoly='{"detail": "superadmin only"}'))
        kod, _, err = self._uruchom(["rozliczenia", "wycena", "ABC-1366", "--kwota", "1"], k)
        self.assertEqual(kod, 1)
        self.assertIn("wymaga superadmina", err)

    def test_nalicz_i_powtorka(self):
        kod, out, _ = self._uruchom(["rozliczenia", "nalicz", "q1"], Atrapa())
        self.assertEqual(kod, 0)
        self.assertIn("✓ naliczone: pozycja i1", out)
        self.assertIn("już naliczone", self._uruchom(["rozliczenia", "nalicz", "q1"], Atrapa(nowa=False))[1])

    def test_sprawa(self):
        kod, out, _ = self._uruchom(["rozliczenia", "sprawa", "ABC-1366"], Atrapa())
        self.assertEqual(kod, 0)
        self.assertIn("Rozliczenie ABC-1366: wycen 1", out)
        self.assertIn("Linku płatności jeszcze nie ma", out)
        _, out, _ = self._uruchom(["rozliczenia", "sprawa", "ABC-1366", "--json"], Atrapa())
        self.assertEqual(json.loads(out)["quotes"][0]["id"], "q1")



class TestBramkaEe88480e(unittest.TestCase):
    """Bramka seweryn-watchera: powtórzona wycena po timeoucie = druga wycena u klienta."""

    def _wywolaj(self, funkcja, blad):
        klient = mock.Mock()
        klient.rozl_klienci.return_value = [{"id": "aaaaaaaa-1", "name": "Firma"}]
        klient.rozl_wycena.side_effect = klient.rozl_nalicz.side_effect = blad
        args = SimpleNamespace(_sprawa={"id": "t"}, _numer="ABC-1", netto=None, vat=None, kwota="100", tytul=None, klient=None,
                               typ="billable", akceptacja=False, notatka=None, sucho=False, json=False, wycena="q1")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            kod = funkcja(klient, args)
        return kod, err.getvalue()

    def test_brak_odpowiedzi_to_kod_3_i_sprawdzenie(self):
        for blad in (BrakOdpowiedzi("timeout"), BladAPI("brama", kod=504)):
            kod, tekst = self._wywolaj(rozliczenia.wycena, blad)
            self.assertEqual(kod, 3)
            self.assertIn("stan NIEZNANY", tekst)
            self.assertIn("sf-kit rozliczenia sprawa ABC-1", tekst)
            kod, tekst = self._wywolaj(rozliczenia.nalicz, blad)
            self.assertEqual(kod, 3)
            self.assertIn("powtórzenie jest tu bezpieczne", tekst)

    def test_zwykla_odmowa_dalej_kod_1(self):
        for f in (rozliczenia.wycena, rozliczenia.nalicz):
            self.assertEqual(self._wywolaj(f, BladAPI("złe dane", kod=422))[0], 1)

    def test_zero_tylko_w_ryczalcie(self):
        dane = dict(klient_id="k", sprawa_id="t", tytul=None)
        for kwoty in (dict(netto=None, vat=None, kwota="0"), dict(netto="0,00", vat="23", kwota=None)):
            with self.assertRaises(ValueError):
                rozliczenia.cialo_wyceny(**dane, **kwoty)
            rozliczenia.cialo_wyceny(**dane, **kwoty, typ="in_retainer")

if __name__ == "__main__":
    unittest.main()

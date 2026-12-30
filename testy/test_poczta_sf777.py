"""Kit: `sf-kit poczta odpowiedz [--na]` na serwerze bez SF-748 — 422 `extra_forbidden` na `w_odpowiedzi_na` (SF-777).

v1.0.0 (30.12.2026) - APro Agents / ireneusz

CZEGO PILNUJĄ
· kształt ciała `POST /poczta/sprawy/{id}/szkic/wersje`: pola `SzkicIn` z PROD (30.12) + `w_odpowiedzi_na` (SF-748),
  nic więcej — nowe pole w ciele ma być świadomą decyzją, a nie przypadkiem;
· 422 `extra_forbidden` na `w_odpowiedzi_na` = czytelna odmowa z SF-748, kod 1, JEDEN zapis (Kit nie ponawia bez pola
  wątku — serwer podpiąłby szkic pod ostatnią wiadomość sprawy, a adresaci są z wybranej); bez akceptu i wysyłki;
· inne 422 = dotychczasowy komunikat (rozpoznanie nie łapie cudzych pól);
· `--sucho` nie dotyka `szkic/wersje`, a w JSON pokazuje pole wątku i listę pól ciała.

Uruchomienie: `bash uruchamianie/testy.sh` (albo `python3 -m unittest testy.test_poczta_sf777`, stdin z /dev/null).
"""
from __future__ import annotations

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
from sf_kit.api import BladAPI  # noqa: E402
from testy.test_poczta_sf491 import PRZYCHODZACA, SPRAWA, WYCHODZACA, _Klient  # noqa: E402

#: Odpowiedź PROD z uwagi Agaty (Kit 0.25.29, 28.12 13:17) — kształt FastAPI/pydantic v2.
ODMOWA_PROD = json.dumps({"detail": [{"type": "extra_forbidden", "loc": ["body", "w_odpowiedzi_na"],
                                      "msg": "Extra inputs are not permitted", "input": PRZYCHODZACA["id"]}],
                          "kod": "validation_error", "komunikat": "Niepoprawne dane"})

#: `SzkicIn` z `https://sales-forge.pl/openapi.json` (30.12.2026), `additionalProperties: false`.
POLA_SZKICIN_PROD = {"konto_id", "do", "dw", "temat", "tresc_html", "tresc_text", "zalaczniki", "udw", "checkpoint",
                     "oczekiwany_nr"}


class _KlientBezSF748(_Klient):
    def __init__(self, szczegoly=ODMOWA_PROD, **kw):
        super().__init__(**kw)
        self.szczegoly = szczegoly

    def zapisz_szkic_poczty(self, sid, cialo):
        self.zapisy.append(cialo)
        raise BladAPI(f"wysłałem coś w złym kształcie (POST /poczta/…/szkic/wersje, 422). {self.szczegoly}",
                      kod=422, szczegoly=self.szczegoly)


class TestKsztaltCiala(unittest.TestCase):
    def test_pola_szkicu_to_szkicin_z_prod_plus_pole_watku(self):
        cialo = poczta.szkic(PRZYCHODZACA, "Dzień dobry", wlasne={"biuro@dpakula.pl"}, oczekiwany_nr=2)
        self.assertEqual(set(cialo) - POLA_SZKICIN_PROD, {"w_odpowiedzi_na"})
        self.assertEqual(cialo["w_odpowiedzi_na"], PRZYCHODZACA["id"])
        self.assertEqual(cialo["oczekiwany_nr"], 2)

    def test_rozpoznanie_tylko_pola_watku(self):
        self.assertTrue(poczta.serwer_bez_watku(BladAPI("x", kod=422, szczegoly=ODMOWA_PROD)))
        inne = ODMOWA_PROD.replace("w_odpowiedzi_na", "udw")
        self.assertFalse(poczta.serwer_bez_watku(BladAPI("x", kod=422, szczegoly=inne)))
        self.assertFalse(poczta.serwer_bez_watku(BladAPI("x", kod=400, szczegoly=ODMOWA_PROD)))
        brak_pola = ODMOWA_PROD.replace("extra_forbidden", "missing")
        self.assertFalse(poczta.serwer_bez_watku(BladAPI("x", kod=422, szczegoly=brak_pola)))


class TestPolecenie(unittest.TestCase):
    def setUp(self):
        self.kat = Path(tempfile.mkdtemp())
        self.plik = self.kat / "odp.md"
        self.plik.write_text("Dzień dobry,\n\nprzesyłam ofertę.", encoding="utf-8")

    def _uruchom(self, klient, **flagi):
        args = SimpleNamespace(sprawa="ADVERTPR-1802", org="advertpro-co", na=None, opis=str(self.plik),
                               do_akceptu=False, akceptujacy=None, wyslij=False, json=False)
        for k, v in flagi.items():
            setattr(args, k, v)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "_sprawa_poczty", return_value=(klient, SPRAWA)), \
                redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_poczta_odpowiedz(args)
        return kod, out.getvalue(), err.getvalue()

    def test_do_akceptu_z_na_na_serwerze_bez_sf748(self):
        """Polecenie z uwagi: `poczta odpowiedz … --do-akceptu` (z `--na` i bez) → odmowa wprost, nic dalej."""
        for na in (None, PRZYCHODZACA["id"]):
            with self.subTest(na=na):
                k = _KlientBezSF748()
                kod, out, err = self._uruchom(k, na=na, do_akceptu=True)
                self.assertEqual(kod, 1)
                self.assertEqual(len(k.zapisy), 1, "bez ponowienia zapisu bez pola wątku")
                self.assertEqual((k.akcepty, k.wysylki), ([], []))
                self.assertIn("SF-748", err)
                self.assertIn("w_odpowiedzi_na", err)
                self.assertNotIn("Odpowiedź mówi, którego pola brakuje", err)
                self.assertEqual(out, "")

    def test_json_mowi_powod(self):
        k = _KlientBezSF748()
        kod, out, _ = self._uruchom(k, json=True)
        self.assertEqual(kod, 1)
        wynik = json.loads(out)
        self.assertEqual((wynik["akcja"], wynik["powod"], wynik["kod_sf"]),
                         ("odmowa_serwera", "serwer_bez_w_odpowiedzi_na", 422))
        self.assertEqual(wynik["w_odpowiedzi_na"], PRZYCHODZACA["id"])

    def test_inne_422_po_staremu(self):
        k = _KlientBezSF748(szczegoly=ODMOWA_PROD.replace("w_odpowiedzi_na", "udw"))
        kod, _, err = self._uruchom(k)
        self.assertEqual(kod, 1)
        self.assertNotIn("SF-748", err)
        self.assertIn("422", err)

    def test_sucho_bez_zapisu_z_ksztaltem_ciala(self):
        k = _KlientBezSF748(lista=[WYCHODZACA, PRZYCHODZACA])
        kod, out, _ = self._uruchom(k, sucho=True, json=True)
        self.assertEqual(kod, 0)
        self.assertEqual(k.zapisy, [])
        wynik = json.loads(out)
        self.assertEqual(wynik["akcja"], "sucho")
        self.assertEqual(wynik["w_odpowiedzi_na"], PRZYCHODZACA["id"])
        self.assertIn("w_odpowiedzi_na", wynik["pola_szkicu"])
        self.assertNotIn("przesyłam ofertę", out, "treść maila nie wychodzi w wyniku --sucho")


if __name__ == "__main__":
    unittest.main()

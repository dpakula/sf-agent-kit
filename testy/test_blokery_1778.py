"""ADVERTPR-1778 (uwaga k-radziborza cb873928): `nastepne`, worker i czujka szarży pomijają zadania z niespełnioną
zależnością — NAJPIERW pole SF (relacja „blokuje” z `zlec --po`), treść pomocniczo.

v1.0.0 (26.12.2026) - APro Agents / ireneusz-localhost · Kit 0.25.43

CZEGO PILNUJĘ
1. Relacja `X blokuje TO` (cel = to zadanie), X ≠ completed/cancelled → powód z tytułem i statusem; X skończone → brak.
2. Relacja w drugą stronę (TO blokuje X), inny rodzaj albo bloker-sprawa → ignorowane.
3. Bloker niewidoczny (`dostepny: false`) albo nieczytelny → nie biorę.
4. Błąd odczytu relacji (np. 404 trasy, sieć) → nie blokuje (zostają zależności z treści).
5. `powod_niebrania(blokery=…)` sprawdza relacje PO bramce startu, PRZED treścią; `czy_biore_klientem` (czujka) i
   `pierwsze_do_wziecia` (worker) przekazują blokery; `GET /relacje?byt=task:<id>`.
"""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import kolejka  # noqa: E402
from sf_kit.api import BladAPI, BrakTrasy, Klient  # noqa: E402

TO = {"id": "t-to", "external_id": "z-to", "title": "Zadanie po E4", "ticket_id": "s-1", "body_md": ""}


def rel(zrodlo, cel, rodzaj="blokuje", dostepny=True, typ_zr="task"):
    return {"rodzaj": rodzaj, "zrodlo": {"typ": typ_zr, "id": zrodlo, "dostepny": dostepny, "etykieta": f"E-{zrodlo}"},
            "cel": {"typ": "task", "id": cel, "dostepny": True}}


class Klient_:
    def __init__(self, relacje=None, statusy=None, blad_relacji=None):
        self.relacje, self.statusy, self.blad_relacji = relacje or [], statusy or {}, blad_relacji
        self.wolania = []

    def relacje_bytu(self, typ, ident):
        self.wolania.append(("relacje", typ, ident))
        if self.blad_relacji:
            raise self.blad_relacji
        return self.relacje

    def zadanie(self, ident):
        self.wolania.append(("zadanie", ident))
        if isinstance(self.statusy.get(ident), Exception):
            raise self.statusy[ident]
        return {"id": ident, "status": self.statusy.get(ident, "queued"), "title": f"Bloker {ident}"}


def blok(klient):
    return kolejka.blokery_klientem(klient)(TO)


class TestBlokery(unittest.TestCase):
    def test_bloker_otwarty_to_powod(self):
        k = Klient_([rel("b-1", "t-to")], {"b-1": "in_progress"})
        powod = blok(k)
        self.assertIn("czeka na zadanie (relacja „blokuje” w SF)", powod)
        self.assertIn("„Bloker b-1” (in_progress)", powod)
        self.assertEqual(k.wolania[0], ("relacje", "task", "t-to"))

    def test_bloker_skonczony_brak_powodu(self):
        for st in ("completed", "cancelled"):
            self.assertIsNone(blok(Klient_([rel("b-1", "t-to")], {"b-1": st})), st)

    def test_ignoruje_druga_strone_inny_rodzaj_i_sprawe(self):
        k = Klient_([rel("t-to", "x-9"), rel("b-2", "t-to", rodzaj="dotyczy"), rel("s-9", "t-to", typ_zr="ticket")])
        self.assertIsNone(blok(k))
        self.assertFalse([w for w in k.wolania if w[0] == "zadanie"])

    def test_niewidoczny_i_nieczytelny_nie_biore(self):
        self.assertIn("niewidoczne dla klucza", blok(Klient_([rel("b-1", "t-to", dostepny=False)])))
        self.assertIn("nie odczytałem", blok(Klient_([rel("b-1", "t-to")], {"b-1": BladAPI("500", kod=500)})))

    def test_0_25_44_skasowany_bloker_404_nie_blokuje(self):
        self.assertIsNone(blok(Klient_([rel("b-1", "t-to")], {"b-1": BladAPI("404", kod=404)})))
        k = Klient_([rel("b-1", "t-to"), rel("b-2", "t-to")], {"b-1": BladAPI("404", kod=404), "b-2": "queued"})
        self.assertIn("Bloker b-2", blok(k))

    def test_blad_odczytu_relacji_nie_blokuje(self):
        for blad in (BrakTrasy("404", kod=404), BladAPI("brak sieci")):
            self.assertIsNone(blok(Klient_(blad_relacji=blad)))

    def test_klient_bez_trasy_relacji_nie_blokuje(self):
        self.assertIsNone(kolejka.blokery_klientem(SimpleNamespace())(TO))

    def test_api_relacje_bytu(self):
        k = Klient(baza="https://sf.example", klucz="K")
        with mock.patch.object(k, "_wywolaj", return_value={"pozycje": [rel("b", "t")]}) as w:
            self.assertEqual(len(k.relacje_bytu("task", "t-to")), 1)
        w.assert_called_once_with("GET", "relacje?byt=task%3At-to")


class TestWpiecie(unittest.TestCase):
    def test_kolejnosc_bramka_blokery_tresc(self):
        bez_sprawy = lambda z: (_ for _ in ()).throw(AssertionError("treść nie powinna być czytana"))
        powod = kolejka.powod_niebrania(TO, bez_sprawy, {}, None, blokery=lambda z: "czeka na zadanie X")
        self.assertEqual(powod, "czeka na zadanie X")
        z_bramka = dict(TO, title="[czeka na start] coś")
        wolane = []
        kolejka.powod_niebrania(z_bramka, bez_sprawy, {}, None, blokery=lambda z: wolane.append(z) or "x")
        self.assertEqual(wolane, [], "bramka startu rozstrzyga przed relacjami")

    def test_czy_biore_klientem_czujka(self):
        k = Klient_([rel("b-1", "t-to")], {"b-1": "queued"})
        k.zadanie_szczegol = None
        powod = kolejka.czy_biore_klientem(k, TO)
        self.assertIn("relacja „blokuje”", powod)

    def test_worker_pierwsze_do_wziecia_pomija_zablokowane(self):
        drugie = dict(TO, id="t-2", external_id="z-2")
        blokery = lambda z: "czeka" if z["id"] == "t-to" else None
        wziete, pominiete = kolejka.pierwsze_do_wziecia([TO, drugie], lambda z: ([], None), None, blokery=blokery)
        self.assertEqual((wziete["id"], [p[0]["id"] for p in pominiete]), ("t-2", ["t-to"]))


if __name__ == "__main__":
    unittest.main()

"""ADVERTPR-1779: `sf-kit nastepne` bez `--org` czyta kolejkę we WSZYSTKICH Organizacjach agenta.

v2.0.0 (31.12.2026) - APro Agents / ireneusz-localhost — członkostwo wystarcza do odczytu; wspólna kolejność; slug
                       z członkostwa; 403 przy podjęciu = pomijam i biorę następne
v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost — zdanie o Organizacjach pominiętych bez nadań

Zgłoszenie 25.12: agent widział „Kolejka pusta (1 Organizacji)”, a zadania leżały w drugiej Organizacji — tej, w której
jego klucz nie miał nadań. v1.0.0 tylko o tym mówiła („odczyt i tak by odmówił”). Kod SF mówi co innego: klucz
osobisty wchodzi do Organizacji po samym członkostwie, a `GET /tasks` nie wymaga nadania. Od v2.0.0 Kit czyta
kolejkę wszędzie, gdzie jest członkiem.

CZEGO PILNUJĘ
═════════════
1. Dwie Organizacje (jedna bez nadań): obie przeczytane; zadanie z drugiej Organizacji jest widoczne.
2. Kolejność wspólna dla Organizacji: tryb (instant-urgent → instant → zwykły → niski) → priorytet → termin.
3. Klucz z członkostwem tylko w jednej Organizacji: czyta tylko ją, pusta kolejka wymienia ją po slugu.
4. Slug agenta z członkostwa danej Organizacji (SF-32); bez niego slug z ustawień.
5. `--org` zawęża do jednej (także bez nadań); `--org` nieznanej = `brak_organizacji`, bez czytania.
6. Podjęcie z 403 (brak nadania do zmiany statusu): pomijam z powodem i biorę następne z innej Organizacji;
   gdy nic innego nie ma — `powod: bez_nadan`, kod 0.
Tylko atrapy — bez sieci i bez pęku kluczy.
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

from sf_kit import cli, kolejka  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402
from sf_kit.tozsamosc import Organizacja, Tozsamosc  # noqa: E402


def _zad(id_, *, tryb="zwykly", priority="medium", deadline=None, ticket=None):
    return {"id": id_, "external_id": id_, "title": f"zadanie {id_}", "status": "queued", "tryb_wykonania": tryb,
            "priority": priority, "deadline": deadline, "ticket_id": ticket, "version": 1,
            "created_at": "2026-12-30T10:00:00Z"}


class _Org:
    """Widok klienta w jednej Organizacji."""

    def __init__(self, wlasciciel, uuid):
        self.w, self.uuid = wlasciciel, uuid

    def moje_zadania(self, *, slug, status="queued"):
        self.w.czytane.append((self.uuid, slug))
        if self.uuid in self.w.bez_odczytu:
            raise BladAPI("Forbidden", kod=403)
        return [dict(z, assigned_agent_slug=slug) for z in self.w.kolejki.get(self.uuid, [])]

    def ustaw_status(self, id_, status, wersja=None):
        if self.uuid in self.w.bez_prawa:
            raise BladAPI("Missing permission: tasks:own", kod=403)
        self.w.podjete.append((self.uuid, id_))

    def komentarz_zadania(self, id_, tresc):
        return {}


class _Klient:
    def __init__(self, kolejki=None, bez_prawa=(), bez_odczytu=()):
        self.bez_odczytu = set(bez_odczytu)
        self.kolejki = kolejki or {}
        self.bez_prawa = set(bez_prawa)
        self.czytane: list = []
        self.podjete: list = []

    def w_organizacji(self, uuid):
        return _Org(self, uuid)


class TestOrganizacje(unittest.TestCase):
    def setUp(self):
        kat = tempfile.mkdtemp()
        self.konf = SimpleNamespace(slug="ag", tryb="kolejka", rejestr_floty=str(Path(kat) / "brak.json"),
                                    tempo_katalog=kat, adres="https://sf.test", tory="")
        self.orgi = [Organizacja("u1", "org-a", "Org A", agent_slug="ag", uprawnienia=["tasks:own"]),
                     Organizacja("u2", "org-b", "Org B", uprawnienia=[])]

    def _uruchom(self, klient, **flagi):
        args = SimpleNamespace(**{"po_end_task": False, "sucho": True, "mimo_to": False, "json": False,
                                  "org": None, **flagi})
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=self.konf), \
                mock.patch.object(cli, "_klient_bez_organizacji", return_value=klient), \
                mock.patch.object(cli, "_tozsamosc", return_value=Tozsamosc("A", "agent", "sk", "user", False,
                                                                           self.orgi)), \
                mock.patch.object(cli, "_zalegle_agenta", return_value=([], None, None)), \
                mock.patch.object(cli.statki_floty, "zglos", return_value=None), \
                mock.patch.object(kolejka, "martwe_klientem", return_value=lambda z: None), \
                mock.patch.object(kolejka, "blokery_klientem", return_value=lambda z: None), \
                mock.patch.object(kolejka, "powod_notki", return_value=None), \
                mock.patch.object(cli, "_komentarze_zadania", return_value=lambda z: []), \
                mock.patch.object(cli, "_karta_bez_wpisow", return_value={}), \
                mock.patch.object(cli, "_drukuj_tresc_zadania"), \
                redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_nastepne(args)
        return kod, out.getvalue(), err.getvalue()

    # 1 + 2
    def test_dwie_organizacje_wspolna_kolejnosc(self):
        k = _Klient({"u1": [_zad("A-niski", tryb="niski", priority="urgent"),
                            _zad("A-zwykly-low", priority="low"),
                            _zad("A-instant", tryb="instant", priority="low")],
                     "u2": [_zad("B-pilne", tryb="instant-urgent", priority="low"),
                            _zad("B-zwykly-high-pozno", priority="high", deadline="2027-01-09T00:00:00Z"),
                            _zad("B-zwykly-high-wczesnie", priority="high", deadline="2027-01-02T00:00:00Z")]})
        kod, out, _ = self._uruchom(k)
        self.assertEqual(kod, 0)
        self.assertEqual({u for u, _ in k.czytane}, {"u1", "u2"})
        kolej = [ln.split("] ")[1].split(" ·")[0] for ln in out.splitlines() if ln.startswith("  [")]
        self.assertEqual(kolej, ["B-pilne", "A-instant", "B-zwykly-high-wczesnie", "B-zwykly-high-pozno",
                                 "A-zwykly-low"])
        self.assertIn("org-b", out)

    # 3
    def test_czlonkostwo_tylko_w_jednej(self):
        self.orgi = self.orgi[:1]
        k = _Klient()
        kod, out, _ = self._uruchom(k, sucho=False)
        self.assertEqual(kod, 0)
        self.assertEqual(k.czytane, [("u1", "ag")])
        self.assertIn("(1 Organizacji: org-a).", out)
        dane = json.loads(self._uruchom(_Klient(), json=True)[1])
        self.assertEqual((dane["powod"], dane["organizacje"], dane["bez_nadan"]), ("pusta", ["org-a"], []))

    def test_pusta_w_dwoch_wymienia_obie(self):
        k = _Klient()
        _, out, _ = self._uruchom(k, sucho=False)
        self.assertIn("(2 Organizacji: org-a, org-b).", out)
        dane = json.loads(self._uruchom(_Klient(), json=True, sucho=False)[1])
        self.assertEqual(dane["organizacje"], ["org-a", "org-b"])
        self.assertEqual(dane["bez_nadan"], ["org-b"])

    def test_nieudany_odczyt_to_nie_pusta_kolejka(self):
        """Odczyt jednej albo obu Organizacji pada: nie „Kolejka pusta”, tylko „nie wiem” z nazwą nieodczytanej."""
        for zle, dobre in ((("u2",), ["org-a"]), (("u1", "u2"), [])):
            _, out, err = self._uruchom(_Klient(bez_odczytu=zle), sucho=False)
            self.assertNotIn("pusta", out)
            self.assertIn("org-b nie odczytałem", out)
            dane = json.loads(self._uruchom(_Klient(bez_odczytu=zle), json=True, sucho=False)[1])
            self.assertEqual((dane["powod"], dane["organizacje"]), ("nie_odczytano", dobre))
            self.assertIn("org-b", dane["nieodczytane"])
        k = _Klient({"u1": [_zad("A1")]}, bez_odczytu=("u2",))      # praca w odczytanej Organizacji idzie dalej
        self._uruchom(k, sucho=False)
        self.assertEqual(k.podjete, [("u1", "A1")])

    # 4
    def test_slug_z_czlonkostwa(self):
        self.orgi[1].agent_slug = "ag-w-b"
        k = _Klient()
        self._uruchom(k, sucho=False)
        self.assertEqual(sorted(k.czytane), [("u1", "ag"), ("u2", "ag-w-b")])
        self.orgi[1].agent_slug = None
        k = _Klient()
        self._uruchom(k, sucho=False)
        self.assertIn(("u2", "ag"), k.czytane)

    # 5
    def test_org_zaweza_takze_bez_nadan(self):
        k = _Klient({"u2": [_zad("B1")]})
        kod, out, _ = self._uruchom(k, org="org-b")
        self.assertEqual(kod, 0)
        self.assertEqual(k.czytane, [("u2", "ag")])
        self.assertIn("B1", out)

    def test_org_nieznana(self):
        k = _Klient()
        _, out, _ = self._uruchom(k, org="nie-ma")
        self.assertIn("nie jesteś członkiem", out)
        self.assertEqual(k.czytane, [])
        self.assertEqual(json.loads(self._uruchom(_Klient(), org="nie-ma", json=True)[1])["powod"],
                         "brak_organizacji")

    # 6
    def test_403_pomija_i_bierze_nastepne(self):
        k = _Klient({"u2": [_zad("B-pilne", tryb="instant-urgent")], "u1": [_zad("A1")]}, bez_prawa={"u2"})
        kod, out, err = self._uruchom(k, sucho=False)
        self.assertEqual(kod, 0)
        self.assertEqual(k.podjete, [("u1", "A1")])
        self.assertIn("pomijam B-pilne", err)
        self.assertIn("Podjęte: A1", out)

    def test_403_bez_innych_mowi_bez_nadan(self):
        k = _Klient({"u2": [_zad("B1")]}, bez_prawa={"u2"})
        kod, out, _ = self._uruchom(k, sucho=False, json=True)
        self.assertEqual(kod, 0)
        dane = json.loads(out)
        self.assertEqual(dane["powod"], "bez_nadan")
        self.assertEqual(dane["bez_nadan"], ["org-b"])
        self.assertEqual(k.podjete, [])


if __name__ == "__main__":
    unittest.main()

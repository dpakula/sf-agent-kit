"""ADVERTPR-1790: `sf-kit nastepne` — instant-urgent, potem tor agenta (flota SF albo ustawienie `tory`), potem reszta.

v2.0.0 (31.12.2026) - APro Agents / ireneusz-localhost · instant-urgent przed torem; tor z floty SF (fotel agenta na
                       statku z torem), bez niej z ustawienia; brak toru = jedna linia ostrzeżenia; pamięć workera
v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost · decyzja Agaty 30.12 (wariant tymczasowy, do floty z torem statku)

Zgłoszenie 27.12: k-general dostał najstarsze high z całej kolejki (Project English, Kalisz) zamiast toru 1601/1420.
Tor statku żyje w trasach floty, których na PROD nie ma — do tego czasu tor podaje ustawienie lokalne `tory`.

CZEGO PILNUJĘ
═════════════
1. `najpierw_tory`: zadania spraw toru (po `ticket_ref` bez wielkości liter albo po `ticket_id`) na czoło, obie grupy
   w kolejności wejścia (stabilnie); puste/spacje/przecinki = bez zmian.
2. `nastepne` (atrapa) z `tory=ADVERTPR-1601`: bierze zadanie toru, choć poza torem jest zadanie o wyższym priorytecie;
   bez ustawienia — zwykła kolejność (wyższy priorytet).
3. (v2) instant-urgent spoza toru idzie przed torem; instant (zwykły pilny) już nie.
4. (v2) `tory_ze_statkow`: tylko statki z torem, na których agent ma fotel zapięty/zarezerwowany; priorytet statku.
5. (v2) `tory_agenta`: flota z fotelem → flota; 404/503 → następna Organizacja, potem ustawienie; inny błąd albo
   brak fotela → ustawienie; nic → brak. Pamięć workera trzyma tylko odpowiedź floty, ustawienie czyta zawsze.
6. (v2) `nastepne` bez toru: jedna linia „brak toru” na stderr; z torem — bez niej.
Tylko atrapy — bez sieci i bez pęku kluczy.
"""
from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sf_kit import cli, kolejka, statki_floty  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402
from sf_kit.tozsamosc import Organizacja, Tozsamosc  # noqa: E402
from test_martwe_771 import _KlientNastepne, ext_z, iso, karta  # noqa: E402


def _z(i, sprawa, ref, prio="medium", tryb=None):
    z = {"id": f"t-{i}", "external_id": ext_z(1, f"zad{i}"), "title": f"Zadanie {i}", "status": "queued",
         "priority": prio, "ticket_id": sprawa, "ticket_ref": ref, "version": 1, "created_at": iso(1 + i / 100)}
    if tryb:
        z["tryb_wykonania"] = tryb
    return z


class TestNajpierwTory(unittest.TestCase):
    def test_kolejnosc(self):
        a, b, c, d = _z(1, "s-x", "PE-7"), _z(2, "s-1601", "ADVERTPR-1601"), _z(3, "s-y", "KAL-962"), \
            _z(4, "s-1420", "ADVERTPR-1420")
        self.assertEqual([z["id"] for z in kolejka.najpierw_tory([a, b, c, d], "advertpr-1601, s-1420")],
                         ["t-2", "t-4", "t-1", "t-3"])
        self.assertEqual([z["id"] for z in kolejka.najpierw_tory([a, b, c, d], " ,  ")], ["t-1", "t-2", "t-3", "t-4"])
        self.assertEqual([z["id"] for z in kolejka.najpierw_tory([a, b], None)], ["t-1", "t-2"])
        self.assertEqual(kolejka.najpierw_tory([], "ADVERTPR-1601"), [])


class TestNastepneTory(unittest.TestCase):
    def setUp(self):
        self.kat = Path(tempfile.mkdtemp())
        self.orgi = [Organizacja("u1", "advertpro-co", "ADVERTpro.co", uprawnienia=["a", "b", "c"])]
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc)
        cli._tozsamosc = lambda kl: Tozsamosc("A", "agent", "sk", "user", False, self.orgi)

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc = self._stare

    def _uruchom(self, tory, obce_tryb=None):
        konf = SimpleNamespace(slug="ag", tryb="kolejka", rejestr_floty=str(self.kat / "brak.json"),
                               tempo_katalog=str(self.kat), adres="https://sf.test", tory=tory)
        cli.konfiguracja.wczytaj = lambda: konf
        obce = _z(1, "s-pe", "PE-7", prio="high", tryb=obce_tryb)
        toru = _z(2, "s-1601", "ADVERTPR-1601", prio="medium")
        kl = _KlientNastepne([obce, toru], {"s-pe": karta("open", wpisy=[iso(1)], prefiks="PE", numer=7),
                                            "s-1601": karta("open", wpisy=[iso(1)], prefiks="ADVERTPR", numer=1601)})
        cli._klient_bez_organizacji = lambda k: kl
        args = SimpleNamespace(po_end_task=False, sucho=False, mimo_to=False, json=False, org=None)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_nastepne(args)
        return kod, kl, err.getvalue()

    def test_tor_przed_wyzszym_priorytetem(self):
        kod, kl, err = self._uruchom("ADVERTPR-1601")
        self.assertEqual(kod, 0, err)
        self.assertEqual(kl.statusy, ["t-2"])
        self.assertNotIn("brak toru", err)

    def test_bez_toru_zwykla_kolejnosc(self):
        kod, kl, err = self._uruchom("")
        self.assertEqual(kod, 0, err)
        self.assertEqual(kl.statusy, ["t-1"])
        self.assertEqual(err.count("UWAGA: brak toru"), 1)

    def test_instant_urgent_przed_torem(self):
        kod, kl, err = self._uruchom("ADVERTPR-1601", obce_tryb="instant-urgent")
        self.assertEqual((kod, kl.statusy), (0, ["t-1"]), err)
        kod, kl, err = self._uruchom("ADVERTPR-1601", obce_tryb="instant")
        self.assertEqual((kod, kl.statusy), (0, ["t-2"]), err)


class TestKolejnoscZInstantUrgent(unittest.TestCase):
    def test_grupy(self):
        iu_obce = _z(1, "s-x", "PE-7", tryb="instant-urgent")
        toru_a, toru_b = _z(2, "s-1601", "ADVERTPR-1601", tryb="instant"), _z(3, "s-1601", "ADVERTPR-1601")
        obce = _z(4, "s-y", "KAL-962", prio="high")
        iu_toru = _z(5, "s-1601", "ADVERTPR-1601", tryb="instant-urgent")
        wej = kolejka.uloz([obce, toru_b, iu_obce, toru_a, iu_toru])
        self.assertEqual([z["id"] for z in kolejka.najpierw_tory(wej, "ADVERTPR-1601")],
                         ["t-5", "t-1", "t-2", "t-3", "t-4"])   # instant-urgent wg uloz (starsze pierwsze)


def _statek(znak, sprawa, fotele, prio=None):
    return {"znak": znak, "priorytet": prio, "tor": {"sprawa_id": sprawa, "stan": "otwarty"} if sprawa else None,
            "fotele": [{"miejsce": m, "stan": st, "agent": a} for m, st, a in fotele]}


class _Flota:
    def __init__(self, odp=None, blad=None):
        self.odp, self.blad, self.ile = odp, blad, 0

    def flota_statki(self):
        self.ile += 1
        if self.blad:
            raise self.blad
        return self.odp


class TestToryZeStatkow(unittest.TestCase):
    def test_fotel_w_drugiej_organizacji(self):
        """Łatka bramki: pierwsza Organizacja ma flotę bez fotela agenta albo odmawia — tor z drugiej i tak się liczy."""
        o1, o2 = SimpleNamespace(slug="o1", agent_slug="ag"), SimpleNamespace(slug="o2", agent_slug="ag-w-o2")
        obcy, moj = [_statek("A-1", "s-obca", [("w:1", "zapiety", "inny")])], [_statek("B-1", "s-moja", [("w:1", "zapiety", "ag-w-o2")])]
        for pierwsza in (_Flota(obcy), _Flota([]), _Flota(blad=BladAPI("Missing permission", kod=403)), _Flota(blad=OSError("sieć"))):
            self.assertEqual(statki_floty.tory_agenta([(o1, pierwsza), (o2, _Flota(moj))], "ag", "X-1"),
                             ("s-moja", "flota SF (o2)"))
        dwa = [_statek("A-1", "s-pierwsza", [("w:1", "zapiety", "ag")])]
        self.assertEqual(statki_floty.tory_agenta([(o1, _Flota(dwa)), (o2, _Flota(moj))], "ag"),
                         ("s-pierwsza, s-moja", "flota SF (o1, o2)"))

    def test_fotel_stan_i_priorytet(self):
        statki = [_statek("A-1", "s-b", [("wykonawca:1", "zapiety", "ag")], prio=3),      # znak A, ale priorytet 3
                  _statek("Z-1", "s-a", [("wykonawca:1", "zarezerwowany", "ag")], prio=1),
                  _statek("C-1", "s-c", [("wykonawca:1", "wolny", "ag")]),
                  _statek("D-1", None, [("wykonawca:1", "zapiety", "ag")]),
                  _statek("E-1", "s-e", [("wykonawca:1", "zapiety", "inny")]),
                  _statek("F-1", "s-b", [("pomocnik:1", "zapiety", "ag")])]
        self.assertEqual(kolejka.tory_ze_statkow(statki, "ag"), ["s-a", "s-b"])
        self.assertEqual(kolejka.tory_ze_statkow({"items": statki}, "ag"), ["s-a", "s-b"])
        self.assertEqual(kolejka.tory_ze_statkow(statki, ""), [])
        self.assertEqual(kolejka.tory_ze_statkow(None, "ag"), [])


class TestToryAgenta(unittest.TestCase):
    def setUp(self):
        statki_floty._pamiec_toru.clear()
        self.statki = [_statek("A-1", "s-a", [("wykonawca:1", "zapiety", "ag")])]

    def test_zrodla(self):
        o1, o2 = SimpleNamespace(slug="o1"), SimpleNamespace(slug="o2")
        self.assertEqual(statki_floty.tory_agenta([(o1, _Flota(self.statki))], "ag", "X-1"), ("s-a", "flota SF (o1)"))
        nie_ma = _Flota(blad=BladAPI("nie ma", kod=404))
        self.assertEqual(statki_floty.tory_agenta([(o1, nie_ma), (o2, _Flota(self.statki))], "ag"),
                         ("s-a", "flota SF (o2)"))
        self.assertEqual(statki_floty.tory_agenta([(o1, nie_ma)], "ag", "X-1"), ("X-1", "ustawienie tory"))
        for zly in (_Flota(blad=BladAPI("serwer", kod=500)), _Flota(blad=ValueError("zła odpowiedź")),
                    _Flota([_statek("A-1", "s-a", [("wykonawca:1", "zapiety", "inny")])]), object()):
            self.assertEqual(statki_floty.tory_agenta([(o1, zly)], "ag", "X-1"), ("X-1", "ustawienie tory"))
        self.assertEqual(statki_floty.tory_agenta([(o1, nie_ma)], "ag", " , "), ("", ""))
        self.assertEqual(statki_floty.tory_agenta([], "ag"), ("", ""))

    def test_pamiec_tylko_floty(self):
        fl = _Flota(blad=BladAPI("nie ma", kod=404))
        k = [("o1", fl)]
        self.assertEqual(statki_floty.tory_agenta(k, "ag", "X-1", pamiec=True), ("X-1", "ustawienie tory"))
        self.assertEqual(statki_floty.tory_agenta(k, "ag", "Y-2", pamiec=True), ("Y-2", "ustawienie tory"))
        self.assertEqual(fl.ile, 1)                                          # flota zapytana raz
        statki_floty.tory_agenta(k, "ag", "Y-2")                             # bez pamięci — pyta zawsze
        self.assertEqual(fl.ile, 2)



class TestSeparatoryTorow(unittest.TestCase):
    def test_przecinek_srednik_i_odstep(self):
        from sf_kit import kolejka
        z = [{"ticket_ref": "C-3"}, {"ticket_ref": "A-1"}, {"ticket_ref": "B-2"}]
        for tory in ("A-1,B-2", "A-1; B-2", "a-1 b-2"):
            self.assertEqual([x["ticket_ref"] for x in kolejka.najpierw_tory(z, tory)], ["A-1", "B-2", "C-3"], tory)

if __name__ == "__main__":
    unittest.main()

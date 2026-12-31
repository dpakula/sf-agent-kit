"""SF-786: zadanie odłożone notką „czeka: …” nie wraca w `nastepne`, dopóki ktoś go nie wznowi.

v1.0.0 (29.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. „czeka: …” (także bez spacji, wielkimi literami, po znaczniku `ODDANE:`) na początku zdania = wstrzymane, bez terminu.
2. Przeciwne zdania nie wstrzymują („Nie czeka: …”, „klient czeka: …”); `WZNOWIONE:` i nowszy komentarz zdejmują.
3. `nastepne` pomija takie zadanie i bierze następne (także po karencji oddania 24 h — czekanie trwa).
4. 403 przy `on_hold` dla `tasks:own` podpowiada `--status queued --notka "czeka: …"`; pomoc ma akapit o odkładaniu.
"""
import argparse
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

KORZEN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KORZEN))

from sf_kit import cli, kolejka  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402
from sf_kit.tozsamosc import Organizacja, Tozsamosc  # noqa: E402


def kom(tresc, godzin_temu=1.0):
    return {"content": tresc, "created_at": (datetime.now(timezone.utc) - timedelta(hours=godzin_temu)).isoformat()}


class TestRegula(unittest.TestCase):
    def test_czeka_dwukropek_wstrzymuje(self):
        for t in ("czeka: na decyzję klienta", "czeka:P4", "CZEKA: odbiór", "Czeka : na arka", "ODDANE: czeka: P4"):
            self.assertTrue(kolejka.czy_wstrzymane(t), t)

    def test_przeciwne_nie_wstrzymuja(self):
        for t in ("Nie czeka: nic", "klient czeka: wynik jutro", "WZNOWIONE: czeka: było, już nie", "czekam na kawę"):
            self.assertFalse(kolejka.czy_wstrzymane(t), t)

    def test_po_karencji_oddania_dalej_czeka(self):
        powod = kolejka.powod_notki([kom("ODDANE: czeka: na decyzję klienta", godzin_temu=72)])
        self.assertTrue(powod and powod.startswith("notka:"), powod)
        self.assertEqual(kolejka.rodzaj_powodu(powod), "wstrzymane")

    def test_swiezo_odlozone_czeka_bez_obietnicy_powrotu(self):
        """Bramka 29.12: w ciągu 24 h po oddaniu powód mówił „wraca po …”, a zadanie z „czeka:” samo nie wraca."""
        powod = kolejka.powod_notki([kom("ODDANE: czeka: na decyzję klienta", godzin_temu=1)])
        self.assertTrue(powod and powod.startswith("notka:"), powod)
        self.assertNotIn("wraca po", powod)
        self.assertIn("wraca po", kolejka.powod_notki([kom("ODDANE: nie zdążę dziś", godzin_temu=1)]))

    def test_wznowienie_zdejmuje(self):
        self.assertIsNone(kolejka.powod_notki([kom("czeka: P4", 5), kom("WZNOWIONE: P4 gotowe", 1)]))
        self.assertIsNone(kolejka.powod_notki([kom("czeka: P4", 5), kom("Zrobione, bierz.", 1)]))


class _Klient:
    def __init__(self, zadania, komentarze):
        self.zadania_, self.kom, self.statusy = zadania, komentarze, []

    def w_organizacji(self, uuid):
        return self

    def moje_zadania(self, *, slug, status="queued"):
        return list(self.zadania_)

    def zadanie(self, tid):
        return {"id": tid, "comments": self.kom.get(tid, [])}

    def relacje_bytu(self, typ, ident):
        return []

    def ustaw_status(self, zid, status, wersja=None):
        self.statusy.append(zid)

    def komentarz_zadania(self, zid, tresc):
        pass


class TestNastepne(unittest.TestCase):
    def test_pomija_czekajace_bierze_nastepne(self):
        teraz = datetime.now(timezone.utc).isoformat()
        czeka = {"id": "z-c", "external_id": "odlozone", "title": "E2 · coś", "status": "queued", "priority": "high",
                 "version": 1, "created_at": teraz}
        wolne = {"id": "z-w", "external_id": "wolne", "title": "Zwykłe", "status": "queued", "priority": "low",
                 "version": 1, "created_at": teraz}
        kl = _Klient([czeka, wolne], {"z-c": [kom("ODDANE: czeka: na decyzję klienta", godzin_temu=30)]})
        kat = Path(tempfile.mkdtemp())
        konf = SimpleNamespace(slug="ag", tryb="kolejka", rejestr_floty=str(kat / "brak.json"), tempo_katalog=str(kat),
                               adres="https://sf.test")
        orgi = [Organizacja("u1", "moja-org", "Moja", uprawnienia=["a", "b", "c"])]
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=konf), \
                mock.patch.object(cli, "_klient_bez_organizacji", return_value=kl), \
                mock.patch.object(cli, "_tozsamosc", return_value=Tozsamosc("A", "agent", "sk", "user", False, orgi)), \
                redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_nastepne(SimpleNamespace(po_end_task=False, sucho=False, mimo_to=False, json=False,
                                                         org=None))
        self.assertEqual(kod, 0, err.getvalue())
        self.assertEqual(kl.statusy, ["z-w"])
        self.assertIn("pomijam odlozone: notka: „ODDANE: czeka:", err.getvalue())


class TestPodpowiedziIPomoc(unittest.TestCase):
    def test_403_on_hold_podpowiada_czeka(self):
        uid = "a1b2c3d4-0000-4000-8000-000000000786"
        k = mock.Mock(spec=["zadanie", "ustaw_status", "komentarz_zadania"])
        k.zadanie.return_value = {"id": uid, "external_id": "e", "status": "in_progress", "version": 3,
                                  "assigned_agent_slug": "ag"}
        k.ustaw_status.side_effect = BladAPI("Manager access required", kod=403)
        args = argparse.Namespace(zadanie=uid, status="on_hold", notka=None, godziny=None, bez_godzin=None, org="m",
                                  tytul=None, wersja=None)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="ag")), \
                mock.patch.object(cli, "_klient", return_value=k), redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(cli.polecenie_zadanie(args), 1)
        self.assertIn('--status queued --notka "czeka: na co i na kogo"', err.getvalue())
        self.assertIn("`nastepne` go nie weźmie", err.getvalue())

    def test_potwierdzenie_oddania_z_czeka_bez_24_h(self):
        uid = "a1b2c3d4-0000-4000-8000-000000000786"
        for notka, jest, nie_ma in (("czeka: na klienta", "nie zdejmie czekania", "karencja oddania"),
                                    ("nie zdążę dziś", "karencja oddania", "nie zdejmie czekania")):
            k = mock.Mock(spec=["zadanie", "ustaw_status", "komentarz_zadania"])
            k.zadanie.return_value = {"id": uid, "external_id": "e", "status": "in_progress", "version": 3,
                                      "assigned_agent_slug": "ag"}
            args = argparse.Namespace(zadanie=uid, status="queued", notka=notka, godziny=None, bez_godzin=None, org="m",
                                      tytul=None, wersja=None)
            out = io.StringIO()
            with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="ag")), \
                    mock.patch.object(cli, "_klient", return_value=k), redirect_stdout(out):
                self.assertEqual(cli.polecenie_zadanie(args), 0)
            self.assertIn(jest, out.getvalue())
            self.assertNotIn(nie_ma, out.getvalue())

    def test_pomoc_ma_akapit_o_odkladaniu(self):
        tekst = (KORZEN / "AGENT.md").read_text(encoding="utf-8")
        self.assertIn("**Jak odłożyć własne zadanie, gdy czekasz na kogoś:**", tekst)
        self.assertIn("--notka 'czeka:", tekst)


if __name__ == "__main__":
    unittest.main()

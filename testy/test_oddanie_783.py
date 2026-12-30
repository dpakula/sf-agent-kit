"""SF-783: zadanie oddane do kolejki z notką nie wraca od razu w `nastepne` (karencja oddania 24 h).

v1.0.0 (29.12.2026) - APro Agents / ireneusz-localhost · Kit 0.25.71

CZEGO PILNUJĘ
1. `zadanie --status queued --notka X` zapisuje komentarz `ODDANE: X` (jawny znacznik zostaje bez zmian) i mówi o karencji.
2. Najnowszy komentarz `ODDANE:` młodszy niż 24 h = nie biorę, bez względu na słowa (regresja: notka bez frazy
   „czeka na” na początku zdania wracała natychmiast).
3. Po 24 h: `ODDANE: wraca po P4` = biorę; `ODDANE: czeka na decyzję` dalej wstrzymuje (reguła 1782 bez zmian).
4. Nowszy `WZNOWIONE:` zdejmuje karencję; komentarz bez znacznika — stara reguła.
5. `nastepne` pomija oddane i bierze następne; worker (`pierwsze_do_wziecia`) i czujka (`czy_biore`) tak samo.
"""
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sf_kit import cli, kolejka  # noqa: E402
from sf_kit.tozsamosc import Organizacja, Tozsamosc  # noqa: E402

TERAZ = datetime(2026, 12, 29, 18, 0, tzinfo=timezone.utc)


def kom(tresc, godzin_temu):
    return {"content": tresc, "created_at": (TERAZ - timedelta(hours=godzin_temu)).isoformat()}


class TestNotkaOddania(unittest.TestCase):
    def test_znacznik_dopisany(self):
        self.assertEqual(kolejka.notka_oddania("E14 — wraca po zakończeniu P4"), "ODDANE: E14 — wraca po zakończeniu P4")

    def test_jawny_znacznik_bez_zmian(self):
        for t in ("ODDANE: już jest", "oddane: małe", "WSTRZYMANE: do decyzji", "WZNOWIONE: bierz"):
            self.assertEqual(kolejka.notka_oddania(t), t)


class TestPowodNotki(unittest.TestCase):
    def test_regresja_notka_bez_frazy_wstrzymuje_24h(self):
        k = [kom("Podjęte przez sf-kit nastepne", 2), kom("ODDANE: E14 — wraca po zakończeniu P4", 1)]
        powod = kolejka.powod_notki(k, teraz=TERAZ)
        self.assertIn("oddane do kolejki", powod)
        self.assertIn("karencja 24 h", powod)
        self.assertIn("E14 — wraca po zakończeniu P4", powod)

    def test_przed_zmiana_ta_notka_nie_wstrzymywala(self):
        self.assertIsNone(kolejka.powod_notki([kom("E14 — wraca po zakończeniu P4", 1)], teraz=TERAZ))

    def test_po_karencji_biore(self):
        self.assertIsNone(kolejka.powod_notki([kom("ODDANE: wraca po P4", 25)], teraz=TERAZ))
        self.assertIsNotNone(kolejka.powod_notki([kom("ODDANE: wraca po P4", 23.9)], teraz=TERAZ))

    def test_po_karencji_czeka_na_dalej_wstrzymuje(self):
        powod = kolejka.powod_notki([kom("ODDANE: czeka na decyzję koordynatora", 48)], teraz=TERAZ)
        self.assertTrue(powod.startswith("notka: „ODDANE: czeka na"))

    def test_wznowione_zdejmuje(self):
        k = [kom("ODDANE: wraca po P4", 3), kom("WZNOWIONE: P4 gotowe, bierz", 1)]
        self.assertIsNone(kolejka.powod_notki(k, teraz=TERAZ))

    def test_zwykle_komentarze_jak_dotad(self):
        self.assertIsNone(kolejka.powod_notki([kom("Nie czeka na nikogo", 1)], teraz=TERAZ))
        self.assertIn("notka:", kolejka.powod_notki([kom("Czeka na decyzję.", 1)], teraz=TERAZ))
        self.assertIsNone(kolejka.powod_notki([], teraz=TERAZ))

    def test_wlasna_karencja(self):
        self.assertIsNone(kolejka.powod_notki([kom("ODDANE: x", 3)], teraz=TERAZ, karencja_h=2))

    def test_bez_daty_komentarza_stara_regula(self):
        self.assertIsNone(kolejka.powod_notki([{"content": "ODDANE: wraca po P4"}], teraz=TERAZ))


class TestCzujkaIWorker(unittest.TestCase):
    Z = {"id": "z1", "external_id": "oddane", "title": "E14 · coś", "ticket_id": None}

    def test_czy_biore_czujka(self):
        # czy_biore liczy karencję od ZEGARA (bez `teraz`), więc komentarz też od zegara — `kom` (od TERAZ = 29.12 18:00)
        # wybuchał po 30.12 18:00 UTC, gdy karencja „minęła” (bomba czasowa wykryta przy bramce w_oknie, 30.12).
        swiezy = {"content": "ODDANE: wraca po P4",
                  "created_at": (datetime.now(timezone.utc) - timedelta(minutes=6)).isoformat()}
        powod = kolejka.czy_biore(self.Z, zadania_sprawy=lambda z: ([], None), komentarze=lambda z: [swiezy])
        self.assertIn("oddane do kolejki", powod)

    def test_worker_pomija_oddane(self):
        drugie = dict(self.Z, id="z2", external_id="wolne")
        komentarze = lambda z: [{"content": "ODDANE: x", "created_at": datetime.now(timezone.utc).isoformat()}] \
            if z["id"] == "z1" else []
        wziete, pominiete = kolejka.pierwsze_do_wziecia([self.Z, drugie], lambda z: ([], None), komentarze)
        self.assertEqual((wziete["id"], [p[0]["id"] for p in pominiete]), ("z2", ["z1"]))


class _Klient:
    def __init__(self, kolejka_, komentarze):
        self.kolejka_, self.kom, self.statusy, self.dodane = kolejka_, komentarze, [], []

    def w_organizacji(self, uuid):
        return self

    def moje_zadania(self, *, slug, status="queued"):
        return list(self.kolejka_)

    def zadanie(self, tid):
        return {"id": tid, "comments": self.kom.get(tid, []), **next((z for z in self.kolejka_ if z["id"] == tid), {})}

    def relacje_bytu(self, typ, ident):
        return []

    def ustaw_status(self, zid, status, wersja=None):
        self.statusy.append((zid, status))

    def komentarz_zadania(self, zid, tresc):
        self.dodane.append((zid, tresc))


class TestCli(unittest.TestCase):
    ODDANE = {"id": "z-odd", "external_id": "e14-oddane", "title": "E14 · coś", "status": "queued", "priority": "high",
              "version": 1, "created_at": datetime.now(timezone.utc).isoformat()}
    WOLNE = {"id": "z-wol", "external_id": "wolne", "title": "Zwykłe", "status": "queued", "priority": "low",
             "version": 1, "created_at": datetime.now(timezone.utc).isoformat()}

    def setUp(self):
        self.kat = Path(tempfile.mkdtemp())
        self.konf = SimpleNamespace(slug="ag", tryb="kolejka", rejestr_floty=str(self.kat / "brak.json"),
                                    tempo_katalog=str(self.kat), adres="https://sf.test")
        self.orgi = [Organizacja("u1", "moja-org", "Moja", uprawnienia=["a", "b", "c"])]
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc)
        cli.konfiguracja.wczytaj = lambda: self.konf
        cli._tozsamosc = lambda kl: Tozsamosc("A", "agent", "sk", "user", False, self.orgi)

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc = self._stare

    def test_nastepne_nie_podaje_swiezo_oddanego(self):
        teraz = datetime.now(timezone.utc).isoformat()
        kl = _Klient([self.ODDANE, self.WOLNE], {"z-odd": [{"content": "ODDANE: E14 — wraca po P4", "created_at": teraz}]})
        cli._klient_bez_organizacji = lambda konf: kl
        args = SimpleNamespace(po_end_task=False, sucho=False, mimo_to=False, json=False, org=None)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(cli.polecenie_nastepne(args), 0)
        self.assertEqual(kl.statusy, [("z-wol", "in_progress")])
        self.assertIn("pomijam e14-oddane: oddane do kolejki", err.getvalue())

    def test_zadanie_queued_zapisuje_znacznik(self):
        import argparse
        uid = "a1b2c3d4-0000-4000-8000-000000000783"
        kl = _Klient([dict(self.ODDANE, id=uid, status="in_progress", assigned_agent_slug="ag")], {})
        for notka, zapis in (("E14 — wraca po P4", "ODDANE: E14 — wraca po P4"),
                             ("WSTRZYMANE: do decyzji", "WSTRZYMANE: do decyzji")):
            args = argparse.Namespace(zadanie=uid, status="queued", notka=notka, godziny=None, bez_godzin=None,
                                      org="moja-org", tytul=None, wersja=None)
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="ag")), \
                    mock.patch.object(cli, "_klient", return_value=kl), redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(cli.polecenie_zadanie(args), 0, err.getvalue())
            self.assertEqual(kl.dodane[-1], (uid, zapis))
            self.assertEqual(kl.statusy[-1], (uid, "queued"))
            self.assertEqual("karencja oddania" in out.getvalue(), zapis.startswith("ODDANE"))

    def test_wznowienie_i_cudze_zadanie_bez_karencji(self):
        """Bramka 29.12: `--notka` przy `queued` jest obowiązkowa, więc koordynator zdejmujący `on_hold` zostawiał `ODDANE:`
        i zadanie stało jeszcze 24 h. Karencja tylko dla wykonawcy, który oddaje własne zadanie."""
        import argparse
        uid = "a1b2c3d4-0000-4000-8000-000000000784"
        for status, wykonawca, znacznik in (("in_progress", "ag", True), ("queued", "ag", True), ("on_hold", "ag", False),
                                            ("completed", "ag", False), ("in_progress", "inny", False),
                                            ("on_hold", "inny", False), ("in_progress", None, False)):
            with self.subTest(status=status, wykonawca=wykonawca):
                z = dict(self.ODDANE, id=uid, status=status, assigned_agent_slug=wykonawca)
                kl = _Klient([z], {})
                args = argparse.Namespace(zadanie=uid, status="queued", notka="GO jest, można brać", godziny=None,
                                          bez_godzin=None, org="moja-org", tytul=None, wersja=None)
                out, err = io.StringIO(), io.StringIO()
                with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="ag")), \
                        mock.patch.object(cli, "_klient", return_value=kl), redirect_stdout(out), redirect_stderr(err):
                    self.assertEqual(cli.polecenie_zadanie(args), 0, err.getvalue())
                tresc = kl.dodane[-1][1]
                self.assertEqual(tresc, "ODDANE: GO jest, można brać" if znacznik else "GO jest, można brać")
                self.assertEqual("karencja oddania" in out.getvalue(), znacznik)
                powod = kolejka.powod_notki([{"content": tresc, "created_at": datetime.now(timezone.utc).isoformat()}])
                self.assertEqual(powod is not None, znacznik)


if __name__ == "__main__":
    unittest.main()

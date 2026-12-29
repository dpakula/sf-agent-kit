"""ADVERTPR-1782 (uwaga cezarego 25.12): `nastepne` i czujka szarży nie biorą zadań czekających na coś, czego Kit nie widział.

v1.0.0 (25.12.2026) - APro Agents / ireneusz-localhost

Przykłady z opisu sprawy (dane z PROD 25.12, `GET /tasks/{id}`):
  · P11 d52505ff (ADVERTPR-1420) — „zależy od: E192 (Brama, k-general), P1 (model), M4”. W sprawie E192 to zadanie
    borysa („Gałąź A”, completed), więc Kit uznał zależność za spełnioną. Dopisek wskazuje innego wykonawcę.
  · 9c7866c1 — queued, najnowszy komentarz: „Agata wstrzymała je do decyzji Damiana … oddane do kolejki”.
  · 191ae33a (SF-629) — oddane z notką „czeka na decyzje”.
CZEGO PILNUJEMY: jedna funkcja `kolejka.czy_biore` dla `nastepne`, workera i `kolejka --do-wziecia` (czujka).
"""
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sf_kit import cli, kolejka, worker  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402
from sf_kit.tozsamosc import Organizacja, Tozsamosc  # noqa: E402
from test_zaleznosci_637 import _KlientSprawy  # noqa: E402

S1420 = "t-1420"
P11 = {"id": "d52505ff-0000-4000-8000-000000000011", "external_id": "cukiernia-p11-zaplecze-u4-pulpit-wydarze-tworzenie-20261209",
       "title": "P11 · Zaplecze U4: pulpit wydarzeń (tworzenie eventów, zapisy, rezerwowa) w paczce sklep-zaplecze",
       "status": "queued", "priority": "high", "version": 1, "created_at": "2026-12-09T12:33:28Z", "ticket_id": S1420,
       "body_md": "# P11\n\nUwaga Damiana: U4 · faza: po_starcie · termin PL: 2026-12-21 18:00 · "
                  "zależy od: E192 (Brama, k-general), P1 (model), M4\n"}


def _r(kod, status, kto, tytul=None):
    return {"id": f"r-{kod}-{kto}", "title": tytul or f"{kod} · zadanie {kod}", "status": status,
            "assigned_agent_slug": kto, "ticket_id": S1420}


RODZ_1420 = [_r("E192", "completed", "borys-sf", "E192 · Gałąź A: wydarzenia w SF — licznik miejsc, lista rezerwowa"),
             _r("P1", "completed", "agata"), _r("M4", "completed", "henryk")]
KOMENTARZE_9C78 = [
    {"created_at": "2026-12-25T16:13:00Z", "content": "Podjęte przez `sf-kit nastepne` 16:13 UTC (agent cezary-dpakula)."},
    {"created_at": "2026-12-25T17:14:00Z", "content": "Pomyłka cezarego 25.12 ok. 16:4x: `sf-kit nastepne` bez --sucho "
                                                      "wziął to zadanie, a Agata wstrzymała je do decyzji Damiana. "
                                                      "Nic nie zrobione; oddane do kolejki."},
    # 0.25.35: wstrzymanie zapisane znacznikiem (pkt 2 watchera f0f7a476) — tak Agata oznacza 9c7866c1
    {"created_at": "2026-12-26T00:40:00Z", "content": "WSTRZYMANE: do decyzji Damiana (wariant A/B)."}]


class TestDopiski(unittest.TestCase):
    def test_p11_e192_innego_wykonawcy_nie_spelnia(self):
        self.assertEqual(kolejka.zaleznosci(P11)[0], ["E192", "P1", "M4"])
        powod = kolejka.niespelnione_zaleznosci(P11, RODZ_1420)
        self.assertIn("E192 (w sprawie jest E192 wykonawcy borys-sf, a zależność wskazuje k-general)", powod)

    def test_p11_e192_k_generala_completed_spelnia(self):
        rodz = RODZ_1420 + [_r("E192", "completed", "k-general", "E192 · Brama: rezerwacje")]
        self.assertIsNone(kolejka.niespelnione_zaleznosci(P11, rodz))

    def test_e192_k_generala_otwarte_czeka(self):
        rodz = RODZ_1420 + [_r("E192", "in_progress", "k-general")]
        self.assertIn("E192 (in_progress)", kolejka.niespelnione_zaleznosci(P11, rodz))

    def test_dopisek_bez_sluga_nie_zaweza(self):
        """„P1 (model)” — „model” to nie wykonawca; P1 agaty spełnia jak dotąd."""
        z = {**P11, "body_md": "zależy od: P1 (model)\n"}
        self.assertIsNone(kolejka.niespelnione_zaleznosci(z, RODZ_1420))
        self.assertEqual(kolejka.dopiski_zaleznosci(z), {"P1": {"model"}})

    def test_jednowyrazowy_slug_obecny_w_sprawie_zaweza(self):
        z = {**P11, "body_md": "zależy od: M4 (agata)\n"}
        self.assertIn("M4 (w sprawie jest M4 wykonawcy henryk", kolejka.niespelnione_zaleznosci(z, RODZ_1420 + [
            _r("X1", "completed", "agata")]))


class TestNotka(unittest.TestCase):
    def test_9c7866c1_znacznik(self):
        self.assertIn("WSTRZYMANE", kolejka.notka_wstrzymania(KOMENTARZE_9C78))

    def test_9c7866c1_bez_znacznika_juz_nie_wstrzymuje(self):
        """0.25.35: „Agata wstrzymała je…” w środku zdania nie jest wstrzymaniem — wymaga `WSTRZYMANE:` (świadomie)."""
        self.assertIsNone(kolejka.notka_wstrzymania(KOMENTARZE_9C78[:2]))

    def test_191ae33a_czeka_na_decyzje(self):
        self.assertIsNotNone(kolejka.notka_wstrzymania([{"created_at": "2026-12-24", "content": "Oddane: czeka na decyzje Damiana (SF-629)."}]))

    def test_nowszy_komentarz_zdejmuje_wstrzymanie(self):
        k = KOMENTARZE_9C78 + [{"created_at": "2026-12-26T08:00:00Z", "content": "WZNOWIONE: decyzja jest (wariant B), czeka na Ciebie."}]
        self.assertIsNone(kolejka.notka_wstrzymania(k))

    def test_tabela_watchera_f0f7a476(self):
        for tresc, wstrzymane in (("Zdjęte: zadanie nie jest już wstrzymane, możesz brać", False),
                                  ("Nie czeka na nikogo, do roboty", False),
                                  ("PILNE: klient czeka na wynik, weź jako pierwsze", False),
                                  ("Zrób tak, żeby nie brać danych klienta do logów", False),
                                  ("STOP, poczekaj na moje słowo", True),
                                  ("na razie odłóż", True),
                                  ("**Wstrzymane** do decyzji Damiana.", True),
                                  ("Oddane. Czeka na decyzję Damiana.", True)):
            with self.subTest(tresc=tresc):
                self.assertEqual(kolejka.czy_wstrzymane(tresc), wstrzymane)

    def test_bez_komentarzy_i_zwykly_slad_podjecia(self):
        self.assertIsNone(kolejka.notka_wstrzymania([]))
        self.assertIsNone(kolejka.notka_wstrzymania(KOMENTARZE_9C78[:1]))

    def test_komentarze_z_odpowiedzi_odporne(self):
        self.assertEqual(kolejka.komentarze_z_odpowiedzi({"comments": KOMENTARZE_9C78}), KOMENTARZE_9C78)
        self.assertEqual(kolejka.komentarze_z_odpowiedzi(mock.MagicMock()), [])
        self.assertEqual(kolejka.komentarze_z_odpowiedzi({"comments": None}), [])


class TestCzyBiore(unittest.TestCase):
    def _sprawy(self, rodz):
        return lambda z: (rodz, None)

    def test_jedna_odpowiedz_dla_wszystkich(self):
        z = {"id": "9c7866c1", "status": "queued", "title": "Makieta: wyszukiwarka", "body_md": ""}
        self.assertIn("notka:", kolejka.czy_biore(z, zadania_sprawy=self._sprawy([]), komentarze=lambda _: KOMENTARZE_9C78))
        self.assertIsNone(kolejka.czy_biore(z, zadania_sprawy=self._sprawy([]), komentarze=lambda _: []))
        self.assertIn("E192", kolejka.czy_biore(P11, zadania_sprawy=self._sprawy(RODZ_1420), komentarze=lambda _: []))
        self.assertIn("status in_progress", kolejka.czy_biore({**z, "status": "in_progress"},
                                                              zadania_sprawy=self._sprawy([])))

    def test_blad_odczytu_komentarzy_nie_biore(self):
        z = {"id": "x", "status": "queued", "title": "t", "body_md": ""}

        def pada(_):
            raise BladAPI("500", kod=500)
        self.assertIn("komentarzy zadania nie odczytałem", kolejka.czy_biore(z, zadania_sprawy=self._sprawy([]),
                                                                              komentarze=pada))

    def test_komentarze_tylko_gdy_reszta_przepuszcza(self):
        wolane = []
        kolejka.czy_biore(P11, zadania_sprawy=self._sprawy(RODZ_1420), komentarze=lambda z: wolane.append(z) or [])
        self.assertEqual(wolane, [], "zależności już mówią „nie” — szczegółu zadania nie czytamy")

    def test_klientem(self):
        kl = mock.Mock(spec=["zadania_sprawy_dla_kodow", "zadanie"])
        kl.zadania_sprawy_dla_kodow.return_value = {"zadania": RODZ_1420, "kompletne": True}
        kl.zadanie.return_value = {"comments": []}
        self.assertIn("k-general", kolejka.czy_biore_klientem(kl, P11))
        kl.zadanie.assert_not_called()


class _KlientNotek(_KlientSprawy):
    def __init__(self, kolejki, rodzenstwo, komentarze_zadan):
        super().__init__(kolejki, rodzenstwo)
        self.komentarze_zadan, self.czytane = komentarze_zadan, []

    def w_organizacji(self, uuid):
        klon = _KlientNotek(self.kolejki, self.rodzenstwo, self.komentarze_zadan)
        klon.organizacja, klon.statusy, klon.komentarze, klon.czytane = uuid, self.statusy, self.komentarze, self.czytane
        return klon

    def zadanie(self, tid):
        self.czytane.append(tid)
        return {"id": tid, "comments": self.komentarze_zadan.get(tid, [])}


class TestNastepneINotka(unittest.TestCase):
    WSTRZYMANE = {"id": "9c7866c1", "external_id": "makieta-wyszukiwarka-zawsze-widoczna-w-n-20261215",
                  "title": "Makieta: wyszukiwarka zawsze widoczna", "status": "queued", "priority": "high",
                  "version": 1, "created_at": "2026-12-15T00:00:00Z"}
    WOLNE = {"id": "id-wolne", "external_id": "wolne", "title": "Zwykłe zadanie", "status": "queued",
             "priority": "low", "version": 1, "created_at": "2026-12-01T00:00:00Z"}

    def setUp(self):
        self.kat = Path(tempfile.mkdtemp())
        self.konf = SimpleNamespace(slug="cezary-dpakula", tryb="kolejka", rejestr_floty=str(self.kat / "brak.json"),
                                    tempo_katalog=str(self.kat), adres="https://sf.test")
        self.orgi = [Organizacja("u1", "advertpro-co", "ADVERTpro.co", uprawnienia=["a", "b", "c"])]
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc)
        cli.konfiguracja.wczytaj = lambda: self.konf
        cli._tozsamosc = lambda kl: Tozsamosc("A", "agent", "sk", "user", False, self.orgi)

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc = self._stare

    def _uruchom(self, klient, **flagi):
        cli._klient_bez_organizacji = lambda konf: klient
        args = SimpleNamespace(**{"po_end_task": False, "sucho": False, "mimo_to": False, "json": False,
                                  "org": None, **flagi})
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_nastepne(args)
        return kod, out.getvalue(), err.getvalue()

    def test_pomija_wstrzymane_bierze_nastepne(self):
        kl = _KlientNotek({"u1": [self.WSTRZYMANE, self.WOLNE]}, [], {"9c7866c1": KOMENTARZE_9C78})
        kod, _, err = self._uruchom(kl)
        self.assertEqual(kod, 0, err)
        self.assertEqual([s[1] for s in kl.statusy], ["id-wolne"])
        self.assertIn("pomijam makieta-wyszukiwarka-zawsze-widoczna-w-n-20261215: notka:", err)

    def test_sucho_tez_pomija(self):
        kl = _KlientNotek({"u1": [self.WSTRZYMANE, self.WOLNE]}, [], {"9c7866c1": KOMENTARZE_9C78})
        kod, out, _ = self._uruchom(kl, sucho=True)
        self.assertEqual(kod, 0)
        self.assertNotIn("makieta-wyszukiwarka", out)
        self.assertIn("wolne", out)
        self.assertEqual(kl.statusy, [])


class _KlientRelacji(_KlientNotek):
    """0.25.43 (ADVERTPR-1778): relacje „blokuje” z SF — `nastepne` pomija zadanie z otwartym blokerem."""

    def w_organizacji(self, uuid):
        klon = _KlientRelacji(self.kolejki, self.rodzenstwo, self.komentarze_zadan)
        klon.organizacja, klon.statusy, klon.komentarze, klon.czytane = uuid, self.statusy, self.komentarze, self.czytane
        return klon

    def relacje_bytu(self, typ, ident):
        if ident == "9c7866c1":
            return [{"rodzaj": "blokuje", "zrodlo": {"typ": "task", "id": "blk-1", "dostepny": True},
                     "cel": {"typ": "task", "id": "9c7866c1", "dostepny": True}}]
        return []

    def zadanie(self, tid):
        if tid == "blk-1":
            return {"id": tid, "status": "in_progress", "title": "E4 · schemat"}
        return super().zadanie(tid)


class TestNastepneBlokerRelacji(TestNastepneINotka):
    def test_pomija_zablokowane_relacja_bierze_nastepne(self):
        kl = _KlientRelacji({"u1": [self.WSTRZYMANE, self.WOLNE]}, [], {})
        kod, _, err = self._uruchom(kl)
        self.assertEqual(kod, 0, err)
        self.assertEqual([s[1] for s in kl.statusy], ["id-wolne"])
        self.assertIn("relacja „blokuje” w SF", err)
        self.assertIn("„E4 · schemat” (in_progress)", err)

    test_pomija_wstrzymane_bierze_nastepne = None
    test_sucho_tez_pomija = None


class TestKolejkaDoWziecia(unittest.TestCase):
    def test_czujka_widzi_tylko_do_wziecia(self):
        zadania = [{**P11, "assigned_agent_slug": "cezary-dpakula"},
                   {**TestNastepneINotka.WSTRZYMANE, "assigned_agent_slug": "cezary-dpakula"},
                   {**TestNastepneINotka.WOLNE, "assigned_agent_slug": "cezary-dpakula"}]
        kl = mock.Mock(spec=["zadania_sprawy_dla_kodow", "zadanie"])
        kl.zadania_sprawy_dla_kodow.return_value = {"zadania": RODZ_1420, "kompletne": True}
        kl.zadanie.side_effect = lambda tid: {"comments": KOMENTARZE_9C78 if tid == "9c7866c1" else []}
        args = SimpleNamespace(status="queued", agent_slug="cezary-dpakula", stare=None, do_wziecia=True)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                mock.patch.object(cli, "_klient_i_organizacja", return_value=(kl, SimpleNamespace(slug="advertpro-co"))), \
                mock.patch.object(cli.koordynator, "strony_zadan", return_value=(zadania, False)), \
                redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(cli.polecenie_kolejka(args), 0)
        self.assertIn("] wolne → cezary-dpakula", out.getvalue())
        self.assertNotIn("cukiernia-p11", out.getvalue())
        self.assertNotIn("makieta-wyszukiwarka", out.getvalue())
        self.assertIn("Kolejka floty w „advertpro-co” (1)", out.getvalue())
        self.assertIn("pomijam cukiernia-p11", err.getvalue())


class TestWorkerNotka(unittest.TestCase):
    """Mutant watchera: kontrola notki w workerze (`przebieg` podaje `komentarze` do `pierwsze_do_wziecia`)."""

    def test_worker_pomija_wstrzymane(self):
        worker._KOMENTARZE.clear()
        wstrzymane = {"id": "9c7866c1", "external_id": "makieta", "title": "Makieta", "status": "queued", "version": 1}
        wolne = {"id": "w", "external_id": "wolne", "title": "Zwykłe", "status": "queued", "version": 1}
        kl = mock.Mock(spec=["moje_zadania", "zadanie", "zadania_sprawy_stronami"])
        from sf_kit.api import WynikSzukania
        kl.moje_zadania.return_value = WynikSzukania(zadania=[wstrzymane, wolne], przejrzano=2, wszystkich=2)
        kl.zadanie.side_effect = lambda tid: {"comments": KOMENTARZE_9C78 if tid == "9c7866c1" else []}
        wziete = []
        with tempfile.TemporaryDirectory() as kat, \
                mock.patch.object(worker, "obsluz_zadanie", side_effect=lambda k, konf, z, **kw: wziete.append(z["id"]) or "ok"), \
                mock.patch.object(worker, "_log"), mock.patch.object(worker, "_przyjmij_skrzynke"), \
                mock.patch.object(worker, "_puls_dla", return_value=mock.Mock()):
            worker.przebieg(kl, SimpleNamespace(slug="cezary-dpakula", runtime="shell"), plik_stanu=Path(kat) / "s.json")
        self.assertEqual(wziete, ["w"])


class TestWorkerBlokerRelacji(unittest.TestCase):
    """0.25.43 (ADVERTPR-1778): `przebieg` podaje blokery z relacji SF do `pierwsze_do_wziecia`."""

    def test_worker_pomija_zablokowane_relacja(self):
        worker._KOMENTARZE.clear()
        zablokowane = {"id": "zb", "external_id": "zablokowane", "title": "Po E4", "status": "queued", "version": 1}
        wolne = {"id": "w", "external_id": "wolne", "title": "Zwykłe", "status": "queued", "version": 1}
        kl = mock.Mock(spec=["moje_zadania", "zadanie", "zadania_sprawy_stronami", "relacje_bytu"])
        from sf_kit.api import WynikSzukania
        kl.moje_zadania.return_value = WynikSzukania(zadania=[zablokowane, wolne], przejrzano=2, wszystkich=2)
        kl.relacje_bytu.side_effect = lambda typ, ident: ([{"rodzaj": "blokuje",
                                                            "zrodlo": {"typ": "task", "id": "e4", "dostepny": True},
                                                            "cel": {"typ": "task", "id": "zb"}}] if ident == "zb" else [])
        kl.zadanie.side_effect = lambda tid: ({"id": "e4", "status": "queued", "title": "E4"} if tid == "e4"
                                              else {"comments": []})
        wziete = []
        with tempfile.TemporaryDirectory() as kat, \
                mock.patch.object(worker, "obsluz_zadanie", side_effect=lambda k, konf, z, **kw: wziete.append(z["id"]) or "ok"), \
                mock.patch.object(worker, "_log"), mock.patch.object(worker, "_przyjmij_skrzynke"), \
                mock.patch.object(worker, "_puls_dla", return_value=mock.Mock()):
            worker.przebieg(kl, SimpleNamespace(slug="cezary-dpakula", runtime="shell"), plik_stanu=Path(kat) / "s.json")
        self.assertEqual(wziete, ["w"])


class TestWorkerKomentarze(unittest.TestCase):
    def setUp(self):
        worker._KOMENTARZE.clear()

    def test_pamiec_na_takty(self):
        kl = mock.Mock(spec=["zadanie"])
        kl.zadanie.return_value = {"comments": KOMENTARZE_9C78}
        z = {"id": "9c7866c1", "version": 3}
        worker._komentarze(kl, z)
        worker._komentarze(kl, z)
        self.assertEqual(kl.zadanie.call_count, 1)
        worker._komentarze(kl, {**z, "version": 4})          # zmiana zadania = świeży odczyt
        self.assertEqual(kl.zadanie.call_count, 2)


if __name__ == "__main__":
    unittest.main()

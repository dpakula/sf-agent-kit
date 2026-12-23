"""ADVERTPR-1768 — dziennik pracy: linia przez jawny hak przy wzięciu i zamknięciu zadania + `sf-kit dziennik` (0.25.10).

v1.0.0 (23.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
═════════════
1. Bez ustawienia (env / konfiguracja) Kit NICZEGO nie uruchamia — także gdy w domu leży plik haka floty.
2. Słownik: in_progress → zadanie_start; completed → zadanie_koniec COMPLETE; failed → BLOCKED; on_hold → czeka
   decyzja/on_hold; queued itp. → nic. Zawsze --zadanie, --zrodlo kit, --dom; --sprawa z `ticket_ref`.
3. Tylko wykonawca: `assigned_agent_slug` ≠ agent domu → nic (koordynator przy `odbierz`); tolerancja `-localhost`.
4. Błąd haka (brak pliku, kod ≠ 0, timeout, wyjątek) → UWAGA na stderr i NIGDY wyjątek; `ustaw_status` oddaje wynik SF.
5. Bez powłoki: lista argumentów, stdin zamknięty, limit 3 s; treść spoza słownika nie idzie do haka.
6. `ustawienia dziennik.hak`: tylko istniejący plik, zapis bezwzględny; `sf-kit dziennik` przez czytnik albo komunikat.
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from sf_kit import api, cli, config, dziennik_pracy as dp, slad_zadan, ustawienia
from sf_kit.api import Klient

TASK = "8425e808-b0c0-403f-88bd-e3df1af8d13e"


class ZDomem(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dom = Path(self._tmp.name) / "homes" / "ireneusz"
        (self.dom / ".claude").mkdir(parents=True)
        (self.dom / ".claude" / "agent-id").write_text("ireneusz-localhost\n")
        self.podkatalog = self.dom / "work" / "x"
        self.podkatalog.mkdir(parents=True)
        self.hak = Path(self._tmp.name) / "hak.py"
        self.hak.write_text("import sys, json, os\n"
                            "open(os.environ['DZ_WYJ'], 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n")
        self.wyj = Path(self._tmp.name) / "wywolania.jsonl"
        self._env = {k: os.environ.get(k) for k in (dp.ZMIENNA_HAKA, dp.ZMIENNA_CZYTNIKA, "DZ_WYJ")}
        os.environ.pop(dp.ZMIENNA_HAKA, None)
        os.environ.pop(dp.ZMIENNA_CZYTNIKA, None)
        os.environ["DZ_WYJ"] = str(self.wyj)
        self.wolania: list = []

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()

    def atrapa(self, kod=0, stderr=b"", rzuc=None):
        def uruchom(argv, **kw):
            self.wolania.append((argv, kw))
            if rzuc:
                raise rzuc
            return SimpleNamespace(returncode=kod, stderr=stderr)
        return uruchom

    def zapisz(self, status, odp=None, *, konf=None, uruchom=None, start=None):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            wynik = dp.zapisz_status(TASK, status, odp if odp is not None else
                                     {"assigned_agent_slug": "ireneusz-localhost", "ticket_ref": "ADVERTPR-1768"},
                                     konf=konf if konf is not None else SimpleNamespace(dziennik_hak=""),
                                     start=start or self.podkatalog, uruchom=uruchom or self.atrapa())
        return wynik, err.getvalue()


class TestWlaczanie(ZDomem):
    def test_bez_ustawienia_nic_nawet_gdy_hak_lezy_w_domu(self):
        (self.dom / ".claude" / "hooks").mkdir()
        (self.dom / ".claude" / "hooks" / "dziennik_pracy.py").write_text("raise SystemExit(9)")
        wynik, err = self.zapisz("in_progress")
        self.assertEqual((wynik, err, self.wolania), ("wylaczony", "", []))

    def test_z_konfiguracji_i_z_env(self):
        wynik, _ = self.zapisz("in_progress", konf=SimpleNamespace(dziennik_hak=str(self.hak)))
        self.assertEqual(wynik, "zapisane")
        os.environ[dp.ZMIENNA_HAKA] = str(self.hak)
        wynik, _ = self.zapisz("in_progress")
        self.assertEqual(wynik, "zapisane")
        self.assertEqual(len(self.wolania), 2)


class TestSlownik(ZDomem):
    def setUp(self):
        super().setUp()
        os.environ[dp.ZMIENNA_HAKA] = str(self.hak)

    def test_mapowanie_statusow(self):
        oczekiwane = {
            "in_progress": ["--zdarzenie", "zadanie_start"],
            "completed": ["--zdarzenie", "zadanie_koniec", "--status", "COMPLETE"],
            "failed": ["--zdarzenie", "zadanie_koniec", "--status", "BLOCKED"],
            "on_hold": ["--zdarzenie", "czeka", "--rodzaj", "decyzja", "--szczegol", "on_hold"],
        }
        for status, fragmenty in oczekiwane.items():
            with self.subTest(status=status):
                self.wolania.clear()
                wynik, _ = self.zapisz(status)
                self.assertEqual(wynik, "zapisane")
                argv, kw = self.wolania[0]
                self.assertEqual(argv[:3], [sys.executable, str(self.hak), "zapisz"])
                self.assertEqual(argv[argv.index("--dom") + 1], str(self.dom.resolve()))
                self.assertEqual(argv[argv.index("--zadanie") + 1], TASK)
                self.assertEqual(argv[argv.index("--zrodlo") + 1], "kit")
                self.assertEqual(argv[argv.index("--sprawa") + 1], "ADVERTPR-1768")
                for i in range(0, len(fragmenty), 2):
                    self.assertEqual(argv[argv.index(fragmenty[i]) + 1], fragmenty[i + 1])
                self.assertIs(kw["stdin"], subprocess.DEVNULL)
                self.assertEqual(kw["timeout"], dp.LIMIT_S)
                self.assertNotIn("shell", kw)

    def test_inne_statusy_nic(self):
        for status in ("queued", "cancelled", "blocked"):
            wynik, _ = self.zapisz(status)
            self.assertEqual(wynik, "bez_zdarzenia")
        self.assertEqual(self.wolania, [])

    def test_bez_numeru_sprawy_bez_flagi(self):
        self.zapisz("in_progress", {"assigned_agent_slug": "ireneusz-localhost"})
        self.assertNotIn("--sprawa", self.wolania[0][0])


class TestTylkoWykonawca(ZDomem):
    def setUp(self):
        super().setUp()
        os.environ[dp.ZMIENNA_HAKA] = str(self.hak)

    def test_cudze_zadanie_nic(self):
        for odp in ({"assigned_agent_slug": "arek-localhost"}, {"assigned_agent_slug": None}, {}):
            wynik, _ = self.zapisz("completed", odp)
            self.assertEqual(wynik, "cudze")
        self.assertEqual(self.wolania, [])

    def test_przyrostek_localhost(self):
        (self.dom / ".claude" / "agent-id").write_text("klaudiusz-general")
        self.assertEqual(self.zapisz("in_progress", {"assigned_agent_slug": "klaudiusz-general-localhost"})[0],
                         "zapisane")
        self.assertTrue(dp.ten_sam_agent("ireneusz", "ireneusz-localhost"))
        self.assertFalse(dp.ten_sam_agent("ireneusz", "ireneusz-sf"))

    def test_bez_domu_uwaga(self):
        poza = Path(self._tmp.name) / "poza"
        poza.mkdir()
        wynik, err = self.zapisz("in_progress", start=poza)
        if dp.dom(poza) is None:                   # gdy żaden przodek tmp nie ma .claude/agent-id
            self.assertEqual(wynik, "bez_domu")
            self.assertIn("UWAGA (dziennik pracy)", err)


class TestBledyNiePsuja(ZDomem):
    def setUp(self):
        super().setUp()
        os.environ[dp.ZMIENNA_HAKA] = str(self.hak)

    def test_kod_rozny_od_zera(self):
        wynik, err = self.zapisz("in_progress", uruchom=self.atrapa(kod=2, stderr=b"usage\nrodzaj spoza listy"))
        self.assertEqual(wynik, "blad")
        self.assertIn("zwrócił 2: rodzaj spoza listy", err)

    def test_timeout_i_wyjatek(self):
        for rzuc, fraza in ((subprocess.TimeoutExpired("x", 3), "nie odpowiedział w 3 s"), (OSError("x"), "OSError")):
            with self.subTest(fraza=fraza):
                wynik, err = self.zapisz("in_progress", uruchom=self.atrapa(rzuc=rzuc))
                self.assertEqual(wynik, "blad")
                self.assertIn(fraza, err)

    def test_brak_pliku_haka(self):
        os.environ[dp.ZMIENNA_HAKA] = str(self.hak) + ".nie-ma"
        wynik, err = self.zapisz("in_progress")
        self.assertEqual((wynik, self.wolania), ("blad", []))
        self.assertIn("nie istnieje", err)

    def test_ustaw_status_oddaje_wynik_sf_mimo_bledu(self):
        k = Klient.__new__(Klient)
        k._wywolaj = lambda *a, **kw: {"id": TASK, "status": "in_progress",
                                       "assigned_agent_slug": "ireneusz-localhost"}
        stare = (slad_zadan.zapisz, dp.zapisz_status)
        wolane = []
        try:
            slad_zadan.zapisz = lambda *a, **kw: True
            # nawet dziennik, który rzuca, nie zabiera wyniku zmiany statusu (podwójna osłona: moduł + api)
            dp.zapisz_status = lambda *a, **kw: (wolane.append(a), (_ for _ in ()).throw(RuntimeError()))[0]
            self.assertEqual(k.ustaw_status(TASK, "in_progress")["status"], "in_progress")
        finally:
            slad_zadan.zapisz, dp.zapisz_status = stare
        self.assertEqual(wolane[-1][:2], (TASK, "in_progress"))

    def test_prawdziwy_zapisz_status_nie_rzuca(self):
        wynik, _ = self.zapisz("in_progress", odp="nie słownik")
        self.assertIn(wynik, ("cudze",))


class TestPelnyBieg(ZDomem):
    def test_prawdziwy_podproces(self):
        os.environ[dp.ZMIENNA_HAKA] = str(self.hak)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            wynik = dp.zapisz_status(TASK, "completed", {"assigned_agent_slug": "ireneusz-localhost",
                                                         "ticket_ref": "ADVERTPR-1768"}, start=self.podkatalog)
        self.assertEqual((wynik, err.getvalue()), ("zapisane", ""))
        argv = json.loads(self.wyj.read_text().splitlines()[0])
        self.assertEqual(argv[:1], ["zapisz"])
        self.assertIn("COMPLETE", argv)


class TestUstawienia(ZDomem):
    def test_tylko_istniejacy_plik_bezwzgledny(self):
        konf = SimpleNamespace(dziennik_hak="")
        with self.assertRaises(ValueError):
            ustawienia.zmien_lokalne(konf, "dziennik_hak", str(self.hak) + ".nie-ma")
        stary = os.getcwd()
        try:
            os.chdir(self.hak.parent)
            ustawienia.zmien_lokalne(konf, "dziennik_hak", self.hak.name)
        finally:
            os.chdir(stary)
        self.assertEqual(konf.dziennik_hak, str(self.hak.resolve()))
        ustawienia.zmien_lokalne(konf, "dziennik_hak", "")
        self.assertIsNone(konf.dziennik_hak)

    def test_alias_i_pola_konfiguracji(self):
        self.assertEqual(ustawienia.ALIASY["dziennik.hak"], "dziennik_hak")
        self.assertEqual(ustawienia.ALIASY["dziennik.czytnik"], "dziennik_czytnik")
        pola = {f for f in config.Konfiguracja.__dataclass_fields__}
        self.assertTrue({"dziennik_hak", "dziennik_czytnik"} <= pola)
        self.assertTrue({"dziennik_hak", "dziennik_czytnik"} <= set(ustawienia.LOKALNE))


class TestPolecenieDziennik(ZDomem):
    def wolaj(self, **kw):
        a = dict(agent_dziennika=None, dzis=True, json=False)
        a.update(kw)
        stary = os.getcwd()
        out, err = io.StringIO(), io.StringIO()
        try:
            os.chdir(self.podkatalog)
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                kod = cli.polecenie_dziennik(SimpleNamespace(**a))
        finally:
            os.chdir(stary)
        return kod, err.getvalue()

    def test_bez_czytnika(self):
        stare = config.wczytaj_jesli_jest
        try:
            config.wczytaj_jesli_jest = lambda: None
            kod, err = self.wolaj()
        finally:
            config.wczytaj_jesli_jest = stare
        self.assertEqual(kod, 1)
        self.assertIn("po wgraniu zasobu SF", err)

    def test_czytnik_pokaz_i_json(self):
        os.environ[dp.ZMIENNA_CZYTNIKA] = str(self.hak)       # atrapa zapisuje argv
        self.assertEqual(self.wolaj()[0], 0)
        self.assertEqual(self.wolaj(agent_dziennika="arek", json=True)[0], 0)
        wywolania = [json.loads(l) for l in self.wyj.read_text().splitlines()]
        self.assertEqual(wywolania[0], ["pokaz", "ireneusz-localhost", "--dzis"])
        self.assertEqual(wywolania[1], ["rozlicz", "--agent", "arek", "--dzis", "--json"])


if __name__ == "__main__":
    unittest.main()

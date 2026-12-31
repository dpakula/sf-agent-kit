"""Po 0.25.78 — „opcja jest w Kicie od X, masz Y” przy błędzie użycia (`sf_kit/opcje_wersje.py`).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. Drzewo parsera: polecenia z aliasami i podpolecenia osobno, opcje globalne pod `""`, bez `-h`.
2. `uzupelnij` nie zmienia pierwszej wersji wpisu, nowe dostają bieżącą; `braki` = to, czego mapa nie zna.
3. Podpowiedź: opcja/polecenie z nowszego Kita (zdanie z obiema wersjami), opcja innego polecenia, opcja spoza wydań;
   polecenie ustalane mimo wartości opcji globalnych; inne błędy użycia i brak mapy = brak podpowiedzi.
4. Skąd mapa: `SF_KIT_MAPA_OPCJI=0` wyłącza, plik wprost, świeża pamięć bez sieci, stara pamięć → pobranie i zapis,
   błąd sieci → stara pamięć, bez pamięci → mapa z paczki.
5. Integracja: `main` z nieznaną opcją → kod 2, zdanie na stderr; z `--json` zdanie jest w polu `blad`.
6. `wydaj.sh --sucho`: mapa zgodna = „tak”, niepełna = „NIE” (kod 1), commit sprzed mapy = informacja.
7. Mapa z paczki czytelna, ma `baza`, wersję nie nowszą niż Kit. Pełność względem parsera sprawdza `wydaj.sh --sucho`
   (`python3 -m sf_kit.opcje_wersje --sprawdz`), bo między wydaniami nowe opcje w mapie jeszcze nie istnieją.
"""
from __future__ import annotations
import argparse
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import WERSJA, cli, opcje_wersje as ow  # noqa: E402
from sf_kit.aktualizacje import porownaj_wersje  # noqa: E402

MAPA = {"wersja": "9.9.9", "baza": "0.20.2", "polecenia": {
    "": {"od": "0.20.2", "opcje": {"--org": "0.20.2", "--agent": "0.20.2"}},
    "kolejka": {"od": "0.20.2", "opcje": {"--status": "0.20.2", "--z-przyszlosci": "9.9.9"}},
    "sprawa": {"od": "0.20.2", "opcje": {"--wpis": "0.20.2"}},
    "przyszle": {"od": "9.9.9", "opcje": {}},
    "konsola": {"od": "0.20.2", "opcje": {}},
    "konsola blok": {"od": "0.20.2", "opcje": {"--do": "0.20.2", "--nowa": "9.9.9"}},
}}
DRZEWO = {"": ["--org", "--agent"], "kolejka": ["--status"], "sprawa": ["--wpis"], "konsola": [], "konsola blok": ["--do"]}


def _parser():
    p = argparse.ArgumentParser(prog="x")
    p.add_argument("--org")
    pod = p.add_subparsers(dest="p")
    a = pod.add_parser("konsola", aliases=["k"])
    a.add_argument("--json", action="store_true")
    a.add_subparsers(dest="q").add_parser("blok").add_argument("--do", "-d")
    return p


class TestDrzewo(unittest.TestCase):
    def test_aliasy_podpolecenia_globalne(self):
        d = ow.drzewo(_parser())
        self.assertEqual(d[""], ["--org"])
        self.assertEqual(d["konsola"], ["--json"])
        self.assertEqual(d["k"], ["--json"])
        self.assertEqual(d["konsola blok"], ["--do", "-d"])

    def test_drzewo_kita_ma_znane_polecenia(self):
        d = ow.drzewo(cli.zbuduj_parser())
        self.assertIn("--org", d[""])
        self.assertIn("--do-wziecia", d["kolejka"])
        self.assertNotIn("-h", d["kolejka"])


class TestMapa(unittest.TestCase):
    def test_uzupelnij_zostawia_pierwsza_wersje(self):
        m = ow.uzupelnij({"polecenia": {"kolejka": {"od": "0.1.0", "opcje": {"--status": "0.1.0"}}}},
                         {"kolejka": ["--status", "--nowa"], "nowe": ["--x"]}, "0.3.0")
        self.assertEqual(m["wersja"], "0.3.0")
        self.assertEqual(m["polecenia"]["kolejka"], {"od": "0.1.0", "opcje": {"--nowa": "0.3.0", "--status": "0.1.0"}})
        self.assertEqual(m["polecenia"]["nowe"], {"od": "0.3.0", "opcje": {"--x": "0.3.0"}})

    def test_braki(self):
        self.assertEqual(ow.braki(MAPA, {"kolejka": ["--status", "--nowa"], "inne": []}),
                         ["kolejka --nowa", "polecenie „inne”"])

    def test_mapa_z_paczki(self):
        m = json.loads(ow.PLIK.read_text(encoding="utf-8"))
        self.assertTrue(m.get("baza"))
        self.assertLessEqual(porownaj_wersje(m["wersja"], WERSJA), 0)
        self.assertIn("kolejka", m["polecenia"])


class TestPodpowiedz(unittest.TestCase):
    def _p(self, argv, komunikat, wersja="0.25.31"):
        return ow.podpowiedz(argv, komunikat, DRZEWO, wersja, mapa=MAPA)

    def test_opcja_z_nowszego_kita(self):
        z = self._p(["--org", "moja-org", "kolejka", "--z-przyszlosci"], "unrecognized arguments: --z-przyszlosci")
        self.assertEqual(z, "`--z-przyszlosci` w `sf-kit kolejka` jest w Kicie od 9.9.9, masz 0.25.31 — `sf-kit update`.")

    def test_opcja_z_wartoscia_po_znaku_rownosci(self):
        z = self._p(["kolejka", "--z-przyszlosci=1"], "unrecognized arguments: --z-przyszlosci=1")
        self.assertIn("od 9.9.9", z)

    def test_polecenie_z_nowszego_kita(self):
        z = self._p(["przyszle"], "argument polecenie: invalid choice: 'przyszle' (choose from 'kolejka', 'sprawa')")
        self.assertEqual(z, "`sf-kit przyszle` jest w Kicie od 9.9.9, masz 0.25.31 — `sf-kit update`.")

    def test_podpolecenie_zagniezdzone(self):
        z = self._p(["--org", "x", "konsola", "blok", "--nowa"], "unrecognized arguments: --nowa")
        self.assertEqual(z, "`--nowa` w `sf-kit konsola blok` jest w Kicie od 9.9.9, masz 0.25.31 — `sf-kit update`.")

    def test_polecenie_znane_w_mojej_wersji_bez_update(self):
        self.assertIsNone(self._p(["sprawa"], "argument polecenie: invalid choice: 'sprawa' (choose from 'kolejka')"))

    def test_polecenie_spoza_wydan(self):
        z = self._p(["nieistnieje"], "argument polecenie: invalid choice: 'nieistnieje' (choose from 'kolejka')")
        self.assertIn("nie ma w żadnym wydanym Kicie (najnowszy: 9.9.9)", z)

    def test_opcja_innego_polecenia(self):
        z = self._p(["kolejka", "--wpis", "x"], "unrecognized arguments: --wpis x")
        self.assertEqual(z, "`--wpis` nie należy do `sf-kit kolejka` — ma ją: `sprawa`.")

    def test_opcja_spoza_wydan(self):
        z = self._p(["kolejka", "--literowka"], "unrecognized arguments: --literowka")
        self.assertEqual(z, "`--literowka` nie ma w żadnym wydanym Kicie (najnowszy: 9.9.9) — opcje: `sf-kit pomoc kolejka`.")

    def test_opcja_znana_u_nas_bez_podpowiedzi(self):
        self.assertIsNone(self._p(["kolejka", "--status"], "unrecognized arguments: --status"))

    def test_ten_sam_kit_co_mapa_bez_update(self):
        z = self._p(["kolejka", "--z-przyszlosci"], "unrecognized arguments: --z-przyszlosci", wersja="9.9.9")
        self.assertIsNone(z)

    def test_inny_blad_uzycia_bez_podpowiedzi(self):
        self.assertIsNone(self._p(["kolejka", "--status"], "argument --status: expected one argument"))

    def test_brak_mapy(self):
        with mock.patch.object(ow, "mapa_najnowsza", return_value=None):
            self.assertIsNone(ow.podpowiedz(["kolejka", "--x"], "unrecognized arguments: --x", DRZEWO, "0.25.31"))


class TestSkadMapa(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pamiec = Path(self.tmp.name) / "opcje-wersje.json"
        self.env = mock.patch.dict(os.environ, {"SF_KIT_MAPA_OPCJI": ""})
        self.env.start()
        self.plik = mock.patch.object(ow, "_plik_pamieci", return_value=self.pamiec)
        self.plik.start()

    def tearDown(self):
        self.plik.stop()
        self.env.stop()
        self.tmp.cleanup()

    def _pamiec(self, pobrano):
        self.pamiec.write_text(json.dumps({**MAPA, "wersja": "1.0.0", "_pobrano": pobrano}), encoding="utf-8")

    def test_env_zero_wylacza(self):
        with mock.patch.dict(os.environ, {"SF_KIT_MAPA_OPCJI": "0"}):
            self.assertIsNone(ow.mapa_najnowsza(pobierz=mock.Mock(side_effect=AssertionError)))

    def test_env_plik(self):
        p = Path(self.tmp.name) / "m.json"
        p.write_text(json.dumps(MAPA), encoding="utf-8")
        with mock.patch.dict(os.environ, {"SF_KIT_MAPA_OPCJI": str(p)}):
            self.assertEqual(ow.mapa_najnowsza()["wersja"], "9.9.9")

    def test_swieza_pamiec_bez_sieci(self):
        self._pamiec(1000.0)
        pobierz = mock.Mock(side_effect=AssertionError("sieć mimo świeżej pamięci"))
        self.assertEqual(ow.mapa_najnowsza(teraz=1000.0 + 3600, pobierz=pobierz)["wersja"], "1.0.0")

    def test_stara_pamiec_pobiera_i_zapisuje(self):
        self._pamiec(0.0)
        pobierz = mock.Mock(return_value=json.dumps(MAPA))
        m = ow.mapa_najnowsza(teraz=ow.WAZNOSC_S + 10, pobierz=pobierz)
        pobierz.assert_called_once_with(ow.ADRES)
        self.assertEqual(m["wersja"], "9.9.9")
        self.assertEqual(json.loads(self.pamiec.read_text())["_pobrano"], ow.WAZNOSC_S + 10)

    def test_blad_sieci_stara_pamiec(self):
        self._pamiec(0.0)
        m = ow.mapa_najnowsza(teraz=ow.WAZNOSC_S + 10, pobierz=mock.Mock(side_effect=OSError("brak sieci")))
        self.assertEqual(m["wersja"], "1.0.0")

    def test_zla_tresc_bez_pamieci_mapa_z_paczki(self):
        m = ow.mapa_najnowsza(teraz=5.0, pobierz=mock.Mock(return_value="<html>nie ta strona</html>"))
        self.assertEqual(m["wersja"], json.loads(ow.PLIK.read_text())["wersja"])
        self.assertNotIn("_pobrano", json.loads(self.pamiec.read_text()), "zła treść to nie udane pobranie")

    def test_po_bledzie_sieci_przerwa_a_potem_kolejna_proba(self):
        pobierz = mock.Mock(side_effect=OSError("brak sieci"))
        t0 = 10 * ow.WAZNOSC_S
        for t in (t0, t0 + 1, t0 + ow.PRZERWA_PO_BLEDZIE_S - 1):
            self.assertTrue(ow.mapa_najnowsza(teraz=t, pobierz=pobierz)["polecenia"])
        self.assertEqual(pobierz.call_count, 1)
        ow.mapa_najnowsza(teraz=t0 + ow.PRZERWA_PO_BLEDZIE_S + 1, pobierz=pobierz)
        self.assertEqual(pobierz.call_count, 2)

    def test_limit_obejmuje_cale_pobranie(self):
        koniec = threading.Event()
        self.addCleanup(koniec.set)
        with mock.patch.object(ow, "LIMIT_S", 0.2), \
                mock.patch.object(ow.urllib.request, "urlopen", side_effect=lambda *a, **k: koniec.wait(5)):
            start = time.monotonic()
            with self.assertRaises(TimeoutError):
                ow._pobierz("http://przyklad.invalid/")
        self.assertLess(time.monotonic() - start, 2)


class TestIntegracja(unittest.TestCase):
    def _main(self, *argv):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "m.json"
            p.write_text(json.dumps({"wersja": "9.9.9", "baza": "0.20.2", "polecenia": {
                "": {"od": "0.20.2", "opcje": {"--org": "0.20.2", "--json": "0.20.2"}},
                "kolejka": {"od": "0.20.2", "opcje": {"--z-przyszlosci": "9.9.9"}}}}), encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.dict(os.environ, {"SF_KIT_MAPA_OPCJI": str(p)}), redirect_stdout(out), redirect_stderr(err):
                with self.assertRaises(SystemExit) as cm:
                    cli.main(list(argv))
            return cm.exception.code, out.getvalue(), err.getvalue()

    def test_stderr_ma_zdanie(self):
        kod, _, err = self._main("--org", "moja-org", "kolejka", "--z-przyszlosci")
        self.assertEqual(kod, 2)
        self.assertIn("unrecognized arguments: --z-przyszlosci", err)
        self.assertIn(f"jest w Kicie od 9.9.9, masz {WERSJA} — `sf-kit update`", err)

    def test_json_ma_zdanie_w_bledzie(self):
        kod, out, _ = self._main("kolejka", "--json", "--z-przyszlosci")
        self.assertEqual(kod, 2)
        self.assertIn("od 9.9.9", json.loads(out.strip().splitlines()[-1])["blad"])

    def test_blad_w_podpowiedzi_nie_psuje_bledu_uzycia(self):
        err = io.StringIO()
        with mock.patch.object(ow, "podpowiedz", side_effect=RuntimeError("x")), redirect_stderr(err), \
                self.assertRaises(SystemExit) as cm:
            cli.main(["kolejka", "--nie-ma-takiej"])
        self.assertEqual(cm.exception.code, 2)
        self.assertIn("unrecognized arguments: --nie-ma-takiej", err.getvalue())


class TestWydajSucho(unittest.TestCase):
    """`wydaj.sh --sucho`: kontrola mapy woła `python3 -m sf_kit.opcje_wersje --sprawdz` z drzewa wydawanego commitu."""

    def _wydaj(self, modul: str | None):
        import shutil
        import subprocess
        if not (shutil.which("git") and shutil.which("bash")):
            self.skipTest("potrzebny git i bash")
        from testy.test_wydaj_sucho_0577 import GLOWA, WYDAJ, git, wpis
        with tempfile.TemporaryDirectory() as d:
            origin, klon = Path(d) / "origin.git", Path(d) / "klon"
            git("init", "-q", "--bare", str(origin), cwd=d)
            git("init", "-q", "-b", "main", str(klon), cwd=d)
            git("remote", "add", "origin", str(origin), cwd=klon)
            (klon / "ZMIANY.md").write_text(GLOWA + wpis("9.9.1", "2026-02-02", "9.9.0"), encoding="utf-8")
            git("add", "-A", cwd=klon); git("commit", "-q", "-m", "9.9.1", cwd=klon); git("tag", "v9.9.1", cwd=klon)
            git("push", "-q", "origin", "main", "v9.9.1", cwd=klon)
            (klon / "sf_kit").mkdir()
            (klon / "sf_kit" / "__init__.py").write_text('WERSJA = "9.9.9"\n')
            if modul is not None:
                (klon / "sf_kit" / "opcje_wersje.py").write_text(modul)
            (klon / "install.sh").write_text('REF="${SF_KIT_REF:-v9.9.9}"\n')
            (klon / "uruchamianie").mkdir()                   # wydaj.sh 1.6.0: kontrola zegara (atrapa zielona)
            (klon / "uruchamianie" / "testy-zegar.sh").write_text("exit 0\n")
            (klon / "ZMIANY.md").write_text(GLOWA + wpis("9.9.9", "dzień tagu v9.9.9", "9.9.1") + "\n" +
                                            wpis("9.9.1", "2026-02-02", "9.9.0"), encoding="utf-8")
            git("add", "-A", cwd=klon); git("commit", "-q", "-m", "wydanie", cwd=klon)
            sha = git("rev-parse", "HEAD", cwd=klon)
            dz = Path(d) / "WYDANIA.md"                       # wydaj.sh 1.7.0: wynik zegara idzie do rekordu
            dz.write_text(f"## 9.9.9\n- commit: {sha}\n- bramka: ZIELONA\n", encoding="utf-8")
            r = subprocess.run(["bash", str(WYDAJ), "--sucho", "9.9.9", sha, str(klon)], capture_output=True, text=True,
                               stdin=subprocess.DEVNULL,
                               env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                                    "SF_KIT_WYDANIA": str(dz)})
            return r.returncode, r.stdout + r.stderr

    def test_mapa_zgodna(self):
        kod, out = self._wydaj("import sys; sys.exit(0)\n")
        self.assertIn("tak: mapa opcji = 9.9.9, cały parser", out)
        self.assertNotIn("NIE: ", out)
        self.assertIn(kod, (2, 3), out)

    def test_mapa_niepelna(self):
        kod, out = self._wydaj("import sys; sys.exit(1)\n")
        self.assertIn("NIE: mapa opcji w ", out)
        self.assertIn("python3 -m sf_kit.opcje_wersje --zapisz", out)
        self.assertEqual(kod, 1, out)

    def test_kit_sprzed_mapy(self):
        kod, out = self._wydaj(None)
        self.assertIn("mapa opcji: w ", out)
        self.assertIn("bez kontroli", out)
        self.assertNotIn("NIE: ", out)


if __name__ == "__main__":
    unittest.main()

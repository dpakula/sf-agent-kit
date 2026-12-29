"""0.25.68 (ADVERTPR-1775): limit czasu CAŁEGO polecenia Kita.

U koordynatora `sf-kit pomoc --tematy` (Kit 0.25.29) wisiało 56 min bez sieci i bez pracy. Samo `pomoc` jest lokalne;
przed każdym poleceniem Kit czyta klucz z pęku (`security` bez limitu — w sesji bez ekranu potrafi czekać na zgodę bez
końca) i pyta SF o wersję. Teraz: `security` z limitem i osobną sesją, sprawdzenie wersji z limitem, a nad wszystkim
strażnik polecenia (120 s, `SF_KIT_LIMIT_S`, 0 = bez limitu; bez limitu: worker, mcp, init, update) — kod 124 i komunikat.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

KORZEN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KORZEN))

from sf_kit import cli, klucz  # noqa: E402


def ns(polecenie, **kw):
    return argparse.Namespace(polecenie=polecenie, **kw)


class TestLimit(unittest.TestCase):
    def test_domyslny_wyjatki_i_env(self):
        with mock.patch.dict(os.environ, {"SF_KIT_LIMIT_S": ""}):
            self.assertEqual(cli.limit_polecenia(ns("pomoc")), 120)
            for p in ("worker", "mcp", "init", "update", "aktualizuj", "instaluj"):
                self.assertIsNone(cli.limit_polecenia(ns(p)), p)
            self.assertEqual(cli.limit_polecenia(ns("zalacz")), 900)
            self.assertEqual(cli.limit_polecenia(ns("wpis", zalacz=["a.pdf"])), 900)
            self.assertEqual(cli.limit_polecenia(ns("wpis", zalacz=None)), 120)
            self.assertEqual(cli.limit_polecenia(ns("strony", czekaj_s=600)), 720)
        with mock.patch.dict(os.environ, {"SF_KIT_LIMIT_S": "0"}):
            self.assertIsNone(cli.limit_polecenia(ns("pomoc")))
        with mock.patch.dict(os.environ, {"SF_KIT_LIMIT_S": "30"}):
            self.assertEqual(cli.limit_polecenia(ns("pomoc")), 30)
        with mock.patch.dict(os.environ, {"SF_KIT_LIMIT_S": "nie-liczba"}):
            self.assertEqual(cli.limit_polecenia(ns("pomoc")), 120)

    def test_straznik_zatrzymany_po_poleceniu(self):
        przed = threading.active_count()
        with mock.patch.dict(os.environ, {"SF_KIT_BEZ_PEKU": "1", "SF_KIT_LIMIT_S": ""}), \
                mock.patch("sys.stdout", new_callable=lambda: __import__("io").StringIO()):
            kod = cli._wykonaj(cli.zbuduj_parser(), ["pomoc", "--tematy"])
        self.assertEqual(kod, 0)
        time.sleep(0.05)
        self.assertLessEqual(threading.active_count(), przed)

    def test_straznik_konczy_proces_kodem_124(self):
        kod = ("import sys, time; sys.path.insert(0, %r); from sf_kit import cli; "
               "cli._straznik_polecenia('pomoc', 0.3); time.sleep(5); print('nie powinno')") % str(KORZEN)
        r = subprocess.run([sys.executable, "-c", kod], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 124)
        self.assertIn("przekroczony limit czasu polecenia", r.stderr)
        self.assertNotIn("nie powinno", r.stdout)


class TestPek(unittest.TestCase):
    def test_security_z_limitem_i_osobna_sesja(self):
        with mock.patch.object(klucz.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired(["security"], klucz.LIMIT_PEKU_S)) as run:
            self.assertEqual(klucz._wczytaj_keychain(), (None, klucz.PEK_NIE_ODPOWIADA))
        kw = run.call_args.kwargs
        self.assertEqual(kw["timeout"], klucz.LIMIT_PEKU_S)
        self.assertTrue(kw["start_new_session"])

    def test_komunikat_pek_nie_odpowiada(self):
        with mock.patch.object(klucz, "czy_macos", return_value=True), \
                mock.patch.object(klucz, "_wczytaj_keychain", return_value=(None, klucz.PEK_NIE_ODPOWIADA)):
            self.assertIn("nie odpowiedział", klucz.powod_braku_klucza(ma_terminal=False))


@unittest.skipUnless(sys.platform == "darwin", "pęk kluczy macOS")
class TestPomocNieWisi(unittest.TestCase):
    def test_pomoc_tematy_przy_wiszacym_peku(self):
        """Atrapa `security`, która nie odpowiada: `pomoc --tematy` kończy się po limicie (kod 124), nie po godzinie."""
        with tempfile.TemporaryDirectory() as d:
            bin_ = Path(d) / "bin"
            bin_.mkdir()
            (bin_ / "security").write_text("#!/bin/sh\nsleep 100\n", encoding="utf-8")
            os.chmod(bin_ / "security", 0o755)
            dom = Path(d) / "dom"
            dom.mkdir()
            (dom / "config.json").write_text(json.dumps({"adres": "https://sf.example.com", "slug": "test"}))
            env = {k: v for k, v in os.environ.items() if k not in ("SF_KIT_KEY", "SF_KIT_BEZ_PEKU")}
            env.update({"PATH": f"{bin_}:{env.get('PATH', '')}", "SF_KIT_HOME": str(dom), "SF_KIT_LIMIT_S": "2",
                        "PYTHONDONTWRITEBYTECODE": "1"})
            start = time.monotonic()
            r = subprocess.run([sys.executable, str(KORZEN / "sf-kit"), "pomoc", "--tematy"], capture_output=True,
                               text=True, env=env, timeout=30)
            trwalo = time.monotonic() - start
        self.assertLess(trwalo, 10)
        self.assertEqual(r.returncode, 124, r.stderr[-400:])
        self.assertIn("przekroczony limit czasu polecenia", r.stderr)


if __name__ == "__main__":
    unittest.main()

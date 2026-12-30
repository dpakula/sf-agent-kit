"""Zgody: podbicie wersji tekstu (`wersja_tekstu`) — ostrzeżenie Kita i temat pomocy (SF-781 wariant A).

v1.1.0 (30.12.2026) - APro Agents / ireneusz-localhost · `--podbij-wersje`: zapis z podbiciem bez flagi = odmowa, kod 2
v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. `podbicie_wersji` jak SF (`modules/strony/zgody.py`): `ponow_pytanie: true` w teksty/kategorie albo NOWA kategoria
   = podbicie; zmiana opisu, usunięcie kategorii, `ponow_pytanie: false`, zgody-ui i serwis bez wersji = nie.
2. `strony <serwis> zgody-teksty|zgody-kategorie`: ostrzeżenie na stderr PRZED zapisem, także w `--sucho` (bez zapisu);
   po zapisie wersja „przed → po”; we wpisie na sprawie to samo ostrzeżenie; bez podbicia — cisza jak dotąd.
3. Odczyt `strony <serwis> zgody` pokazuje wersję tekstu.
5. `--podbij-wersje` (wzorzec `--mimo-sekretu`): zapis z podbiciem bez flagi = kod 2, nic nie zapisane, bez wpisu i bez
   plików „przed”; `--sucho` daje ten sam kod co zapis; flaga przy zapisie bez podbicia = uwaga, zapis jak dotąd.
4. `sf-kit pomoc "Zgody: wersja tekstu"` znajduje temat, przykłady parsują się parserem Kita, w temacie bez nazw floty.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

KORZEN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KORZEN))

from sf_kit import cli, przeglad  # noqa: E402
from sf_kit import strony_modul as sm  # noqa: E402

PRZED = {"skonfigurowany": True, "ui": {"tryb": "modal"},
         "konfiguracja": {"wersja_tekstu": "2026-12.1", "kategorie": ["analityka", "marketing"], "teksty": {"pl": {}}}}
KAT = [{"id": "analityka", "nazwa": {"pl": "Analityka"}}, {"id": "marketing", "nazwa": {"pl": "Marketing"}}]


class TestPodbicie(unittest.TestCase):
    def test_ponow_pytanie_teksty_i_kategorie(self):
        for akcja, cialo in (("zgody-teksty", {"teksty": {"pl": {"wstep": "x"}}, "ponow_pytanie": True}),
                             ("zgody-kategorie", {"kategorie": KAT, "ponow_pytanie": True})):
            with self.subTest(akcja=akcja):
                powod, stara = sm.podbicie_wersji(akcja, cialo, PRZED)
                self.assertEqual(stara, "2026-12.1")
                self.assertIn("ponow_pytanie", powod)

    def test_nowa_kategoria_bez_ponow_pytanie(self):
        cialo = {"kategorie": KAT + [{"id": "preferencje"}]}
        powod, _ = sm.podbicie_wersji("zgody-kategorie", cialo, PRZED)
        self.assertIn("nowa kategoria preferencje", powod)

    def test_bez_podbicia(self):
        przypadki = [
            ("zgody-teksty", {"teksty": {"pl": {"wstep": "x"}}}, PRZED),
            ("zgody-teksty", {"teksty": {"pl": {"wstep": "x"}}, "ponow_pytanie": False}, PRZED),
            ("zgody-teksty", {"teksty": {}, "ponow_pytanie": "tak"}, PRZED),           # tylko prawdziwe true
            ("zgody-kategorie", {"kategorie": [{"id": "analityka", "opis": {"pl": "nowy"}}]}, PRZED),   # usunięcie + opis
            ("zgody-ui", {"tryb": "pasek", "ponow_pytanie": True}, PRZED),
            ("zgody-teksty", {"ponow_pytanie": True}, {"konfiguracja": None}),              # pierwsza konfiguracja
            ("zgody-kategorie", {"kategorie": KAT + [{"id": "preferencje"}]}, {}),
        ]
        for akcja, cialo, przed in przypadki:
            with self.subTest(akcja=akcja, cialo=cialo):
                self.assertIsNone(sm.podbicie_wersji(akcja, cialo, przed))

    def test_zdanie_mowi_od_razu_i_stara_integracje(self):
        z = sm.zdanie_podbicia(("`ponow_pytanie: true`", "2026-12.1"))
        for fraza in ("teraz 2026-12.1", "OD RAZU", "bez okna przejściowego", "wpisaną na stałe", "w tej samej chwili",
                      "GET /api/v1/public/zgody/{serwis}"):
            self.assertIn(fraza, z)

    def test_odczyt_pokazuje_wersje(self):
        self.assertIn("wersja tekstu 2026-12.1", "\n".join(sm.linie_zgod(PRZED)))
        self.assertIn("wersja tekstu —", "\n".join(sm.linie_zgod({"konfiguracja": None})))


class _Klient:
    def __init__(self, po_wersja="2026-12.2"):
        self.zapisy, self.wpisy, self.po_wersja = [], [], po_wersja
        self.odczyty = 0

    def odczyt_serwisu(self, sid, trasa=None):
        self.odczyty += 1
        if self.zapisy:
            return {**PRZED, "konfiguracja": {**PRZED["konfiguracja"], "wersja_tekstu": self.po_wersja}}
        return json.loads(json.dumps(PRZED))

    def zapis_ustawien_serwisu(self, sid, metoda, trasa, *, cialo=None, zapytanie=None):
        self.zapisy.append((metoda, trasa, cialo))
        self.stderr_przy_zapisie = sys.stderr.getvalue()      # ostrzeżenie ma być PRZED zapisem
        return {}

    def wpis(self, sprawa_id, tresc):
        self.wpisy.append(tresc)
        return {"id": "w1"}


class TestPolecenie(unittest.TestCase):
    def setUp(self):
        self.kat = Path(tempfile.mkdtemp())
        stary = os.getcwd()
        self.addCleanup(os.chdir, stary)
        os.chdir(self.kat)

    def _uruchom(self, akcja, dane, *, sucho=False, klient=None, podbij=False):
        plik = self.kat / "z.json"
        plik.write_text(json.dumps(dane), encoding="utf-8")
        klient = klient or _Klient()
        args = SimpleNamespace(z=str(plik), cel=None, notatka=None, sucho=sucho, podbij_wersje=podbij)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = cli._strony_ustawienia(klient, SimpleNamespace(slug="moja-org"), {"id": "s1", "slug": "moj-serwis"},
                                         akcja, args, {"id": "t1", "ticket_prefix": "ABC", "ticket_number": 77})
        return kod, out.getvalue(), err.getvalue(), klient

    def test_sucho_ostrzega_i_nie_zapisuje(self):
        """`--sucho` daje kod jak zapis: bez flagi 2, z flagą 0; w obu przypadkach nic nie zapisane."""
        dane = {"teksty": {"pl": {"wstep": "x"}}, "ponow_pytanie": True}
        for podbij, oczekiwany in ((False, 2), (True, 0)):
            with self.subTest(podbij=podbij):
                kod, out, err, k = self._uruchom("zgody-teksty", dane, sucho=True, podbij=podbij)
                self.assertEqual((kod, k.zapisy, k.wpisy), (oczekiwany, [], []))
                self.assertIn("PODBIJE wersję tekstu zgód (teraz 2026-12.1)", err)
                self.assertIn("Na sucho", out)
                self.assertEqual("zostałby odrzucony (kod 2)" in err, not podbij)

    def test_bez_flagi_odmowa_kod_2(self):
        for akcja, dane in (("zgody-teksty", {"teksty": {}, "ponow_pytanie": True}),
                            ("zgody-kategorie", {"kategorie": KAT + [{"id": "preferencje"}]})):
            with self.subTest(akcja=akcja):
                kod, out, err, k = self._uruchom(akcja, dane)
                self.assertEqual((kod, k.zapisy, k.wpisy), (2, [], []))
                self.assertIn("bez `--podbij-wersje` nic nie zmieniam (kod 2)", err)
                self.assertIn("PODBIJE", err)
                self.assertEqual(sorted(p.name for p in self.kat.iterdir()), ["z.json"], "bez plików „przed”/„cofnij”")

    def test_ponow_pytanie_nie_bool_odmowa_bez_zapisu(self):
        """SF czyta "true"/"yes"/1 jako prawdę: bez odmowy taki plik podbijał wersję z pominięciem flagi."""
        for v in ("true", "yes", "1", 1, "tak", "false", None):
            with self.subTest(v=v):
                self.assertRaises(sm.ZleWejscie, sm.cialo_ustawien, "zgody-teksty",
                                  dane={"teksty": {"pl": {"wstep": "x"}}, "ponow_pytanie": v}, cel=None, przed=PRZED)
        for v in (True, False):
            sm.cialo_ustawien("zgody-kategorie", dane={"kategorie": KAT, "ponow_pytanie": v}, cel=None, przed=PRZED)

    def test_flaga_bez_podbicia_uwaga_i_zapis(self):
        kod, _, err, k = self._uruchom("zgody-teksty", {"teksty": {"pl": {"wstep": "x"}}}, podbij=True)
        self.assertEqual((kod, len(k.zapisy)), (0, 1))
        self.assertIn("--podbij-wersje bez skutku", err)

    def test_flaga_w_parserze(self):
        args = cli.zbuduj_parser().parse_args(["strony", "moj-serwis", "zgody-teksty", "--z", "t.json", "--sprawa",
                                               "ABC-77", "--podbij-wersje"])
        self.assertTrue(args.podbij_wersje)
        self.assertFalse(cli.zbuduj_parser().parse_args(["strony", "moj-serwis", "zgody"]).podbij_wersje)

    def test_zapis_wersja_przed_po_i_slad(self):
        kod, out, err, k = self._uruchom("zgody-kategorie", {"kategorie": KAT + [{"id": "preferencje"}]}, podbij=True)
        self.assertEqual(kod, 0)
        self.assertEqual(len(k.zapisy), 1)
        self.assertIn("nowa kategoria preferencje", err)
        self.assertIn("PODBIJE", k.stderr_przy_zapisie, "ostrzeżenie przed zapisem, nie po")
        self.assertIn("Wersja tekstu zgód: 2026-12.1 → 2026-12.2", out)
        self.assertIn("Wersja tekstu zgód: 2026-12.1 → 2026-12.2", k.wpisy[0])
        self.assertIn("nie przywraca starych zgód", k.wpisy[0])
        self.assertIn("świadomie: `--podbij-wersje`", k.wpisy[0])

    def test_sf_nie_podbil_mowi_wprost(self):
        _, out, _, _ = self._uruchom("zgody-teksty", {"teksty": {}, "ponow_pytanie": True},
                                     klient=_Klient(po_wersja="2026-12.1"), podbij=True)
        self.assertIn("SF jej NIE podbił", out)

    def test_bez_podbicia_bez_ostrzezenia(self):
        kod, out, err, k = self._uruchom("zgody-teksty", {"teksty": {"pl": {"wstep": "x"}}})
        self.assertEqual(kod, 0)
        self.assertNotIn("PODBIJE", err)
        self.assertNotIn("Wersja tekstu zgód", out + k.wpisy[0])


class TestPomoc(unittest.TestCase):
    AGENT_MD = (KORZEN / "AGENT.md").read_text(encoding="utf-8")

    def _sekcja(self):
        trafienia = przeglad.temat(self.AGENT_MD, "Zgody: wersja tekstu")
        self.assertEqual(len(trafienia), 1, [t for t, _ in trafienia])
        return trafienia[0][1]

    def test_temat_i_tresc(self):
        tresc = self._sekcja()
        for fraza in ("wersja_tekstu", "GET /api/v1/public/zgody/{serwis}", "od razu", "starą integracją",
                      "dokłada kategorię", "raz na minutę", "tylko do odczytu", "--sucho", "--podbij-wersje", "kod 2"):
            self.assertIn(fraza, tresc)

    def test_przyklady_parsuja_sie(self):
        polecenia = [shlex.split(l.split("#", 1)[0].strip())[1:]
                     for b in re.findall(r"```bash\n(.*?)```", self._sekcja(), re.S) for l in b.splitlines()
                     if l.strip().startswith("sf-kit ")]
        self.assertGreaterEqual(len(polecenia), 2)
        for argv in polecenia:
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()):
                self.assertIs(cli.zbuduj_parser().parse_args(argv).funkcja, cli.polecenie_strony)

    def test_bez_nazw_floty(self):
        tresc = self._sekcja()
        numery = set(re.findall(r"\b[A-Z]{2,}-\d+\b", tresc)) - {"ABC-77"}
        self.assertEqual(numery, set(), "temat pomocy bez numerów spraw (poza przykładowym ABC-77)")


if __name__ == "__main__":
    unittest.main()

"""`sprawa --tytul / --priorytet` i odczyt tytułu po zapisie w `krok nowy` (po 0.25.77; zgłoszenia `sf-kit uwaga`).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. `sprawa X --tytul T` / `--priorytet P` → jeden `PATCH /tickets/{id}` z samymi zmienianymi polami, odczyt po zapisie,
   komunikat „było → jest”; `med` = `medium`; tytuł w jednej linii; pusty tytuł = kod 2.
2. Pole już takie samo → bez zapisu („nic nie zmieniam”). `--sucho` → plan, bez zapisu. `--sucho` ze `--status` = kod 2.
3. SF przyjął zapis, a odczyt pokazuje co innego → błąd (kod 1) z tym, co SF naprawdę zapisał.
4. Powtórzona `--tytul` z różnymi wartościami = kod 2 (strażnik jednej wartości).
5. `krok nowy --tytul`: po zapisie odczyt; SF zostawił swój tytuł → jedna ponowna próba, potem brak z poleceniem
   naprawy; odczyt niemożliwy → nic nie twierdzimy.
"""
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli  # noqa: E402

SID = "5a1c9c2e-0000-4000-8000-000000000001"


def _args(**kw):
    baza = dict(sprawa="ABC-12", status=None, kind=None, tytul=None, priorytet=None, sucho=False, json=False,
                mimo_to=False, org="moja-org")
    baza.update(kw)
    return SimpleNamespace(**baza)


def _uruchom(args, karty):
    """`_sprawa_zmien` z atrapą klienta; `karty` = kolejne odczyty karty. → (kod, klient, stdout, stderr)."""
    k = mock.Mock()
    wy, bl = io.StringIO(), io.StringIO()
    with mock.patch.object(cli, "_klient_dla_zapisu", return_value=(k, None)), \
            mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=({"id": SID}, "")), \
            mock.patch.object(cli, "_karta_bez_wpisow", side_effect=list(karty)), \
            contextlib.redirect_stdout(wy), contextlib.redirect_stderr(bl):
        kod = cli._sprawa_zmien(SimpleNamespace(), args)
    return kod, k, wy.getvalue(), bl.getvalue()


PRZED = {"id": SID, "title": "Stary tytuł", "priority": "low"}


class TestSprawaTytulPriorytet(unittest.TestCase):
    def test_zmiana_obu_pol_jednym_zapisem(self):
        po = {**PRZED, "title": "Nowy tytuł", "priority": "medium"}
        kod, k, wy, _ = _uruchom(_args(tytul="  Nowy\n tytuł ", priorytet="med"), [PRZED, po])
        self.assertEqual(kod, 0)
        k.zmien_sprawe.assert_called_once_with(SID, {"title": "Nowy tytuł", "priority": "medium"})
        self.assertIn("tytuł: „Stary tytuł” → „Nowy tytuł”", wy)
        self.assertIn("priorytet: „low” → „medium”", wy)

    def test_odczyt_po_zapisie_padl_to_nie_bez_zmian(self):
        """Bramka 30.12: tytuł już zmieniony, a komunikat „sprawa bez zmian” kazał zmieniać drugi raz."""
        kod, k, wy, bl = _uruchom(_args(tytul="Nowy", json=True), [PRZED, cli.BladAPI("502", kod=502)])
        k.zmien_sprawe.assert_called_once()
        self.assertEqual(kod, 1)
        self.assertNotIn("bez zmian", wy + bl)
        self.assertIn("SF przyjął zmianę", json.loads(wy)["blad"])

    def test_to_samo_bez_zapisu(self):
        kod, k, wy, _ = _uruchom(_args(priorytet="low"), [PRZED])
        self.assertEqual(kod, 0)
        k.zmien_sprawe.assert_not_called()
        self.assertIn("już jest „low” — nic nie zmieniam", wy)

    def test_sucho_plan_bez_zapisu(self):
        kod, k, wy, _ = _uruchom(_args(tytul="Nowy", sucho=True), [PRZED])
        self.assertEqual(kod, 0)
        k.zmien_sprawe.assert_not_called()
        self.assertIn("PLAN (nic nie zmieniłem)", wy)

    def test_sucho_ze_statusem_i_pusty_tytul_to_blad_uzycia(self):
        for args in (_args(status="resolved", sucho=True), _args(tytul="   ")):
            with self.subTest(args=args):
                kod, k, _, _ = _uruchom(args, [PRZED])
                self.assertEqual(kod, 2)
                k.zmien_sprawe.assert_not_called()

    def test_odczyt_po_zapisie_rozjazd_to_blad(self):
        po = {**PRZED, "title": "KROK CXXXVII · Rozgrywka"}
        kod, _, _, bl = _uruchom(_args(tytul="KROK X · Rozgrywka 21.12"), [PRZED, po])
        self.assertEqual(kod, 1)
        self.assertIn("KROK CXXXVII · Rozgrywka", bl)
        self.assertIn("chciałem „KROK X · Rozgrywka 21.12”", bl)

    def test_json(self):
        po = {**PRZED, "priority": "high"}
        kod, _, wy, _ = _uruchom(_args(priorytet="high", json=True), [PRZED, po])
        d = json.loads(wy)
        self.assertEqual((kod, d["ok"]), (0, True))
        self.assertTrue(any("priorytet" in z for z in d["zrobione"]))

    def test_parser_i_powtorzona_opcja(self):
        a = cli.zbuduj_parser().parse_args(["sprawa", "ABC-12", "--tytul", "T", "--prio", "urgent", "--sucho"])
        self.assertEqual((a.tytul, a.priorytet, a.sucho), ("T", "urgent", True))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            cli.zbuduj_parser().parse_args(["sprawa", "ABC-12", "--tytul", "A", "--tytul", "B"])
        self.assertEqual(cm.exception.code, 2)

    def test_polecenie_sprawa_kieruje_do_zmiany(self):
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                mock.patch.object(cli, "_sprawa_zmien", return_value=0) as zm:
            self.assertEqual(cli.polecenie_sprawa(_args(tytul="T")), 0)
            self.assertEqual(cli.polecenie_sprawa(_args(priorytet="high")), 0)
        self.assertEqual(zm.call_count, 2)


class TestPomoc(unittest.TestCase):
    def test_temat_znajdowany_i_przyklady_parsuja_sie(self):
        import re
        import shlex
        from sf_kit import przeglad
        md = (Path(__file__).resolve().parents[1] / "AGENT.md").read_text(encoding="utf-8")
        trafienia = przeglad.temat(md, "Tytuł i priorytet sprawy")
        self.assertEqual(len(trafienia), 1)
        linie = [l for b in re.findall(r"```bash\n(.*?)```", trafienia[0][1], re.S) for l in b.splitlines()
                 if l.startswith("sf-kit ")]
        self.assertGreaterEqual(len(linie), 2)
        for l in linie:
            a = cli.zbuduj_parser().parse_args(shlex.split(l)[1:])
            self.assertTrue(a.tytul is not None or a.priorytet)


class TestKrokNowyTytul(unittest.TestCase):
    def _krok(self, karty, tytul="KROK X · Rozgrywka 21.12"):
        k = mock.Mock()
        with mock.patch.object(cli, "_karta_bez_wpisow", side_effect=list(karty)):
            braki = cli._uzupelnij_krok(k, SID, SimpleNamespace(tytul=tytul, tag=None, obserwujacy=[], zalacz=[]))
        return braki, k

    def test_tytul_przyjety_jeden_zapis(self):
        braki, k = self._krok([{"title": "KROK X · Rozgrywka 21.12"}])
        self.assertEqual(braki, [])
        self.assertEqual(k.zmien_sprawe.call_count, 1)

    def test_druga_proba_poprawia(self):
        braki, k = self._krok([{"title": "KROK CXXXVII"}, {"title": "KROK X · Rozgrywka 21.12"}])
        self.assertEqual(braki, [])
        self.assertEqual(k.zmien_sprawe.call_count, 2)

    def test_sf_zostawia_swoj_tytul_brak_z_poleceniem(self):
        braki, k = self._krok([{"title": "KROK CXXXVII"}, {"title": "KROK CXXXVII"}])
        self.assertEqual(k.zmien_sprawe.call_count, 2)
        self.assertEqual(len(braki), 1)
        self.assertIn("SF zostawił „KROK CXXXVII”", braki[0])
        self.assertIn(f"sf-kit sprawa {SID} --tytul", braki[0])

    def test_bez_odczytu_nic_nie_twierdzimy(self):
        k = mock.Mock()
        with mock.patch.object(cli, "_karta_bez_wpisow", side_effect=RuntimeError("brak sieci")):
            braki = cli._uzupelnij_krok(k, SID, SimpleNamespace(tytul="T", tag=None, obserwujacy=[], zalacz=[]))
        self.assertEqual(braki, [])
        self.assertEqual(k.zmien_sprawe.call_count, 1)


if __name__ == "__main__":
    unittest.main()

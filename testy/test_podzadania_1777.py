"""Kit: podzadania zadania — `zadanie <id> --podzadanie | --zrobione | --niezrobione` (ADVERTPR-1777 #6).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. `podzadania`: kolejność po `order_key`, wskazanie numerem / początkiem id (brak, poza zakresem, niejednoznaczne =
   ZleWskazanie), tytuł jednej linii i niepusty, linie karty `[x] 1. …`.
2. Polecenie: najpierw kontrola wszystkich wskazań i tytułów (zły = kod 2, ZERO zapisów), potem zapisy; stan już taki
   = bez PATCH; przerwa SF w połowie = kod 1 i lista tego, co zapisane; pozycja z listy (bez subtasks) = dociągnięcie karty.
3. Flagi podzadań z --status / --tytul / zegarem = kod 2 bez łączenia; karta zadania pokazuje listę.
4. Parser (powtarzalne) i temat pomocy (przykłady się parsują).
Tylko atrapy — bez sieci i bez pęku kluczy.
"""
from __future__ import annotations

import io
import re
import shlex
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

KORZEN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KORZEN))

from sf_kit import cli, podzadania as pz, przeglad  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402

TID = "59c603c5-97ce-4094-bba7-aa1e124069af"
PODZ = [{"id": "aaaaaaaa-0000-4000-8000-000000000002", "title": "Test dymny", "completed": False, "order_key": 2.0},
        {"id": "aaaaaaaa-0000-4000-8000-000000000001", "title": "Migracja", "completed": True, "order_key": 1.0},
        {"id": "bbbbbbbb-0000-4000-8000-000000000003", "title": "Ogłoszenie", "completed": False, "order_key": 3.0}]


class SF:
    def __init__(self, *, podz=PODZ, karta=True, blad_po=None):
        self.z = {"id": TID, "external_id": "E14", "status": "in_progress", "version": 1, "title": "Wdrożenie"}
        if karta:
            self.z["subtasks"] = [dict(p) for p in podz]
        self._podz = [dict(p) for p in podz]
        self.blad_po, self.zapisy = blad_po, []

    def zadanie(self, uuid):
        return dict(self.z, subtasks=[dict(p) for p in self._podz])

    def _zapis(self, co):
        if self.blad_po is not None and len(self.zapisy) >= self.blad_po:
            raise BladAPI("serwer", kod=500)
        self.zapisy.append(co)

    def dodaj_podzadanie(self, uuid, tytul):
        self._zapis(("dodaj", tytul))
        self._podz.append({"id": f"cccccccc-0000-4000-8000-00000000000{len(self._podz)}", "title": tytul,
                           "completed": False, "order_key": 10.0 + len(self._podz)})
        return self._podz[-1]

    def zmien_podzadanie(self, uuid, sid, **pola):
        self._zapis(("zmien", sid, pola))
        for p in self._podz:
            if p["id"] == sid:
                p.update(pola)
        return {}

    def szukaj_zadan(self, *, statusy, agent_slug=None, limit=200, offset=0, q=None):
        z = {k: v for k, v in self.z.items() if k != "subtasks"}
        return {"items": [z] if q and q.lower() in z["external_id"].lower() else [], "total": 1}


def _uruchom(argv, k):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli, "_klient", return_value=k), \
            mock.patch.object(cli, "_tozsamosc", return_value=SimpleNamespace(z_nadaniami=[])), \
            mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="ag")), \
            redirect_stdout(out), redirect_stderr(err):
        args = cli.zbuduj_parser().parse_args(argv)
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


class TestModul(unittest.TestCase):
    def test_kolejnosc_i_linie(self):
        z = {"subtasks": PODZ}
        self.assertEqual([p["title"] for p in pz.lista(z)], ["Migracja", "Test dymny", "Ogłoszenie"])
        self.assertEqual(pz.linie(z), ["podzadania (1/3):", "  [x] 1. Migracja", "  [ ] 2. Test dymny",
                                       "  [ ] 3. Ogłoszenie"])
        self.assertEqual(pz.linie({"subtasks": []}), [])
        self.assertFalse(pz.ma_liste({"id": "x"}))

    def test_znajdz(self):
        z = {"subtasks": PODZ}
        self.assertEqual(pz.znajdz(z, "2")["title"], "Test dymny")
        self.assertEqual(pz.znajdz(z, "bbbbbbbb")["title"], "Ogłoszenie")
        for zle in ("0", "4", "aaaaaaaa", "xyz", ""):
            with self.subTest(zle=zle), self.assertRaises(pz.ZleWskazanie):
                pz.znajdz(z, zle)

    def test_tytul(self):
        self.assertEqual(pz.tytul("  Krok\n  drugi "), "Krok drugi")
        for zly in ("", "   ", "x" * 501):
            with self.assertRaises(pz.ZleWskazanie):
                pz.tytul(zly)


class TestPolecenie(unittest.TestCase):
    def test_dodaj_i_odhacz(self):
        k = SF()
        kod, out, err = _uruchom(["zadanie", TID, "--podzadanie", "Rollback", "--zrobione", "2"], k)
        self.assertEqual(kod, 0, err)
        self.assertEqual(k.zapisy, [("dodaj", "Rollback"),
                                    ("zmien", "aaaaaaaa-0000-4000-8000-000000000002", {"completed": True})])
        self.assertIn("✓ E14: + Rollback", out)
        self.assertIn("[x] 2. Test dymny", out)
        self.assertIn("4. Rollback", out)

    def test_juz_taki_stan_bez_zapisu(self):
        k = SF()
        kod, out, _ = _uruchom(["zadanie", TID, "--zrobione", "1"], k)
        self.assertEqual((kod, k.zapisy), (0, []))
        self.assertIn("już zrobione", out)

    def test_zle_wskazanie_zero_zapisow(self):
        k = SF()
        kod, _, err = _uruchom(["zadanie", TID, "--podzadanie", "OK", "--zrobione", "9"], k)
        self.assertEqual((kod, k.zapisy), (2, []))
        self.assertIn("Nic nie zapisałem", err)

    def test_przerwa_w_polowie(self):
        k = SF(blad_po=1)
        kod, _, err = _uruchom(["zadanie", TID, "--podzadanie", "A", "--podzadanie", "B"], k)
        self.assertEqual(kod, 1)
        self.assertEqual(k.zapisy, [("dodaj", "A")])
        self.assertIn("Przerwane po 1 zmianach", err)
        self.assertIn("+ A", err)

    def test_pozycja_z_listy_dociaga_karte(self):
        k = SF(karta=False)
        kod, _, err = _uruchom(["zadanie", "E14", "--niezrobione", "1"], k)
        self.assertEqual(kod, 0, err)
        self.assertEqual(k.zapisy, [("zmien", "aaaaaaaa-0000-4000-8000-000000000001", {"completed": False})])

    def test_sprzeczne_flagi(self):
        for argv in (["--status", "completed"], ["--tytul", "x"], ["--start"], ["--stop"]):
            with self.subTest(argv=argv), \
                    mock.patch.object(cli, "_klient", side_effect=AssertionError("bez łączenia")):
                kod, _, _ = _uruchom(["zadanie", TID, "--podzadanie", "A", *argv], SF())
                self.assertEqual(kod, 2)

    def test_karta_pokazuje_liste(self):
        kod, out, _ = _uruchom(["zadanie", TID], SF())
        self.assertEqual(kod, 0)
        self.assertIn("podzadania (1/3):", out)
        self.assertIn("[x] 1. Migracja", out)


class TestPomoc(unittest.TestCase):
    def test_temat(self):
        trafienia = przeglad.temat((KORZEN / "AGENT.md").read_text(encoding="utf-8"), "Podzadania")
        self.assertEqual(len(trafienia), 1)
        sekcja = trafienia[0][1]
        for fraza in ("kod 2, nic nie zapisane", "osobnym", "Usuwania podzadań Kit nie ma"):
            self.assertIn(fraza, sekcja)
        polecenia = [shlex.split(l.strip())[1:] for b in re.findall(r"```bash\n(.*?)```", sekcja, re.S)
                     for l in b.splitlines() if l.strip().startswith("sf-kit ")]
        self.assertEqual(len(polecenia), 3)
        for argv in polecenia:
            self.assertIs(cli.zbuduj_parser().parse_args(argv).funkcja, cli.polecenie_zadanie)


if __name__ == "__main__":
    unittest.main()

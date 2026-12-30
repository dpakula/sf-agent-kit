"""SF-779 — `nastepne` rozpoznaje kody w tytułach „SF-4 E6: …”; `sf-kit zadanie <id> --tytul "…"` z kontrolą wersji.

v1.1.0 (29.12.2026) - APro Agents / cezary-dpakula · bramka e46fd990: `--tytul` z `--notka` — notka pod zadaniem
  (dotąd pomijana po cichu); nieudana notka = kod 1 z informacją, tytuł już zmieniony
v1.0.0 (29.12.2026) - APro Agents / cezary-dpakula · zgłoszenie k-generala (wpis 2e63fe07), przypadek SF-622 (tor SF-4)

Czego te testy pilnują:
  · `kolejka._kody_zadania`: oba formaty głowy tytułu — „E6 · …” i „SF-4 E6: …” (prefiks sprawy/toru), także po
    `[czeka: …]`; „SF-4 etap 1: …” i wzmianki dalej w tytule kodu NIE dają;
  · zależności na PRAWDZIWYCH tytułach SF-622 (29.12): E7 `[czeka: E6, E5]` → „czeka na E6 (queued)”, a nie
    „E6 (nie ma w sprawie), E5 (nie ma w sprawie)”; po E6 completed — do wzięcia; E16 czeka na E14 i E15;
  · `zadanie --tytul`: PATCH z `title` + `version` (odczytana albo `--wersja`); 409 = nic nie nadpisane + podpowiedź;
    403 (`tasks:own`) = powód i do kogo; puste / z `--status` / `--wersja` bez `--tytul` = kod 2; ten sam = bez PATCH;
  · `--godziny 0`: komunikat bez sprzeczności („poza zakresem 0–200 h”), z podpowiedzią `--bez-godzin`.

Uruchomienie: `python3 -m unittest discover -s testy </dev/null`
"""
from __future__ import annotations
import argparse
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import api, cli, kolejka, szacunek  # noqa: E402

#: Tytuły zadań SF-622 (tor SF-4, Org sf) z 29.12 — `status | title`, skrócone na końcu.
SF622 = [
    ("completed", "SF-4 etap 1: stan zastany, model warstwowy profili komunikacji"),
    ("completed", "[czeka: B1] SF-4 E2: makieta: zakładka Komunikacja na karcie osoby"),
    ("completed", "[czeka: B1] SF-4 E3: DDL-SPEC rozszerzenia profile_komunikacji"),
    ("completed", "[czeka: E3] SF-4 E5: API profili: CRUD z zakresami"),
    ("queued", "[czeka: E3] SF-4 E4: rewizja alembic profile_komunikacji_622 z DDL-SPEC"),
    ("queued", "[czeka: E3 (atrapa); odbiór po E5] SF-4 E6: Kit: sf-kit profil <adres|org> [--jako] pokaż/ustaw"),
    ("queued", "[czeka: E6, E5] SF-4 E7: Kit: sprawdzenie formy w odpowiedz"),
    ("queued", "[czeka: E13; załącznik LUDZIE.md od Agaty] SF-4 E14: seed profili z LUDZIE.md"),
    ("queued", "[czeka: E11, E12, E13] SF-4 E15: wdrożenie UI (E8, E9) + wydanie Kita"),
    ("queued", "[czeka: E14, E15] SF-4 E16: LUDZIE.md generowane z SF (sf-kit profil eksport --md)"),
]


def _sprawa(nadpisz: dict | None = None) -> list[dict]:
    return [{"id": f"t{i}", "status": (nadpisz or {}).get(i, st), "title": t} for i, (st, t) in enumerate(SF622)]


def _po_kodzie(kod: str, rodzenstwo: list[dict]) -> dict:
    return next(z for z in rodzenstwo if kod in kolejka._kody_zadania(z))


class TestKodyZTytulu(unittest.TestCase):

    def test_oba_formaty_i_prefiks_sprawy(self):
        k = lambda t: kolejka._kody_zadania({"title": t})  # noqa: E731
        self.assertEqual(k("SF-4 E6: Kit: sf-kit profil"), {"E6"})
        self.assertEqual(k("[czeka: E3 (atrapa); odbiór po E5] SF-4 E6: Kit: sf-kit profil"), {"E6"})
        self.assertEqual(k("ADVERTPR-1601 E3: czujka"), {"E3"})
        self.assertEqual(k("SF-4 E14/E15 · wspólny odbiór"), {"E14", "E15"})
        self.assertEqual(k("E6 · Kit profil"), {"E6"})                       # stary format bez zmian
        self.assertEqual(k("TOR SF-4 · E6: Kit"), {"E6"})
        self.assertEqual(k("1420 E5v · zamknięcie"), {"E5v"})

    def test_bez_kodu_i_wzmianki_dalej(self):
        k = lambda t: kolejka._kody_zadania({"title": t})  # noqa: E731
        self.assertEqual(k("SF-4 etap 1: stan zastany"), set())
        self.assertEqual(k("SF-4 przegląd E5 i E6"), set(), "wzmianka po prefiksie to nie głowa")
        self.assertEqual(k("sf-4 E6: małe litery prefiksu"), set(), "prefiks wielkimi literami, jak numery spraw SF")
        self.assertEqual(k("SF-622: profile komunikacji"), set())

    def test_kazdy_etap_sf622_ma_swoj_kod(self):
        kody = [kolejka._kody_zadania({"title": t}) for _, t in SF622]
        self.assertEqual(kody, [set(), {"E2"}, {"E3"}, {"E5"}, {"E4"}, {"E6"}, {"E7"}, {"E14"}, {"E15"}, {"E16"}])


class TestZaleznosciSF622(unittest.TestCase):

    def test_e7_czeka_na_e6_a_nie_nie_ma_w_sprawie(self):
        rodz = _sprawa()
        e7 = _po_kodzie("E7", rodz)
        self.assertEqual(kolejka.niespelnione_zaleznosci(e7, rodz), "czeka na E6 (queued)")
        gotowe = _sprawa({5: "completed"})
        self.assertIsNone(kolejka.niespelnione_zaleznosci(_po_kodzie("E7", gotowe), gotowe))

    def test_e16_czeka_na_e14_i_e15(self):
        rodz = _sprawa()
        self.assertEqual(kolejka.niespelnione_zaleznosci(_po_kodzie("E16", rodz), rodz),
                         "czeka na E14 (queued), E15 (queued)")

    def test_odsiej_dla_nastepne(self):
        rodz = _sprawa({5: "completed"})
        e7 = {**_po_kodzie("E7", rodz), "ticket_id": "sf622"}
        brac, pominiete = kolejka.odsiej_zaleznosci([e7], lambda z: (rodz, None))
        self.assertEqual((len(brac), pominiete), (1, []))


class _Klient:
    def __init__(self, zadanie: dict, blad: Exception | None = None, blad_notki: Exception | None = None):
        self.z, self.blad, self.patche, self.notki, self.blad_notki = zadanie, blad, [], [], blad_notki

    def komentarz_zadania(self, task_id, tresc, **_):
        if self.blad_notki:
            raise self.blad_notki
        self.notki.append((task_id, tresc))
        return {}

    def zadanie(self, _id):
        return dict(self.z)

    def zmien_tytul(self, task_id, tytul, *, wersja):
        self.patche.append((task_id, tytul, wersja))
        if self.blad:
            raise self.blad
        return {**self.z, "title": tytul, "version": wersja + 1}


ID = "f66db187-0998-490e-9fb5-8fbb8b589a05"
ZAD = {"id": ID, "external_id": "sf-4-e6", "title": "[czeka: E3 (atrapa); odbiór po E5] SF-4 E6: Kit profil",
       "status": "queued", "version": 7}


def _wolaj(klient, **opcje):
    args = argparse.Namespace(**{"zadanie": ID, "status": None, "notka": None, "godziny": None, "bez_godzin": None,
                                 "org": "sf", "tytul": None, "wersja": None, **opcje})
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="cezary")), \
            mock.patch.object(cli, "_klient", return_value=klient), redirect_stdout(out), redirect_stderr(err):
        kod = cli.polecenie_zadanie(args)
    return kod, out.getvalue(), err.getvalue()


class TestTytul(unittest.TestCase):

    def test_zmiana_z_wersja_odczytana(self):
        kl = _Klient(ZAD)
        kod, out, _ = _wolaj(kl, tytul="SF-4 E6: Kit profil")
        self.assertEqual(kod, 0)
        self.assertEqual(kl.patche, [(ID, "SF-4 E6: Kit profil", 7)])
        self.assertIn("v7 → v8", out)
        self.assertIn("było: [czeka:", out)

    def test_wersja_podana_i_jedna_linia(self):
        kl = _Klient(ZAD)
        _wolaj(kl, tytul="  SF-4 E6:\n Kit   profil ", wersja=5)
        self.assertEqual(kl.patche, [(ID, "SF-4 E6: Kit profil", 5)])

    def test_409_nic_nie_nadpisane(self):
        kl = _Klient(ZAD, api.BladAPI("ktoś zmienił ten obiekt przed tobą (PATCH …, 409).", kod=409))
        kod, _, err = _wolaj(kl, tytul="SF-4 E6: Kit profil")
        self.assertEqual(kod, 1)
        self.assertIn("zmieniło się po odczycie", err)
        self.assertIn("v7", err)

    def test_403_tasks_own(self):
        kl = _Klient(ZAD, api.BladAPI("nie wolno ci (PATCH …, 403). Serwer: `tasks:own` pozwala zmienić wyłącznie "
                                      "status zadania.", kod=403))
        kod, _, err = _wolaj(kl, tytul="SF-4 E6: Kit profil")
        self.assertEqual(kod, 1)
        self.assertIn("wyłącznie", err)
        self.assertIn("poproś koordynatora", err)

    def test_odmowy_przed_zapisem(self):
        for opcje in ({"tytul": "   "}, {"tytul": "X", "status": "in_progress"}, {"wersja": 3}):
            with self.subTest(opcje=opcje):
                kl = _Klient(ZAD)
                kod, _, _ = _wolaj(kl, **opcje)
                self.assertEqual((kod, kl.patche), (2, []))

    def test_ten_sam_tytul_bez_patch(self):
        kl = _Klient(ZAD)
        kod, out, _ = _wolaj(kl, tytul=ZAD["title"])
        self.assertEqual((kod, kl.patche), (0, []))
        self.assertIn("już jest taki", out)

    def test_notka_przy_tytule_trafia_pod_zadanie(self):
        kl = _Klient(ZAD)
        kod, out, _ = _wolaj(kl, tytul="SF-4 E6: Kit profil", notka="E3 i E5 zrobione — zdejmuję [czeka]")
        self.assertEqual(kod, 0)
        self.assertEqual(kl.notki, [(ID, "E3 i E5 zrobione — zdejmuję [czeka]")])
        self.assertIn("(notka pod zadaniem)", out)

    def test_nieudana_notka_przy_tytule_nie_po_cichu(self):
        kl = _Klient(ZAD, blad_notki=api.BladAPI("nie wolno ci (POST …, 403).", kod=403))
        kod, _, err = _wolaj(kl, tytul="SF-4 E6: Kit profil", notka="powód")
        self.assertEqual(kod, 1)
        self.assertEqual(len(kl.patche), 1, "tytuł zmieniony")
        self.assertIn("notki NIE dodałem", err)

    def test_api_wysyla_title_i_version(self):
        k = api.Klient.__new__(api.Klient)
        wolania = []
        k._wywolaj = lambda metoda, sciezka, *, cialo=None, dodatkowe=None: wolania.append((metoda, sciezka, cialo)) or {}
        k.zmien_tytul(ID, "Nowy", wersja="4")
        self.assertEqual(wolania, [("PATCH", f"tasks/{ID}", {"title": "Nowy", "version": 4})])


class TestGodzinyZero(unittest.TestCase):

    def test_zero_bez_sprzecznego_zakresu(self):
        with self.assertRaises(szacunek.BrakDecyzji) as e:
            szacunek._liczba("0", "--godziny", "--bez-godzin")
        self.assertNotIn("zakresem 0", str(e.exception))
        self.assertIn("większa od zera", str(e.exception))
        self.assertIn('--bez-godzin "powód"', str(e.exception))
        with self.assertRaises(szacunek.BrakDecyzji) as e:
            szacunek._liczba("250", "--godziny")
        self.assertIn(f"najwyżej {szacunek.MAKS_GODZIN} h", str(e.exception))


if __name__ == "__main__":
    unittest.main()

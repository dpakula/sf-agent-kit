"""Tor koordynatora: `zadanie --status queued` i `odbierz` po identyfikatorze (SF-637 + ADVERTPR-1602, 0.25.x).

v1.0 (14.12.2026) - APro Agents / ireneusz

SF-637 (dariusz, 14.12): sześć zadań do oddania w kolejkę, koordynator robił surowy `PATCH /tasks/{id}`, bo wydany Kit
nie miał `--status queued`, a `zadanie EXT-ID` widziało tylko własne zadania. `odbierz EXT-ID` przeglądało całą
kolejkę status po statusie, a pełne uuid szukało listą zamiast czytać wprost.

CZEGO PILNUJEMY
1. `--status queued` bez `--notka` = odmowa przed jakimkolwiek zapytaniem (kod 2).
2. `queued` idzie z `version` odczytaną przed chwilą (OCC), notka pod zadaniem PO zmianie statusu.
3. 409 = „zmieniło się po odczycie” z podpowiedzią; notka wtedy NIE idzie.
4. Status zmieniony, notka nie przeszła = kod 1 i zdanie „notki NIE dodałem”, a nie „nie zmieniłem statusu”.
5. Cudze zadanie po `external_id` — jednym zapytaniem z `q`, bez filtra sluga; dokładna równość, nie podciąg.
6. `odbierz` / `znajdz_zadanie`: external_id jednym zapytaniem z `q` (nie stary tor `zadania` status po statusie),
   pełne uuid wprost `GET /tasks/{id}`, skrót etapami; dwa takie same external_id = odmowa.
"""
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, koordynator  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402

CUDZE = {"id": "59c603c5-97ce-4094-bba7-aa1e124069af", "external_id": "P6-zamowienia", "status": "in_progress",
         "version": 2, "assigned_agent_slug": "klaudiusz", "title": "P6", "actual_hours": 1}
PODOBNE = {"id": "8106b115-8534-4295-8ae1-30e43a1a337e", "external_id": "P6-zamowienia-2", "status": "queued",
           "version": 1, "assigned_agent_slug": "klaudiusz", "title": "P6 bis"}


class SF:
    """Atrapa listy zadań z filtrem `q` jak w SF (podciąg w tytule/opisie/external_id) i odczytu jednego zadania."""

    def __init__(self, zadania):
        self.zadania = [dict(z) for z in zadania]
        self.organizacja = "org-dom"
        self.zapytania: list[dict] = []
        self.odczyty: list[str] = []
        self.ustaw_status = mock.Mock()
        self.komentarz_zadania = mock.Mock()

    def szukaj_zadan(self, *, statusy, agent_slug=None, limit=200, offset=0, q=None):
        self.zapytania.append({"statusy": tuple(statusy), "slug": agent_slug, "q": q, "offset": offset})
        p = [z for z in self.zadania if z["status"] in statusy
             and (not agent_slug or z.get("assigned_agent_slug") == agent_slug)
             and (not q or any(q.lower() in str(z.get(k) or "").lower() for k in ("title", "short_desc", "external_id")))]
        return {"items": p[offset:offset + limit], "total": len(p)}

    def zadanie(self, uuid):
        self.odczyty.append(uuid)
        for z in self.zadania:
            if z["id"] == uuid:
                return dict(z)
        raise BladAPI("404", kod=404)

    def zadania(self, **kw):
        raise AssertionError("stary tor: kolejka status po statusie")

    def moje_zadania(self, **kw):
        raise AssertionError("external_id nie szuka już tylko wśród własnych")


def _uruchom(argv, k):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli, "_klient", return_value=k), \
            mock.patch.object(cli, "_tozsamosc", return_value=SimpleNamespace(z_nadaniami=[])), \
            mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="agata")), \
            redirect_stdout(out), redirect_stderr(err):
        args = cli.zbuduj_parser().parse_args(argv)
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


class TestQueued(unittest.TestCase):
    def test_bez_notki_odmowa_bez_zapytan(self):
        k = SF([CUDZE])
        with mock.patch.object(cli, "_klient", side_effect=AssertionError("nie wolno nawet łączyć")):
            kod, _, err = _uruchom(["zadanie", CUDZE["id"], "--status", "queued"], k)
        self.assertEqual(kod, 2)
        self.assertIn("wymaga --notka", err)
        k.ustaw_status.assert_not_called()

    def test_pusta_notka_to_brak_notki(self):
        kod, _, err = _uruchom(["zadanie", CUDZE["id"], "--status", "queued", "--notka", "  "], SF([CUDZE]))
        self.assertEqual(kod, 2)

    def test_cudze_po_external_id_z_wersja_i_notka(self):
        k = SF([CUDZE, PODOBNE])
        kod, out, err = _uruchom(["zadanie", "P6-zamowienia", "--status", "queued", "--notka", "czeka na P4"], k)
        self.assertEqual(kod, 0, err)
        k.ustaw_status.assert_called_once_with(CUDZE["id"], "queued", wersja=2)      # nie PODOBNE (podciąg)
        k.komentarz_zadania.assert_called_once_with(CUDZE["id"], "ODDANE: czeka na P4")   # 0.25.71 SF-783: znacznik oddania
        self.assertEqual(len(k.zapytania), 1)
        self.assertEqual((k.zapytania[0]["q"], k.zapytania[0]["slug"]), ("P6-zamowienia", None))
        self.assertIn("in_progress → queued", out)

    def test_wielkosc_liter_external_id_bez_znaczenia(self):
        k = SF([CUDZE])
        kod, _, err = _uruchom(["zadanie", "p6-ZAMOWIENIA", "--status", "queued", "--notka", "x"], k)
        self.assertEqual(kod, 0, err)

    def test_409_podpowiedz_bez_notki(self):
        k = SF([CUDZE])
        k.ustaw_status.side_effect = BladAPI("Stale task (version 2 != 3)", kod=409)
        kod, _, err = _uruchom(["zadanie", CUDZE["id"], "--status", "queued", "--notka", "czeka"], k)
        self.assertEqual(kod, 1)
        self.assertIn("zmieniło się po odczycie (było v2)", err)
        k.komentarz_zadania.assert_not_called()

    def test_notka_nie_przeszla_ale_status_tak(self):
        k = SF([CUDZE])
        k.komentarz_zadania.side_effect = BladAPI("500", kod=500)
        kod, _, err = _uruchom(["zadanie", CUDZE["id"], "--status", "queued", "--notka", "czeka"], k)
        self.assertEqual(kod, 1)
        self.assertIn("notki NIE dodałem", err)
        self.assertNotIn("Nie zmieniłem statusu", err)
        k.ustaw_status.assert_called_once()

    def test_pelne_uuid_czytane_wprost(self):
        k = SF([CUDZE])
        kod, _, err = _uruchom(["zadanie", CUDZE["id"], "--status", "queued", "--notka", "x"], k)
        self.assertEqual(kod, 0, err)
        self.assertEqual(k.zapytania, [])
        self.assertEqual(k.odczyty, [CUDZE["id"]])


class TestOdbierzSzukanie(unittest.TestCase):
    def test_external_id_jednym_zapytaniem_q(self):
        k = SF([CUDZE, PODOBNE])
        z = koordynator.znajdz_zadanie(k, "P6-zamowienia")
        self.assertEqual(z.zadanie["id"], CUDZE["id"])
        self.assertEqual([x["q"] for x in k.zapytania], ["P6-zamowienia"])
        self.assertEqual(set(k.zapytania[0]["statusy"]), set(koordynator.STATUSY_SZUKANIA))

    def test_podciag_to_nie_trafienie(self):
        k = SF([PODOBNE])
        self.assertIsNone(koordynator.znajdz_zadanie(k, "P6-zamowienia").zadanie)

    def test_pelne_uuid_wprost_i_404_to_brak(self):
        k = SF([CUDZE])
        self.assertEqual(koordynator.znajdz_zadanie(k, CUDZE["id"]).zadanie["id"], CUDZE["id"])
        self.assertIsNone(koordynator.znajdz_zadanie(k, "00000000-0000-4000-8000-000000000000").zadanie)
        self.assertEqual(k.zapytania, [])

    def test_inny_blad_przy_odczycie_nie_jest_brakiem(self):
        k = SF([])
        k.zadanie = mock.Mock(side_effect=BladAPI("503", kod=503))
        with self.assertRaises(BladAPI):
            koordynator.znajdz_zadanie(k, CUDZE["id"])

    def test_skrot_etapami(self):
        k = SF([CUDZE])
        z = koordynator.znajdz_zadanie(k, CUDZE["id"][:8])
        self.assertEqual(z.zadanie["id"], CUDZE["id"])
        self.assertTrue(all(x["q"] is None for x in k.zapytania))

    def test_dubel_external_id_odmowa(self):
        drugi = dict(CUDZE, id="9a9a9a9a-0000-4000-8000-000000000000")
        with self.assertRaises(koordynator.Odmowa) as o:
            koordynator.znajdz_zadanie(SF([CUDZE, drugi]), "P6-zamowienia")
        self.assertIn("podaj pełne id", str(o.exception))

    def test_odbierz_hurt_po_external_id_cudzego(self):
        k = SF([CUDZE])
        with mock.patch.object(cli, "_koordynator", return_value=(k, None)), \
                mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="agata")), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            args = cli.zbuduj_parser().parse_args(["odbierz", "P6-zamowienia", "--hurt", "--status", "failed",
                                                   "--notka", "martwe"])
            kod = args.funkcja(args)
        self.assertEqual(kod, 0, err.getvalue())
        k.ustaw_status.assert_called_once_with(CUDZE["id"], "failed")
        self.assertIn("in_progress → failed", out.getvalue())


if __name__ == "__main__":
    unittest.main()

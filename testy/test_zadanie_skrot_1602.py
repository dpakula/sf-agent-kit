"""`sf-kit zadanie <skrót id>` — szybko i z granicą 8 znaków (ADVERTPR-1602 + uwagi watchera).

v1.1 (14.12.2026) - APro Agents / ireneusz · watcher: 19 s w jednej Organizacji, 1 min 41 s bez --org, brak testu granicy
v1.0 (14.12.2026) - APro Agents / ireneusz

Agata 10.12: `zadanie 331ee960` → „Nie znalazłem”. Pierwsza poprawka szukała skrótu całą kolejką Organizacji, status po
statusie (tysiące zamkniętych) — stąd sekundy. Teraz etapami po stronie serwera: własne (filtr `assigned_agent_slug`),
otwarte, zamknięte; pierwszy etap z trafieniem kończy.

CZEGO PILNUJEMY
1. Granica: 7 znaków = nie skrót (zero zapytań o listę), 8 = skrót, pełne uuid = bezpośredni odczyt (bez listy).
2. Własne zadanie po skrócie = JEDNO zapytanie listy (filtr serwera po slugu), zamknięte nieruszane.
3. Cudze otwarte = 2 zapytania; zamknięte czytane tylko, gdy nic nie pasuje wcześniej.
4. Dwa trafienia w etapie = odmowa z listą; brak = „nie znalazłem”.
"""
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import api, cli  # noqa: E402

PELNE = "331ee960-1111-4111-8111-111111111111"


class Atrapa:
    """SF z filtrami serwera; liczy zapytania listy. `zamknietych` = ile zamkniętych zadań w tle."""

    def __init__(self, zadania, zamknietych=5000):
        self.zadania = list(zadania) + [{"id": f"f{i:07d}-0000-4000-8000-000000000000", "external_id": f"z{i}",
                                         "status": "completed", "assigned_agent_slug": "inny"} for i in range(zamknietych)]
        self.organizacja = "org-dom"
        self.zapytania: list[tuple] = []

    def szukaj_zadan(self, *, statusy, agent_slug=None, limit, offset):
        self.zapytania.append((tuple(statusy), agent_slug, offset))
        p = [z for z in self.zadania if z["status"] in statusy and (not agent_slug or z.get("assigned_agent_slug") == agent_slug)]
        return {"items": p[offset:offset + limit], "total": len(p)}

    def moje_zadania(self, *, slug, status="queued", ile_najwyzej=None):
        return []

    def zadanie(self, uuid):
        for z in self.zadania:
            if z["id"] == uuid:
                return z
        raise api.BladAPI("404", kod=404)

    def zadania(self, **kw):  # stary tor — nie powinien być używany przez skrót
        raise AssertionError("skrót nie może przeglądać kolejki status po statusie")


def _uruchom(argv, k):
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli, "_klient", return_value=k), \
            mock.patch.object(cli, "_tozsamosc", return_value=SimpleNamespace(z_nadaniami=[])), \
            mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="agata")), \
            redirect_stdout(out), redirect_stderr(err):
        args = cli.zbuduj_parser().parse_args(argv)
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


def _z(id_, status="in_progress", slug="agata"):
    return {"id": id_, "external_id": f"e-{id_[:4]}", "status": status, "assigned_agent_slug": slug, "title": "T"}


class TestGranica(unittest.TestCase):
    def test_siedem_znakow_to_nie_skrot(self):
        k = Atrapa([_z(PELNE)])
        kod, _, _ = _uruchom(["zadanie", PELNE[:7]], k)
        self.assertEqual(kod, 1)
        # 7 znaków = szukanie external_id wśród WŁASNYCH (jedno zapytanie z filtrem sluga), bez etapów skrótu
        self.assertEqual([(z[1]) for z in k.zapytania], ["agata"])

    def test_osiem_znakow_to_skrot(self):
        k = Atrapa([_z(PELNE)])
        kod, out, err = _uruchom(["zadanie", PELNE[:8]], k)
        self.assertEqual(kod, 0, err)
        self.assertIn(PELNE, out)

    def test_pelne_uuid_bez_listy(self):
        k = Atrapa([_z(PELNE)])
        kod, out, _ = _uruchom(["zadanie", PELNE], k)
        self.assertEqual(kod, 0)
        self.assertEqual(k.zapytania, [])


class TestSzybkosc(unittest.TestCase):
    def test_wlasne_jednym_zapytaniem(self):
        k = Atrapa([_z(PELNE)])
        _uruchom(["zadanie", PELNE[:8]], k)
        self.assertEqual(len(k.zapytania), 1)
        self.assertEqual(k.zapytania[0][1], "agata")

    def test_cudze_otwarte_bez_zamknietych(self):
        k = Atrapa([_z(PELNE, slug="dariusz")])
        kod, _, _ = _uruchom(["zadanie", PELNE[:8]], k)
        self.assertEqual(kod, 0)
        self.assertEqual([z[0] for z in k.zapytania], [("queued", "in_progress", "on_hold", "completed", "failed"),
                                                        ("queued", "in_progress", "on_hold")])

    def test_zamkniete_dopiero_na_koncu(self):
        k = Atrapa([_z(PELNE, status="completed", slug="dariusz")], zamknietych=450)
        kod, out, _ = _uruchom(["zadanie", PELNE[:8]], k)
        self.assertEqual(kod, 0)
        self.assertEqual(k.zapytania[-1][0], ("completed", "failed"))
        self.assertLessEqual(len(k.zapytania), 2 + 3)       # własne + otwarte + 3 strony po 200 zamkniętych


class TestOdmowa(unittest.TestCase):
    def test_niejednoznaczny_w_etapie(self):
        k = Atrapa([_z(PELNE, slug="x"), _z("331ee960-2222-4222-8222-222222222222", slug="y")])
        kod, _, err = _uruchom(["zadanie", "331ee960"], k)
        self.assertEqual(kod, 2)
        self.assertIn("pasuje do 2 zadań", err)

    def test_nigdzie(self):
        k = Atrapa([], zamknietych=10)
        kod, _, err = _uruchom(["zadanie", "deadbeef"], k)
        self.assertEqual(kod, 1)
        self.assertIn("Nie znalazłem", err)


if __name__ == "__main__":
    unittest.main()

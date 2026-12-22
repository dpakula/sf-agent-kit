"""`sf-kit zadanie <skrót id>` — szybko i z granicą 8 znaków (ADVERTPR-1602 + uwagi watchera).

v1.2 (14.12.2026) - APro Agents / ireneusz · bramka e25e3a9: strony etapu i Organizacje równolegle, 3 mutanty, bezpiecznik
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
5. (v1.2) Trafienie na dalszej stronie etapu się liczy; wszystkie statusy etapu idą do SF; skrót to POCZĄTEK id,
   nie środek; przecięta bezpiecznikiem lista bez trafienia = odmowa, nie „nie ma”; bez --org pierwsza Organizacja
   z trafieniem wygrywa, choć pytamy je naraz.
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

    def szukaj_zadan(self, *, statusy, agent_slug=None, limit, offset, q=None):
        self.zapytania.append((tuple(statusy), agent_slug, offset) + ((q,) if q else ()))
        p = [z for z in self.zadania if z["status"] in statusy and (not agent_slug or z.get("assigned_agent_slug") == agent_slug)
             and (not q or q.lower() in str(z.get("external_id") or "").lower() or q.lower() in str(z.get("title") or "").lower())]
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
        # 7 znaków = szukanie external_id (jedno zapytanie z `q`, cała Organizacja), bez etapów skrótu
        self.assertEqual(k.zapytania, [(k.zapytania[0][0], None, 0, PELNE[:7])])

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


class TestRownolegleIMutanty(unittest.TestCase):
    """Bramka watchera e25e3a9: trzy mutanty przeżyły (tylko pierwsza strona etapu, tylko pierwszy status, skrót
    w środku id). Plus nowe: strony równolegle, bezpiecznik, Organizacje naraz."""

    def test_trafienie_na_dalszej_stronie_etapu(self):
        k = Atrapa([], zamknietych=900)
        k.zadania.append(_z(PELNE, status="failed", slug="dariusz"))     # ostatnia pozycja = piąta strona
        kod, out, err = _uruchom(["zadanie", PELNE[:8]], k)
        self.assertEqual(kod, 0, err)
        self.assertIn(PELNE, out)
        zamkniete = sorted(z[2] for z in k.zapytania if z[0] == ZAMKNIETE and z[1] is None)
        self.assertEqual(zamkniete, [0, 200, 400, 600, 800])           # każda strona dokładnie raz

    def test_klient_wysyla_wszystkie_statusy_etapu(self):
        kl = api.Klient(baza="https://sf.invalid", klucz="k", organizacja="o")
        with mock.patch.object(kl, "_wywolaj", return_value={"items": [], "total": 0}) as w:
            kl.szukaj_zadan(statusy=("queued", "in_progress", "on_hold"), agent_slug="agata", limit=200, offset=400)
        sciezka = w.call_args.args[1]
        for s in ("status=queued", "status=in_progress", "status=on_hold", "assigned_agent_slug=agata",
                  "offset=400", "limit=200"):
            self.assertIn(s, sciezka)

    def test_skrot_w_srodku_id_nie_trafia(self):
        k = Atrapa([_z("aaaaaaaa-bbbb-4ccc-8ddd-331ee960ffff", slug="dariusz")], zamknietych=3)
        kod, _, err = _uruchom(["zadanie", "331ee960"], k)            # ciągły fragment w środku uuid
        self.assertEqual(kod, 1, err)
        self.assertIn("Nie znalazłem", err)

    def test_przeciety_bezpiecznikiem_to_odmowa(self):
        k = Atrapa([], zamknietych=api.NA_STRONE * api.STRON_NAJWYZEJ + 1)
        kod, _, err = _uruchom(["zadanie", "deadbeef"], k)
        self.assertEqual(kod, 2)
        self.assertIn("nie przejrzałem jej całej", err)
        self.assertEqual(len([z for z in k.zapytania if z[0] == ZAMKNIETE]), api.STRON_NAJWYZEJ)

    def test_strony_naprawde_rownolegle(self):
        import threading
        import time
        k = Atrapa([], zamknietych=1600)
        naraz, szczyt, blokada = [0], [0], threading.Lock()
        oryginal = k.szukaj_zadan

        def wolno(**kw):
            with blokada:
                naraz[0] += 1
                szczyt[0] = max(szczyt[0], naraz[0])
            time.sleep(0.05)
            try:
                return oryginal(**kw)
            finally:
                with blokada:
                    naraz[0] -= 1
        k.szukaj_zadan = wolno
        _uruchom(["zadanie", "deadbeef"], k)
        self.assertGreater(szczyt[0], 1)

    def test_bez_org_pierwsza_organizacja_z_trafieniem_wygrywa(self):
        cel = "77777777-1111-4111-8111-111111111111"
        orgi = {"o-a": Atrapa([], zamknietych=2), "o-b": Atrapa([_z(cel, slug="x")], zamknietych=2),
                "o-c": Atrapa([_z(cel, slug="y")], zamknietych=2)}
        dom = Atrapa([], zamknietych=2)
        dom.w_organizacji = lambda uuid: orgi[uuid]
        toz = SimpleNamespace(z_nadaniami=[SimpleNamespace(uuid=u, slug=f"slug-{u}") for u in orgi])
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "_klient", return_value=dom), \
                mock.patch.object(cli, "_tozsamosc", return_value=toz), \
                mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="agata")), \
                redirect_stdout(out), redirect_stderr(err):
            args = cli.zbuduj_parser().parse_args(["zadanie", cel[:8]])
            kod = args.funkcja(args)
        self.assertEqual(kod, 0, err.getvalue())
        self.assertIn("slug-o-b", err.getvalue())
        self.assertNotIn("slug-o-c", err.getvalue())


ZAMKNIETE = ("completed", "failed")


if __name__ == "__main__":
    unittest.main()

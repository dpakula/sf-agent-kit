"""`sf-kit nastepne` nie bierze zadań z bramką startu (ADVERTPR-1615, kandydat 0.24.2).

v1.0 (13.12.2026) - APro Agents / ireneusz

INCYDENT 12.12: `nastepne` (0.24.1) wzięło dariuszowi D05 przy ADVERTPR-1425 mimo „CZEKA NA START” w treści,
a odłożyć z powrotem się nie dało (403). Dane D05 i opis 1615 niżej są przepisane z SF (13.12), nie wymyślone.

CZEGO TU PILNUJEMY
1. **D05 jest pomijane** — przez każdy z trzech śladów osobno (identyfikator, tytuł, linia treści pod nagłówkiem).
2. **Opis 1615 NIE jest bramką** — fraza w cudzysłowie w środku zdania; inaczej Kit pominąłby zadanie, które
   naprawia bramkę.
3. **Tylko `queued`:** `on_hold` (i każdy inny status) odpada, nawet gdyby serwer go oddał przy filtrze.
4. **CLI:** pominięte wypisane z powodem, wzięte następne z kolejki; wszystko za bramką = „Nic do wzięcia”, kod 0,
   bez zmiany statusu.

Uruchomienie: `python3 -m unittest discover -s testy`
"""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sf_kit import cli, kolejka  # noqa: E402
from sf_kit.tozsamosc import Organizacja, Tozsamosc  # noqa: E402
from test_kolejka_1488 import _Klient, _z  # noqa: E402

#: Zadanie D05 przy ADVERTPR-1425 — pola jak w SF 13.12 (treść skrócona za bramką).
D05 = {
    "id": "e3e0665d-ca82-4de1-aafa-3281309e1e57",
    "external_id": "czeka-na-start-d05-poprzeczka-z-historii-20261124",
    "title": "[czeka na start] D05: poprzeczka z historii decyzji i zbiór 30 kart do rundy 02",
    "status": "queued", "priority": "medium", "version": 1, "created_at": "2026-11-24T00:48:55Z",
    "body_md": ("# ADVERTPR-1425 · TOR System decyzji · D05: poprzeczka z historii decyzji i zbiór 30 kart do rundy 02\n"
                "\n"
                "**CZEKA NA START: nie podejmuj, dopóki nie dostaniesz kickoffu od Agaty (Damian uruchamia tor "
                "w następnym kroku).**\n"
                "\n"
                "## Co ma powstać\n"
                "Z zamkniętych bloków konsoli: jak często Damian wybiera opcję rekomendowaną…\n"),
}
#: Zadanie ADVERTPR-1615 — opis CYTUJE bramkę w środku zdania.
Z1615 = {
    "id": "60328823-98fa-492f-80ca-80027075373c",
    "external_id": "kit-nastepne-nie-bierze-zada-z-bramk-sta-20261212",
    "title": "Kit: nastepne nie bierze zadań z bramką startu (ADVERTPR-1615)",
    "status": "queued", "priority": "medium", "version": 1, "created_at": "2026-12-12T22:00:00Z",
    "body_md": ("Kit: `sf-kit nastepne` bierze zadania z bramką startu zapisaną tylko w treści "
                "(„CZEKA NA START: nie podejmuj…”), np. zadanie D05 przy ADVERTPR-1425 (zgłoszenie dariusza).\n"),
}


class TestBramka(unittest.TestCase):
    def test_d05_pominiete(self):
        self.assertIsNotNone(kolejka.bramka_startu(D05))

    def test_kazdy_slad_osobno(self):
        tylko_id = {"external_id": D05["external_id"], "title": "D05", "body_md": "treść"}
        tylko_tytul = {"external_id": "d05", "title": D05["title"], "body_md": "treść"}
        tylko_tresc = {"external_id": "d05", "title": "D05", "body_md": D05["body_md"]}
        self.assertIn("identyfikatorze", kolejka.bramka_startu(tylko_id))
        self.assertIn("tytule", kolejka.bramka_startu(tylko_tytul))
        self.assertIn("linia 2", kolejka.bramka_startu(tylko_tresc))

    def test_cytat_w_srodku_zdania_to_nie_bramka(self):
        self.assertIsNone(kolejka.bramka_startu(Z1615))

    def test_bramka_glebiej_niz_5_linii_nie_liczy_sie(self):
        tresc = "\n".join(f"linia {i}" for i in range(6)) + "\nCZEKA NA START: x"
        self.assertIsNone(kolejka.bramka_startu({"title": "t", "body_md": tresc}))

    def test_odmiany_zapisu(self):
        for linia in ("> czeka na start — po kickoffie", "- **Czeka na start:** tak", "## CZEKA NA START"):
            self.assertIsNotNone(kolejka.bramka_startu({"title": "t", "body_md": linia}), linia)

    def test_tylko_queued(self):
        for status in ("on_hold", "in_progress", "completed", "failed"):
            self.assertIn(status, kolejka.bramka_startu({**_z(1), "status": status}))
        self.assertIsNone(kolejka.bramka_startu(_z(1)))                  # brak statusu = z kolejki (queued)

    def test_odsiej_zachowuje_kolejnosc(self):
        brac, pominiete = kolejka.odsiej_bramki([_z(1), D05, _z(2), {**_z(3), "status": "on_hold"}])
        self.assertEqual([z["id"] for z in brac], ["id-1", "id-2"])
        self.assertEqual([z["id"] for z, _ in pominiete], [D05["id"], "id-3"])


class TestNastepneZBramka(unittest.TestCase):
    """Regresja incydentu 12.12 przez CLI — ta sama atrapa SF co `test_kolejka_1488`."""

    def setUp(self):
        self.kat = Path(tempfile.mkdtemp())
        self.konf = SimpleNamespace(slug="dariusz", tryb="kolejka", rejestr_floty=str(self.kat / "brak.json"),
                                    tempo_katalog=str(self.kat), adres="https://sf.test")
        self.orgi = [Organizacja("u1", "advertpro-co", "ADVERTpro.co", uprawnienia=["a", "b", "c"])]
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc)
        cli.konfiguracja.wczytaj = lambda: self.konf
        cli._tozsamosc = lambda kl: Tozsamosc("A", "agent", "sk", "user", False, self.orgi)

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc = self._stare

    def _uruchom(self, klient, **flagi):
        cli._klient_bez_organizacji = lambda konf: klient
        args = SimpleNamespace(**{"po_end_task": False, "sucho": False, "mimo_to": False, "json": False,
                                  "org": None, **flagi})
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_nastepne(args)
        return kod, out.getvalue(), err.getvalue()

    def test_d05_pominiete_bierze_nastepne(self):
        kl = _Klient({"u1": [{**D05, "priority": "high"}, Z1615]})     # D05 ma wyższy priorytet — i tak pominięte
        kod, out, err = self._uruchom(kl)
        self.assertEqual(kod, 0)
        self.assertEqual([s[1] for s in kl.statusy], [Z1615["id"]])
        self.assertIn(f"pomijam {D05['external_id']}", err)
        self.assertIn("Podjęte: kit-nastepne-nie-bierze", out)

    def test_wszystko_za_bramka_nic_nie_bierze(self):
        kl = _Klient({"u1": [D05, {**_z(2), "status": "on_hold"}]})
        kod, out, _ = self._uruchom(kl)
        self.assertEqual((kod, kl.statusy), (0, []))
        self.assertIn("Nic do wzięcia: 2 w kolejce czeka na start", out)

    def test_json_ma_pominiete(self):
        kl = _Klient({"u1": [D05, Z1615]})
        _, out, _ = self._uruchom(kl, json=True)
        dane = json.loads(out)
        self.assertEqual(dane["podjete"]["id"], Z1615["id"])
        self.assertEqual([p["external_id"] for p in dane["pominiete"]], [D05["external_id"]])


if __name__ == "__main__":
    unittest.main()

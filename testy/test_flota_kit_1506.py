"""Flota w Kicie (ADVERTPR-1506 E2 krok 3, kandydat 0.25): `nastepne` jako zgłoszenie, `zlec --tor/--po`, `tory`, `statek`.

v0.1.0 (02.12.2026) - APro Agents / borys-sf

CZEGO PILNUJĄ
· `nastepne`: najpierw zgłoszenie do floty; `przydzial` = podejmuje DOKŁADNIE przydzielone zadanie; `czekaj` = kod 3
  (przy `--po-end-task` 0 — hak się nie pętli); zapięty `na_pokladzie` = nic spoza toru; flota niedostępna (404/503)
  albo `brak_pracy` = kolejka jak w 0.23; `--json` bez śmieci na wyjściu;
· `zlec --tor` idzie do SF, ostrzeżenia bramki są wypisane, `--po` zakłada relację „blokuje” (bloker → nowe zadanie);
· `tory --czeka-na-zaloge` filtruje; `statek --fotel` wymaga jednego wyboru i powodu; 503 = zdanie o migracji.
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

from sf_kit import cli, statki_floty  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402
from sf_kit.tozsamosc import Organizacja, Tozsamosc  # noqa: E402
from test_kolejka_1488 import _Klient, _z  # noqa: E402


class _KlientFloty(_Klient):
    """`_Klient` 0.23 + trasy floty: odpowiedź zgłoszenia per Organizacja (wyjątek albo słownik)."""

    def __init__(self, kolejki, zgloszenia, konflikty=()):
        super().__init__(kolejki, konflikty)
        self.zgloszenia, self.wolania = zgloszenia, []

    def w_organizacji(self, uuid):
        klon = _KlientFloty(self.kolejki, self.zgloszenia, self.konflikty)
        klon.organizacja, klon.statusy, klon.komentarze, klon.wolania = uuid, self.statusy, self.komentarze, self.wolania
        return klon

    def flota_zglos(self):
        self.wolania.append(self.organizacja)
        odp = self.zgloszenia.get(self.organizacja, BladAPI("nie ma takiej funkcji", kod=404))
        if isinstance(odp, Exception):
            raise odp
        return odp


class TestNastepneFlota(unittest.TestCase):
    def setUp(self):
        self.kat = Path(tempfile.mkdtemp())
        self.konf = SimpleNamespace(slug="ag", tryb="kolejka", rejestr_floty=str(self.kat / "brak.json"),
                                    tempo_katalog=str(self.kat), adres="https://sf.test")
        self.orgi = [Organizacja("u1", "advertpro-co", "Flota", uprawnienia=["a"]),
                     Organizacja("u2", "klient", "Klient", uprawnienia=["a"])]
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc)
        cli.konfiguracja.wczytaj = lambda: self.konf
        cli._tozsamosc = lambda kl: Tozsamosc("A", "agent", "sk", "user", False, self.orgi)

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc = self._stare

    def _uruchom(self, klient, **flagi):
        cli._klient_bez_organizacji = lambda konf: klient
        args = SimpleNamespace(**{"po_end_task": False, "sucho": False, "mimo_to": False, "json": False, "org": None,
                                  **flagi})
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_nastepne(args)
        return kod, out.getvalue(), err.getvalue()

    def test_przydzial_bierze_dokladnie_przydzielone_zadanie(self):
        kl = _KlientFloty({"u2": [_z(1, "urgent", sprawa="t1"), _z(2, "low", sprawa="t2")]},
                          {"u1": {"stan": "przydzial", "statek": "ER-1", "zadanie_id": "id-2"}})
        kod, out, _ = self._uruchom(kl)
        self.assertEqual(kod, 0)
        self.assertEqual(kl.statusy, [("u2", "id-2", "in_progress", 1)], "pilniejsze id-1 NIE — statek wybrał id-2")
        self.assertIn("przydział na ER-1", out)

    def test_czekaj_kod_3_a_po_end_task_0(self):
        odp = {"stan": "czekaj", "statek": "SE-1", "decyzja_id": 7, "powod": "decyzja_u_damiana"}
        kl = _KlientFloty({"u1": [_z(1)]}, {"u1": odp})
        kod, out, _ = self._uruchom(kl)
        self.assertEqual((kod, kl.statusy), (3, []))
        self.assertIn("decyzja #7", out)
        self.assertIn("blok do Damiana", out)
        kod, _, _ = self._uruchom(_KlientFloty({"u1": [_z(1)]}, {"u1": odp}), po_end_task=True)
        self.assertEqual(kod, 0)

    def test_zapiety_na_pokladzie_nie_bierze_spoza_toru(self):
        kl = _KlientFloty({"u1": [_z(1, "urgent")]}, {"u1": {"stan": "na_pokladzie", "statek": "ER-1", "powod": "brak_zadan"}})
        kod, out, _ = self._uruchom(kl)
        self.assertEqual((kod, kl.statusy), (0, []))
        self.assertIn("czekasz na pokładzie", out)

    def test_brak_pracy_i_flota_niedostepna_to_kolejka_jak_w_023(self):
        for zgl in ({"u1": {"stan": "brak_pracy", "powod": "brak_kandydata"}},
                    {"u1": BladAPI("flota przed migracją", kod=503)}, {}):
            kl = _KlientFloty({"u2": [_z(1, "high", sprawa="t1")]}, zgl)
            kod, out, _ = self._uruchom(kl)
            self.assertEqual((kod, kl.statusy[0][1]), (0, "id-1"), zgl)

    def test_inny_blad_floty_nie_zatrzymuje_pracy(self):
        kl = _KlientFloty({"u2": [_z(1, sprawa="t1")]}, {"u1": BladAPI("wewnętrzny", kod=500)})
        kod, _, err = self._uruchom(kl)
        self.assertEqual((kod, kl.statusy[0][1]), (0, "id-1"))
        self.assertIn("zgłoszenie do floty nie przeszło", err)

    def test_json_czysty(self):
        kl = _KlientFloty({"u1": [_z(1)]}, {"u1": {"stan": "czekaj", "statek": "SE-1", "decyzja_id": 7}})
        kod, out, _ = self._uruchom(kl, json=True)
        self.assertEqual(json.loads(out)["powod"], "czekaj")

    def test_sucho_nie_zglasza(self):
        kl = _KlientFloty({"u1": [_z(1)]}, {"u1": {"stan": "przydzial", "zadanie_id": "id-1"}})
        self._uruchom(kl, sucho=True)
        self.assertEqual(kl.wolania, [])


class TestZlecTor(unittest.TestCase):
    def test_tor_ostrzezenia_i_blokery(self):
        zalozone, relacje = {}, []

        class Kl:
            def zaloz_zadanie(self, **kw):
                zalozone.update(kw)
                return {"id": "nowe", "external_id": "x-1", "status": "queued", "ostrzezenia": ["agent_poza_statkiem"]}

            def relacja(self, *, zrodlo, cel, rodzaj):
                relacje.append((zrodlo, cel, rodzaj))
                if zrodlo[1] == "zly":
                    raise BladAPI("nie ma takiego zadania", kod=404)

        stare = (cli.konfiguracja.wczytaj, cli._koordynator, cli.koordynator.flota, cli.koordynator.znajdz_agenta,
                 cli.asystent.znajdz_sprawe, cli.koordynator.sprawdz_sprawe_dla_wykonawcy)
        try:
            cli.konfiguracja.wczytaj = lambda: SimpleNamespace(adres="https://sf.test")
            cli._koordynator = lambda konf, args: (Kl(), SimpleNamespace(slug="advertpro-co"))
            cli.koordynator.flota = lambda kl: []
            cli.koordynator.znajdz_agenta = lambda agenci, slug: SimpleNamespace(user_id="u-ag", slug=slug)
            cli.asystent.znajdz_sprawe = lambda kl, s: {"id": "t-1", "ticket_prefix": "ADVERTPR", "ticket_number": 1506}
            cli.koordynator.sprawdz_sprawe_dla_wykonawcy = lambda *a, **k: None
            args = SimpleNamespace(tytul="T", agent_slug="ag", sprawa="ADVERTPR-1506", opis=None, tresc="x",
                                   priorytet="medium", termin=None, projekt=None, kategoria=None, rodzaj=None,
                                   dostarcz=False, json=True, tor="ER-1", po=["bloker-1", "zly"], org=None,
                                   szacunek_h="2", bez_szacunku=None)   # ADVERTPR-1436: zlec wymaga szacunku
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                kod = cli.polecenie_zlec(args)
        finally:
            (cli.konfiguracja.wczytaj, cli._koordynator, cli.koordynator.flota, cli.koordynator.znajdz_agenta,
             cli.asystent.znajdz_sprawe, cli.koordynator.sprawdz_sprawe_dla_wykonawcy) = stare
        wynik = json.loads(out.getvalue())
        self.assertEqual((kod, zalozone["tor"]), (0, "ER-1"))
        self.assertEqual(wynik["ostrzezenia"], ["agent_poza_statkiem"])
        self.assertEqual(relacje[0], (("task", "bloker-1"), ("task", "nowe"), "blokuje"))
        self.assertTrue(any("zly" in u for u in wynik["uwagi"]), "nieudany bloker = uwaga, zadanie zostaje")


class TestToryStatek(unittest.TestCase):
    def _z_klientem(self, klient, funkcja, **args):
        stare = (cli.konfiguracja.wczytaj, cli._klient)
        cli.konfiguracja.wczytaj = lambda: SimpleNamespace()
        cli._klient = lambda konf, a=None: klient
        out, err = io.StringIO(), io.StringIO()
        try:
            with redirect_stdout(out), redirect_stderr(err):
                kod = funkcja(SimpleNamespace(org=None, json=False, **args))
        finally:
            cli.konfiguracja.wczytaj, cli._klient = stare
        return kod, out.getvalue(), err.getvalue()

    def test_tory_filtr_czeka_na_zaloge(self):
        statki = [{"znak": "ER-1", "stan": "czynny", "zadanie_biezace": {"stan": "czeka_na_zaloge"},
                   "liczniki": {"workerzy_czekajacy": 0, "do_przyjecia": 0, "zakolejkowane": 3, "presja": 1}},
                  {"znak": "SE-1", "stan": "czynny", "zadanie_biezace": None, "liczniki": {}}]
        kod, out, _ = self._z_klientem(SimpleNamespace(flota_statki=lambda: statki), cli.polecenie_tory, czeka_na_zaloge=True)
        self.assertEqual(kod, 0)
        self.assertIn("ER-1", out)
        self.assertIn("CZEKA NA ZAŁOGĘ", out)
        self.assertNotIn("SE-1", out)

    def test_statek_przed_migracja_zdanie_o_migracji(self):
        def _503():
            raise BladAPI("x", kod=503)
        kod, out, err = self._z_klientem(SimpleNamespace(flota_statek=lambda znak: _503()), cli.polecenie_statek,
                                         znak="ER-1", fotel=None)
        self.assertEqual(kod, 2)
        self.assertIn("migrację", out + err)

    def test_zmiana_fotela_wymaga_jednego_wyboru_i_powodu(self):
        wolania = []
        kl = SimpleNamespace(flota_fotel=lambda *a, **k: wolania.append((a, k)) or {"znak": "ER-1", "fotele": []})
        kod, _, _ = self._z_klientem(kl, cli.polecenie_statek, znak="ER-1", fotel="wykonawca:1", zarezerwuj="a",
                                     zapnij="b", zwolnij=False, powod="x")
        self.assertEqual((kod, wolania), (2, []))
        kod, _, _ = self._z_klientem(kl, cli.polecenie_statek, znak="ER-1", fotel="wykonawca:1", zarezerwuj=None,
                                     zapnij="b", zwolnij=False, powod="na stałe do toru", uslugowy=False)
        self.assertEqual(kod, 0)
        self.assertEqual(wolania[0][1]["stan"], "zapiety")
        self.assertEqual(wolania[0][1]["agent"], "b")


if __name__ == "__main__":
    unittest.main()

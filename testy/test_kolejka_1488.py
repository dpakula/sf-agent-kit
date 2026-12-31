"""Tryb `kolejka` i `sf-kit nastepne` (ADVERTPR-1488, 0.23).

v0.1.0 (30.11.2026) - APro Agents / borys-sf

CZEGO PILNUJĄ
· kolejność: priorytet → termin (brak na końcu) → priorytet sprawy (tylko remis na czele) → data zlecenia;
· tryb: rejestr floty (`agents.json`, pole `tryb`) > ustawienia Kita > `zlecenia`; zła wartość = pominięta;
· tempo: brak pliku / zepsuty = wolno; `wolno: false` hamuje wszystko poza `urgent`;
· `nastepne`: zbiera ze WSZYSTKICH Organizacji z członkostwem (1779: także bez nadań), bierze pierwsze, przy 409 (OCC) bierze następne,
  zostawia ślad pod zadaniem, `--po-end-task` poza trybem `kolejka` nic nie robi, pusta kolejka = jedno zdanie.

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

from sf_kit import cli, kolejka  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402
from sf_kit.tozsamosc import Organizacja, Tozsamosc  # noqa: E402


def _z(i, prio="medium", termin=None, utw="2026-11-01T00:00:00Z", sprawa=None):
    return {"id": f"id-{i}", "external_id": f"z{i}", "title": f"Zadanie {i}", "priority": prio,
            "deadline": termin, "created_at": utw, "ticket_id": sprawa, "version": 1}


class TestKolejnosc(unittest.TestCase):
    def test_priorytet_termin_data(self):
        lista = [_z(1, "low"), _z(2, "high", "2026-12-05"), _z(3, "high", "2026-12-01"), _z(4, "urgent"),
                 _z(5, "high"), _z(6, "medium", utw="2026-10-01"), _z(7, "medium", utw="2026-09-01")]
        self.assertEqual([z["external_id"] for z in kolejka.uloz(lista)],
                         ["z4", "z3", "z2", "z5", "z7", "z6", "z1"])

    def test_nieznany_priorytet_na_koncu(self):
        self.assertEqual(kolejka.uloz([_z(1, "dziwny"), _z(2, "low")])[0]["external_id"], "z2")

    def test_remis_rozstrzyga_priorytet_sprawy_i_dociaga_tylko_czolo(self):
        lista = [_z(1, "high", sprawa="s-low", utw="2026-01-01"), _z(2, "high", sprawa="s-urgent", utw="2026-02-01"),
                 _z(3, "low", sprawa="s-x")]
        pytane = []

        def prio(z):
            pytane.append(z["ticket_id"])
            return {"s-low": "low", "s-urgent": "urgent"}.get(z["ticket_id"])
        self.assertEqual([z["external_id"] for z in kolejka.uloz(lista, prio)], ["z2", "z1", "z3"])
        self.assertNotIn("s-x", pytane)              # spoza remisu na czele — bez żądania

    def test_bez_remisu_nie_pyta_o_sprawy(self):
        kolejka.uloz([_z(1, "urgent", sprawa="a"), _z(2, "low", sprawa="b")],
                     lambda z: self.fail("nie powinno pytać"))


class TestTrybITempo(unittest.TestCase):
    def setUp(self):
        self.kat = Path(tempfile.mkdtemp())

    def _rejestr(self, wpisy):
        p = self.kat / "agents.json"
        p.write_text(json.dumps({"agents": wpisy}), encoding="utf-8")
        return str(p)

    def test_kolejnosc_zrodel(self):
        brak = str(self.kat / "nie-ma.json")
        self.assertEqual(kolejka.ustal_tryb("a", rejestr=brak).tryb, "zlecenia")
        self.assertEqual(kolejka.ustal_tryb("a", z_ustawien="kolejka", rejestr=brak).zrodlo, "ustawienia Kita")
        r = self._rejestr([{"id": "x", "sf_agent_slug": "a", "tryb": "stop"}, {"id": "b", "tryb": "kolejka"}])
        t = kolejka.ustal_tryb("a", z_ustawien="kolejka", rejestr=r)
        self.assertEqual((t.tryb, t.zrodlo), ("stop", "agents.json"))
        self.assertIn("wygrywa rejestr", t.uwaga)
        self.assertEqual(kolejka.ustal_tryb("b", rejestr=r).tryb, "kolejka")          # po `id`

    def test_zla_wartosc_pominieta(self):
        r = self._rejestr([{"sf_agent_slug": "a", "tryb": "turbo"}])
        self.assertEqual(kolejka.ustal_tryb("a", z_ustawien="xyz", rejestr=r).tryb, "zlecenia")

    def test_tempo(self):
        self.assertTrue(kolejka.tempo("a", str(self.kat)).wolno)                       # brak pliku
        (self.kat / "a.json").write_text("{zepsuty", encoding="utf-8")
        self.assertTrue(kolejka.tempo("a", str(self.kat)).wolno)
        (self.kat / "a.json").write_text(json.dumps({"wolno": False, "powod": "3 sprawy w toku"}), encoding="utf-8")
        t = kolejka.tempo("a", str(self.kat))
        self.assertEqual((t.wolno, t.powod), (False, "3 sprawy w toku"))
        self.assertTrue(kolejka.wolno_brac({"priority": "urgent"}, t))
        self.assertFalse(kolejka.wolno_brac({"priority": "high"}, t))


class _Klient:
    """Atrapa klienta SF: kolejki per Organizacja, zapis statusów i komentarzy."""

    def __init__(self, kolejki, konflikty=()):
        self.kolejki, self.konflikty = kolejki, set(konflikty)
        self.organizacja = ""
        self.statusy, self.komentarze = [], []

    def w_organizacji(self, uuid):
        klon = _Klient(self.kolejki, self.konflikty)
        klon.organizacja, klon.statusy, klon.komentarze = uuid, self.statusy, self.komentarze
        return klon

    def moje_zadania(self, *, slug, status="queued"):
        return list(self.kolejki.get(self.organizacja, []))

    def sprawa(self, tid):
        # 0.25.69 (SF-771): sprawa ŻYWA — świeży wpis; bez niego stare zadania (created_at 01.11) są martwe.
        from datetime import datetime, timezone
        return {"id": tid, "ticket_prefix": "SF", "ticket_number": 7, "priority": "medium", "status": "open",
                "entries": [{"created_at": datetime.now(timezone.utc).isoformat()}]}

    def ustaw_status(self, zid, status, wersja=None):
        if zid in self.konflikty:
            raise BladAPI("konflikt wersji", kod=409)
        if self.organizacja == "u3":                  # Organizacja bez nadań: odczyt tak, zmiana statusu = 403
            raise BladAPI("Missing permission: tasks:own", kod=403)
        self.statusy.append((self.organizacja, zid, status, wersja))

    def komentarz_zadania(self, zid, tresc):
        self.komentarze.append((zid, tresc))


class TestNastepne(unittest.TestCase):
    def setUp(self):
        self.kat = Path(tempfile.mkdtemp())
        self.konf = SimpleNamespace(slug="ag", tryb="kolejka", rejestr_floty=str(self.kat / "brak.json"),
                                    tempo_katalog=str(self.kat), adres="https://sf.test")
        self.orgi = [Organizacja("u1", "jedna", "Jedna", uprawnienia=["a", "b", "c"]),
                     Organizacja("u2", "druga", "Druga", uprawnienia=["a", "b", "c"]),
                     Organizacja("u3", "bez-nadan", "Bez", uprawnienia=[])]
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc)
        cli.konfiguracja.wczytaj = lambda: self.konf
        cli._tozsamosc = lambda kl: Tozsamosc("A", "agent", "sk", "user", False, self.orgi)

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc = self._stare

    def _uruchom(self, klient, **flagi):
        cli._klient_bez_organizacji = lambda konf: klient
        args = SimpleNamespace(po_end_task=False, sucho=False, mimo_to=False, json=False, org=None, **flagi)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_nastepne(args)
        return kod, out.getvalue(), err.getvalue()

    def test_bierze_najwazniejsze_ze_wszystkich_organizacji_i_zostawia_slad(self):
        kl = _Klient({"u1": [_z(1, "medium", sprawa="t1")], "u2": [_z(2, "high", sprawa="t2")],
                      "u3": [_z(3, "urgent", sprawa="t3")]})            # u3 bez nadań — widać, 403 przy podjęciu
        kod, out, err = self._uruchom(kl)
        self.assertEqual(kod, 0)
        self.assertIn("pomijam z3: w bez-nadan klucz nie może zmienić statusu", err)
        self.assertEqual(kl.statusy, [("u2", "id-2", "in_progress", 1)])
        self.assertIn("Podjęte: z2 [high] w druga", out)
        self.assertIn("Nowe zadanie z2", out)                           # treść jak przy doręczeniu
        self.assertIn("Podjęte przez `sf-kit nastepne`", kl.komentarze[0][1])

    def test_konflikt_occ_bierze_nastepne(self):
        kl = _Klient({"u1": [_z(1, "urgent", sprawa="t1"), _z(2, "high", sprawa="t2")]}, konflikty={"id-1"})
        kod, out, err = self._uruchom(kl)
        self.assertEqual((kod, kl.statusy[0][1]), (0, "id-2"))
        self.assertIn("zajęte w międzyczasie", err)

    def test_pusta_kolejka_jedno_zdanie(self):
        kod, out, _ = self._uruchom(_Klient({}))
        self.assertEqual(kod, 0)
        self.assertTrue(out.startswith("Kolejka pusta"))

    def test_po_end_task_poza_trybem_kolejka_nic(self):
        self.konf.tryb = "zlecenia"
        kl = _Klient({"u1": [_z(1)]})
        kod, out, _ = self._uruchom(kl, **{})
        self.assertEqual(kl.statusy[0][1], "id-1")                       # zwykłe `nastepne` bierze
        kl2 = _Klient({"u1": [_z(1)]})
        cli._klient_bez_organizacji = lambda konf: kl2
        args = SimpleNamespace(po_end_task=True, sucho=False, mimo_to=False, json=False, org=None)
        with redirect_stdout(io.StringIO()) as out2:
            self.assertEqual(cli.polecenie_nastepne(args), 0)
        self.assertEqual(kl2.statusy, [])
        self.assertIn("nie biorę", out2.getvalue())

    def test_tryb_stop_i_hamulec_tempa(self):
        self.konf.tryb = "stop"
        kl = _Klient({"u1": [_z(1, "high")]})
        self._uruchom(kl)
        self.assertEqual(kl.statusy, [])
        self.konf.tryb = "kolejka"
        (self.kat / "ag.json").write_text(json.dumps({"wolno": False, "powod": "przeciążenie"}), encoding="utf-8")
        kod, out, _ = self._uruchom(kl)
        self.assertEqual((kod, kl.statusy), (0, []))
        self.assertIn("Hamulec tempa: przeciążenie", out)
        kl = _Klient({"u1": [_z(1, "high"), _z(2, "urgent")]})
        self._uruchom(kl)
        self.assertEqual(kl.statusy[0][1], "id-2")                       # urgent przechodzi mimo hamulca

    def test_na_sucho_niczego_nie_zmienia(self):
        kl = _Klient({"u1": [_z(1, "high")]})
        kod, out, _ = self._uruchom(kl, **{})
        kl2 = _Klient({"u1": [_z(1, "high")]})
        cli._klient_bez_organizacji = lambda konf: kl2
        args = SimpleNamespace(po_end_task=False, sucho=True, mimo_to=False, json=False, org=None)
        with redirect_stdout(io.StringIO()) as o:
            cli.polecenie_nastepne(args)
        self.assertEqual(kl2.statusy, [])
        self.assertIn("Na sucho", o.getvalue())

    def test_json(self):
        kl = _Klient({"u1": [_z(1, "high", sprawa="t1")]})
        _, out, _ = self._uruchom(kl, **{})
        kl2 = _Klient({"u1": [_z(1, "high", sprawa="t1")]})
        cli._klient_bez_organizacji = lambda konf: kl2
        args = SimpleNamespace(po_end_task=False, sucho=False, mimo_to=False, json=True, org=None)
        with redirect_stdout(io.StringIO()) as o:
            cli.polecenie_nastepne(args)
        dane = json.loads(o.getvalue())
        self.assertEqual((dane["podjete"]["external_id"], dane["org"], dane["tryb"]), ("z1", "jedna", "kolejka"))


if __name__ == "__main__":
    unittest.main()

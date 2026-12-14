"""`sf-kit odbierz`: dowód na długiej sprawie (SF-654) i `--hurt --status cancelled` + krótkie id (SF-656), kandydat 0.24.2.

v1.0 (14.12.2026) - APro Agents / ireneusz

SF-654 (dariusz, 14.12): `odbierz` czytał JEDNĄ stronę dziennika (100 najstarszych wpisów). Na sprawach z > 100 wpisami
(ADVERTPR-1420 ma 3890) świeży wpis z wynikiem był zawsze poza zasięgiem — 11 z 23 zadań dariusza nie do odebrania.
SF-656 (Agata, 13.12): `odbierz --hurt --status cancelled` → 422 na KAŻDYM zadaniu (serwer: queued, in_progress, on_hold,
completed, failed); krótkie id (8 znaków z list) nie było przyjmowane.

CZEGO PILNUJEMY
1. Wpis z wynikiem na stronie 39 z 40 (wpisy 3800+) jest znaleziony.
2. Dowodem jest `external_id`, pełne id albo 8-znakowy skrót id jako osobne słowo — skrót wewnątrz innego hasha nie.
3. Bezpiecznik stron → „dziennik jest dłuższy”, nie „nie ma”.
4. `--hurt --status cancelled` wysyła `failed` z notką „ANULOWANE: …”; powtórka = „już failed — pomijam”.
5. Krótkie id (≥ 8) wskazuje zadanie; niejednoznaczny skrót = odmowa z listą, nic nie zmienione.

Uruchomienie: `python3 -m unittest discover -s testy`
"""
import contextlib
import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, koordynator  # noqa: E402

TID = "89ba7750-8566-45f1-a517-395b0460bb3e"
EXT = "kickoff:2026-11-05-rad-d2.md"



def _pasuje_q(z, q):
    """Atrapa filtra `q` z SF (`tasks/filtry.py`): podciąg bez wielkości liter w title, short_desc, external_id."""
    if not q:
        return True
    q = q.lower()
    return any(q in str(z.get(p) or "").lower() for p in ("title", "short_desc", "external_id"))

class DlugiDziennik:
    """Sprawa z `ile` wpisami; wynik (`tresc_wyniku`) w wpisie nr `gdzie` (od 0)."""

    def __init__(self, ile, gdzie, tresc_wyniku):
        self.ile, self.gdzie, self.tresc = ile, gdzie, tresc_wyniku
        self.offsety = []

    def wpisy_sprawy(self, ticket_id, *, limit=100, offset=0):
        self.offsety.append(offset)
        pozycje = [{"id": f"w{i}", "content": (self.tresc if i == self.gdzie else f"zwykły wpis {i} 0a1b2c3d4e5f")}
                   for i in range(offset, min(offset + limit, self.ile))]
        return {"pozycje": pozycje, "ukryte": 0}


class TestDowodNaDlugiejSprawie(unittest.TestCase):
    def test_wpis_na_dalekiej_stronie_znaleziony(self):
        kl = DlugiDziennik(3890, 3850, f"Wynik zadania {EXT}: gotowe.")
        jest, co = koordynator.wynik_jest_na_sprawie(kl, ticket_id="t", external_id=EXT, task_id=TID)
        self.assertTrue(jest, co)
        self.assertGreater(max(kl.offsety), 3000)

    def test_pelne_id_i_skrot_jako_slowo(self):
        for tresc in (f"zadanie {TID} zrobione", f"zadanie {TID[:8]} zrobione", f"(id {TID[:8].upper()})"):
            jest, _ = koordynator.wynik_jest_na_sprawie(DlugiDziennik(250, 240, tresc), ticket_id="t",
                                                         external_id="inny-ext", task_id=TID)
            self.assertTrue(jest, tresc)

    def test_skrot_wewnatrz_innego_hasha_to_nie_dowod(self):
        for tresc in (f"commit ff{TID[:8]}aa", f"sha {TID[:8]}0", f"x-{TID[:8]}"):
            jest, _ = koordynator.wynik_jest_na_sprawie(DlugiDziennik(50, 10, tresc), ticket_id="t",
                                                         external_id="inny-ext", task_id=TID)
            self.assertFalse(jest, tresc)

    def test_brak_wyniku_na_krotkiej_sprawie_to_nie_ma(self):
        jest, co = koordynator.wynik_jest_na_sprawie(DlugiDziennik(30, -1, ""), ticket_id="t", external_id=EXT,
                                                     task_id=TID)
        self.assertFalse(jest)
        self.assertIn("nie ma wpisu", co)

    def test_bezpiecznik_stron_mowi_dluzszy_nie_brak(self):
        stary = koordynator.WPISY_STRON_NAJWYZEJ
        koordynator.WPISY_STRON_NAJWYZEJ = 2
        try:
            jest, co = koordynator.wynik_jest_na_sprawie(DlugiDziennik(500, 450, EXT), ticket_id="t",
                                                         external_id=EXT, task_id=TID)
        finally:
            koordynator.WPISY_STRON_NAJWYZEJ = stary
        self.assertFalse(jest)
        self.assertIn("dziennik jest dłuższy", co)


class DziennikZRazem(DlugiDziennik):
    """Jak SF: odpowiedź niesie `razem` (liczbę wszystkich wpisów) — wtedy Kit czyta od końca."""

    def wpisy_sprawy(self, ticket_id, *, limit=100, offset=0):
        return {**super().wpisy_sprawy(ticket_id, limit=limit, offset=offset), "razem": self.ile}


class TestOdKonca(unittest.TestCase):
    """Rekomendacja z raportu dariusza (sf654-format-odbierz): dowód jest świeży, dziennik idzie od najstarszych."""

    def test_swiezy_wynik_w_dwoch_zapytaniach(self):
        kl = DziennikZRazem(3890, 3889, f"external_id `{EXT}` — wynik rundy 3")
        jest, _ = koordynator.wynik_jest_na_sprawie(kl, ticket_id="t", external_id=EXT, task_id=TID)
        self.assertTrue(jest)
        self.assertEqual(kl.offsety, [0, 3800])

    def test_wynik_w_srodku_nadal_znaleziony(self):
        kl = DziennikZRazem(1000, 450, EXT)
        jest, _ = koordynator.wynik_jest_na_sprawie(kl, ticket_id="t", external_id=EXT, task_id=TID)
        self.assertTrue(jest)
        self.assertEqual(kl.offsety[:3], [0, 900, 800])

    def test_brak_po_przejrzeniu_calosci_to_nie_ma(self):
        kl = DziennikZRazem(350, -1, "")
        jest, co = koordynator.wynik_jest_na_sprawie(kl, ticket_id="t", external_id=EXT, task_id=TID)
        self.assertFalse(jest)
        self.assertIn("nie ma wpisu", co)
        self.assertEqual(sorted(kl.offsety), [0, 100, 200, 300])

    def test_bezpiecznik_przy_razem(self):
        stary = koordynator.WPISY_STRON_NAJWYZEJ
        koordynator.WPISY_STRON_NAJWYZEJ = 3
        try:
            jest, co = koordynator.wynik_jest_na_sprawie(DziennikZRazem(1000, 150, EXT), ticket_id="t",
                                                         external_id=EXT, task_id=TID)
        finally:
            koordynator.WPISY_STRON_NAJWYZEJ = stary
        self.assertFalse(jest)
        self.assertIn("dziennik jest dłuższy", co)


class Kolejka:
    """Atrapa SF do `--hurt`: zadania po statusach, zapis komentarzy i statusów; 422 na statusie spoza listy SF."""

    STATUSY_SF = ("queued", "in_progress", "on_hold", "completed", "failed")

    def __init__(self, zadania):
        self.z = {x["id"]: x for x in zadania}
        self.komentarze, self.statusy = [], []

    def zadania(self, *, status, limit, offset):
        pozycje = [x for x in self.z.values() if x["status"] == status][offset:offset + limit]
        return {"items": pozycje, "total": len([x for x in self.z.values() if x["status"] == status])}

    def szukaj_zadan(self, *, statusy, agent_slug=None, limit, offset, q=None):
        pozycje = [x for x in self.z.values() if x["status"] in statusy and _pasuje_q(x, q)
                   and (not agent_slug or x.get("assigned_agent_slug") == agent_slug)]
        return {"items": pozycje[offset:offset + limit], "total": len(pozycje)}

    def komentarz_zadania(self, zid, tresc):
        self.komentarze.append((zid, tresc))

    def ustaw_status(self, zid, status, wersja=None):
        from sf_kit.api import BladAPI
        if status not in self.STATUSY_SF:
            raise BladAPI("422 status must be one of …", kod=422)
        self.statusy.append((zid, status))
        self.z[zid]["status"] = status


def _hurt(kl, *wsk, status="cancelled", notka="Martwe po przeglądzie radosława."):
    args = SimpleNamespace(zadanie=list(wsk), status=status, notka=notka)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        kod = cli._odbierz_hurt(kl, args)
    return kod, out.getvalue(), err.getvalue()


class TestHurtCancelled(unittest.TestCase):
    def setUp(self):
        self.kl = Kolejka([{"id": TID, "external_id": EXT, "status": "queued"},
                           {"id": "07754965-92d9-45bd-8586-7bafd47fdbde", "external_id": "kickoff:b.md",
                            "status": "in_progress"}])

    def test_cancelled_idzie_jako_failed_z_notka(self):
        kod, out, err = _hurt(self.kl, EXT, "kickoff:b.md")
        self.assertEqual(kod, 0, err)
        self.assertEqual({s for _, s in self.kl.statusy}, {"failed"})
        self.assertTrue(all(t.startswith("ANULOWANE: ") for _, t in self.kl.komentarze))
        self.assertIn("failed (anulowane)", out)

    def test_powtorka_pomija(self):
        _hurt(self.kl, EXT)
        kod, out, _ = _hurt(self.kl, EXT)
        self.assertEqual(kod, 0)
        self.assertIn("już failed — pomijam", out)
        self.assertEqual(len(self.kl.statusy), 1)

    def test_on_hold_bez_zmian(self):
        _hurt(self.kl, EXT, status="on_hold")
        self.assertEqual(self.kl.statusy, [(TID, "on_hold")])
        self.assertFalse(self.kl.komentarze[0][1].startswith("ANULOWANE"))

    def test_krotkie_id(self):
        kod, _, err = _hurt(self.kl, TID[:8])
        self.assertEqual(kod, 0, err)
        self.assertEqual(self.kl.statusy, [(TID, "failed")])

    def test_niejednoznaczny_skrot_odmowa_nic_nie_zmienia(self):
        kl = Kolejka([{"id": "abcdef12-0000-4000-8000-000000000001", "external_id": "a", "status": "queued"},
                      {"id": "abcdef12-0000-4000-8000-000000000002", "external_id": "b", "status": "queued"}])
        kod, _, err = _hurt(kl, "abcdef12")
        self.assertEqual(kod, 1)
        self.assertIn("pasuje do 2 zadań", err)
        self.assertEqual(kl.statusy, [])

    def test_za_krotki_skrot_nie_dopasowuje(self):
        kod, _, err = _hurt(self.kl, TID[:6])
        self.assertEqual(kod, 1)
        self.assertEqual(self.kl.statusy, [])


if __name__ == "__main__":
    unittest.main()

"""Demon `sf-kit worker` sprawdza bramkę startu i zależności jak `nastepne` (uwaga watchera, bramka 99baeb5, 14.12).

v1.0 (14.12.2026) - APro Agents / ireneusz · ADVERTPR-1602 / SF-637

Watcher 14.12 05:26: `worker.przebieg` brał pierwsze gotowe zadanie z `moje_zadania` i nie wołał ani bramki startu
(ADVERTPR-1615), ani filtra zależności (SF-637) — agent na demonie wziąłby O6 mimo W4 = queued i D05 mimo
„CZEKA NA START”.

CZEGO PILNUJEMY
1. Demon pomija zadanie z bramką startu i z niespełnionymi zależnościami, bierze następne gotowe.
2. Wszystko czeka = nic nie bierze, puls „bezczynny” z liczbą czekających, kod 0.
3. Leniwie: lista sprawy czytana tylko do pierwszego zadania do wzięcia; zadanie bez zależności = zero odczytów.
4. Nieczytelna lista sprawy = nie bierze (jak `nastepne`).
5. Log pominięcia raz na powód: drugi takt z tym samym powodem nie loguje, zmiana powodu loguje.
6. Odłożone backoffem (`StanProb`) nadal odpadają przed bramkami.
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import kolejka, worker  # noqa: E402
from sf_kit.api import BladAPI, WynikSzukania  # noqa: E402
from testy.test_worker import konfiguracja  # noqa: E402

SPRAWA = "t-1420"
O6 = {"id": "o6", "external_id": "cukiernia-o6", "title": "O6 · Odbiór powłoki B", "status": "queued",
      "ticket_id": SPRAWA, "body_md": "**Zależy od:** Z6, Z7, W4 · **Bramka:** brak"}
D05 = {"id": "d05", "external_id": "czeka-na-start-d05", "title": "[czeka na start] D05: x", "status": "queued",
       "ticket_id": "t-1425", "body_md": ""}
WOLNE = {"id": "wolne", "external_id": "wolne", "title": "Zwykłe zadanie", "status": "queued", "ticket_id": SPRAWA,
         "body_md": "Bez zależności."}


def _r(kod, status):
    return {"id": f"r-{kod}", "title": f"{kod} · x", "status": status, "ticket_id": SPRAWA}


class Klient:
    def __init__(self, zadania, rodzenstwo=None, blad_listy=None, kompletne=True):
        self.zadania, self.rodzenstwo, self.blad_listy = zadania, rodzenstwo or [], blad_listy
        self.kompletne = kompletne
        self.odczyty_spraw: list[str] = []
        self.organizacja = "org"

    def moje_zadania(self, *, slug, status="queued", ile_najwyzej=None):
        return WynikSzukania(zadania=list(self.zadania), przejrzano=len(self.zadania), wszystkich=len(self.zadania))

    def zadania_sprawy_stronami(self, tid):
        self.odczyty_spraw.append(tid)
        if self.blad_listy:
            raise BladAPI(self.blad_listy, kod=403)
        return {"zadania": list(self.rodzenstwo), "razem": len(self.rodzenstwo) + (0 if self.kompletne else 7),
                "kompletne": self.kompletne}


class TestPrzebieg(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.stan = Path(self._tmp.name) / "state.json"
        self.wziete, self.log, self.puls = [], [], mock.Mock()
        worker._ZALOGOWANE_POMINIECIA.clear()
        self.p = [mock.patch.object(worker, "obsluz_zadanie",
                                    side_effect=lambda k, konf, z, **kw: self.wziete.append(z["id"]) or "ok"),
                  mock.patch.object(worker, "_log", side_effect=self.log.append),
                  mock.patch.object(worker, "_przyjmij_skrzynke"),
                  mock.patch.object(worker, "_puls_dla", return_value=self.puls)]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()
        worker._ZALOGOWANE_POMINIECIA.clear()
        self._tmp.cleanup()

    def _takt(self, k):
        return worker.przebieg(k, konfiguracja(), plik_stanu=self.stan)

    def test_pomija_bramke_i_zaleznosci_bierze_nastepne(self):
        k = Klient([D05, O6, WOLNE], [_r("Z6", "completed"), _r("Z7", "completed"), _r("W4", "queued")])
        self.assertEqual(self._takt(k), 1)
        self.assertEqual(self.wziete, ["wolne"])
        tekst = "\n".join(self.log)
        self.assertIn("pomijam czeka-na-start-d05: bramka startu", tekst)
        self.assertIn("pomijam cukiernia-o6: czeka na W4 (queued)", tekst)

    def test_o2_przypadek_14_12_demon_nie_bierze(self):
        from testy.test_zaleznosci_637 import B3_14_12, O2 as O2_SF
        k = Klient([O2_SF, WOLNE], B3_14_12)
        self._takt(k)
        self.assertEqual(self.wziete, ["wolne"])
        self.assertIn("pomijam cukiernia-o2-odbi-r-b2-b3: czeka na B3 (completed/queued)", "\n".join(self.log))

    def test_spelnione_bierze_o6(self):
        k = Klient([O6, WOLNE], [_r("Z6", "completed"), _r("Z7", "completed"), _r("W4", "completed")])
        self._takt(k)
        self.assertEqual(self.wziete, ["o6"])

    def test_wszystko_czeka_nic_nie_bierze(self):
        k = Klient([D05, O6], [_r("W4", "queued")])
        self.assertEqual(self._takt(k), 0)
        self.assertEqual(self.wziete, [])
        stan, kw = self.puls.melduj.call_args.args[0], self.puls.melduj.call_args.kwargs
        self.assertEqual(stan, "bezczynny")
        self.assertIn("2 w kolejce czeka", kw["przyczyna"])

    def test_leniwie_bez_odczytu_sprawy_gdy_pierwsze_wolne(self):
        k = Klient([WOLNE, O6], [_r("W4", "queued")])
        self._takt(k)
        self.assertEqual((self.wziete, k.odczyty_spraw), (["wolne"], []))

    def test_lista_raz_na_sprawe_w_takcie(self):
        o7 = {**O6, "id": "o7", "external_id": "o7", "body_md": "**Zależy od:** W4"}
        o8 = {**o7, "id": "o8", "external_id": "o8"}                     # te same kody co o7 → bez drugiego odczytu
        k = Klient([O6, o7, o8, WOLNE], [_r("Z6", "completed"), _r("Z7", "completed"), _r("W4", "queued")])
        self._takt(k)
        # 0.25.33: raz na sprawę I ZESTAW KODÓW (od 0.25.31 odczyt jest po kodach zależności, SF-755).
        self.assertEqual(k.odczyty_spraw, [SPRAWA, SPRAWA])

    def test_nieczytelna_lista_nie_bierze(self):
        k = Klient([O6], blad_listy="brak tickets:read")
        self.assertEqual(self._takt(k), 0)
        self.assertIn("zadań sprawy nie odczytałem", "\n".join(self.log))

    def test_niekompletna_lista_nie_bierze(self):
        # mutant watchera (bramka 99baeb5): `kompletne: False` przyjęte jak pełne — kierunek niebezpieczny
        k = Klient([O6], [_r("Z6", "completed"), _r("Z7", "completed"), _r("W4", "completed")], kompletne=False)
        self.assertEqual(self._takt(k), 0)
        self.assertIn("lista zadań sprawy niekompletna", "\n".join(self.log))

    def test_log_raz_na_powod(self):
        rodz = [_r("Z6", "completed"), _r("Z7", "completed"), _r("W4", "queued")]
        self._takt(Klient([O6], rodz))
        self._takt(Klient([O6], rodz))
        self.assertEqual(sum("pomijam cukiernia-o6" in l for l in self.log), 1)
        rodz[2] = _r("W4", "in_progress")
        self._takt(Klient([O6], rodz))
        self.assertEqual(sum("pomijam cukiernia-o6" in l for l in self.log), 2)

    def test_odlozone_backoffem_odpadaja_przed_bramkami(self):
        k = Klient([WOLNE, O6], [_r("W4", "queued")])
        with mock.patch.object(worker.StanProb, "gotowe", side_effect=lambda z, teraz=None: z["id"] != "wolne"):
            self.assertEqual(self._takt(k), 0)
        self.assertEqual(self.wziete, [])


class TestPierwszeDoWziecia(unittest.TestCase):
    def test_pominiete_tylko_przed_wzietym(self):
        z, pom = kolejka.pierwsze_do_wziecia([D05, WOLNE, O6], lambda z: ([], None))
        self.assertEqual(z["id"], "wolne")
        self.assertEqual([p["id"] for p, _ in pom], ["d05"])


if __name__ == "__main__":
    unittest.main()

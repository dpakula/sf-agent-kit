"""SF-771: `nastepne`, worker i czujka szarży pomijają MARTWE zadania — reguła 1:1 z dyspozytorem floty
(`wez_nastepne` 1.2.0, ADVERTPR-1488).

v1.0.0 (29.12.2026) - APro Agents / ireneusz-localhost · Kit 0.25.69

CZEGO PILNUJĘ
1. Sprawa `resolved` / `closed` → powód „sprawa ABC-1 resolved” (bez względu na wiek zadania).
2. Zadanie > 30 dni (data z końcówki external_id, inaczej created_at) i brak wpisu na sprawie od 14 dni (albo
   żadnego) → powód „zadanie > 30 dni, sprawa X bez wpisu od DD.MM”; świeży wpis albo młode zadanie → żywe.
3. Fail-open: karta nieczytelna, ostatni wpis nieznany (ogon dziennika nie wyszedł) → bierzemy jak dotąd.
4. Ostatni wpis na sprawie > 200 wpisów czytany z ogona dziennika, nie z okna karty (okno = najstarsze wpisy).
5. Progi z konfiguracji (`martwe_wiek_dni`, `martwe_cisza_dni`); zła wartość → domyślne; `sf-kit ustawienia`.
6. `nastepne`: pomija martwe i bierze następne, wypis z powodem + zdanie „Pominąłem martwych zadań: N”; same martwe
   → komunikat „kolejka NIE jest pusta”; karta przeczytana raz (priorytet z tej samej karty).
7. Worker (`pierwsze_do_wziecia`) i czujka (`czy_biore_klientem`) dostają tę samą kontrolę.
"""
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sf_kit import cli, kolejka, ustawienia, worker  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402
from sf_kit.tozsamosc import Organizacja, Tozsamosc  # noqa: E402

#: Od zegara: `nastepne`, `--sucho` i worker liczą wiek zadania od zegara (stała 29.12 wybuchała pod koniec stycznia).
TERAZ = datetime.now(timezone.utc).replace(microsecond=0)


def iso(dni_temu: float) -> str:
    return (TERAZ - timedelta(days=dni_temu)).isoformat()


def ext_z(dni_temu: int, nazwa="zadanie") -> str:
    return f"{nazwa}-{(TERAZ - timedelta(days=dni_temu)).astimezone():%Y%m%d}"   # data lokalna, jak czyta ją kolejka


def karta(status="open", wpisy=(), numer=1, prefiks="ABC", razem=None, kursor=None):
    k = {"id": "s-1", "ticket_prefix": prefiks, "ticket_number": numer, "status": status, "priority": "medium",
         "entries": [{"created_at": w} for w in wpisy]}
    if razem is not None:
        k["wpisy_strona"] = {"razem": razem, "kursor_wczesniej": kursor}
    return k


def ost(znane=True, kiedy=None):
    return lambda: (znane, kiedy)


class TestRegula(unittest.TestCase):
    def test_sprawa_zamknieta_martwa_niezaleznie_od_wieku(self):
        for st in ("resolved", "closed", "Resolved"):
            z = {"external_id": ext_z(1), "ticket_id": "s-1"}
            self.assertEqual(kolejka.powod_martwego(z, karta(st), ost(), TERAZ), f"sprawa ABC-1 {st.lower()}")

    def test_otwarta_mloda_zywa_bez_czytania_wpisow(self):
        z = {"external_id": ext_z(5), "ticket_id": "s-1"}
        nie_wolno = lambda: (_ for _ in ()).throw(AssertionError("wpisów nie czytamy dla młodego zadania"))
        self.assertIsNone(kolejka.powod_martwego(z, karta("open"), nie_wolno, TERAZ))

    def test_stare_i_cisza_martwe(self):
        z = {"external_id": ext_z(40), "ticket_id": "s-1"}
        stary = TERAZ - timedelta(days=20)
        powod = kolejka.powod_martwego(z, karta("in_progress"), ost(True, stary), TERAZ)
        self.assertEqual(powod, f"zadanie > 30 dni, sprawa ABC-1 bez wpisu od {stary.astimezone():%d.%m}")
        self.assertTrue(kolejka.czy_martwy_powod(powod))

    def test_stare_bez_zadnego_wpisu_martwe(self):
        z = {"external_id": ext_z(40), "ticket_id": "s-1"}
        self.assertEqual(kolejka.powod_martwego(z, karta(), ost(True, None), TERAZ),
                         "zadanie > 30 dni, sprawa ABC-1 bez wpisu od brak")

    def test_stare_ze_swiezym_wpisem_zywe(self):
        z = {"external_id": ext_z(40), "ticket_id": "s-1"}
        self.assertIsNone(kolejka.powod_martwego(z, karta(), ost(True, TERAZ - timedelta(days=3)), TERAZ))

    def test_granice_progow(self):
        z29 = {"external_id": ext_z(29), "ticket_id": "s-1"}
        self.assertIsNone(kolejka.powod_martwego(z29, karta(), ost(True, None), TERAZ), "29 dni = jeszcze żywe")
        z31 = {"external_id": ext_z(31), "ticket_id": "s-1"}
        self.assertIsNone(kolejka.powod_martwego(z31, karta(), ost(True, TERAZ - timedelta(days=13)), TERAZ),
                          "wpis 13 dni temu = sprawa żyje")
        self.assertIsNotNone(kolejka.powod_martwego(z31, karta(), ost(True, TERAZ - timedelta(days=15)), TERAZ))

    def test_data_z_created_at_gdy_brak_daty_w_external_id(self):
        z = {"external_id": "bez-daty", "created_at": iso(45), "ticket_id": "s-1"}
        self.assertIsNotNone(kolejka.powod_martwego(z, karta(), ost(True, None), TERAZ))
        z_mlode = {"external_id": "bez-daty", "created_at": iso(2), "ticket_id": "s-1"}
        self.assertIsNone(kolejka.powod_martwego(z_mlode, karta(), ost(True, None), TERAZ))

    def test_data_ext_wygrywa_z_created_at(self):
        z = {"external_id": ext_z(2), "created_at": iso(90), "ticket_id": "s-1"}
        self.assertIsNone(kolejka.powod_martwego(z, karta(), ost(True, None), TERAZ))

    def test_bez_daty_wcale_zywe(self):
        self.assertIsNone(kolejka.powod_martwego({"external_id": "x", "ticket_id": "s"}, karta(), ost(True, None), TERAZ))

    def test_fail_open(self):
        z = {"external_id": ext_z(40), "ticket_id": "s-1"}
        self.assertIsNone(kolejka.powod_martwego(z, None, ost(True, None), TERAZ), "karta nieczytelna")
        self.assertIsNone(kolejka.powod_martwego(z, karta(), ost(False, None), TERAZ), "wpis nieznany")

    def test_wlasne_progi(self):
        z = {"external_id": ext_z(10), "ticket_id": "s-1"}
        powod = kolejka.powod_martwego(z, karta(), ost(True, TERAZ - timedelta(days=4)), TERAZ, wiek_dni=7, cisza_dni=3)
        self.assertEqual(powod.split(",")[0], "zadanie > 7 dni")

    def test_czy_martwy_powod_nie_myli_innych(self):
        for p in ("notka: „czeka na”", "sprawa niekompletna (3 z 9)", "czeka na zadanie (relacja „blokuje” w SF): x",
                  None, ""):
            self.assertFalse(kolejka.czy_martwy_powod(p), p)


class _KlientKart:
    def __init__(self, karty, blad=None, dziennik=None):
        self.karty, self.blad, self.dziennik, self.czytane = karty, blad, dziennik, []

    def sprawa(self, tid, ostatnie=None):
        self.czytane.append((tid, ostatnie))
        if self.blad:
            raise self.blad
        return self.karty[tid]

    def wpisy_sprawy(self, tid, *, limit=100, offset=0):
        if self.dziennik is None:
            raise BladAPI("500", kod=500)
        if limit == 1:
            return {"razem": len(self.dziennik)}
        return {"pozycje": self.dziennik[offset:offset + limit]}


class TestKlientem(unittest.TestCase):
    def test_zamknieta_przez_klienta_i_pamiec_kart(self):
        kl = _KlientKart({"s-1": karta("resolved")})
        pamiec: dict = {}
        f = kolejka.martwe_klientem(kl, karty=pamiec, teraz=TERAZ)
        z = {"external_id": ext_z(1), "ticket_id": "s-1"}
        self.assertEqual(f(z), "sprawa ABC-1 resolved")
        f(dict(z, external_id="inne"))
        self.assertEqual(kl.czytane, [("s-1", 1)], "jedna karta na sprawę, okno jednego wpisu")
        self.assertIn("s-1", pamiec)

    def test_blad_odczytu_fail_open(self):
        f = kolejka.martwe_klientem(_KlientKart({}, blad=BladAPI("503", kod=503)), teraz=TERAZ)
        self.assertIsNone(f({"external_id": ext_z(90), "ticket_id": "s-1"}))

    def test_bez_sprawy_zywe(self):
        self.assertIsNone(kolejka.martwe_klientem(_KlientKart({}), teraz=TERAZ)({"external_id": ext_z(90)}))

    def test_stara_z_wpisem_z_karty(self):
        z = {"external_id": ext_z(40), "ticket_id": "s-1"}
        f = kolejka.martwe_klientem(_KlientKart({"s-1": karta(wpisy=[iso(2)])}), teraz=TERAZ)
        self.assertIsNone(f(z))
        f = kolejka.martwe_klientem(_KlientKart({"s-1": karta(wpisy=[iso(20)])}), teraz=TERAZ)
        self.assertIn("bez wpisu od", f(z))

    def test_dluga_sprawa_ogon_dziennika_nie_okno_karty(self):
        z = {"external_id": ext_z(40), "ticket_id": "s-1"}
        # okno karty = NAJSTARSZY wpis (sprzed 100 dni); prawdziwy ostatni wpis w dzienniku sprzed 2 dni → żywe
        dziennik = [{"created_at": iso(100 - i * 0.3)} for i in range(300)]
        kl = _KlientKart({"s-1": karta(wpisy=[iso(100)], razem=300, kursor="k")}, dziennik=dziennik)
        self.assertIsNone(kolejka.martwe_klientem(kl, teraz=TERAZ)(z))

    def test_dluga_sprawa_ogon_nieczytelny_fail_open(self):
        z = {"external_id": ext_z(40), "ticket_id": "s-1"}
        kl = _KlientKart({"s-1": karta(wpisy=[iso(100)], razem=300, kursor="k")}, dziennik=None)
        self.assertIsNone(kolejka.martwe_klientem(kl, teraz=TERAZ)(z))


class TestProgi(unittest.TestCase):
    def test_progi_z_konfiguracji(self):
        self.assertEqual(kolejka.progi_martwych(SimpleNamespace()), {"wiek_dni": 30, "cisza_dni": 14})
        self.assertEqual(kolejka.progi_martwych(SimpleNamespace(martwe_wiek_dni="45", martwe_cisza_dni=7)),
                         {"wiek_dni": 45, "cisza_dni": 7})
        self.assertEqual(kolejka.progi_martwych(SimpleNamespace(martwe_wiek_dni="x", martwe_cisza_dni=-3)),
                         {"wiek_dni": 30, "cisza_dni": 14})
        self.assertEqual(kolejka.progi_martwych(None), {"wiek_dni": 30, "cisza_dni": 14})

    def test_ustawienia(self):
        konf = SimpleNamespace(martwe_wiek_dni=30, martwe_cisza_dni=14)
        self.assertIn("30 → 45", ustawienia.zmien_lokalne(konf, "martwe_wiek_dni", "45"))
        self.assertEqual(konf.martwe_wiek_dni, 45)
        with self.assertRaises(ValueError):
            ustawienia.zmien_lokalne(konf, "martwe_cisza_dni", "0")
        ustawienia.zmien_lokalne(konf, "martwe_wiek_dni", "")
        self.assertEqual(konf.martwe_wiek_dni, 30)

    def test_konfiguracja_ma_pola(self):
        from sf_kit.config import Konfiguracja
        k = Konfiguracja()
        self.assertEqual((k.martwe_wiek_dni, k.martwe_cisza_dni), (30, 14))


class _KlientNastepne:
    """Atrapa dla `nastepne`: kolejka, karty spraw, zapis statusu."""

    def __init__(self, kolejka_, karty):
        self.kolejka_, self.karty, self.statusy, self.czytane, self.organizacja = kolejka_, karty, [], [], ""
        self.czytane_okno1: list = []

    def w_organizacji(self, uuid):
        return self

    def moje_zadania(self, *, slug, status="queued"):
        return list(self.kolejka_)

    def sprawa(self, tid, ostatnie=None):
        self.czytane.append(tid)
        if ostatnie == 1:
            self.czytane_okno1.append(tid)
        if tid not in self.karty:
            raise BladAPI("503", kod=503)
        return self.karty[tid]

    def zadanie(self, tid):
        return {"id": tid, "comments": []}

    def relacje_bytu(self, typ, ident):
        return []

    def ustaw_status(self, zid, status, wersja=None):
        self.statusy.append(zid)

    def komentarz_zadania(self, zid, tresc):
        pass


ABC = {"id": "t-abc", "external_id": "deploy-na-prod-20261005", "title": "Deploy na PROD", "status": "queued",
         "priority": "urgent", "ticket_id": "s-abc", "version": 1, "created_at": "2026-10-05T08:00:00Z"}
ZYWE = {"id": "t-zywe", "external_id": ext_z(1, "zwykle"), "title": "Zwykłe", "status": "queued", "priority": "low",
        "ticket_id": "s-zywa", "version": 1, "created_at": iso(1)}


class TestNastepne(unittest.TestCase):
    def setUp(self):
        self.kat = Path(tempfile.mkdtemp())
        self.konf = SimpleNamespace(slug="ag", tryb="kolejka", rejestr_floty=str(self.kat / "brak.json"),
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

    def _karty(self):
        return {"s-abc": karta("resolved", numer=1), "s-zywa": karta("open", wpisy=[iso(1)], prefiks="ADVERTPR",
                                                                        numer=9)}

    def test_pomija_urgent_na_rozwiazanej_bierze_nastepne(self):
        kl = _KlientNastepne([ABC, ZYWE], self._karty())
        kod, _, err = self._uruchom(kl)
        self.assertEqual(kod, 0, err)
        self.assertEqual(kl.statusy, ["t-zywe"])
        self.assertIn("pomijam deploy-na-prod-20261005: sprawa ABC-1 resolved — martwe, nie biorę", err)
        self.assertIn("Pominąłem martwych zadań: 1", err)
        self.assertEqual(sorted(set(kl.czytane)), ["s-abc", "s-zywa"])
        self.assertEqual(kl.czytane_okno1.count("s-zywa"), 1, "karta (okno 1) raz: kontrola, priorytet i treść podjęcia")

    def test_same_martwe_komunikat_nie_pusta(self):
        kl = _KlientNastepne([ABC], self._karty())
        kod, out, err = self._uruchom(kl)
        self.assertEqual(kod, 0)
        self.assertEqual(kl.statusy, [])
        self.assertIn("kolejka NIE jest pusta", out)
        self.assertIn("martwych: 1", out)
        self.assertNotIn("Kolejka pusta", out)

    def test_same_martwe_json(self):
        import json
        kl = _KlientNastepne([ABC], self._karty())
        _, out, _ = self._uruchom(kl, json=True)
        d = json.loads(out)
        self.assertEqual((d["podjete"], d["powod"]), (None, "martwe"))
        self.assertEqual(d["pominiete"], [{"external_id": "deploy-na-prod-20261005", "powod": "sprawa ABC-1 resolved"}])

    def test_sucho_pomija_martwe(self):
        kl = _KlientNastepne([ABC, ZYWE], self._karty())
        kod, out, _ = self._uruchom(kl, sucho=True)
        self.assertEqual(kod, 0)
        self.assertNotIn("deploy-na-prod", out)
        self.assertIn("zwykle-", out)
        self.assertEqual(kl.statusy, [])

    def test_blad_karty_fail_open_bierze(self):
        kl = _KlientNastepne([ABC], {})          # KeyError przy odczycie karty = nieudany odczyt
        kod, _, err = self._uruchom(kl)
        self.assertEqual(kod, 0, err)
        self.assertEqual(kl.statusy, ["t-abc"])


class TestWorkerICzujka(unittest.TestCase):
    def test_pierwsze_do_wziecia_z_martwe(self):
        martwe = lambda z: "sprawa ABC-1 resolved" if z["id"] == "t-abc" else None
        wziete, pominiete = kolejka.pierwsze_do_wziecia([ABC, ZYWE], lambda z: ([], None), None, martwe=martwe)
        self.assertEqual((wziete["id"], [p[1] for p in pominiete]), ("t-zywe", ["sprawa ABC-1 resolved"]))

    def test_martwe_przed_blokerami(self):
        blokery = lambda z: (_ for _ in ()).throw(AssertionError("relacji nie czytamy dla martwego"))
        self.assertEqual(kolejka.powod_niebrania(ABC, lambda z: ([], None), {}, None, blokery=blokery,
                                                 martwe=lambda z: "sprawa ABC-1 resolved"),
                         "sprawa ABC-1 resolved")

    def test_worker_przebieg_pomija_martwe(self):
        worker._KOMENTARZE.clear()
        kl = mock.Mock(spec=["moje_zadania", "zadanie", "zadania_sprawy_stronami", "relacje_bytu", "sprawa"])
        from sf_kit.api import WynikSzukania
        kl.moje_zadania.return_value = WynikSzukania(zadania=[ABC, ZYWE], przejrzano=2, wszystkich=2)
        kl.sprawa.side_effect = lambda tid, ostatnie=None: self_karty()[tid]
        kl.zadanie.side_effect = lambda tid: {"comments": []}
        kl.relacje_bytu.return_value = []
        wziete = []
        with tempfile.TemporaryDirectory() as kat, \
                mock.patch.object(worker, "obsluz_zadanie", side_effect=lambda k, konf, z, **kw: wziete.append(z["id"]) or "ok"), \
                mock.patch.object(worker, "_log"), mock.patch.object(worker, "_przyjmij_skrzynke"), \
                mock.patch.object(worker, "_puls_dla", return_value=mock.Mock()):
            worker.przebieg(kl, SimpleNamespace(slug="ag", runtime="shell"), plik_stanu=Path(kat) / "s.json")
        self.assertEqual(wziete, ["t-zywe"])

    def test_worker_same_martwe_puls_mowi_o_martwych(self):
        worker._KOMENTARZE.clear()
        kl = mock.Mock(spec=["moje_zadania", "zadanie", "zadania_sprawy_stronami", "relacje_bytu", "sprawa"])
        from sf_kit.api import WynikSzukania
        kl.moje_zadania.return_value = WynikSzukania(zadania=[ABC], przejrzano=1, wszystkich=1)
        kl.sprawa.side_effect = lambda tid, ostatnie=None: self_karty()[tid]
        puls = mock.Mock()
        with tempfile.TemporaryDirectory() as kat, \
                mock.patch.object(worker, "obsluz_zadanie") as obs, \
                mock.patch.object(worker, "_log"), mock.patch.object(worker, "_przyjmij_skrzynke"), \
                mock.patch.object(worker, "_puls_dla", return_value=puls):
            worker.przebieg(kl, SimpleNamespace(slug="ag", runtime="shell"), plik_stanu=Path(kat) / "s.json")
        obs.assert_not_called()
        self.assertIn("martwe: 1", puls.melduj.call_args.kwargs["przyczyna"])

    def test_czujka_czy_biore_klientem(self):
        kl = _KlientKart({"s-abc": karta("closed")})
        self.assertEqual(kolejka.czy_biore_klientem(kl, ABC), "sprawa ABC-1 closed")


def self_karty():
    return {"s-abc": karta("resolved", numer=1), "s-zywa": karta("open", wpisy=[iso(1)], prefiks="ADVERTPR", numer=9)}


class TestBramka2912(unittest.TestCase):
    """Bramka watchera 29.12: sprawa z ukrytymi wpisami nie jest „bez wpisów”; `rotate` bez strażnika czasu."""

    def _powod(self, razem, ogon):
        from datetime import datetime, timezone
        from sf_kit import kolejka

        class Kl:
            def sprawa(self, tid, ostatnie=None):
                return {"id": tid, "ticket_prefix": "A", "ticket_number": 1, "status": "in_progress", "entries": [],
                        "wpisy_strona": {"razem": razem}}

            def wpisy_sprawy(self, tid, limit=1, offset=0):
                return {"razem": razem, "pozycje": ogon}
        return kolejka.martwe_klientem(Kl(), teraz=datetime(2026, 12, 29, 16, tzinfo=timezone.utc))(
            {"ticket_id": "t", "external_id": "x-20261101"})

    def test_okno_puste_ale_wpisy_sa_biore(self):
        self.assertIsNone(self._powod(57, []))

    def test_okno_puste_swiezy_wpis_z_dziennika_biore(self):
        self.assertIsNone(self._powod(57, [{"kiedy": "2026-12-28T10:00:00+00:00"}]))

    def test_okno_puste_stary_wpis_z_dziennika_martwe(self):
        self.assertIn("bez wpisu od", self._powod(57, [{"kiedy": "2026-11-05T10:00:00+00:00"}]) or "")

    def test_sprawa_naprawde_bez_wpisow_martwe(self):
        self.assertIn("bez wpisu od brak", self._powod(0, []) or "")

    def test_rotate_bez_straznika(self):
        from types import SimpleNamespace
        from sf_kit import cli
        self.assertIsNone(cli.limit_polecenia(SimpleNamespace(polecenie="rotate")))


if __name__ == "__main__":
    unittest.main()

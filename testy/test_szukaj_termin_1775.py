"""Audyt ignacego (ADVERTPR-1775): `sf-kit szukaj` (dosłownie / --wektorowo) i `sf-kit termin` (kalendarz SF).

v1.0.0 (25.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
═════════════
1. Trasy: dosłownie `GET szukaj?q=&zakres=&limit=&offset=`, wektorowo `POST retrieval/szukaj {zapytanie, limit, zrodla,
   sprawa_id}` (POST — pytanie nie w adresie), termin `POST calendar/terminy {entity_type: ticket, …}`.
2. `--zrodla`: nazwy Kita → nazwy SF przy --wektorowo (sprawy→ticket, wpisy→entry, kb→kb_document, ustalenia→ustalenie);
   `ustalenia` bez --wektorowo = kod 2 bez zapytania; nieznane źródło = kod 2.
3. `--sprawa`: wektorowo → `sprawa_id` w ciele; dosłownie → filtr po stronie Kita.
4. 429 → zdanie o limicie, kod 1; zero trafień → kod 0 z podpowiedzią.
5. Termin: dzień = cały dzień, 12:00 Europe/Warsaw (bez przesunięcia daty); z godziną = all_day false; przeszłość = kod 2.
6. Pomoc: § 10k opisuje szukaj, termin, kontekst i ustalenia; zdanie „sprawa nie ma pola terminu” zniknęło.
"""
import contextlib
import datetime as dt
import io
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from sf_kit import cli, przeglad, szukanie
from sf_kit.api import BladAPI, Klient

SPRAWA = {"id": "t-9", "ticket_prefix": "ADVERTPR", "ticket_number": 9}


class Atrapa:
    def __init__(self):
        self.wolania = []
        self.pada = None

    def szukaj_doslownie(self, q, **kw):
        self.wolania.append(("doslownie", q, kw))
        if self.pada:
            raise self.pada
        return {"q": q, "zakres": kw["zakres"], "razem": 2, "liczniki": {}, "pominieto": [], "wyniki": [
            {"rodzaj": "wpis", "id": "e1", "tytul": "Sernik", "fragment": "kod zapasowy  wielokrotny",
             "sprawa": {"id": "t-9", "numer": "ADVERTPR-9"}, "kiedy": "2026-12-24T10:00:00"},
            {"rodzaj": "kb", "id": "k1", "tytul": "Instrukcja", "fragment": "…", "sprawa": None, "kiedy": "2026-12-01"}]}

    def szukaj_wektorowo(self, q, **kw):
        self.wolania.append(("wektorowo", q, kw))
        return {"zapytanie": q, "model": "m", "czas_ms": 12, "pominieto_bez_dostepu": 3,
                "pominieto_powody": {"bez_uprawnien": 3},
                "wyniki": [{"tresc": "Ustalono X", "wynik": 0.71, "widocznosc": "internal",
                            "zrodlo": {"rodzaj": "ustalenie", "id": "u1", "tytul": "U-1"}, "sprawa": None}]}

    def nadaj_termin(self, **kw):
        self.wolania.append(("termin", kw))
        if self.pada:
            raise self.pada
        return {"id": "d1", **kw}


class ZAtrapa(unittest.TestCase):
    def setUp(self):
        self._stare = (cli.konfiguracja.wczytaj, cli._klient, cli.asystent.znajdz_sprawe)
        cli.konfiguracja.wczytaj = lambda: {}
        self.kl = Atrapa()
        cli._klient = lambda konf, args: self.kl
        cli.asystent.znajdz_sprawe = lambda kl, nr: dict(SPRAWA)

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient, cli.asystent.znajdz_sprawe = self._stare

    def wolaj(self, funkcja, **pola):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = funkcja(SimpleNamespace(**pola))
        return kod, out.getvalue(), err.getvalue()

    def szukaj(self, *fraza, **kw):
        a = dict(fraza=list(fraza), wektorowo=False, zrodla=None, sprawa=None, limit=20, json=False)
        a.update(kw)
        return self.wolaj(cli.polecenie_szukaj, **a)


class TestSzukaj(ZAtrapa):
    def test_doslownie_domyslne_zrodla(self):
        kod, out, _ = self.szukaj("kod", "zapasowy")
        self.assertEqual(kod, 0)
        self.assertEqual(self.kl.wolania[0], ("doslownie", "kod zapasowy", {"zakres": ["sprawy", "wpisy", "kb"], "limit": 20}))
        self.assertIn("ADVERTPR-9", out)
        self.assertIn("kod zapasowy wielokrotny", out, "fragment w jednej linii")

    def test_wektorowo_mapuje_zrodla_i_sprawe(self):
        kod, out, _ = self.szukaj("co", "ustalono", wektorowo=True, zrodla="ustalenia,kb", sprawa="ADVERTPR-9")
        self.assertEqual(kod, 0)
        _, q, kw = self.kl.wolania[0]
        self.assertEqual((q, kw["zrodla"], kw["sprawa_id"]), ("co ustalono", ["ustalenie", "kb_document"], "t-9"))
        self.assertIn("Pominięte bez dostępu: 3 (bez_uprawnien: 3)", out)

    def test_ustalenia_bez_wektorowo_i_nieznane_zrodlo(self):
        for kw in (dict(zrodla="ustalenia"), dict(zrodla="maile"), dict(wektorowo=True, zrodla="maile")):
            with self.subTest(kw=kw):
                self.kl.wolania.clear()
                kod, _, err = self.szukaj("fraza", **kw)
                self.assertEqual((kod, self.kl.wolania), (2, []))
                self.assertIn("Nieznane źródło", err)

    def test_sprawa_doslownie_filtr_po_stronie_kita(self):
        kod, out, _ = self.szukaj("sernik", sprawa="ADVERTPR-9")
        self.assertEqual(kod, 0)
        self.assertEqual(self.kl.wolania[0][2]["limit"], 100, "z filtrem pobieram więcej")
        self.assertIn("w tej sprawie 1 z pobranych", out)
        self.assertNotIn("Instrukcja", out)

    def test_429_i_za_krotka_fraza(self):
        self.kl.pada = BladAPI("limit", kod=429)
        kod, _, err = self.szukaj("fraza")
        self.assertEqual(kod, 1)
        self.assertIn("limit szukania klucza", err)
        self.assertEqual(self.szukaj("a")[0], 2)
        self.assertEqual(self.szukaj("ab", wektorowo=True)[0], 2)

    def test_json(self):
        kod, out, _ = self.szukaj("kod", json=True)
        self.assertEqual(json.loads(out)["razem"], 2)


class TestTermin(ZAtrapa):
    def termin(self, data, **kw):
        a = dict(sprawa="ADVERTPR-9", data=data, rodzaj="due", etykieta=None, json=False)
        a.update(kw)
        return self.wolaj(cli.polecenie_termin, **a)

    def test_nadaje_termin_calodniowy(self):
        kod, out, _ = self.termin("2099-03-04", etykieta="Oferta")
        self.assertEqual(kod, 0)
        _, kw = self.kl.wolania[0]
        self.assertEqual((kw["entity_type"], kw["entity_id"], kw["kind"], kw["all_day"], kw["label"]),
                         ("ticket", "t-9", "due", True, "Oferta"))
        self.assertTrue(kw["due_at"].startswith("2099-03-04T12:00"), kw["due_at"])
        self.assertIn("„Oferta”", out)

    def test_z_godzina_i_rodzaj(self):
        self.termin("2099-03-04 09:30", rodzaj="reminder")
        _, kw = self.kl.wolania[0]
        self.assertEqual((kw["kind"], kw["all_day"]), ("reminder", False))
        self.assertTrue(kw["due_at"].startswith("2099-03-04T09:30"))

    def test_przeszlosc_i_smieci_bez_zapytania(self):
        for d in ("2020-01-01", "kiedyś"):
            with self.subTest(d=d):
                self.kl.wolania.clear()
                self.assertEqual(self.termin(d)[0], 2)
                self.assertEqual(self.kl.wolania, [])

    def test_odmowa_sf(self):
        self.kl.pada = BladAPI("Terminy czekają na migrację", kod=422)
        kod, _, err = self.termin("2099-03-04")
        self.assertEqual(kod, 1)
        self.assertIn("Terminu NIE nadałem", err)


class TestPrzeniesioneZP7(ZAtrapa):
    """Przegląd P7 ignacego (25.12): termin zadania, strefa Organizacji, aliasy źródeł, pewność SF."""

    def termin(self, cel, data="2099-03-04 09:30", **kw):
        a = dict(sprawa=cel, data=data, rodzaj="due", etykieta=None, json=False)
        a.update(kw)
        return self.wolaj(cli.polecenie_termin, **a)

    def test_uuid_zadania_to_termin_zadania(self):
        uid = "11111111-2222-4333-8444-555555555555"
        self.kl.zadanie = lambda i: {"id": i, "external_id": "zad-x"}
        kod, out, _ = self.termin(uid)
        self.assertEqual(kod, 0)
        _, kw = self.kl.wolania[-1]
        self.assertEqual((kw["entity_type"], kw["entity_id"]), ("task", uid))
        self.assertIn("zad-x (zadanie)", out)

    def test_uuid_bez_zadania_to_sprawa(self):
        uid = "11111111-2222-4333-8444-555555555555"
        def brak(i):
            raise BladAPI("404", kod=404)
        self.kl.zadanie = brak
        self.kl.sprawa = lambda i: {"id": i, "ticket_prefix": "ADVERTPR", "ticket_number": 7}
        kod, out, _ = self.termin(uid)
        self.assertEqual(self.kl.wolania[-1][1]["entity_type"], "ticket")
        self.assertIn("ADVERTPR-7", out)

    def test_uuid_ani_zadanie_ani_sprawa_kod_1_bez_zapisu(self):
        """Bramka 0.25.27 (fefd7ffd): SF nie sprawdza istnienia encji — Kit sprawdza sprawę przed zapisem."""
        uid = "11111111-2222-4333-8444-555555555555"
        def brak(i):
            raise BladAPI("404", kod=404)
        self.kl.zadanie = brak
        self.kl.sprawa = brak
        kod, _, err = self.termin(uid)
        self.assertEqual(kod, 1)
        self.assertFalse(any(w[0] == "termin" for w in self.kl.wolania))
        self.assertIn("ani zadanie, ani sprawa", err)

    def test_link_do_sprawy_to_sprawa(self):
        """Mutant Q5: link `…/tickets/<uuid>` to sprawa, nie zadanie."""
        uid = "11111111-2222-4333-8444-555555555555"
        self.kl.zadanie = lambda i: {"id": i, "external_id": "nie-to"}
        self.termin(f"https://sales-forge.pl/tickets/{uid}?org=advertpro-co")
        self.assertEqual((self.kl.wolania[-1][1]["entity_type"], self.kl.wolania[-1][1]["entity_id"]), ("ticket", uid))

    def test_external_id_zadania(self):
        from unittest import mock
        with mock.patch.object(cli.koordynator, "po_external_id", return_value=({"id": "z-9", "external_id": "e-9"}, None, None)):
            self.termin("kit-cos-20261225")
        self.assertEqual((self.kl.wolania[-1][1]["entity_type"], self.kl.wolania[-1][1]["entity_id"]), ("task", "z-9"))

    def test_strefa_z_ustawien_kalendarza(self):
        self.kl.kalendarz_ustawienia = lambda: {"domyslna_strefa": "America/New_York"}
        self.termin("ADVERTPR-9", data="2099-03-04 09:30")
        self.assertTrue(self.kl.wolania[-1][1]["due_at"].startswith("2099-03-04T09:30-05:00"))

    def test_aliasy_i_pewnosc(self):
        self.assertEqual(szukanie.zrodla("ticket,wpis,ustalenie", wektorowo=True), ["ticket", "entry", "ustalenie"])
        self.assertEqual(szukanie.zrodla("sprawa,sprawy", wektorowo=False), ["sprawy"])
        linie = szukanie.linie_wektorowe({"zapytanie": "x", "model": "m", "czas_ms": 1, "wyniki": [],
                                          "pewnosc": {"poziom": "niska", "najlepszy": 0.88, "margines": 0.01}})
        self.assertIn("Pewność SF: niska (najlepszy 0.88, margines 0.01)", "\n".join(linie))


class TestDzisWStrefie(unittest.TestCase):
    def test_dzis_liczone_w_strefie_organizacji(self):
        """Mutant Q3: „dziś” w strefie Organizacji, nie Warszawy. Kiritimati (UTC+14) i Pago Pago (UTC−11) mają zawsze
        różne daty, więc co najmniej jedna różni się od Warszawy — mutant odpada o każdej porze."""
        from zoneinfo import ZoneInfo
        for nazwa in ("Pacific/Kiritimati", "Pacific/Pago_Pago"):
            with self.subTest(strefa=nazwa):
                tz = ZoneInfo(nazwa)
                iso, _ = szukanie.due_at("dziś", strefa=tz)
                self.assertTrue(iso.startswith(dt.datetime.now(tz).date().isoformat()), iso)


class TestCzyste(unittest.TestCase):
    def test_due_at_dzien_poludnie_w_strefie(self):
        iso, caly = szukanie.due_at("jutro", dzis=dt.date(2026, 12, 25))
        self.assertEqual((iso, caly), ("2026-12-26T12:00+01:00", True))
        self.assertEqual(szukanie.due_at("2026-07-01 08:00", dzis=dt.date(2026, 6, 1)), ("2026-07-01T08:00+02:00", False))

    def test_dzis_to_dzis(self):
        """Bramka 0.25.23 (eb95df7d), mutant S11: „dziś” nie może zostać jutrem."""
        for slowo in ("dziś", "dzis", "dzisiaj"):
            self.assertEqual(szukanie.due_at(slowo, dzis=dt.date(2026, 12, 25)), ("2026-12-25T12:00+01:00", True))

    def test_wektorowo_domyslnie_wszystkie_zrodla_z_ustaleniami(self):
        """Mutant S12: pomoc obiecuje, że --wektorowo bez --zrodla szuka też w ustaleniach."""
        self.assertEqual(sorted(szukanie.zrodla(None, wektorowo=True)),
                         sorted(["ticket", "entry", "kb_document", "ustalenie"]))
        self.assertEqual(szukanie.zrodla(None, wektorowo=False), ["sprawy", "wpisy", "kb"])


class TestKlient(unittest.TestCase):
    def test_trasy(self):
        k = Klient.__new__(Klient)
        wolane = []
        k._wywolaj = lambda metoda, sciezka, **kw: wolane.append((metoda, sciezka, kw.get("cialo"))) or {}
        k.szukaj_doslownie("kod zapasowy", zakres=["sprawy", "kb"], limit=500, offset=-1)
        k.szukaj_wektorowo("czy rolety", zrodla=["ticket"], sprawa_id="t-9", limit=99)
        k.nadaj_termin(entity_type="ticket", entity_id="t-9", due_at="2099-01-01T12:00+01:00", label="x" * 200)
        self.assertEqual(wolane[0], ("GET", "szukaj?q=kod+zapasowy&zakres=sprawy%2Ckb&limit=100&offset=0", None))
        self.assertEqual(wolane[1], ("POST", "retrieval/szukaj",
                                     {"zapytanie": "czy rolety", "limit": 50, "zrodla": ["ticket"], "sprawa_id": "t-9"}))
        self.assertEqual(wolane[2][:2], ("POST", "calendar/terminy"))
        self.assertEqual((wolane[2][2]["kind"], wolane[2][2]["all_day"], len(wolane[2][2]["label"])), ("due", True, 120))


class TestPomoc(unittest.TestCase):
    def test_10k_i_bez_starego_zdania(self):
        agent = (Path(cli.__file__).resolve().parent.parent / "AGENT.md").read_text(encoding="utf-8")
        self.assertNotIn("nie ma dziś osobnego pola terminu", agent)
        tekst = " ".join("\n".join(tr for _, tr in przeglad.temat(przeglad.czytaj_agent_md(
            Path(cli.__file__).resolve().parent.parent / "AGENT.md"), "10k. Szukanie")).split())
        for fraza in ("GET /api/v1/szukaj", "POST /api/v1/retrieval/szukaj", "POST /api/v1/calendar/terminy",
                      "**przesuwa** termin", "GET /api/v1/kontekst", "Rejestr ustaleń", "gdzie jest wyłączony, SF odpowiada 404",
                      "`ustalenia:revoke`", "30 zapytań na minutę"):
            self.assertIn(fraza, tekst, fraza)


if __name__ == "__main__":
    unittest.main()

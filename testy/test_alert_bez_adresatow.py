"""`sf-kit alert` w Organizacji bez adresatów eskalacji (ADVERTPR-1601, 30.12.2026).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

Zdarzenie 30.12 13:02: alert urgent o kliencie bez `--do` → SF 422 `alert_odrzucony` „adresaci: wskaż adresatów albo
ustaw alerty.eskalacja.adresaci_user_ids” — alert nie wyszedł. Nocna czujka toru klienta straciłaby go po cichu.

CZEGO PILNUJĘ
═════════════
1. 422 `alert_odrzucony` „adresaci: …” bez `--do` → JEDNO ponowienie w Organizacji zapasowej (domyślnie advertpro-co,
   ustawienie `alert_org_zapasowa`): bez adresatów (= jej ustawienia), BEZ `ticket_id` (sprawa innej Organizacji),
   tytuł `[slug] …`, w treści numer i link sprawy z `?org=` klienta. Wpis zostaje na sprawie klienta i mówi, dokąd
   alert poszedł; stderr: „Organizacja X nie ma adresatów eskalacji — wysłane do adresatów advertpro-co”; kod 0.
2. Gdy ponowienie zawiedzie (brak adresatów i tam, brak członkostwa, odmowa SF, Organizacja klienta = zapasowa):
   kod 1, ZERO wpisów, podpowiedź `--do` i `alert-ustawienia --adresaci`. Brak odpowiedzi SF przy ponowieniu = kod 3.
3. Inne odrzucenia (eskalacja wyłączona, adresat spoza Organizacji, 422 bez kodu) i alert z `--do` — bez ponowienia.
4. Kształt błędu: `detail` jako obiekt (trasa alertów) i poziom główny (SF-722); prawdziwy `Klient` z lokalnym
   serwerem HTTP: Organizacja w `X-Tenant-Id` przy ponowieniu jest zapasowa.
5. `alert-ustawienia`: odczyt (BRAK adresatów = zdanie z poleceniem), zapis e-maili jako id członków, nie-członek = 2.
"""
import contextlib
import http.server
import io
import json
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import alerty, api, cli  # noqa: E402
from sf_kit.api import BladAPI, BrakOdpowiedzi, BrakUprawnienia  # noqa: E402

TICKET = "b69f1bbb-82ea-4e84-8f3b-128c8619ffc6"
ORG_KLIENTA = "aaaaaaaa-0000-4000-8000-000000000001"
ORG_ZAP = "bbbbbbbb-0000-4000-8000-000000000002"
AGATA = "11111111-2222-4333-8444-555555555555"
KOMUNIKAT = "adresaci: wskaż adresatów albo ustaw alerty.eskalacja.adresaci_user_ids"


def _blad_422(kod="alert_odrzucony", komunikat=KOMUNIKAT, *, ksztalt="detail"):
    detail = {"kod": kod, "komunikat": komunikat}
    cialo = {"detail": detail} if ksztalt == "detail" else {"detail": "x", **detail}
    return BladAPI("wysłałem coś w złym kształcie (422)", kod=422, szczegoly=json.dumps(cialo, ensure_ascii=False))


def _me(*slugi):
    uuidy = {"klient-a": ORG_KLIENTA, "advertpro-co": ORG_ZAP, "inna": "cccccccc-0000-4000-8000-000000000003"}
    return {"konto": {"email": "agent@x.pl"},
            "organizacje": [{"tenant_uuid": uuidy[s], "slug": s, "uprawnienia_efektywne": ["console:write"] * 3}
                            for s in slugi]}


class _Klient:
    def __init__(self, *, blad_alertu=None, organizacje=None, w_org=None, czlonkowie=None, ustawienia=None):
        self.wolania = []
        self.blad_alertu = blad_alertu
        self.tozsamosc_odpowiedz = _me(*(organizacje or ("klient-a", "advertpro-co")))
        self.w_org = w_org or {}
        self.czlonkowie = {"agata@dpakula.pl": AGATA} if czlonkowie is None else czlonkowie
        self.ustawienia = ustawienia

    def czlonek(self, email):
        self.wolania.append(("czlonek", email))
        if email not in self.czlonkowie:
            raise BladAPI("nie członek", kod=404)
        return {"user_id": self.czlonkowie[email]}

    def alert(self, cialo):
        self.wolania.append(("alert", cialo))
        if self.blad_alertu:
            raise self.blad_alertu
        return {"priorytet": cialo.get("priorytet") or "medium", "bloki": [{"id": "b1", "numer": 1, "adresat": AGATA}]}

    def wpis(self, ticket_id, tresc, *, widocznosc="internal", **_):
        self.wolania.append(("wpis", ticket_id, tresc, widocznosc))
        return {"id": "w1"}

    def w_organizacji(self, uuid):
        self.wolania.append(("w_organizacji", uuid))
        return self.w_org[uuid]

    def ustawienia_alertow(self):
        self.wolania.append(("ustawienia",))
        return self.ustawienia

    def zmien_ustawienia_alertow(self, zmiany):
        self.wolania.append(("zmien", zmiany))
        return {**(self.ustawienia or {}), **zmiany}

    def ile(self, rodzaj):
        return sum(1 for w in self.wolania if w[0] == rodzaj)

    def ciala(self):
        return [w[1] for w in self.wolania if w[0] == "alert"]


def _uruchom(argv, klient, *, slug="klient-a", uuid=ORG_KLIENTA, zapasowa=""):
    wyj, bl = io.StringIO(), io.StringIO()
    konf = SimpleNamespace(adres="https://sales-forge.pl", maszyna="M1", alert_org_zapasowa=zapasowa)
    org = SimpleNamespace(agent_slug="agata", uuid=uuid, slug=slug)
    sprawa = {"id": TICKET, "ticket_prefix": "ABC", "ticket_number": 348}
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=konf), \
            mock.patch.object(cli, "_klient_dla_zapisu", return_value=(klient, org)), \
            mock.patch.object(cli, "_klient_i_organizacja", return_value=(klient, org)), \
            mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=(sprawa, "")), \
            mock.patch.object(cli, "_jak_wolac", return_value="sf-kit"), \
            contextlib.redirect_stdout(wyj), contextlib.redirect_stderr(bl):
        kod = cli.main(argv)
    return kod, wyj.getvalue(), bl.getvalue()


class Rozpoznanie(unittest.TestCase):
    def test_tylko_brak_adresatow(self):
        self.assertTrue(alerty.brak_adresatow(_blad_422()))
        self.assertTrue(alerty.brak_adresatow(_blad_422(ksztalt="glowny")))
        self.assertFalse(alerty.brak_adresatow(_blad_422(komunikat="eskalacja alertów jest wyłączona w tej Organizacji")))
        self.assertFalse(alerty.brak_adresatow(_blad_422(kod="adresat_spoza_organizacji")))
        self.assertFalse(alerty.brak_adresatow(BladAPI("x", kod=422, szczegoly='{"detail": "adresaci: brak"}')))
        self.assertFalse(alerty.brak_adresatow(BladAPI("x", kod=422, szczegoly="nie json")))
        b = _blad_422()
        b.kod = 400
        self.assertFalse(alerty.brak_adresatow(b))

    def test_org_zapasowa_z_ustawienia(self):
        self.assertEqual(alerty.org_zapasowa(SimpleNamespace(alert_org_zapasowa="")), "advertpro-co")
        self.assertEqual(alerty.org_zapasowa(SimpleNamespace(alert_org_zapasowa=" sf ")), "sf")
        self.assertEqual(alerty.org_zapasowa(None), "advertpro-co")

    def test_cialo_zastepcze(self):
        c = alerty.cialo(tytul="Brak płatności", tresc="szczegóły", priorytet="urgent", autor_="agata@M1",
                         zrodlo="czujka", adresaci=[], ticket_id=TICKET)
        z = alerty.cialo_zastepcze(c, org_klienta="klient-a", sprawa="ABC-348", link="https://x/tickets/1?org=klient-a")
        self.assertNotIn("ticket_id", z)
        self.assertEqual(z["adresaci"], [])
        self.assertEqual(z["tytul"], "[klient-a] Brak płatności")
        self.assertTrue(z["tresc"].startswith("Organizacja klient-a nie ma adresatów eskalacji"))
        self.assertIn("ABC-348 https://x/tickets/1?org=klient-a", z["tresc"])
        self.assertTrue(z["tresc"].endswith("szczegóły"))
        self.assertEqual((z["priorytet"], z["autor"], z["zrodlo"]), ("urgent", "agata@M1", "czujka"))
        self.assertEqual(c["ticket_id"], TICKET)            # oryginał nietknięty
        dlugi = alerty.cialo_zastepcze({**c, "tytul": "x" * 200, "tresc": "y" * 7000}, org_klienta="klient-a")
        self.assertEqual(len(dlugi["tytul"]), alerty.TYTUL_MAX)
        self.assertEqual(len(dlugi["tresc"]), alerty.TRESC_MAX)


class Ponowienie(unittest.TestCase):
    def test_brak_adresatow_idzie_do_zapasowej(self):
        zap = _Klient()
        k = _Klient(blad_alertu=_blad_422(), w_org={ORG_ZAP: zap})
        kod, wyj, bl = _uruchom(["alert", "ABC-348", "--tytul", "Brak płatności", "--priorytet", "urgent"], k)
        self.assertEqual(kod, 0, bl)
        self.assertEqual(k.ile("alert"), 1)
        self.assertEqual(zap.ile("alert"), 1)
        z = zap.ciala()[0]
        self.assertNotIn("ticket_id", z)
        self.assertEqual(z["adresaci"], [])
        self.assertEqual(z["tytul"], "[klient-a] Brak płatności")
        self.assertIn("ABC-348", z["tresc"])
        self.assertIn(f"/tickets/{TICKET}?org=klient-a", z["tresc"])
        self.assertEqual(z["priorytet"], "urgent")
        self.assertIn("Organizacja klient-a nie ma adresatów eskalacji — wysłane do adresatów advertpro-co", bl)
        self.assertIn("alert-ustawienia --adresaci", bl)
        self.assertIn("(adresaci eskalacji advertpro-co)", wyj)
        wpisy = [w for w in k.wolania if w[0] == "wpis"]
        self.assertEqual(len(wpisy), 1)                     # wpis w Organizacji KLIENTA, nie w zapasowej
        self.assertEqual(zap.ile("wpis"), 0)
        self.assertEqual(wpisy[0][1], TICKET)
        self.assertIn("wysłane do adresatów advertpro-co (1 blok w ich Konsoli)", wpisy[0][2])
        # 31.12 (zadanie 3c0d0937): wpis (wewnętrzny) mówi też koordynatorowi, jak to naprawić na stałe
        self.assertIn("alert-ustawienia --adresaci", wpisy[0][2])
        self.assertIn("Gdzie poszedł alert:", wpisy[0][2])

    def test_json_mowi_o_zapasowej(self):
        zap = _Klient()
        k = _Klient(blad_alertu=_blad_422(), w_org={ORG_ZAP: zap})
        kod, wyj, _ = _uruchom(["alert", "--tytul", "T", "--json"], k)
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(wyj)["organizacja_zapasowa"], "advertpro-co")
        self.assertIn("alert-ustawienia", json.loads(wyj)["podpowiedz"])
        self.assertNotIn("Sprawa:", zap.ciala()[0]["tresc"])     # bez sprawy: bez numeru i linku
        ok = _Klient()
        bez = json.loads(_uruchom(["alert", "--tytul", "T", "--json"], ok)[1])
        self.assertIsNone(bez["organizacja_zapasowa"])
        self.assertNotIn("podpowiedz", bez)

    def test_ustawienie_innej_zapasowej(self):
        inna_uuid = "cccccccc-0000-4000-8000-000000000003"
        zap = _Klient()
        k = _Klient(blad_alertu=_blad_422(), organizacje=("klient-a", "advertpro-co", "inna"), w_org={inna_uuid: zap})
        kod, _, bl = _uruchom(["alert", "--tytul", "T"], k, zapasowa="inna")
        self.assertEqual(kod, 0, bl)
        self.assertIn(("w_organizacji", inna_uuid), k.wolania)
        self.assertIn("wysłane do adresatów inna", bl)


class PorazkaPonowienia(unittest.TestCase):
    def _sprawdz_podpowiedz(self, kod, bl, k):
        self.assertEqual(kod, 1, bl)
        self.assertIn("--do <e-mail członka klient-a>", bl)
        self.assertIn("sf-kit --org klient-a alert-ustawienia --adresaci", bl)
        self.assertEqual(k.ile("wpis"), 0)

    def test_zapasowa_tez_bez_adresatow(self):
        zap = _Klient(blad_alertu=_blad_422())
        k = _Klient(blad_alertu=_blad_422(), w_org={ORG_ZAP: zap})
        kod, _, bl = _uruchom(["alert", "ABC-348", "--tytul", "T"], k)
        self._sprawdz_podpowiedz(kod, bl, k)
        self.assertIn("ani klient-a, ani Organizacja zapasowa advertpro-co", bl)
        self.assertEqual(zap.ile("alert"), 1)                # jedno ponowienie, bez pętli

    def test_brak_czlonkostwa_w_zapasowej(self):
        k = _Klient(blad_alertu=_blad_422(), organizacje=("klient-a",))
        kod, _, bl = _uruchom(["alert", "ABC-348", "--tytul", "T"], k)
        self._sprawdz_podpowiedz(kod, bl, k)
        self.assertIn("nie ma członkostwa w Organizacji zapasowej advertpro-co", bl)
        self.assertEqual(k.ile("w_organizacji"), 0)

    def test_organizacja_klienta_jest_zapasowa(self):
        k = _Klient(blad_alertu=_blad_422())
        kod, _, bl = _uruchom(["alert", "--tytul", "T"], k, slug="advertpro-co", uuid=ORG_ZAP)
        self.assertEqual(kod, 1)
        self.assertIn("Organizacja advertpro-co nie ma adresatów eskalacji", bl)
        self.assertIn("alert-ustawienia --adresaci", bl)
        self.assertEqual((k.ile("alert"), k.ile("w_organizacji")), (1, 0))

    def test_odmowa_sf_w_zapasowej(self):
        zap = _Klient(blad_alertu=BrakUprawnienia("nie wolno ci tej operacji (403)", kod=403))
        k = _Klient(blad_alertu=_blad_422(), w_org={ORG_ZAP: zap})
        kod, _, bl = _uruchom(["alert", "--tytul", "T"], k)
        self._sprawdz_podpowiedz(kod, bl, k)
        self.assertIn("ponowienie w advertpro-co SF odrzucił", bl)
        self.assertIn("403", bl)

    def test_brak_odpowiedzi_przy_ponowieniu_kod_3(self):
        for blad in (BrakOdpowiedzi("timed out"), BladAPI("Gateway Timeout", kod=504)):
            with self.subTest(kod=blad.kod):
                zap = _Klient(blad_alertu=blad)
                k = _Klient(blad_alertu=_blad_422(), w_org={ORG_ZAP: zap})
                kod, _, bl = _uruchom(["alert", "ABC-348", "--tytul", "T"], k)
                self.assertEqual(kod, 3)
                self.assertIn("stan NIEZNANY", bl)
                self.assertNotIn("nie wysłany", bl)
                self.assertEqual(k.ile("wpis"), 0)


class BezPonowienia(unittest.TestCase):
    def test_inne_odrzucenia(self):
        for blad in (_blad_422(komunikat="eskalacja alertów jest wyłączona w tej Organizacji"),
                     _blad_422(kod="adresat_spoza_organizacji", komunikat="Adresaci spoza Organizacji: 1"),
                     BladAPI("422", kod=422, szczegoly="")):
            with self.subTest(blad=blad.szczegoly[:40]):
                zap = _Klient()
                k = _Klient(blad_alertu=blad, w_org={ORG_ZAP: zap})
                kod, _, bl = _uruchom(["alert", "--tytul", "T"], k)
                self.assertEqual(kod, 1)
                self.assertIn("alert nie wysłany", bl)
                self.assertEqual((k.ile("w_organizacji"), zap.ile("alert")), (0, 0))

    def test_z_do_bez_ponowienia(self):
        zap = _Klient()
        k = _Klient(blad_alertu=_blad_422(), w_org={ORG_ZAP: zap})
        kod, _, _ = _uruchom(["alert", "--tytul", "T", "--do", "agata@dpakula.pl"], k)
        self.assertEqual(kod, 1)
        self.assertEqual(zap.ile("alert"), 0)


class _SF(http.server.BaseHTTPRequestHandler):
    """Organizacja klienta bez adresatów (422 jak SF), zapasowa przyjmuje alert."""
    def do_POST(self):
        cialo = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        self.server.zadania.append((self.headers.get("X-Tenant-Id"), cialo))
        if self.headers.get("X-Tenant-Id") == ORG_KLIENTA:
            kod, odp = 422, {"detail": {"kod": "alert_odrzucony", "komunikat": KOMUNIKAT},
                             "kod": "alert_odrzucony", "komunikat": KOMUNIKAT}
        else:
            kod, odp = 201, {"priorytet": "urgent", "bloki": [{"id": "b1", "numer": 7, "adresat": AGATA}]}
        dane = json.dumps(odp).encode()
        self.send_response(kod)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dane)))
        self.end_headers()
        self.wfile.write(dane)

    def log_message(self, *_):
        pass


class PrawdziwyKlient(unittest.TestCase):
    def test_naglowek_organizacji_przy_ponowieniu(self):
        srv = http.server.HTTPServer(("127.0.0.1", 0), _SF)
        srv.zadania = []
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        k = api.Klient(baza=f"http://127.0.0.1:{srv.server_port}", klucz="x", organizacja=ORG_KLIENTA)
        k.tozsamosc_odpowiedz = _me("klient-a", "advertpro-co")
        kod, wyj, bl = _uruchom(["alert", "--tytul", "T", "--priorytet", "urgent", "--bez-wpisu"], k)
        self.assertEqual(kod, 0, bl)
        self.assertEqual([t for t, _ in srv.zadania], [ORG_KLIENTA, ORG_ZAP])
        self.assertEqual(srv.zadania[1][1]["tytul"], "[klient-a] T")
        self.assertIn("✓ alert urgent → 1 adresat (adresaci eskalacji advertpro-co)", wyj)


class AlertUstawienia(unittest.TestCase):
    def test_odczyt_bez_adresatow(self):
        k = _Klient(ustawienia={"wlaczona": True, "adresaci_user_ids": [], "priorytet_domyslny": "medium"})
        kod, wyj, _ = _uruchom(["alert-ustawienia"], k)
        self.assertEqual(kod, 0)
        self.assertIn("Adresaci: BRAK", wyj)
        self.assertIn("sf-kit --org klient-a alert-ustawienia --adresaci", wyj)
        self.assertEqual(k.ile("zmien"), 0)

    def test_odczyt_z_adresatami(self):
        k = _Klient(ustawienia={"wlaczona": False, "adresaci_user_ids": [AGATA], "priorytet_domyslny": "high"})
        kod, wyj, _ = _uruchom(["alert-ustawienia"], k)
        self.assertEqual(kod, 0)
        self.assertIn("WYŁĄCZONA", wyj)
        self.assertIn(f"Adresaci (1): {AGATA}", wyj)

    def test_zapis_emaili_jako_id(self):
        k = _Klient(ustawienia={"adresaci_user_ids": []})
        kod, _, bl = _uruchom(["alert-ustawienia", "--adresaci", "agata@dpakula.pl"], k)
        self.assertEqual(kod, 0, bl)
        self.assertIn(("zmien", {"adresaci_user_ids": [AGATA]}), k.wolania)

    def test_nie_czlonek_kod_2_bez_zapisu(self):
        k = _Klient(ustawienia={})
        kod, _, bl = _uruchom(["alert-ustawienia", "--adresaci", "obcy@example.com"], k)
        self.assertEqual(kod, 2)
        self.assertEqual(k.ile("zmien"), 0)
        self.assertIn("nie jest członkiem", bl)

    def test_pusty_adresat_nie_czysci_listy(self):
        """`--adresaci ""` (pusta zmienna w skrypcie) NIE może wysłać pustej listy — to wyłączyłoby alerty bez --do."""
        k = _Klient(ustawienia={"adresaci_user_ids": [AGATA]})
        kod, _, bl = _uruchom(["alert-ustawienia", "--adresaci", " "], k)
        self.assertEqual(kod, 2)
        self.assertEqual(k.ile("zmien"), 0)
        self.assertIn("co najmniej jednego adresata", bl)

    def test_odmowa_sf_kod_1(self):
        k = _Klient(ustawienia={})
        k.zmien_ustawienia_alertow = mock.Mock(side_effect=BrakUprawnienia("owner albo admin (403)", kod=403))
        kod, _, bl = _uruchom(["alert-ustawienia", "--adresaci", AGATA], k)
        self.assertEqual(kod, 1)
        self.assertIn("ustawienia eskalacji", bl)


class Skrocenie(unittest.TestCase):
    """Bramka 6c958356: nagłówek + treść ponad TRESC_MAX — skraca się TREŚĆ, jawnie, nagłówek zostaje cały."""
    LINK = "https://x/tickets/1?org=klient-a"

    def _c(self, n):
        return alerty.cialo(tytul="T", tresc="y" * n, priorytet=None, autor_="a@M1", zrodlo=None, adresaci=[],
                            ticket_id=TICKET)

    def _naglowek(self, **kw):
        return alerty.cialo_zastepcze(self._c(1), org_klienta="klient-a", **kw)["tresc"][:-3]   # bez "\n\ny"

    def test_granica_plus_minus_jeden(self):
        kw = dict(sprawa="ABC-348", link=self.LINK)
        miejsce = alerty.TRESC_MAX - len(self._naglowek(**kw)) - 2
        for n, skrocona in ((miejsce - 1, False), (miejsce, False), (miejsce + 1, True)):
            with self.subTest(n=n):
                t = alerty.cialo_zastepcze(self._c(n), org_klienta="klient-a", **kw)["tresc"]
                self.assertLessEqual(len(t), alerty.TRESC_MAX)
                self.assertTrue(t.startswith(self._naglowek(**kw)))           # nagłówek zawsze cały
                if skrocona:
                    self.assertEqual(len(t), alerty.TRESC_MAX)
                    self.assertTrue(t.endswith("… (skrócone — całość we wpisie na sprawie ABC-348)"), t[-80:])
                else:
                    self.assertTrue(t.endswith("y" * n))
                    self.assertNotIn("skrócone", t)

    def test_bez_sprawy_albo_bez_wpisu_sam_znacznik(self):
        for kw in ({}, dict(sprawa="ABC-348", link=self.LINK, wpis_na_sprawie=False)):
            with self.subTest(kw=kw):
                t = alerty.cialo_zastepcze(self._c(alerty.TRESC_MAX), org_klienta="klient-a", **kw)["tresc"]
                self.assertEqual(len(t), alerty.TRESC_MAX)
                self.assertTrue(t.endswith("y… (skrócone)"), t[-40:])
                self.assertNotIn("we wpisie", t)

    def test_cli_bez_wpisu_i_ze_sprawa(self):
        for argv, koniec in ((["--bez-wpisu"], "… (skrócone)"), ([], "całość we wpisie na sprawie ABC-348)")):
            with self.subTest(argv=argv):
                zap = _Klient()
                k = _Klient(blad_alertu=_blad_422(), w_org={ORG_ZAP: zap})
                with mock.patch.object(sys, "stdin", io.StringIO("z" * alerty.TRESC_MAX)):
                    kod, _, bl = _uruchom(["alert", "ABC-348", "--tytul", "T", "--tresc", "-", *argv], k)
                self.assertEqual(kod, 0, bl)
                t = zap.ciala()[0]["tresc"]
                self.assertEqual(len(t), alerty.TRESC_MAX)
                self.assertTrue(t.endswith(koniec), t[-60:])
                wpisy = [w for w in k.wolania if w[0] == "wpis"]
                if not argv:                                                # całość naprawdę jest we wpisie
                    self.assertIn("z" * alerty.TRESC_MAX, wpisy[0][2])
                else:
                    self.assertEqual(wpisy, [])


class PomocSekcje(unittest.TestCase):
    """`pomoc alert`: rozdział z własnymi przykładami zostaje, choć podsekcja też wspomina polecenie."""
    def test_rozdzial_i_podsekcja(self):
        from sf_kit import przeglad
        md = ("## A\n### Czujki\n`sf-kit alert --tytul x`\n#### Bez adresatów\n`sf-kit --org k alert X-1`\n"
              "### Ustawienia\n`sf-kit alert-ustawienia`\n### Inne\n`sf-kit wpis`\n")
        self.assertEqual(przeglad.sekcje_z_poleceniem(md, "alert"), ["Czujki", "Bez adresatów"])
        self.assertEqual(przeglad.sekcje_z_poleceniem(md, "alert-ustawienia"), ["Ustawienia"])
        tylko_pod = "### Rozdział\nbez przykładu\n#### Pod\n`sf-kit alert`\n"
        self.assertEqual(przeglad.sekcje_z_poleceniem(tylko_pod, "alert"), ["Pod"])


if __name__ == "__main__":
    unittest.main()

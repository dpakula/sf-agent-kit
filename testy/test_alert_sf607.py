"""SF-607 etap 1 — `sf-kit alert` (alert z eskalacją SF-598 dla czujek każdej Organizacji).

v1.2.0 (14.12.2026) - APro Agents / arek-sf · recenzja 22a2bf9: kod 3 tylko gdy żądanie WYSZŁO (transport naprawdę)
v1.1.0 (14.12.2026) - APro Agents / borys-sf · brak odpowiedzi SF = stan nieznany, kod 3 (recenzja SF-607)
v1.0.0 (11.12.2026) - APro Agents / borys-sf

CZEGO PILNUJĘ
═════════════
1. Podpis `imię@maszyna` (Damian 11.12 11:28): `--autor` > slug agenta > adres konta przed `@`; maszyna z ustawienia >
   `SF_KIT_MASZYNA` > nazwa hosta (VPS OVH `vps-b5c3dac1-…` → `b5c3`); sufit 60 znaków (`AlertIn.autor`).
2. Walidacja PRZED siecią: pusty/za długi tytuł, za długa treść, > 20 adresatów = kod 2 i zero wywołań SF.
3. Treść ze stdin (`--tresc -`) trafia do ciała alertu — szczegóły czujki nie muszą być w argv.
4. `--do` e-mail spoza Organizacji (404 członka) = kod 2 i ZERO alertów; id konta idzie bez zapytania.
5. Sukces z ODPOWIEDZI SF: pusta lista `bloki` = ✗ i kod 3, bez wpisu na sprawie.
6. Ze sprawą: `ticket_id` w ciele + wpis WEWNĘTRZNY po alercie; błąd wpisu = kod 3, alert zostaje;
   `--bez-wpisu` = sam alert; bez sprawy = bez `ticket_id` i bez wpisu.
7. Odrzucenie przez SF (422) = kod 1 z komunikatem SF.
8. Stan nieznany (kod 3) tylko, gdy żądanie wyszło: timeout odczytu / zerwanie po POST (`BrakOdpowiedzi`) i 504.
   Odmowa połączenia (SF leży) = kod 1 — czujka bierze zapasowy kanał, alert nie ginie jako „może wyszedł”.
   Sprawdzane na prawdziwym `Klient` z lokalnym serwerem HTTP, nie na atrapie wyjątku.
"""
import contextlib
import http.server
import io
import socket
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import alerty, cli  # noqa: E402
from sf_kit import api  # noqa: E402
from sf_kit.api import BladAPI, BrakOdpowiedzi  # noqa: E402

TICKET = "b69f1bbb-82ea-4e84-8f3b-128c8619ffc6"
AGATA = "11111111-2222-4333-8444-555555555555"
DAMIAN_ID = "66666666-7777-4888-9999-000000000000"


class _Klient:
    """Atrapa: zapisuje wywołania i oddaje to, co oddałby SF."""

    def __init__(self, *, bloki=None, blad_alertu=None, blad_wpisu=None, czlonkowie=None):
        self.wolania = []
        self.bloki = [{"id": "b1", "numer": 101, "adresat": AGATA}] if bloki is None else bloki
        self.blad_alertu, self.blad_wpisu = blad_alertu, blad_wpisu
        self.czlonkowie = {"agata@dpakula.pl": AGATA} if czlonkowie is None else czlonkowie

    def czlonek(self, email):
        self.wolania.append(("czlonek", email))
        if email not in self.czlonkowie:
            raise BladAPI("nie członek", kod=404)
        return {"user_id": self.czlonkowie[email], "email": email}

    def alert(self, cialo):
        self.wolania.append(("alert", cialo))
        if self.blad_alertu:
            raise self.blad_alertu
        return {"priorytet": cialo.get("priorytet") or "medium", "bloki": self.bloki, "plan": []}

    def wpis(self, ticket_id, tresc, *, widocznosc="internal", **_):
        self.wolania.append(("wpis", ticket_id, tresc, widocznosc))
        if self.blad_wpisu:
            raise self.blad_wpisu
        return {"id": "w1", "visibility": widocznosc}

    def ile(self, rodzaj):
        return sum(1 for w in self.wolania if w[0] == rodzaj)


class Podpis(unittest.TestCase):
    def test_maszyna_kolejnosc_zrodel(self):
        self.assertEqual(alerty.maszyna("M5", env={"SF_KIT_MASZYNA": "X"}, host="h"), "M5")
        self.assertEqual(alerty.maszyna("", env={"SF_KIT_MASZYNA": "M1"}, host="h"), "M1")
        self.assertEqual(alerty.maszyna("", env={}, host="vps-b5c3dac1-vps-ovh-net"), "b5c3")
        self.assertEqual(alerty.maszyna("", env={}, host="vps-98a0f928.vps.ovh.net"), "98a0")
        self.assertEqual(alerty.maszyna("", env={}, host="Damians-MBP.local"), "Damians-MBP")

    def test_autor(self):
        self.assertEqual(alerty.autor(podany=None, slug="k-general", email=None, maszyna_="M5"), "k-general@M5")
        self.assertEqual(alerty.autor(podany=None, slug=None, email="seweryn@dpakula.pl", maszyna_="M5"), "seweryn@M5")
        self.assertEqual(alerty.autor(podany="  agata@M1 ", slug="x", email=None, maszyna_="M5"), "agata@M1")
        self.assertEqual(alerty.autor(podany=None, slug=None, email=None, maszyna_="b5c3"), "b5c3")
        self.assertEqual(len(alerty.autor(podany="a" * 100, slug=None, email=None, maszyna_="m")), alerty.AUTOR_MAX)


class Cialo(unittest.TestCase):
    def _c(self, **kw):
        dane = dict(tytul="Dysk b5c3 91%", tresc=None, priorytet="high", autor_="seweryn@M5", zrodlo=None,
                    adresaci=[], ticket_id=None)
        dane.update(kw)
        return alerty.cialo(**dane)

    def test_tylko_znane_pola_i_bez_pustych(self):
        c = self._c()
        self.assertEqual(set(c), {"tytul", "autor", "adresaci", "priorytet"})
        c = self._c(tresc="  szczegóły ", zrodlo="disk-alert", ticket_id=TICKET, adresaci=[AGATA, AGATA])
        self.assertEqual(c["tresc"], "szczegóły")
        self.assertEqual(c["adresaci"], [AGATA])
        self.assertEqual(c["ticket_id"], TICKET)

    def test_walidacja(self):
        for kw in ({"tytul": "   "}, {"tytul": "x" * 201}, {"tresc": "y" * 7001},
                   {"priorytet": "pilne"}, {"adresaci": [str(i) for i in range(21)]}):
            with self.subTest(kw=list(kw)), self.assertRaises(alerty.ZleWejscie):
                self._c(**kw)

    def test_podsumowanie_z_odpowiedzi(self):
        self.assertFalse(alerty.podsumowanie({"priorytet": "high", "bloki": []}, 1)[0])
        ok, zdanie = alerty.podsumowanie({"priorytet": "high", "bloki": [{"id": "1"}, {"id": "2"}]}, 0)
        self.assertTrue(ok)
        self.assertIn("2 adresatów", zdanie)
        self.assertIn("z ustawień", zdanie)


class Polecenie(unittest.TestCase):
    def uruchom(self, argv, klient, *, stdin=""):
        wyj, bl = io.StringIO(), io.StringIO()
        konf = SimpleNamespace(adres="https://x", maszyna="M5")
        org = SimpleNamespace(agent_slug="k-general", uuid="org")
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=konf), \
                mock.patch.object(cli, "_klient_dla_zapisu", return_value=(klient, org)), \
                mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=({"id": TICKET}, "")), \
                mock.patch.object(sys, "stdin", io.StringIO(stdin)), \
                contextlib.redirect_stdout(wyj), contextlib.redirect_stderr(bl):
            kod = cli.main(argv)
        return kod, wyj.getvalue(), bl.getvalue()

    def test_stdin_sprawa_wpis_i_podpis(self):
        k = _Klient()
        kod, wyj, _ = self.uruchom(["alert", "SF-607", "--tytul", "Dysk b5c3 91%", "--priorytet", "high",
                                    "--tresc", "-", "--do", "agata@dpakula.pl", "--zrodlo", "disk-alert"],
                                   k, stdin="9,4 GB wolne\n")
        self.assertEqual(kod, 0, wyj)
        cialo = [w[1] for w in k.wolania if w[0] == "alert"][0]
        self.assertEqual(cialo["tresc"], "9,4 GB wolne")
        self.assertEqual(cialo["autor"], "k-general@M5")
        self.assertEqual(cialo["adresaci"], [AGATA])
        self.assertEqual(cialo["ticket_id"], TICKET)
        wpis = [w for w in k.wolania if w[0] == "wpis"][0]
        self.assertEqual(wpis[3], "internal")
        self.assertIn("Dysk b5c3 91%", wpis[2])
        self.assertIn("✓ alert high", wyj)
        # kolejność: alert przed wpisem (alert ważniejszy)
        self.assertLess([w[0] for w in k.wolania].index("alert"), [w[0] for w in k.wolania].index("wpis"))

    def test_nie_czlonek_kod_2_bez_alertu(self):
        k = _Klient()
        kod, _, bl = self.uruchom(["alert", "--tytul", "T", "--do", "obcy@example.com"], k)
        self.assertEqual(kod, 2)
        self.assertEqual(k.ile("alert"), 0)
        self.assertIn("nie jest członkiem", bl)

    def test_id_konta_bez_zapytania_o_czlonka(self):
        k = _Klient()
        kod, _, _ = self.uruchom(["alert", "--tytul", "T", "--do", DAMIAN_ID], k)
        self.assertEqual(kod, 0)
        self.assertEqual(k.ile("czlonek"), 0)

    def test_pusta_lista_blokow_to_porazka(self):
        k = _Klient(bloki=[])
        kod, wyj, _ = self.uruchom(["alert", "SF-607", "--tytul", "T"], k)
        self.assertEqual(kod, 3)
        self.assertIn("✗", wyj)
        self.assertEqual(k.ile("wpis"), 0)

    def test_blad_wpisu_kod_3_alert_zostaje(self):
        k = _Klient(blad_wpisu=BladAPI("500", kod=500))
        kod, _, bl = self.uruchom(["alert", "SF-607", "--tytul", "T"], k)
        self.assertEqual(kod, 3)
        self.assertEqual(k.ile("alert"), 1)
        self.assertIn("wpis na sprawie", bl)

    def test_bez_wpisu_i_bez_sprawy(self):
        k = _Klient()
        self.assertEqual(self.uruchom(["alert", "SF-607", "--tytul", "T", "--bez-wpisu"], k)[0], 0)
        self.assertEqual(k.ile("wpis"), 0)
        k2 = _Klient()
        self.assertEqual(self.uruchom(["alert", "--tytul", "T"], k2)[0], 0)
        self.assertNotIn("ticket_id", [w[1] for w in k2.wolania if w[0] == "alert"][0])
        self.assertEqual(k2.ile("wpis"), 0)

    def test_walidacja_przed_siecia(self):
        k = _Klient()
        kod, _, _ = self.uruchom(["alert", "--tytul", "x" * 201], k)
        self.assertEqual(kod, 2)
        self.assertEqual(k.wolania, [])

    def test_brak_odpowiedzi_sf_stan_nieznany_kod_3(self):
        """Timeout: SF mógł rozesłać drabinę — nie mówimy „nie wysłany” (czujka by ponowiła = drugi SMS)."""
        for blad in (BrakOdpowiedzi("timed out"), BladAPI("Gateway Timeout", kod=504)):
            with self.subTest(blad=type(blad).__name__, kod=blad.kod):
                k = _Klient(blad_alertu=blad)
                kod, _, bl = self.uruchom(["alert", "SF-607", "--tytul", "T"], k)
                self.assertEqual(kod, 3)
                self.assertIn("stan NIEZNANY", bl)
                self.assertNotIn("nie wysłany", bl)
                self.assertEqual(k.ile("wpis"), 0)

    def test_brak_polaczenia_nie_wyslany_kod_1(self):
        """SF nieosiągalny = żądanie nie doszło. Kod 3 kazałby czujce czekać na Konsolę, której nie ma."""
        k = _Klient(blad_alertu=BladAPI("nie mogę połączyć się z https://sales-forge.pl (Connection refused)"))
        kod, _, bl = self.uruchom(["alert", "SF-607", "--tytul", "T"], k)
        self.assertEqual(kod, 1)
        self.assertIn("nie wysłany", bl)

    def test_odrzucenie_sf_kod_1(self):
        k = _Klient(blad_alertu=BladAPI("eskalacja wyłączona", kod=422))
        kod, _, bl = self.uruchom(["alert", "--tytul", "T"], k)
        self.assertEqual(kod, 1)
        self.assertIn("eskalacja wyłączona", bl)


class _Wolny(http.server.BaseHTTPRequestHandler):
    """SF przyjął POST, odpowiedź nie zdążyła przed limitem czasu Kita."""
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.server.zatrzymaj.wait(5)

    def log_message(self, *_):
        pass


class _Zrywa(http.server.BaseHTTPRequestHandler):
    """SF przyjął POST i zerwał połączenie bez odpowiedzi (restart workera)."""
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.connection.shutdown(socket.SHUT_RDWR)

    def log_message(self, *_):
        pass


class Transport(unittest.TestCase):
    """Prawdziwy `Klient._wywolaj`: `urlopen` owija w URLError tylko wysyłkę, odczyt odpowiedzi rzuca surowo."""

    def _serwer(self, handler):
        srv = http.server.HTTPServer(("127.0.0.1", 0), handler)
        srv.zatrzymaj = threading.Event()
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.addCleanup(srv.zatrzymaj.set)
        return api.Klient(baza=f"http://127.0.0.1:{srv.server_port}", klucz="x")

    def test_po_wyslaniu_brak_odpowiedzi(self):
        for nazwa, handler in (("timeout odczytu", _Wolny), ("zerwanie po POST", _Zrywa)):
            with self.subTest(nazwa), mock.patch.object(api, "LIMIT_CZASU_S", 0.5):
                with self.assertRaises(BrakOdpowiedzi) as ctx:
                    self._serwer(handler).alert({"tytul": "T", "autor": "a@b", "adresaci": []})
                self.assertIsNone(ctx.exception.kod)
                self.assertIn("stan po stronie SF nieznany", str(ctx.exception))

    def test_odmowa_polaczenia_to_nie_brak_odpowiedzi(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()                                   # port wolny = nikt nie słucha = Connection refused
        with self.assertRaises(BladAPI) as ctx:
            api.Klient(baza=f"http://127.0.0.1:{port}", klucz="x").alert({"tytul": "T", "autor": "a", "adresaci": []})
        self.assertNotIsInstance(ctx.exception, BrakOdpowiedzi)
        self.assertIn("nie mogę połączyć się", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()

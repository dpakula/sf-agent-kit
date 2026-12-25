"""Tor SF-7 (ADVERTPR-1775, dosyłka 2 Damiana 25.12): decyzja = zadanie `kind=decide`.

v1.0.0 (25.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
═════════════
1. `zadania` bez sprawy → `GET /tasks?kind=&assignee_kind=&status=…` (jedna strona); ze sprawą filtr `kind`/`kto` w Kicie.
2. `zlec --decyzja` → blok ACTION (adresat: `--do` człowiek albo `--agent-slug` agent, opcje, rekomendacja), NIE
   `POST /tasks`; `--termin` → `PATCH /tasks/{id}` na zadaniu bloku; brak decydenta = kod 2; termin nieudany = kod 3.
3. Hak `wpis`: nagłówek „Decyzja …” w pierwszej linii → blok ACTION do siebie + zamknięcie (`closed`); pytanie, cytat,
   zwykły wpis i `--bez-decyzji` → nic; porażka haka = ostrzeżenie, wpis kod 0.
4. Pomoc § 10l.
"""
import contextlib
import io
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from sf_kit import cli, decyzje, przeglad
from sf_kit.api import BladAPI, Klient

SPRAWA = {"id": "t-9", "ticket_prefix": "ADVERTPR", "ticket_number": 9}
TOZ = SimpleNamespace(konto_id="u-ja", konto_email="ireneusz-localhost@dpakula.pl", konto_nazwa="ireneusz")


class TestNaglowek(unittest.TestCase):
    def test_rozpoznaje(self):
        for tekst, tytul in (("## Decyzja koordynatora: E144 wstrzymane\n\ntreść", "Decyzja koordynatora: E144 wstrzymane"),
                             ("**Decyzja Agaty — tor SF-7**\nreszta", "Decyzja Agaty — tor SF-7"),
                             ("\n\nDecyzja: wydanie po GO\n", "Decyzja: wydanie po GO")):
            with self.subTest(tekst=tekst):
                self.assertEqual(decyzje.naglowek_decyzji(tekst), tytul)

    def test_nie_rozpoznaje(self):
        for tekst in ("Decyzja?\nCzy wydajemy?", "> ## Decyzja klienta: tak", "## Sedno\nDecyzja: tak",
                      "## Decyzja", "Decyzja do podjęcia przez Damiana?", ""):
            with self.subTest(tekst=tekst):
                self.assertIsNone(decyzje.naglowek_decyzji(tekst))


class AtrapaKlienta:
    def __init__(self):
        self.wolania = []
        self.blok_pada = None
        self.termin_pada = None

    def zadania_organizacji(self, **kw):
        self.wolania.append(("org", kw))
        return {"total": 2, "items": [
            {"id": "z1", "title": "Decyzja #5: wydanie", "status": "completed", "kind": "decide", "assignee_kind": "human",
             "assignee_name": "Damian Pakuła", "ticket_ref": "ADVERTPR-9",
             "decyzja": {"numer": "#5", "status": "answered", "odpowiedz": "A: wydaj", "odpowiedziano_at": "2026-12-25T01:00",
                         "odpowiedzial": "Damian"}},
            {"id": "z2", "title": "Decyzja #6", "status": "queued", "kind": "decide", "assignee_kind": "agent",
             "assigned_agent_slug": "agata", "decyzja": None}]}

    def termin_zadania(self, task_id, deadline):
        self.wolania.append(("termin", task_id, deadline))
        if self.termin_pada:
            raise self.termin_pada
        return {}

    def zmien_blok(self, box_id, cialo):
        self.wolania.append(("zmien_blok", box_id, cialo))
        return {}

    def czlonek(self, email):
        return {"user_id": "u-damian"}


class ZAtrapa(unittest.TestCase):
    def setUp(self):
        self.kl = AtrapaKlienta()
        self.bloki = []
        kl = self.kl

        def zaloz_blok(klient, toz, **kw):
            self.bloki.append(kw)
            if kl.blok_pada:
                raise kl.blok_pada
            return {"id": "b-1", "numer": "#77", "converted_task_id": "z-77"}, True
        self.lata = [mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(konsola_adresat="")),
                     mock.patch.object(cli, "_klient", return_value=self.kl),
                     mock.patch.object(cli, "_klient_dla_zapisu", return_value=(self.kl, None)),
                     mock.patch.object(cli, "_tozsamosc", return_value=TOZ),
                     mock.patch.object(cli.konsola, "zaloz_blok", side_effect=zaloz_blok),
                     mock.patch.object(cli.koordynator, "flota", return_value=[]),
                     mock.patch.object(cli.koordynator, "znajdz_agenta",
                                       return_value=SimpleNamespace(slug="agata", user_id="u-agata"))]
        for l in self.lata:
            l.start()

    def tearDown(self):
        for l in self.lata:
            l.stop()

    def wolaj(self, funkcja, **pola):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = funkcja(SimpleNamespace(**pola))
        return kod, out.getvalue(), err.getvalue()


class TestZadaniaOrganizacji(ZAtrapa):
    def test_decide_ludzi(self):
        kod, out, _ = self.wolaj(cli.polecenie_zadania, sprawa=None, status=None, agent_slug=None, pelne=False,
                                 json=False, kind="decide", kto="human", limit=20)
        self.assertEqual(kod, 0)
        self.assertEqual(self.kl.wolania[0], ("org", {"kind": "decide", "kto": "human", "statusy": [], "limit": 20}))
        for fraza in ("Decyzje ludzi w Organizacji: 2", "Damian Pakuła (człowiek)", "blok #5 (answered)", "decyzja: A: wydaj"):
            self.assertIn(fraza, out)

    def test_json_niesie_kind_i_decyzje(self):
        kod, out, _ = self.wolaj(cli.polecenie_zadania, sprawa=None, status=None, agent_slug=None, pelne=False,
                                 json=True, kind="decide", kto=None, limit=50)
        d = json.loads(out)
        self.assertEqual((d["razem"], d["zadania"][0]["kind"], d["zadania"][0]["decyzja"]["numer"]), (2, "decide", "#5"))


class TestZlecDecyzja(ZAtrapa):
    def args(self, **kw):
        a = dict(tytul="Wydanie linii 0.25.14–23", sprawa="ADVERTPR-9", opis=None, tresc="Wydajemy?", priorytet="high",
                 termin=None, agent_slug=None, do="damian@example.pl", opcja=["A=Wydaj", "B=Czekaj"], rekomendowana="A",
                 json=False, decyzja=True)
        a.update(kw)
        return a

    def test_blok_action_do_czlowieka_z_opcjami_i_terminem(self):
        with mock.patch.object(cli, "_opis_z_wejscia", return_value="Wydajemy?"):
            kod, out, _ = self.wolaj(cli.polecenie_zlec, **self.args(termin="2099-01-02 10:00"))
        self.assertEqual(kod, 0)
        b = self.bloki[0]
        self.assertEqual((b["rodzaj"], b["adresat_id"], b["sprawa"], b["priorytet"], b["effort"]),
                         ("action", "u-damian", "ADVERTPR-9", "high", "decyzja"))
        self.assertEqual([o["klucz"] for o in b["opcje"]], ["A", "B"])
        self.assertTrue(b["opcje"][0]["rekomendowana"])
        self.assertEqual(self.kl.wolania[-1][:2], ("termin", "z-77"))
        self.assertTrue(self.kl.wolania[-1][2].startswith("2099-01-02T10:00"))
        self.assertIn("zadanie decide z-77", out)

    def test_agent_decydent(self):
        with mock.patch.object(cli, "_opis_z_wejscia", return_value="?"):
            self.wolaj(cli.polecenie_zlec, **self.args(do=None, agent_slug="agata"))
        self.assertEqual(self.bloki[0]["adresat_id"], "u-agata")

    def test_bez_decydenta_kod_2_bez_bloku(self):
        with mock.patch.object(cli, "_opis_z_wejscia", return_value="?"):
            kod, _, err = self.wolaj(cli.polecenie_zlec, **self.args(do=None, agent_slug=None))
        self.assertEqual((kod, self.bloki), (2, []))
        self.assertIn("decydenta", err)

    def test_termin_nieudany_kod_3(self):
        self.kl.termin_pada = BladAPI("422", kod=422)
        with mock.patch.object(cli, "_opis_z_wejscia", return_value="?"):
            kod, _, err = self.wolaj(cli.polecenie_zlec, **self.args(termin="2099-01-02"))
        self.assertEqual(kod, 3)
        self.assertIn("terminu NIE nadałem", err)


class TestHakWpisu(ZAtrapa):
    def hak(self, tresc):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            tytul = decyzje.naglowek_decyzji(tresc)
            if tytul:
                cli._decyzja_z_wpisu(self.kl, dict(SPRAWA), "t-9", "e-1", tytul, tresc)
        return tytul, err.getvalue()

    def test_naglowek_zaklada_i_zamyka_blok(self):
        tytul, err = self.hak("## Decyzja koordynatora: E144 wstrzymane\n\nUzasadnienie.")
        b = self.bloki[0]
        self.assertEqual((b["rodzaj"], b["adresat_id"], b["sprawa"], b["tytul"], b["bez_dedupu"]),
                         ("action", "u-ja", "t-9", "Decyzja koordynatora: E144 wstrzymane", True))
        self.assertIn("Źródło: wpis e-1 na ADVERTPR-9", b["tresc"])
        self.assertIn(("zmien_blok", "b-1", {"status": "closed"}), self.kl.wolania)
        self.assertIn("zadanie decide", err)

    def test_zwykly_wpis_i_pytanie_nic(self):
        for t in ("## Sedno\ncoś", "Decyzja?\nCzy?"):
            self.hak(t)
        self.assertEqual(self.bloki, [])

    def test_porazka_to_ostrzezenie(self):
        self.kl.blok_pada = BladAPI("403", kod=403)
        _, err = self.hak("## Decyzja: X")
        self.assertIn("NIE założyłem", err)
        self.assertNotIn(("zmien_blok", "b-1", {"status": "closed"}), self.kl.wolania)


class TestPolecenieWpisWolaHak(unittest.TestCase):
    """Integracja: `polecenie_wpis` po zapisie woła hak dla nagłówka „Decyzja …”, a z `--bez-decyzji` — nie."""

    def wolaj(self, tresc, bez=False):
        import argparse
        klient = mock.Mock()
        klient.wpis.return_value = {"id": "e9"}
        a = argparse.Namespace(sprawa="ADVERTPR-9", do=None, opis=None, tresc=tresc, zalacz=[], widocznosc="internal",
                               json=True, bez_decyzji=bez)
        with mock.patch.object(cli, "_klient_dla_zapisu", return_value=(klient, "")), \
                mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=(dict(SPRAWA), "")), \
                mock.patch.object(cli, "_ostrzez_o_szkicu"), \
                mock.patch.object(cli, "_decyzja_z_wpisu") as hak, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            kod = cli.polecenie_wpis(a)
        return kod, hak

    def test_naglowek_wola_hak_z_id_wpisu(self):
        kod, hak = self.wolaj("## Decyzja koordynatora: tak\nbo tak")
        self.assertEqual(kod, 0)
        self.assertEqual(hak.call_args.args[2:4], ("t-9", "e9"))
        self.assertEqual(hak.call_args.args[4], "Decyzja koordynatora: tak")

    def test_bez_decyzji_i_zwykly_wpis(self):
        self.assertFalse(self.wolaj("## Decyzja: tak", bez=True)[1].called)
        self.assertFalse(self.wolaj("Postęp: zrobione")[1].called)


class TestParserIWpis(unittest.TestCase):
    def test_wpis_ma_bez_decyzji_i_zlec_ma_decyzje(self):
        p = cli._parser() if hasattr(cli, "_parser") else None
        pomoc = io.StringIO()
        with contextlib.redirect_stdout(pomoc), self.assertRaises(SystemExit):
            cli.main(["wpis", "--help"])
        self.assertIn("--bez-decyzji", pomoc.getvalue())
        pomoc = io.StringIO()
        with contextlib.redirect_stdout(pomoc), self.assertRaises(SystemExit):
            cli.main(["zlec", "--help"])
        for f in ("--decyzja", "--opcja", "--rekomendowana", "--do"):
            self.assertIn(f, pomoc.getvalue())


class TestKlient(unittest.TestCase):
    def test_trasy(self):
        k = Klient.__new__(Klient)
        wolane = []
        k._wywolaj = lambda metoda, sciezka, **kw: wolane.append((metoda, sciezka, kw.get("cialo"))) or {}
        k.zadania_organizacji(kind="decide", kto="human", statusy=["queued", "on_hold"], limit=999)
        k.termin_zadania("z-1", "2099-01-01T12:00+01:00")
        self.assertEqual(wolane[0][:2], ("GET", "tasks?limit=200&offset=0&kind=decide&assignee_kind=human"
                                                "&status=queued&status=on_hold"))
        self.assertEqual(wolane[1], ("PATCH", "tasks/z-1", {"deadline": "2099-01-01T12:00+01:00"}))


class TestPomoc(unittest.TestCase):
    def test_10l(self):
        md = przeglad.czytaj_agent_md(Path(cli.__file__).resolve().parent.parent / "AGENT.md")
        tekst = " ".join("\n".join(tr for _, tr in przeglad.temat(md, "10l. Decyzje")).split())
        for fraza in ("**tylko z bloku ACTION konsoli**", "sf-kit zadania --kind decide", "sf-kit zlec --decyzja",
                      "`sf-kit wpis … --bez-decyzji`", "Nie ma osobnej encji"):
            self.assertIn(fraza, tekst, fraza)


if __name__ == "__main__":
    unittest.main()

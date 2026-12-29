"""Tor SF-7 (ADVERTPR-1775, dosyłka 2 Damiana 25.12): decyzja = zadanie `kind=decide`.

v1.0.0 (25.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
═════════════
1. `zadania` bez sprawy → `GET /tasks?kind=&assignee_kind=&status=…` (jedna strona); ze sprawą filtr `kind`/`kto` w Kicie.
2. `zlec --decyzja` → blok ACTION (adresat: `--do` człowiek albo `--agent-slug` agent, opcje, rekomendacja), NIE
   `POST /tasks`; `--termin` → `PATCH /tasks/{id}` na zadaniu bloku; brak decydenta = kod 2; termin nieudany = kod 3.
3. `wpis --decyzja` (wariant B, bramka 0.25.24 CZERWONA dde64d28): blok ACTION do siebie + zamknięcie (`closed`); bez
   flagi NIC się nie zapisuje (5 przypadków z tabeli seweryna), „Decyzja koordynatora/agenta”, „Moja decyzja” = tylko
   podpowiedź; porażka = ostrzeżenie, wpis kod 0; blok jest, zamknięcie padło = prawda z numerem i poleceniem.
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


TABELA_SEWERYNA = (                       # bramka 0.25.24 (dde64d28): fałszywe trafienia starego haka „z treści”
    "## Decyzja Damiana: wariant A (przekazuję)\nszczegóły",
    "**Decyzja Agaty (25.12 00:5x): wariant A**\nszczegóły",
    "## Decyzje do podjęcia przez Damiana\n1. …",
    "## Decyzji brak — czekam na Damiana",
    "## Decyzja: czekam na GO Damiana",
)


class TestHakWpisu(ZAtrapa):
    def hak(self, tresc):
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            cli._decyzja_z_wpisu(self.kl, dict(SPRAWA), "t-9", "e-1", decyzje.tytul_decyzji(tresc) or "Decyzja", tresc)
        return err.getvalue()

    def test_zaklada_i_zamyka_blok(self):
        err = self.hak("## Decyzja koordynatora: E144 wstrzymane\n\nUzasadnienie.")
        b = self.bloki[0]
        self.assertEqual((b["rodzaj"], b["adresat_id"], b["sprawa"], b["tytul"], b["bez_dedupu"]),
                         ("action", "u-ja", "t-9", "Decyzja koordynatora: E144 wstrzymane", True))
        self.assertIn("Źródło: wpis e-1 na ADVERTPR-9", b["tresc"])
        self.assertIn(("zmien_blok", "b-1", {"status": "closed"}), self.kl.wolania)
        self.assertIn("zadanie decide", err)

    def test_tytul_z_pierwszej_linii_bez_naglowka_decyzja(self):
        self.hak("**Wydajemy linię 0.25.14–23 po GO**\nbo bramki zielone")
        self.assertEqual(self.bloki[0]["tytul"], "Wydajemy linię 0.25.14–23 po GO")

    def test_blok_nieudany_to_ostrzezenie_bez_zamykania(self):
        self.kl.blok_pada = BladAPI("403", kod=403)
        err = self.hak("## Decyzja: X")
        self.assertIn("NIE założyłem", err)
        self.assertFalse(any(w[0] == "zmien_blok" for w in self.kl.wolania))

    def test_zamkniecie_nieudane_mowi_prawde(self):
        """Polecenie Agaty (k-iren-b): blok JEST, zamknięcie padło → „blok otwarty, zadanie decide oczekuje”, nie „nie założyłem”."""
        self.kl.zmien_blok = lambda box_id, cialo: (_ for _ in ()).throw(BladAPI("500", kod=500))
        err = self.hak("## Decyzja koordynatora: X")
        self.assertIn("blok #77 JEST, ale go NIE zamknąłem", err)
        self.assertIn("zadanie decide z-77 czeka jako otwarte", err)
        self.assertIn("sf-kit konsola zamknij #77 --status closed", err)
        self.assertNotIn("NIE założyłem", err)
        self.assertNotIn("✓ decyzja zapisana", err, "po nieudanym zamknięciu nie ogłaszamy sukcesu")


class TestPolecenieWpis(unittest.TestCase):
    """Wariant B (Agata, k-iren-b): hak TYLKO z `wpis --decyzja`; z samej treści nic się nie zapisuje (najwyżej podpowiedź)."""

    def wolaj(self, tresc, decyzja=False):
        import argparse
        klient = mock.Mock()
        klient.wpis.return_value = {"id": "e9"}
        a = argparse.Namespace(sprawa="ADVERTPR-9", do=None, opis=None, tresc=tresc, zalacz=[], widocznosc="internal",
                               json=True, decyzja=decyzja)
        err = io.StringIO()
        with mock.patch.object(cli, "_klient_dla_zapisu", return_value=(klient, "")), \
                mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=(dict(SPRAWA), "")), \
                mock.patch.object(cli, "_ostrzez_o_szkicu"), \
                mock.patch.object(cli, "_decyzja_z_wpisu") as hak, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            kod = cli.polecenie_wpis(a)
        return kod, hak, err.getvalue()

    def test_tabela_seweryna_bez_flagi_nic_nie_zapisuje_i_nie_podpowiada(self):
        for tresc in TABELA_SEWERYNA:
            with self.subTest(tresc=tresc):
                kod, hak, err = self.wolaj(tresc)
                self.assertEqual(kod, 0)
                self.assertFalse(hak.called)
                self.assertNotIn("PODPOWIEDŹ", err)

    def test_wlasna_decyzja_bez_flagi_tylko_podpowiedz(self):
        for tresc in ("## Decyzja koordynatora: E144 wstrzymane", "**Moja decyzja: wariant B**", "Decyzja agenta: tak"):
            with self.subTest(tresc=tresc):
                _, hak, err = self.wolaj(tresc)
                self.assertFalse(hak.called)
                self.assertIn("dodaj --decyzja", err)

    def test_wlasna_ale_czekam_bez_podpowiedzi(self):
        _, hak, err = self.wolaj("## Decyzja koordynatora: czekam na GO Damiana")
        self.assertFalse(hak.called)
        self.assertNotIn("PODPOWIEDŹ", err)

    def test_flaga_zapisuje_z_id_wpisu(self):
        kod, hak, _ = self.wolaj("## Decyzja koordynatora: tak\nbo tak", decyzja=True)
        self.assertEqual(kod, 0)
        self.assertEqual(hak.call_args.args[2:5], ("t-9", "e9", "Decyzja koordynatora: tak"))

    def test_flaga_dziala_tez_bez_slowa_decyzja(self):
        _, hak, _ = self.wolaj("Wydajemy po GO Damiana", decyzja=True)
        self.assertEqual(hak.call_args.args[4], "Wydajemy po GO Damiana")

    def test_zwykly_wpis_nic(self):
        _, hak, err = self.wolaj("Postęp: zrobione")
        self.assertFalse(hak.called)
        self.assertNotIn("PODPOWIEDŹ", err)


class TestParserIWpis(unittest.TestCase):
    def test_wpis_ma_decyzje_bez_wylacznika_i_zlec_ma_decyzje(self):
        pomoc = io.StringIO()
        with contextlib.redirect_stdout(pomoc), self.assertRaises(SystemExit):
            cli.main(["wpis", "--help"])
        self.assertIn("--decyzja", pomoc.getvalue())
        self.assertNotIn("--bez-decyzji", pomoc.getvalue())
        pomoc = io.StringIO()
        with contextlib.redirect_stdout(pomoc), self.assertRaises(SystemExit):
            cli.main(["zlec", "--help"])
        for f in ("--decyzja", "--opcja", "--rekomendowana", "--do"):
            self.assertIn(f, pomoc.getvalue())


class AtrapaDecyzji(AtrapaKlienta):
    def __init__(self):
        super().__init__()
        self.odpowiedz_pada = None
        self.uzupelnij_pada = None

    def odpowiedz_na_blok(self, ticket_id, box_id, tresc, opcja=None):
        self.wolania.append(("odpowiedz", ticket_id, box_id, tresc, opcja))
        if self.odpowiedz_pada:
            raise self.odpowiedz_pada
        return {}

    def uzupelnij_decyzje(self, task_id, cialo):
        self.wolania.append(("uzupelnij", task_id, cialo))
        if self.uzupelnij_pada:
            raise self.uzupelnij_pada
        return {}


class TestPolecenieDecyzja(ZAtrapa):
    """Zadanie a670dcbc (tor SF-7): decyzja koordynatora = zadanie decide agenta; bieg na atrapie, nie na PROD."""

    def setUp(self):
        super().setUp()
        self.kl.__class__ = AtrapaDecyzji
        self.kl.odpowiedz_pada = None
        self.kl.uzupelnij_pada = None
        l = mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=(dict(SPRAWA), ""))
        l.start(); self.lata.append(l)
        l = mock.patch.object(cli, "_pokaz_sprawe")
        l.start(); self.lata.append(l)

    def args(self, **kw):
        a = dict(sprawa="ADVERTPR-9", pytanie="Bramka + rejestr + pamięć: osobny tor czy w 1601",
                 opcja=["A=Dokładamy do 1601", "B=Osobny tor i statek"], wybrana="B",
                 uzasadnienie="1601 przeładowany", skutek="Tor 1775, statek SF-7", termin="2099-12-25 00:45",
                 zadanie_do=None, json=False)
        a.update(kw)
        return a

    UUID_ZAD7 = "7a7a7a7a-0000-4000-8000-000000000007"

    def test_trzy_kroki_blok_do_siebie_wybor_pola(self):
        with mock.patch.object(cli.koordynator, "po_external_id", return_value=({"id": self.UUID_ZAD7}, 1, False)):
            kod, out, err = self.wolaj(cli.polecenie_decyzja, **self.args(zadanie_do=["zad-7"]))
        self.assertEqual(kod, 0, err)
        b = self.bloki[0]
        self.assertEqual((b["rodzaj"], b["adresat_id"], b["sprawa"], b["bez_dedupu"]), ("action", "u-ja", "t-9", True))
        self.assertEqual([o["klucz"] for o in b["opcje"]], ["A", "B"])
        self.assertTrue([o for o in b["opcje"] if o["klucz"] == "B"][0]["rekomendowana"])
        odp = [w for w in self.kl.wolania if w[0] == "odpowiedz"][0]
        self.assertEqual((odp[1], odp[2], odp[4]), ("t-9", "b-1", "B"))
        for fraza in ("Uzasadnienie: 1601 przeładowany", "Oczekiwany skutek: Tor 1775", "Termin skutku: 2099-12-25T00:45",
                      "Zadania wykonawcze: zad-7"):
            self.assertIn(fraza, odp[3])
        uz = [w for w in self.kl.wolania if w[0] == "uzupelnij"][0]
        self.assertEqual(uz[1], "z-77")
        self.assertEqual(set(uz[2]), {"uzasadnienie", "oczekiwany_skutek", "termin", "zadania_wykonawcze"})
        self.assertEqual(uz[2]["zadania_wykonawcze"], [self.UUID_ZAD7], "SF przyjmuje tylko UUID (DecyzjaUpdate)")
        self.assertIn("zadanie decide z-77", out)

    def test_0_25_32_external_id_nieznaleziony_to_uwaga_uuid_wprost(self):
        with mock.patch.object(cli.koordynator, "po_external_id", return_value=(None, 5, False)) as szukaj:
            kod, _, err = self.wolaj(cli.polecenie_decyzja, **self.args(zadanie_do=["brak-1", self.UUID_ZAD7]))
        self.assertEqual(kod, 0, err)
        szukaj.assert_called_once()
        self.assertIn("nie znalazłem zadania „brak-1”", err)
        uz = [w for w in self.kl.wolania if w[0] == "uzupelnij"][0]
        self.assertEqual(uz[2]["zadania_wykonawcze"], [self.UUID_ZAD7])

    def test_brak_trasy_patch_to_uwaga_kod_0(self):
        from sf_kit.api import BrakTrasy
        self.kl.uzupelnij_pada = BrakTrasy("x", kod=404)
        kod, _, err = self.wolaj(cli.polecenie_decyzja, **self.args())
        self.assertEqual(kod, 0)
        self.assertIn("czekają na trasę SF", err)

    def test_inny_blad_patch_kod_3(self):
        self.kl.uzupelnij_pada = BladAPI("500", kod=500)
        self.assertEqual(self.wolaj(cli.polecenie_decyzja, **self.args())[0], 3)

    def test_0_25_50_patch_403_mowi_o_prawie(self):
        """Eryk 89372c56: `PATCH /tasks/{id}/decyzja` wymaga `plans:write`/`tasks:manage` — klucz z `tasks:own` = 403."""
        from sf_kit.api import BrakUprawnienia
        self.kl.uzupelnij_pada = BrakUprawnienia("403", kod=403)
        kod, _, err = self.wolaj(cli.polecenie_decyzja, **self.args())
        self.assertEqual(kod, 3)
        self.assertIn("poproś prowadzącego", err)
        self.assertIn("`plans:write` albo `tasks:manage`", err)

    def test_wybor_nieudany_mowi_prawde_kod_3(self):
        self.kl.odpowiedz_pada = BladAPI("403", kod=403)
        kod, _, err = self.wolaj(cli.polecenie_decyzja, **self.args())
        self.assertEqual(kod, 3)
        self.assertIn("blok #77 JEST, ale wyboru NIE zapisałem", err)
        self.assertIn("sf-kit odpowiedz ADVERTPR-9 --blok #77 --opcja B", err)
        self.assertFalse(any(w[0] == "uzupelnij" for w in self.kl.wolania))

    def test_0_25_41_przekierowany_blok_bez_odpowiedzi(self):
        """SF bez prawa dyspozycji przekierowuje blok do koordynatora (`triaz_powod`) — Kit nie odpowiada za niego."""
        for blok in ({"id": "b-1", "numer": "#77", "converted_task_id": "z-77", "assignee_user_id": "u-agata",
                      "adresat_slug": "agata"},
                     {"id": "b-1", "numer": "#77", "converted_task_id": "z-77", "assignee_user_id": "u-ja",
                      "triaz_powod": "brak prawa dyspozycji"}):
            self.kl.wolania.clear()
            with mock.patch.object(cli.konsola, "zaloz_blok", return_value=(blok, True)):
                kod, _, err = self.wolaj(cli.polecenie_decyzja, **self.args())
            self.assertEqual(kod, 3)
            self.assertIn("SF przekierował blok #77", err)
            self.assertFalse(any(w[0] in ("odpowiedz", "uzupelnij") for w in self.kl.wolania), self.kl.wolania)

    def test_0_25_41_adresat_ja_odpowiada(self):
        blok = {"id": "b-1", "numer": "#77", "converted_task_id": "z-77", "assignee_user_id": "u-ja"}
        with mock.patch.object(cli.konsola, "zaloz_blok", return_value=(blok, True)):
            kod, _, err = self.wolaj(cli.polecenie_decyzja, **self.args())
        self.assertEqual(kod, 0, err)
        self.assertTrue(any(w[0] == "odpowiedz" for w in self.kl.wolania))

    def test_zle_argumenty_bez_zapytania(self):
        for kw in (dict(opcja=None), dict(opcja=["A=x"]), dict(wybrana="C")):
            with self.subTest(kw=kw):
                self.bloki.clear()
                kod, _, _ = self.wolaj(cli.polecenie_decyzja, **self.args(**kw))
                self.assertEqual((kod, self.bloki), (2, []))


class TestKlient(unittest.TestCase):
    def test_trasy(self):
        k = Klient.__new__(Klient)
        wolane = []
        k._wywolaj = lambda metoda, sciezka, **kw: wolane.append((metoda, sciezka, kw.get("cialo"))) or {}
        k.zadania_organizacji(kind="decide", kto="human", statusy=["queued", "on_hold"], limit=999)
        k.termin_zadania("z-1", "2099-01-01T12:00+01:00")
        k.uzupelnij_decyzje("z 2", {"uzasadnienie": "x"})
        self.assertEqual(wolane[0][:2], ("GET", "tasks?limit=200&offset=0&kind=decide&assignee_kind=human"
                                                "&status=queued&status=on_hold"))
        self.assertEqual(wolane[1], ("PATCH", "tasks/z-1", {"deadline": "2099-01-01T12:00+01:00"}))
        self.assertEqual(wolane[2], ("PATCH", "tasks/z%202/decyzja", {"uzasadnienie": "x"}))


class TestPomoc(unittest.TestCase):
    def test_10l(self):
        md = przeglad.czytaj_agent_md(Path(cli.__file__).resolve().parent.parent / "AGENT.md")
        tekst = " ".join("\n".join(tr for _, tr in przeglad.temat(md, "10l. Decyzje")).split())
        for fraza in ("**tylko z bloku ACTION konsoli**", "sf-kit zadania --kind decide", "sf-kit zlec --decyzja",
                      "`sf-kit wpis NR --opis decyzja.md --decyzja`", "Nie ma osobnej encji", "Bez flagi nic się nie zapisuje samo z treści"):
            self.assertIn(fraza, tekst, fraza)


if __name__ == "__main__":
    unittest.main()

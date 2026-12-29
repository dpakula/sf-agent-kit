"""Dziennik audytu wydań Kita (`sf-kit wydania`) i GO wydania jako zadanie decide (`--sprawdz-go`) — ADVERTPR-1601.

v1.2.0 (26.12.2026) - Kit 0.25.53: zasady zgody wg bramki 4bd124f0 (lista kont w całości, autor, najnowsza decyzja, bramka
  zielona, uprawnienia ≠ „nie” = lista uprawnień), publiczne pliki bez nazw organizacji wydającej, klucz przez `-H @-`.
v1.1.0 (26.12.2026) - Kit 0.25.52: dziennik poza paczką, `--sprawdz-go`, skrypty wydania, strażnik dziennika (gdy `SF_KIT_WYDANIA`).
v1.0.0 (26.12.2026) - APro Agents / ireneusz-localhost · Kit 0.25.51

CZEGO PILNUJĘ
1. Paczka Kita NIE zawiera dziennika (`WYDANIA.md`), `CHANGELOG.md` ani notatek `uruchamianie/WYDANIE-*.md` (0.25.56) —
   jedyny plik zmian to `ZMIANY.md`.
2. Parser: `## X.Y.Z` + `- pole: wartość`; inny nagłówek `##` kończy rekord.
3. `sprawdz_go`: 0 = zakończone zadanie decide z SHA w tytule i „Wybór: … — GO”; 2 = brak rekordu w dzienniku / brak GO /
   wybór STOP / decyzja niezakończona; 3 = rekord z „uprawnienia agentów w SF: tak” bez GO od konta Damiana.
4. CLI: lista z dziennika (ścieżka z env/konfiguracji), bez dziennika = ZMIANY.md (kod 0), `--sprawdz-go` bez dziennika = 2;
   `--sprawdz-go` czyta zadania decide sprawy Kita przez atrapę (nic nie idzie do SF ani pęku).
5. Skrypty `uruchamianie/wydaj.sh` i `ustaw-wersje.sh`: składnia bash, wołają `--sprawdz-go` kodem z wydawanego SHA,
   STOP przy kodzie ≠ 0.
6. Strażnik dziennika floty (gdy `SF_KIT_WYDANIA` wskazuje plik): rekord dla bieżącej `WERSJA` z kompletem pól; rekordy
   „wydane” mają niepuste GO; brak wartości kluczy.
"""
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import WERSJA, cli, wydania  # noqa: E402

KORZEN = Path(__file__).resolve().parents[1]
SHA = "185c84b0000000000000000000000000000000aa"

DZIENNIK = f"""# Dziennik
## 0.25.52
- status: czeka na bramkę
- commit: {SHA}
- data commitu wydania: 2026-12-26 22:00 CET
- zakres: GO jako zadanie decide
- uprawnienia agentów w SF: nie
- bramka: seweryn-watcher ZIELONA, wpis 1234abcd
- testy: brak danych
- GO: brak
- maszyny: —
- cofnięcie: 0.25.50
- cofnięcia: brak
## 0.25.53
- status: czeka na bramkę
- commit: 999aaaa111
- data commitu wydania: 2026-12-27
- zakres: nowe nadania dla agentów
- uprawnienia agentów w SF: tak (nowe nadanie `tasks:manage`)
- bramka: ZIELONA, wpis 5678
- testy: —
- GO: —
- maszyny: —
- cofnięcie: —
- cofnięcia: brak
## Inny nagłówek
- status: obce
"""


KOORD = "koordynator@firma.pl"
SZEF = "szef@firma.pl"


def decyzja(sha=SHA, wybor="A — GO", status="completed", kto=f"api:{KOORD}", tytul=None, kiedy="2026-12-26T21:00Z",
            ident="z-go"):
    return {"id": ident, "kind": "decide", "status": status, "title": tytul or f"GO: wydanie Kita 0.25.52 @ {sha[:7]}",
            "decyzja": {"numer": 3500, "status": "answered", "odpowiedzial": kto, "odpowiedziano_at": kiedy,
                        "odpowiedz": f"Wybór: {wybor}\n\nUzasadnienie: bramka 1234abcd ZIELONA, uprawnienia: nie"}}


class TestPaczkaIParser(unittest.TestCase):
    def test_paczka_bez_dziennika_changelog_i_notatek(self):
        self.assertFalse((KORZEN / "WYDANIA.md").exists(), "dziennik wewnętrzny nie może być w paczce Kita (klienci)")
        self.assertFalse((KORZEN / "CHANGELOG.md").exists(), "decyzja A (26.12): CHANGELOG.md poza paczką")
        self.assertEqual(sorted(p.name for p in (KORZEN / "uruchamianie").glob("WYDANIE-*.md")), [],
                         "decyzja A (26.12): notatki wydań poza paczką (repo floty)")
        self.assertTrue((KORZEN / "ZMIANY.md").exists())

    def test_parser(self):
        r = wydania.czytaj(DZIENNIK)
        self.assertEqual([x["wersja"] for x in r], ["0.25.52", "0.25.53"])
        self.assertNotIn("obce", json.dumps(r, ensure_ascii=False))




class TestSprawdzGo(unittest.TestCase):
    R = wydania.czytaj(DZIENNIK)

    def go(self, sha=SHA, zadania=None, **kw):
        kw.setdefault("konta_go", KOORD)
        return wydania.sprawdz_go(sha, [decyzja()] if zadania is None else zadania, self.R, **kw)

    def test_go_jest(self):
        kod, opis, z = self.go()
        self.assertEqual(kod, 0, opis)
        self.assertIn(f"zadanie decide z-go (blok #3500, {KOORD}", opis)

    def test_brak(self):
        for zad, dlaczego in (([], "brak zadań"), ([decyzja(wybor="B — STOP")], "STOP"),
                              ([decyzja(status="queued")], "niezakończona"),
                              ([decyzja(tytul="GO: wydanie Kita 0.25.52 @ 1234567")], "inny SHA")):
            self.assertEqual(self.go(zadania=zad)[0], 2, dlaczego)

    # ── tabela bramki 4bd124f0 ──
    def test_autor_nie_daje_sobie_zgody(self):
        self.assertEqual(self.go(konta_go=f"{KOORD},autor@firma.pl", zadania=[decyzja(kto="api:autor@firma.pl")],
                                 autor="autor@firma.pl")[0], 2)

    def test_zgoda_bez_osoby(self):
        kod, opis, _ = self.go(zadania=[decyzja(kto="")])
        self.assertEqual(kod, 2)
        self.assertIn("bez wskazanej osoby", opis)

    def test_najnowsza_decyzja_decyduje(self):
        go = decyzja(kiedy="2026-12-26T21:00Z", ident="z1")
        stop = decyzja(wybor="B — STOP", kiedy="2026-12-26T21:30Z", ident="z2")
        self.assertEqual(self.go(zadania=[go, stop])[0], 2)
        self.assertEqual(self.go(zadania=[stop, decyzja(kiedy="2026-12-26T22:00Z", ident="z3")])[0], 0)

    def test_bramka_nie_zielona(self):
        r = wydania.czytaj(DZIENNIK.replace("seweryn-watcher ZIELONA, wpis 1234abcd", "seweryn-watcher DO POPRAWKI, wpis x"))
        self.assertEqual(wydania.sprawdz_go(SHA, [decyzja()], r, konta_go=KOORD)[0], 2)

    def test_uprawnienia_brak_danych_albo_puste_wymaga_listy(self):
        for wartosc in ("brak danych", ""):
            r = wydania.czytaj(DZIENNIK.replace("- uprawnienia agentów w SF: nie", f"- uprawnienia agentów w SF: {wartosc}", 1))
            self.assertEqual(wydania.sprawdz_go(SHA, [decyzja()], r, konta_go=KOORD)[0], 3, repr(wartosc))

    def test_konto_porownywane_w_calosci(self):
        sha = "999aaaa111"
        z = decyzja(sha=sha, kto="api:nie-szef-agent@x.pl")
        self.assertEqual(self.go(sha, [z], konta_uprawnien="szef")[0], 3, "fragment „szef” nie wystarcza")
        self.assertEqual(self.go(sha, [decyzja(sha=sha, kto=f"api:{SZEF}")], konta_uprawnien=SZEF)[0], 0)

    def test_spoza_listy_go(self):
        self.assertEqual(self.go(zadania=[decyzja(kto="api:ktos@x.pl")])[0], 2)
        self.assertEqual(self.go(konta_go="")[0], 2, "pusta lista = brak zgody")

    def test_brak_rekordu_w_dzienniku(self):
        kod, opis, _ = wydania.sprawdz_go("deadbeefcafe", [decyzja(sha="deadbeefcafe")], self.R, konta_go=KOORD)
        self.assertEqual(kod, 2)
        self.assertIn("brak rekordu", opis)

    def test_pole_sf7_wybrana_z_etykieta_z_odpowiedzi(self):
        z = decyzja()
        z["decyzja"]["wybrana"] = "A"
        self.assertEqual(self.go(zadania=[z])[0], 0)


class TestPolecenie(unittest.TestCase):
    def setUp(self):
        self.kat = tempfile.TemporaryDirectory()
        self.plik = Path(self.kat.name) / "WYDANIA.md"
        self.plik.write_text(DZIENNIK, encoding="utf-8")

    def tearDown(self):
        self.kat.cleanup()

    def _wolaj(self, argv, env=None, klient=None):
        out, err = io.StringIO(), io.StringIO()
        konf = SimpleNamespace(wydania_dziennik="", wydania_sprawa="ADVERTPR-1601", wydania_konta_go=KOORD,
                               wydania_konta_uprawnien="")
        latki = [mock.patch.dict(os.environ, env or {}, clear=False),
                 mock.patch.object(cli.konfiguracja, "wczytaj_jesli_jest", return_value=konf),
                 mock.patch.object(cli.konfiguracja, "wczytaj", return_value=konf)]
        if klient is not None:
            latki += [mock.patch.object(cli, "_klient_i_organizacja", return_value=(klient, SimpleNamespace(slug="advertpro-co"))),
                      mock.patch.object(cli.asystent, "znajdz_sprawe", return_value={"id": "t-1601"})]
        for l in latki:
            l.start()
        try:
            with redirect_stdout(out), redirect_stderr(err):
                args = cli.zbuduj_parser().parse_args(argv)
                kod = args.funkcja(args)
        finally:
            for l in latki:
                l.stop()
        return kod, out.getvalue(), err.getvalue()

    def test_lista_z_dziennika_floty(self):
        kod, out, _ = self._wolaj(["wydania", "--ile", "1"], env={"SF_KIT_WYDANIA": str(self.plik)})
        self.assertEqual(kod, 0)
        self.assertIn("0.25.52", out)
        self.assertNotIn("0.25.53", out)

    def test_bez_dziennika_changelog(self):
        kod, out, _ = self._wolaj(["wydania"], env={"SF_KIT_WYDANIA": str(Path(self.kat.name) / "brak.md")})
        self.assertEqual(kod, 0)
        self.assertIn("Wydania Kita (ZMIANY.md", out)
        self.assertIn(WERSJA, out)

    def test_sprawdz_go_przez_atrape(self):
        class SF:
            def zadania_sprawy(self, tid):
                return [{"id": "z-go", "kind": "decide", "title": f"GO: wydanie Kita 0.25.52 @ {SHA[:7]}"},
                        {"id": "z-inne", "kind": "do", "title": "inne"}]

            def zadanie(self, ident):
                return decyzja()
        kod, out, _ = self._wolaj(["wydania", "--sprawdz-go", SHA], env={"SF_KIT_WYDANIA": str(self.plik)}, klient=SF())
        self.assertEqual(kod, 0)
        self.assertIn("GO: zadanie decide z-go", out)

    def test_sprawdz_go_bez_dziennika_kod_2(self):
        kod, _, err = self._wolaj(["wydania", "--sprawdz-go", SHA], env={"SF_KIT_WYDANIA": str(Path(self.kat.name) / "x")})
        self.assertEqual(kod, 2)
        self.assertIn("Bez dziennika nie ma zgody", err)


class TestSkrypty(unittest.TestCase):
    def test_skladnia_i_sprawdzenie_go(self):
        for nazwa in ("wydaj.sh", "ustaw-wersje.sh"):
            sciezka = KORZEN / "uruchamianie" / nazwa
            self.assertEqual(subprocess.run(["bash", "-n", str(sciezka)], capture_output=True).returncode, 0, nazwa)
            tresc = sciezka.read_text(encoding="utf-8")
            self.assertIn('wydania --sprawdz-go "$SHA"', tresc, nazwa)
            self.assertIn('worktree add -q --detach "$DRZEWO" "$SHA"', tresc, f"{nazwa}: GO kodem z wydawanego SHA")
            self.assertIn("STOP", tresc)
            self.assertIn('--autor', tresc, f"{nazwa}: autor nie zatwierdza sam siebie")

    def test_tag_sam_numer_i_klucz_przez_stdin(self):
        wydaj = (KORZEN / "uruchamianie" / "wydaj.sh").read_text(encoding="utf-8")
        self.assertIn('-m "SF Agent Kit $WERSJA"', wydaj)
        self.assertNotIn("$GO\"", wydaj.split("git tag", 1)[1].split("\n", 1)[0])
        ogl = (KORZEN / "uruchamianie" / "ustaw-wersje.sh").read_text(encoding="utf-8")
        self.assertIn("-H @-", ogl)
        self.assertNotIn('-H "Authorization: Bearer', ogl, "klucz nie może być w argumentach curl (widać go w ps)")


class TestZmianyWPaczce(unittest.TestCase):
    """Decyzja koordynatora (wariant A): w paczce krótki `ZMIANY.md` — wersja, data, zakres, jak cofnąć; bez nazw osób,
    serwerów i wersji niewydanych. Pełny dziennik — poza paczką."""

    TEKST = (KORZEN / "ZMIANY.md").read_text(encoding="utf-8")
    REK = wydania.czytaj(TEKST)

    def test_komplet_pol_i_wpis_biezacej_wersji(self):
        self.assertEqual(self.REK[0]["wersja"], WERSJA, "ZMIANY.md: pierwszy wpis = bieżąca WERSJA")
        for r in self.REK:
            for pole in ("data", "zakres", "jak cofnąć"):
                self.assertTrue(r.get(pole), (r["wersja"], pole))

    def test_cofniecie_tylko_do_wydanej_wersji(self):
        """Watcher 180b6fcf: „jak cofnąć: do X” — X musi być w tym pliku WYDANA (konkretna data, nie „dzień tagu”) albo
        starsza od wszystkich wpisów (wydana wcześniej). Inaczej instalator dostałby tag, którego nie ma (404)."""
        def wersja(v):
            return tuple(int(x) for x in v.split("."))
        wydane = {r["wersja"] for r in self.REK if re.match(r"^\d{4}-\d{2}-\d{2}$", r.get("data", ""))}
        najstarszy = min(wersja(r["wersja"]) for r in self.REK)
        for r in self.REK:
            m = re.search(r"do (\d+\.\d+\.\d+)", r.get("jak cofnąć", ""))
            self.assertIsNotNone(m, r["wersja"])
            cel = m.group(1)
            self.assertTrue(cel in wydane or wersja(cel) < najstarszy, f"{r['wersja']}: cofnięcie do {cel}, które nie jest wydane")
            self.assertIn(f"SF_KIT_REF=v{cel}", r["jak cofnąć"], r["wersja"])

    def test_bez_wewnetrznych_sladow(self):
        for wzor in (r"@dpakula\.pl", r"sk_live", r"\bbramk", r"\bwatcher", r"kandydat", r"odrzuc", r"DO POPRAWKI",
                     r"\bGO\b.*(koordynator|Damian)", r"ADVERTPR-", r"\[[0-9a-f]{8}\]"):
            self.assertIsNone(re.search(wzor, self.TEKST, re.I), wzor)

    @unittest.skipUnless(os.environ.get("SF_KIT_FLOTA_REJESTR"), "nazwy floty: ustaw SF_KIT_FLOTA_REJESTR (agents.json)")
    def test_bez_nazw_floty_z_rejestru(self):
        """ZMIANY.md oraz — gdyby wróciły — CHANGELOG.md i uruchamianie/WYDANIE-*.md (decyzja A, 26.12)."""
        rejestr = json.loads(Path(os.environ["SF_KIT_FLOTA_REJESTR"]).read_text(encoding="utf-8"))
        agenci = rejestr.get("agents", rejestr) if isinstance(rejestr, dict) else rejestr
        nazwy = set()
        for a in agenci:
            for pole in ("id", "name", "maszyna", "maszyna_docelowa", "hostname", "tmux_session"):
                v = str(a.get(pole) or "").strip()
                if v:
                    nazwy.add(v.lower())
                    nazwy.add(v.split("-")[0].lower())
        # zwykłe słowa / nazwy produktów, które przypadkiem są też tokenami rejestru — nie są nazwami floty
        pospolite = {"localhost", "local", "brak", "kimi", "vps"}
        pliki = [KORZEN / "ZMIANY.md", KORZEN / "AGENT.md", KORZEN / "CHANGELOG.md",
                 *(KORZEN / "uruchamianie").glob("WYDANIE-*.md")]
        for plik in (p for p in pliki if p.exists()):
            tekst = plik.read_text(encoding="utf-8")
            for n in sorted(x for x in nazwy if len(x) >= 2 and x not in pospolite):
                self.assertIsNone(re.search(rf"(?<![\w.-]){re.escape(n)}(?![\w-])", tekst, re.I), f"{plik.name}: {n}")

    def test_paczka_bez_pelnego_dziennika(self):
        self.assertFalse((KORZEN / "WYDANIA.md").exists())


class TestAgentMdBezSladowFloty(unittest.TestCase):
    """0.25.57 (bramka 20507a7f): AGENT.md czyta klient i jego asystent — bez adresów floty, numerów spraw i opisu
    naszego serwera. Nazwy osób/agentów sprawdza test z rejestrem (`SF_KIT_FLOTA_REJESTR`)."""

    def test_bez_adresow_numerow_i_infrastruktury(self):
        tekst = (KORZEN / "AGENT.md").read_text(encoding="utf-8")
        for wzor in (r"@dpakula\.pl", r"\bADVERTPR-\d", r"\bSF-\d+\b", r"/etc/salesforge", r"127\.0\.0\.1", r"\bnginx\b",
                     r"\bb5c3\b", r"\b98a0\b"):
            self.assertIsNone(re.search(wzor, tekst), wzor)


class TestPelneSlowa(unittest.TestCase):
    """Uwaga watchera e1a34f6d: „nie sprawdzono”, „nie wiadomo” ≠ „nie”; „NIEZIELONA” ≠ „ZIELONA”."""

    def test_uprawnienia(self):
        for t, wymaga in (("nie", False), ("nie (tylko odczyt)", False), ("Nie, tylko odczyt", False),
                          ("nie sprawdzono", True), ("nie wiadomo", True), ("niejasne", True), ("brak danych", True),
                          ("", True), ("tak", True)):
            self.assertEqual(wydania.wymaga_uprawnien({"uprawnienia agentów w SF": t}), wymaga, t)

    def test_bramka(self):
        for t, zielona in (("seweryn-watcher ZIELONA, wpis x", True), ("ZIELONY", True), ("NIEZIELONA", False),
                           ("zielona? DO POPRAWKI", False), ("brak danych", False)):
            self.assertEqual(wydania.bramka_zielona({"bramka": t}), zielona, t)


class TestPubliczneBezNazwOrganizacji(unittest.TestCase):
    """Repo Kita jest publiczne: nowe pliki zgody/dziennika nie niosą imion ani obiegu zgód organizacji wydającej."""

    def test_brak_imion(self):
        agent = (KORZEN / "AGENT.md").read_text(encoding="utf-8")
        sekcja = agent[agent.index("### 10q."):agent.index("## Polecenia w Claude Code")]
        for plik, tresc in (("10q", sekcja), *[(n, (KORZEN / n).read_text(encoding="utf-8")) for n in (
                "sf_kit/wydania.py", "uruchamianie/wydaj.sh", "uruchamianie/ustaw-wersje.sh")]):
            for imie in ("agata", "damian", "seweryn", "ireneusz"):
                if imie == "ireneusz" and plik != "10q":
                    continue                                       # podpis autora w nagłówku pliku
                self.assertNotIn(imie, tresc.lower(), f"{plik}: {imie}")


@unittest.skipUnless(os.environ.get("SF_KIT_WYDANIA"), "strażnik dziennika floty: ustaw SF_KIT_WYDANIA (repo floty)")
class TestStraznikDziennikaFloty(unittest.TestCase):
    def setUp(self):
        self.tekst = Path(os.environ["SF_KIT_WYDANIA"]).read_text(encoding="utf-8")
        self.rekordy = wydania.czytaj(self.tekst)

    def test_rekord_dla_biezacej_wersji(self):
        r = [x for x in self.rekordy if x["wersja"] == WERSJA]
        self.assertEqual(len(r), 1, f"dziennik floty nie ma rekordu dla {WERSJA}")
        self.assertEqual(wydania.brakujace_pola(r[0]), [])

    def test_wydane_maja_go(self):
        for r in self.rekordy:
            if r.get("status", "").startswith("wydane"):
                self.assertFalse(r.get("GO", "").lower().startswith(("brak", "—")), r["wersja"])

    def test_bez_wartosci_kluczy(self):
        for wzor in (r"sk_live_\w+", r"\bsk_[A-Za-z0-9]{8,}", r"Bearer\s+\S{8,}"):
            self.assertIsNone(re.search(wzor, self.tekst), wzor)


if __name__ == "__main__":
    unittest.main()

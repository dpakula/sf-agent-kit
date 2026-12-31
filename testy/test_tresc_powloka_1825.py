"""ADVERTPR-1825 — treść wpisu „zjedzona” przez powłokę (heredoc <<EOF bez cudzysłowu, "$(…)"): Kit wyłapuje dziury.

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost · Przykłady zmyślone, w stylu wpisów floty (repo publiczne).

CZEGO PILNUJĘ
═════════════
1. Prawdziwy przebieg bash: treść z backtickami przepuszczona przez `"$(cat <<EOF …)"` → ślady wykryte; ta sama treść
   z `<<'EOF'` → czysto. (Polecenia w próbie nieszkodliwe: nieistniejące albo `echo`.)
2. Zwykłe wpisy (bloki kodu, tabele, wcięcia, `backup()`, pogrubienia obok siebie, godziny, nawiasy, listy) → ZERO śladów.
   Pomiar 31.12 na 2134 prawdziwych wpisach 4 spraw floty: 0 trafień; te same wpisy „zjedzone”: 96 % wykrytych.
3. Te same wpisy „zjedzone” (backticki z zawartością usunięte jak przez powłokę) → wykryte.
4. `sprawdz`: `--tak` = ostrzeżenie na stderr i zapis; terminal = pytanie [t/N]; bez terminala = `TrescZPowloki`.
5. `nawyki.tresc` (każde polecenie z treścią): ślady → `ZleWejscie` (kod 2, nic nie wysłane), z `--tak` przechodzi.
6. `--tak` jest przy poleceniach z treścią (wpis, zlec, nowa-sprawa, odpowiedz, poczta odpowiedz, konsola blok), nie przy
   `sprawa --wpis ID` ani `readme --tresc`; `_uruchom` przenosi go do `powloka.OPCJE`.
7. AGENT.md: temat „Treść wpisu”, zero przykładów `--tresc "…"` przy wpis/zlec/nowa-sprawa/odpowiedz/konsola/krok/tura,
   zero `<<EOF` bez apostrofów i `$(cat`.
"""
import io
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from sf_kit import cli, nawyki, powloka

ZWYKLE = [
    "## Bramka 1234, czujka 1.2.0 `5ad04abe`: ZIELONA · @agent-a @koordynator\n\n## Sedno\n- **Wzorzec łapie to, co ma.** "
    "Gołe „do N” nie działa, tak jak miało być.\n- **Łatka je zostawia.** Zwykłe dopiski idą razem z główną prośbą.",
    "**Polecenie dla Ciebie (zamyka 4 pozycje):**\n```\ncd /tmp/narzedzie\npython3 sprzatanie.py --tsv a.tsv            "
    "# podgląd\npython3 sprzatanie.py --tsv a.tsv --wykonaj  # zamknięcie\n```\n- Przy okazji: grupy 1–2 są zamknięte.",
    "| Dopisek | Główna | O co prosi |\n|---|---|---|\n| **5409534** (1816, PE) | 5409330 | decyzja o mailach  |\n"
    "| 4581431 | 4581430 | rotacja klucza |",
    "Kopia przez backup(), stan bloków odczytany Kitem (35 otwartych, 103 zamknięte). Testy **19/19**, mutanty **14/14**.",
    "Przebieg ruszył o **04:04**, a krok czujki jest w nim **za** `tic.sh`. O 04:11 trwał już 5 min.",
    "- Testy na M1: stdin **15/15**, bramka **7/7**, przepięcie **12/12**.\n- **Wywołanie `x` daje kod 0.**",
    "Pliki:\n    tic.sh  (wersja z M5)\n    czujka.py  1.2.0\nKoniec listy.",
    "Decyzja (Agata, 25.12 19:4x): wariant A (blok-ab.md; f45dac99, 65d3ce92) · bez zmian w SF.",
    "Odpowiedź: tak — `--sucho` niczego nie zapisuje, a `` `--wykonaj` `` zamyka pozycje. Szczegóły w ``x ` y``.",
    "Wynik: 0 = GO, 2 = brak, 3 = potrzebny człowiek. Bez kodu 0 nic nie wyjdzie (zob. `wydaj.sh` 1.7.0).",
    "Plan:\n1. Kopia 1.1.0;\n2. Podmiana dwóch plików (`cp` + `mv`), gdy czujka nie biegnie;\n3. md5 żywego = gałąź.",
    "Zdanie: hasła nie podaję, dostęp jest w sejfie. Kontakt: jan@example.com (dział IT).",
    "**Sedno:** proszę o bramkę gałęzi `praca/x` @ **1ec4991** (nad `main` fdf3c19). Nic nie jest wydane.",
    "Linki: https://example.com/a?b=1 oraz [opis](https://example.com/c). Termin: 02.01, godz. 10:00.",
    "Wpis jest tu: https://sf.example/tickets/abc?org=xyz . Przy okazji: druga sprawa odczytana.",
    "Tabela w kodzie:\n```text\nkolumna   wartość\nA         1\n```\nOK.",
]


def zjedz(t: str) -> str:
    """Jak `"$(cat <<EOF …)"`: każda para ` … ` → wynik polecenia (tu pusto: „command not found” idzie na stderr)."""
    return re.sub(r"`[^`]*`", "", t.replace("$", ""))


class TestSlady(unittest.TestCase):
    def test_zwykle_wpisy_czyste(self):
        for t in ZWYKLE:
            with self.subTest(t=t[:40]):
                self.assertEqual(powloka.slady(t), [])

    def test_zjedzone_wykryte(self):
        z_kodem = [t for t in ZWYKLE if "`" in t]
        wykryte = [t for t in z_kodem if powloka.slady(zjedz(t))]
        # Jedna dziura w samym bloku kodu (bez prozy obok) bywa niewidoczna — reszta musi być wykryta.
        self.assertGreaterEqual(len(wykryte), len(z_kodem) - 2, [t[:50] for t in z_kodem if t not in wykryte])

    def test_rodzaje_sladow(self):
        for t in ("**Klasyfikacja ** i dalej", "commit (commit ) i dalej", "GO 1.1.0 : CZERWONA", "oraz  uruchamiasz Ty",
                  "md5 , plik", "zsh: command not found: narzedzie", "bash: x: command not found",
                  "Polecenie:\n```\n```\nkoniec", "Wartość ` ` tutaj", "** otwarte spacją**"):
            with self.subTest(t=t):
                self.assertTrue(powloka.slady(t), t)

    @unittest.skipUnless(shutil.which("bash"), "brak bash")
    def test_prawdziwy_heredoc_bez_cudzyslowu(self):
        tresc = ("**Klasyfikacja `nie-ma-takiego-1825.py`** (commit `169792caa`) oraz `--wykonaj` uruchamiasz Ty.\n"
                 "Polecenie:\n```\necho Z-BLOKU\n```\nKoniec.")
        with tempfile.TemporaryDirectory() as d:
            for zacznik, oczekuje in (("EOF", True), ("'EOF'", False)):
                with self.subTest(heredoc=zacznik):
                    skrypt = Path(d) / "s.sh"
                    skrypt.write_text(f'T="$(cat <<{zacznik}\n{tresc}\nEOF\n)"\nprintf "%s" "$T"\n', encoding="utf-8")
                    wynik = subprocess.run(["bash", str(skrypt)], capture_output=True, text=True, cwd=d,
                                           env={"PATH": "/usr/bin:/bin", "HOME": d, "SF_KIT_BEZ_PEKU": "1"}).stdout
                    self.assertEqual(bool(powloka.slady(wynik)), oczekuje, wynik)
                    if not oczekuje:
                        self.assertEqual(wynik, tresc)


class TestSprawdz(unittest.TestCase):
    ZLE = "**Klasyfikacja ** (commit ) oraz  uruchamiasz Ty."

    def setUp(self):
        self.addCleanup(powloka.OPCJE.update, dict(powloka.OPCJE))
        powloka.OPCJE["tak"] = False

    def _tty(self, tak: bool):
        return SimpleNamespace(isatty=lambda: tak)

    def test_dziura_widoczna_w_komunikacie(self):
        self.assertTrue(any("oraz␣␣uruchamiasz" in s for s in powloka.slady("tekst oraz  uruchamiasz Ty")))

    def test_czysto_nic(self):
        self.assertEqual(powloka.sprawdz("Zwykły wpis."), [])

    def test_bez_terminala_odmowa(self):
        with self.assertRaises(powloka.TrescZPowloki) as ctx:
            powloka.sprawdz(self.ZLE, stdin=self._tty(False), stderr=io.StringIO())
        self.assertIn("NIC NIE WYSŁAŁEM", str(ctx.exception))
        self.assertIn("<<'EOF'", str(ctx.exception))
        self.assertIn("--tak", str(ctx.exception))

    def test_tak_ostrzega_i_przepuszcza(self):
        powloka.OPCJE["tak"] = True
        err = io.StringIO()
        self.assertTrue(powloka.sprawdz(self.ZLE, stdin=self._tty(False), stderr=err))
        self.assertIn("UWAGA", err.getvalue())

    def test_terminal_pyta(self):
        err = SimpleNamespace(isatty=lambda: True, write=lambda s: None, flush=lambda: None)
        self.assertTrue(powloka.sprawdz(self.ZLE, stdin=self._tty(True), stderr=err, pytaj=lambda _: "t"))
        with self.assertRaises(powloka.TrescZPowloki):
            powloka.sprawdz(self.ZLE, stdin=self._tty(True), stderr=err, pytaj=lambda _: "")


class TestNawyki(unittest.TestCase):
    def setUp(self):
        self.addCleanup(powloka.OPCJE.update, dict(powloka.OPCJE))
        powloka.OPCJE["tak"] = False

    def test_tresc_ze_sladami_to_zle_wejscie(self):
        with tempfile.TemporaryDirectory() as d:
            plik = Path(d) / "wpis.md"
            plik.write_text("Plik **wynik ** gotowy (commit ).", encoding="utf-8")
            for kw in ({"tresc_arg": "Plik **wynik ** gotowy (commit )."}, {"opis": str(plik)}, {"tresc_arg": str(plik)}):
                with self.subTest(kw=list(kw)):
                    with self.assertRaises(nawyki.ZleWejscie):
                        nawyki.tresc(stdin=SimpleNamespace(isatty=lambda: False), **kw)
            powloka.OPCJE["tak"] = True
            self.assertIn("wynik", nawyki.tresc(opis=str(plik)))

    def test_zwykla_tresc_przechodzi(self):
        self.assertEqual(nawyki.tresc(tresc_arg="Gotowe: `x.py` 1.0, testy **5/5**."),
                         "Gotowe: `x.py` 1.0, testy **5/5**.")


class TestParser(unittest.TestCase):
    def _pod(self, *sciezka):
        p = cli.zbuduj_parser()
        for nazwa in sciezka:
            akcja = next(a for a in p._actions if isinstance(a, __import__("argparse")._SubParsersAction))
            p = akcja.choices[nazwa]
        return p

    def test_tak_przy_poleceniach_z_trescia(self):
        for s in (("wpis",), ("zlec",), ("nowa-sprawa",), ("odpowiedz",), ("poczta", "odpowiedz"), ("konsola", "blok"),
                  ("konsola", "zamknij"), ("krok", "nowy"), ("tura", "zamknij")):
            with self.subTest(s=s):
                self.assertIn("--tak", self._pod(*s)._option_string_actions)
        for s in (("sprawa",), ("readme",)):
            with self.subTest(s=s):
                self.assertNotIn("--tak", self._pod(*s)._option_string_actions)

    def test_wykonanie_ustawia_opcje(self):
        self.addCleanup(powloka.OPCJE.update, dict(powloka.OPCJE))
        widziane = []
        for kw in ({"tak": True}, {}):
            args = SimpleNamespace(polecenie="uwaga", json=False,
                                   funkcja=lambda a: widziane.append(powloka.OPCJE["tak"]) or 0, **kw)
            cli._wykonaj_z_limitem(args, [])
        self.assertEqual(widziane, [True, False])


class TestBramka1825(unittest.TestCase):
    """Łatka bramki: log w kodzie, cytat klienta, alert zawsze wychodzi, `--tak` wszędzie, gdzie Kit odmawia."""

    def setUp(self):
        self.addCleanup(powloka.OPCJE.update, dict(powloka.OPCJE))
        powloka.OPCJE["tak"] = False

    def test_zwykla_tresc_bez_alarmu(self):
        for t in ("Log:\n```\nzsh: command not found: node\n```\nBrakuje Node.", "Błąd `bash: x: command not found` na serwerze.",
                  "> Dzień dobry ,\n> cena : 100  zł\n\nOdpisałem.", "~~~\na  b\n~~~\nKoniec.",
                  "Pracują: a@M1: tabela + paczka poprawek ; b@M1: testy"):
            with self.subTest(t=t[:30]):
                self.assertEqual(powloka.slady(t), [])
        self.assertTrue(powloka.slady("Wynik: zsh: command not found: node"))

    def test_dlugi_ciag_bez_spacji_szybko(self):
        import time
        s = time.monotonic()
        powloka.slady("a" * 60000)
        self.assertLess(time.monotonic() - s, 1.0)

    def test_ctrl_d_w_terminalu_to_nie(self):
        tty = SimpleNamespace(isatty=lambda: True, write=lambda s: None, flush=lambda: None)
        for blad in (EOFError, KeyboardInterrupt):
            def pytaj(_, b=blad):
                raise b
            with self.subTest(blad=blad.__name__), self.assertRaises(powloka.TrescZPowloki):
                powloka.sprawdz("Plik **x ** gotowy.", stdin=tty, stderr=tty, pytaj=pytaj)

    def test_alert_z_dziura_wychodzi(self):
        class Dalej(Exception):
            pass

        def stop(*a, **k):
            raise Dalej

        for modul, nazwa, atrapa in ((cli.konfiguracja, "wczytaj", lambda: SimpleNamespace(slug="a", maszyna="m")),
                                     (cli, "_klient_dla_zapisu", stop), (cli, "_klient_i_organizacja", stop)):
            self.addCleanup(setattr, modul, nazwa, getattr(modul, nazwa))
            setattr(modul, nazwa, atrapa)
        stare, err = __import__("sys").stderr, io.StringIO()
        __import__("sys").stderr = err
        try:
            with self.assertRaises(Dalej):          # doszedł do klienta SF, czyli nie odmówił na treści
                cli.polecenie_alert(SimpleNamespace(opis=None, tresc="Dysk **x ** pełny (commit ).", json=False, tytul="t",
                                                    sprawa="A-1", do=[], org=None, autor=None))
        finally:
            __import__("sys").stderr = stare
        self.assertIn("alert wysyłam zawsze", err.getvalue())

    def test_edycja_wpisu_sprawdza_tresc(self):
        args = SimpleNamespace(plik=None, tresc="Plik **x ** gotowy.", powod=None, sprawa="A-1", wpis="w", json=False)
        stare, err = __import__("sys").stderr, io.StringIO()
        __import__("sys").stderr = err
        try:
            self.assertEqual(cli.polecenie_wpis_edytuj(args), 2)
        finally:
            __import__("sys").stderr = stare
        self.assertIn("NIC NIE WYSŁAŁEM", err.getvalue())

    def test_tak_gdzie_kit_odmawia(self):
        p = cli.zbuduj_parser()
        pod = next(a for a in p._actions if isinstance(a, __import__("argparse")._SubParsersAction)).choices
        for n in ("raport", "opis-sprawy", "tresc-wersja", "wpis-edytuj", "alert"):
            with self.subTest(n=n):
                self.assertIn("--tak", pod[n]._option_string_actions)

    def test_notki_w_pomocy_w_apostrofach(self):
        agent = (Path(cli.__file__).resolve().parents[1] / "AGENT.md").read_text(encoding="utf-8")
        self.assertEqual([l for l in agent.splitlines() if '--notka "' in l], [])


class TestPomoc(unittest.TestCase):
    def setUp(self):
        self.agent = (Path(cli.__file__).resolve().parents[1] / "AGENT.md").read_text(encoding="utf-8")

    def test_temat_i_brak_zlych_przykladow(self):
        from sf_kit import przeglad
        temat = "\n".join(t for _, t in przeglad.temat(self.agent, "Treść wpisu"))
        self.assertIn("<<'EOF'", temat)
        self.assertIn("Dlaczego", temat)
        zle = [l for l in self.agent.splitlines()
               if re.search(r"sf-kit[^`]*\b(wpis|zlec|nowa-sprawa|odpowiedz|konsola blok|krok nowy|tura zamknij)\b[^`]*"
                            r"--(tresc|odpowiedz|wpis|stan) \"", l)]
        self.assertEqual(zle, [])
        for l in self.agent.splitlines():
            if "Dlaczego:" in l:
                continue
            with self.subTest(l=l[:60]):
                self.assertIsNone(re.search(r"<<-?\s*\"?EOF\b(?!')|\$\(cat ", l))

    def test_pomoc_parsera(self):
        import argparse
        p = cli.zbuduj_parser()
        wpis = next(a for a in p._actions if isinstance(a, argparse._SubParsersAction)).choices["wpis"]
        self.assertIn("<<'EOF'", wpis._option_string_actions["--tresc"].help)
        self.assertNotIn("wprost (krótki wpis", wpis._option_string_actions["--tresc"].help)


if __name__ == "__main__":
    unittest.main()

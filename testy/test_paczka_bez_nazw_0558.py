"""0.25.58 — strażnik nazw w KAŻDYM pliku tekstowym paczki (poza kodem i testami).

Repozytorium Kita jest publiczne, a paczkę czyta klient i jego asystent. W tekstach paczki nie ma:
1. numerów spraw zespołu wydającego ani jego adresów i maszyn (zawsze);
2. nazw klientów — w teście są tylko skróty SHA-256 (sama lista nazw nie trafia do publicznego repozytorium);
   pełną listę wskazuje zmienna `SF_KIT_NAZWY_KLIENTOW` (plik: jedna nazwa w linii, `^` na początku = rdzeń,
   np. `^nazw` łapie też odmiany), wtedy test sprawdza też, że skróty niżej są z nią zgodne;
3. nazw agentów i maszyn z rejestru zespołu (`SF_KIT_FLOTA_REJESTR`, jak w test_wydania_0551);
4. stoku pojazdów sklejonego z przykładową Organizacją (`<cos>-inna-org`): w przykładach `moj-stok` albo
   `<nazwa-stoku>` — prawdziwą nazwę podaje administrator Organizacji.

WYJĄTEK (0.25.70, decyzja koordynatora D-622-slug-stoku): sekcja AGENT.md § 10g `pojazdy` niesie JEDEN prawdziwy slug
stoku i zdanie, skąd go brać (slug stoku traktujemy jak slug Organizacji). Punkty 2 i 4 pomijają tylko tę sekcję;
punkt 1 (numery spraw, adresy, maszyny) obejmuje ją jak resztę.

0.25.72 (uwagi bramki 29.12):
5. § 10g zawężona: wolno w niej tylko nazwy z decyzji D-622 (`DOZWOLONE_10G`, skróty) — inna nazwa klienta w § 10g = błąd;
6. KOD I TESTY (`sf_kit/**/*.py`, `testy/**/*.py`) bez nazw klientów — także komentarze i dane atrap; wyjątek tylko dla
   identyfikatora, który działa (trasa SF, nazwa projektu narzędzia): `WYJATKI_KODU` = (plik, skrót) z uzasadnieniem;
8. (0.25.75) SKRYPTY paczki (`install.sh`, `install.ps1`, `uruchamianie/*.sh`, `sf-kit`, `hooks/*`) jak kod; nazwy-FRAZY
   (tryb `~`: kolejne słowa po normalizacji, np. „Zielony Dom”, `zielony-dom`) — gdy pierwsze słowo samo jest zwykłym słowem;
   testy z pełną listą porównują tekst po normalizacji (bez polskich znaków, małe litery), tak jak skróty.
9. (0.25.76) Pozycje odmienne zapisane jako RDZEŃ (`^`), żeby łapać polskie odmiany; całym słowem zostają tylko pozycje,
   których rdzeń trafiałby w zwykłe słowa (przegląd fałszywych trafień na całym repo przed zmianą listy).
7. OPISY COMMITÓW od ostatniego tagu (`git log --format=%B <tag>..HEAD`) bez nazw klientów — opis trafia do publicznej
   historii na stałe. Bez `.git` albo bez tagu test się pomija (bramka na archiwum sprawdza pliki, nie historię).
"""
from __future__ import annotations
import subprocess
import hashlib
import json
import os
import re
import unicodedata
import unittest
from pathlib import Path

KORZEN = Path(__file__).resolve().parents[1]

#: Kod i testy pilnują inne testy; tu tylko teksty, które czyta człowiek albo asystent.
KOD = {".py", ".sh", ".ps1", ".pyc"}
POMIJANE_KATALOGI = {".git", "testy", "__pycache__", ".pytest_cache", "outgoing", "build", "dist"}

#: (tryb, długość, sha256[:16]) nazw klientów: „=” całe słowo, „^” początek słowa (odmiany).
KLIENCI = {
    ("^", 8, "4c22b33f6e5e56fe"),
    ("~", 9, "28868633d627c7d1"),     # fraza (dwa słowa); samo pierwsze słowo jest zwykłym słowem
    ("^", 6, "863fcac51c36f469"),
    ("^", 10, "acba0de24c5f5e11"),
    ("^", 5, "406c9b0d40c5a6e4"),
    ("^", 8, "98b7a845825459ef"),
    ("^", 4, "f1777572b442a40e"),
    ("=", 5, "aee81ccdc6ecd279"),
    ("=", 10, "f3e5bb934597183a"),
    ("^", 8, "7a25d123ef35fb86"),
    ("^", 12, "1c222aea0d774c45"),
    ("^", 8, "94b52d9206b6d5c9"),
    ("^", 6, "0e1a9ff8e94f4ad1"),
    ("^", 14, "b7f0d859ef07119f"),
    ("^", 6, "93fc0319509ef56e"),
    ("^", 6, "a7e140083b476456"),
    ("=", 4, "dc9aa932c68af6af"),
    ("^", 7, "b6e5ce7454d0d225"),
    ("^", 7, "0c2b2fff8fe732bc"),
}

#: Argument `pojazdy` w przykładach: tylko nazwy przykładowe i miejsca na argument.
STOK_PRZYKLADOWY = {"moj-stok", "<nazwa-stoku>", "<stok>", "<serwis>", "…", "{{args}}", "$ARGUMENTS"}


def skrot(slowo):
    return hashlib.sha256(slowo.encode("utf-8")).hexdigest()[:16]


#: D-622-slug-stoku: jedyne nazwy klientów dozwolone w AGENT.md § 10g (slug stoku, dwie Organizacje, nazwa CRM).
DOZWOLONE_10G = {"f1777572b442a40e", "7a25d123ef35fb86", "5ddc3fd6a455addd", "98b7a845825459ef"}

#: Identyfikatory, które DZIAŁAJĄ i nie mogą być zmyślone (plik, skrót słowa) → dlaczego.
WYJATKI_KODU = {
    ("sf_kit/kontrakt.py", "89000d329e1267a8"): "trasa SF `/delegacje/…/kursy/*` w opisie kontraktu (nazwa z API SF)",
    ("sf_kit/skrzynka.py", "acba0de24c5f5e11"): "nazwa projektu narzędzia powiadomień (`iris-notify -p`)",
    ("sf_kit/skrypty_floty.py", "acba0de24c5f5e11"): "nazwa zmiennej środowiska z korzeniem repozytorium floty — ustalają ją skrypty floty (`flota stan|wstan`)",
}


def sekcja_10g(tekst: str) -> str:
    m = re.search(r"(?ms)^### 10g\..*?(?=^### )", tekst)
    return m.group(0) if m else ""


def pliki_kodu(korzen=KORZEN):
    """Kod i testy Kita, razem z tym plikiem (bramka 29.12: przykład w jego opisie był prawdziwą nazwą)."""
    for katalog in ("sf_kit", "testy"):
        for p in sorted((korzen / katalog).rglob("*.py")):
            if "__pycache__" in p.parts:
                continue
            yield p.relative_to(korzen).as_posix(), p.read_text(encoding="utf-8")
    # 0.25.75 (bramka c8568c62): skrypty paczki — instalator i wydanie czyta każdy, kto instaluje Kita
    skrypty = [korzen / n for n in ("install.sh", "install.ps1", "sf-kit")]
    skrypty += sorted((korzen / "uruchamianie").glob("*.sh")) + sorted(p for p in (korzen / "hooks").glob("*") if p.is_file())
    for p in skrypty:
        if p.is_file():
            yield p.relative_to(korzen).as_posix(), p.read_text(encoding="utf-8")


def nazwy_z_listy():
    """[(tryb, nazwa)] z `SF_KIT_NAZWY_KLIENTOW` albo pusta lista."""
    plik = os.environ.get("SF_KIT_NAZWY_KLIENTOW")
    if not plik:
        return []
    return [p for p in map(pozycja_listy, Path(plik).read_text(encoding="utf-8").splitlines()) if p]


def ostatni_tag(korzen=KORZEN) -> str | None:
    try:
        wynik = subprocess.run(["git", "-C", str(korzen), "describe", "--tags", "--abbrev=0"], capture_output=True,
                               text=True, timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return wynik.stdout.strip() or None if wynik.returncode == 0 else None


def bez_sekcji_10g(tekst: str) -> str:
    """AGENT.md bez sekcji § 10g (od nagłówka „### 10g.” do następnego „### ”) — wyjątek D-622-slug-stoku."""
    return re.sub(r"(?ms)^### 10g\..*?(?=^### )", "", tekst, count=1)


def dla_nazw(rel, tekst: str) -> str:
    return bez_sekcji_10g(tekst) if str(rel) == "AGENT.md" else tekst


def pliki_tekstowe(korzen=KORZEN):
    """Pliki tekstowe paczki: wszystko poza kodem (rozszerzenie albo `#!` w pierwszej linii), testami i katalogami
    roboczymi. Działa bez `.git` (bramka sprawdza też rozpakowane archiwum)."""
    for p in sorted(korzen.rglob("*")):
        rel = p.relative_to(korzen)
        if not p.is_file() or POMIJANE_KATALOGI & set(rel.parts) or p.suffix in KOD:
            continue
        try:
            tekst = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue                                            # binarny (obrazek itp.)
        if tekst.startswith("#!"):
            continue                                            # skrypt bez rozszerzenia (sf-kit, hooks/pre-commit)
        yield rel, tekst


def normalizuj(tekst: str) -> str:
    """Małe litery, bez znaków diakrytycznych (ł → l) — długość jak w oryginale (pozycje trafień się zgadzają)."""
    tekst = unicodedata.normalize("NFKD", tekst.lower())
    return "".join(z for z in tekst if not unicodedata.combining(z)).replace("ł", "l")


def lista_slow(tekst):
    return re.findall(r"[^\W\d_]+", normalizuj(tekst))


def slowa(tekst):
    """Słowa małymi literami, bez znaków diakrytycznych; łącznik, kropka i podkreślnik rozdzielają (`stok-firma.pl`
    → stok, firma, pl), wielkie litery w środku nie (`FirmaABC` → firmaabc)."""
    return set(lista_slow(tekst))


def trafienia_klientow(tekst, klienci=KLIENCI):
    dlugosci_rdzeni = {d for tryb, d, _ in klienci if tryb == "^"}
    wynik = set()
    kolejne = lista_slow(tekst)
    for s in set(kolejne):
        if ("=", len(s), skrot(s)) in klienci:
            wynik.add(s)
        for d in dlugosci_rdzeni:
            if len(s) >= d and ("^", d, skrot(s[:d])) in klienci:
                wynik.add(s)
    if any(t == "~" for t, _, _ in klienci):          # 0.25.75: frazy dwóch kolejnych słów
        for a, b in zip(kolejne, kolejne[1:]):
            fraza = f"{a} {b}"
            if ("~", len(fraza), skrot(fraza)) in klienci:
                wynik.add(fraza)
    return wynik


def pozycja_listy(linia: str) -> tuple[str, str] | None:
    """Linia pliku listy → (tryb, nazwa po normalizacji): `^rdzeń`, `fraza ze spacją` (`~`), `słowo` (`=`)."""
    linia = normalizuj(linia.strip())
    if not linia or linia.startswith("#"):
        return None
    if linia.startswith("^"):
        return "^", linia[1:]
    return ("~" if " " in linia else "="), " ".join(linia.split())


def wzor_nazwy(tryb: str, nazwa: str) -> str:
    """Wzór na tekst PO normalizacji; fraza: słowa rozdzielone dowolnym niealfanumerycznym (spacja, łącznik, `_`)."""
    rdzen = r"[\W_]+".join(re.escape(c) for c in nazwa.split(" ")) if tryb == "~" else re.escape(nazwa)
    return r"(?<![^\W\d_])" + rdzen + ("" if tryb == "^" else r"(?![^\W\d_])")


class TestPlikiTekstowe(unittest.TestCase):
    PLIKI = list(pliki_tekstowe())

    def test_obejmuje_teksty_i_pomija_kod(self):
        nazwy = {str(r) for r, _ in self.PLIKI}
        for wymagany in ("AGENT.md", "README.md", "ZALOZENIA.md", "ZMIANY.md", "uruchamianie/README.md",
                         "uruchamianie/TEST-CZYSTY-AGENT.md", "pakiet/komendy.json"):
            self.assertIn(wymagany, nazwy)
        self.assertFalse([n for n in nazwy if n.endswith(".py") or n.startswith("testy/") or n == "sf-kit"])

    def test_bez_numerow_spraw_adresow_i_maszyn(self):
        for rel, tekst in self.PLIKI:
            for wzor in (r"\bADVERTPR-\d", r"\bSF-\d+\b", r"@dpakula\.pl", r"\bb5c3\b", r"\b98a0\b", r"/home/ubuntu/homes"):
                self.assertIsNone(re.search(wzor, tekst), f"{rel}: {wzor}")

    def test_bez_nazw_klientow(self):
        for rel, tekst in self.PLIKI:
            self.assertEqual(trafienia_klientow(dla_nazw(rel, tekst)), set(), str(rel))

    def test_stok_nie_jest_sklejka_z_przykladowa_organizacja(self):
        for rel, tekst in self.PLIKI:
            self.assertIsNone(re.search(r"[\w.]-inna-org\b|\binna-org-[\w]", tekst), f"{rel}: sklejka z inna-org")
            for arg in re.findall(r"\bpojazdy +([^\s`\"|)]+)", dla_nazw(rel, tekst)):
                if not arg.startswith("-"):
                    self.assertIn(arg, STOK_PRZYKLADOWY, f"{rel}: `pojazdy {arg}` — w przykładzie moj-stok / <nazwa-stoku>")

    @unittest.skipUnless(os.environ.get("SF_KIT_NAZWY_KLIENTOW"), "pełna lista klientów: ustaw SF_KIT_NAZWY_KLIENTOW")
    def test_lista_klientow_zgodna_ze_skrotami(self):
        """Każda nazwa z listy zespołu ma skrót w KLIENCI (inaczej nowy klient nie byłby pilnowany w publicznym teście)
        i żadna nie występuje w tekstach paczki (także jako fragment słowa)."""
        brak = []
        for tryb, nazwa in nazwy_z_listy():
            if (tryb, len(nazwa), skrot(nazwa)) not in KLIENCI:
                brak.append(f"{tryb}{len(nazwa)}:{skrot(nazwa)}")       # bez nazwy w komunikacie (log bramki)
            wzor = wzor_nazwy(tryb, nazwa)
            for rel, tekst in self.PLIKI:
                self.assertIsNone(re.search(wzor, normalizuj(dla_nazw(rel, tekst))),
                                  f"{rel}: nazwa klienta z listy (pozycja {skrot(nazwa)})")
        self.assertEqual(brak, [], "dopisz skróty do KLIENCI (tryb, długość, sha256[:16])")

    @unittest.skipUnless(os.environ.get("SF_KIT_FLOTA_REJESTR"), "nazwy zespołu: ustaw SF_KIT_FLOTA_REJESTR (agents.json)")
    def test_bez_nazw_z_rejestru_zespolu(self):
        rejestr = json.loads(Path(os.environ["SF_KIT_FLOTA_REJESTR"]).read_text(encoding="utf-8"))
        agenci = rejestr.get("agents", rejestr) if isinstance(rejestr, dict) else rejestr
        nazwy = set()
        for a in agenci:
            for pole in ("id", "name", "maszyna", "maszyna_docelowa", "hostname", "tmux_session"):
                v = str(a.get(pole) or "").strip().lower()
                if v:
                    nazwy.update((v, v.split("-")[0]))
        pospolite = {"localhost", "local", "brak", "kimi", "vps"}
        for rel, tekst in self.PLIKI:
            for n in sorted(x for x in nazwy if len(x) >= 2 and x not in pospolite):
                self.assertIsNone(re.search(rf"(?<![\w.-]){re.escape(n)}(?![\w-])", tekst, re.I), f"{rel}: {n}")


class TestKodTestyIHistoria(unittest.TestCase):
    """0.25.72: § 10g zawężona, kod i testy, opisy commitów."""

    def test_sekcja_10g_tylko_nazwy_z_decyzji(self):
        tekst = (KORZEN / "AGENT.md").read_text(encoding="utf-8")
        inne = {s for s in trafienia_klientow(sekcja_10g(tekst)) if skrot(s) not in DOZWOLONE_10G}
        self.assertEqual(inne, set(), "AGENT.md § 10g: nazwa klienta spoza decyzji D-622")

    def test_kod_i_testy_bez_nazw_klientow(self):
        for rel, tekst in pliki_kodu():
            for nr, linia in enumerate(tekst.splitlines(), 1):
                zle = {s for s in trafienia_klientow(linia) if (rel, skrot(s)) not in WYJATKI_KODU}
                self.assertEqual(zle, set(), f"{rel}:{nr} (pozycje {sorted(skrot(s) for s in zle)})")

    @unittest.skipUnless(os.environ.get("SF_KIT_NAZWY_KLIENTOW"), "pełna lista klientów: ustaw SF_KIT_NAZWY_KLIENTOW")
    def test_kod_i_testy_bez_nazw_z_listy(self):
        """Pełna lista łapie też fragmenty słów (np. ścieżki z podkreślnikiem); wyjątki jak wyżej."""
        for tryb, nazwa in nazwy_z_listy():
            wzor = wzor_nazwy(tryb, nazwa)
            for rel, tekst in pliki_kodu():
                for nr, linia in enumerate(normalizuj(tekst).splitlines(), 1):
                    for m in re.finditer(wzor, linia):
                        slowo = re.match(r"[^\W\d_]+", linia[m.start():]).group(0)   # całe trafione słowo
                        if (rel, skrot(slowo)) not in WYJATKI_KODU:
                            self.fail(f"{rel}:{nr}: nazwa klienta z listy (pozycja {skrot(nazwa)})")

    def test_wyjatki_kodu_dalej_potrzebne(self):
        """Wyjątek bez trafienia = do usunięcia (inaczej lista rośnie po cichu)."""
        kod = dict(pliki_kodu())
        for (rel, s), dlaczego in WYJATKI_KODU.items():
            self.assertIn(s, {skrot(w) for w in trafienia_klientow(kod.get(rel, ""))}, f"{rel}: {dlaczego}")

    def test_opisy_commitow_od_ostatniego_tagu(self):
        tag = ostatni_tag()
        if not tag:
            self.skipTest("bez .git albo bez tagu — historia nie do sprawdzenia (archiwum)")
        wynik = subprocess.run(["git", "-C", str(KORZEN), "log", "--format=%H%n%B%n--", f"{tag}..HEAD"],
                               capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(wynik.returncode, 0, wynik.stderr)
        lista = nazwy_z_listy()
        for blok in wynik.stdout.split("\n--\n"):
            if not blok.strip():
                continue
            sha, _, opis = blok.strip().partition("\n")
            self.assertEqual(trafienia_klientow(opis), set(), f"opis commita {sha[:8]}: nazwa klienta")
            for tryb, nazwa in lista:
                self.assertIsNone(re.search(wzor_nazwy(tryb, nazwa), normalizuj(opis)),
                                  f"opis commita {sha[:8]}: pozycja {skrot(nazwa)}")


class TestMechanizm(unittest.TestCase):
    """Strażnik sam łapie to, co powinien (bez prawdziwych nazw w teście)."""

    def test_zakres_kodu_obejmuje_skrypty_i_ten_plik(self):
        pliki = {rel for rel, _ in pliki_kodu()}
        for rel in ("install.sh", "install.ps1", "sf-kit", "uruchamianie/wydaj.sh", "testy/" + Path(__file__).name):
            self.assertIn(rel, pliki)
        self.assertTrue(any(rel.startswith("hooks/") for rel in pliki))

    def test_fraza_dwoch_slow_i_samo_slowo(self):
        klienci = {("~", len("zielony dom"), skrot("zielony dom"))}
        for tekst in ("Salon Zielony Dom Łódź", "slug zielony-dom", "plik zielony_dom.md", "ZIELONY  DOM"):
            self.assertEqual(trafienia_klientow(tekst, klienci), {"zielony dom"}, tekst)
        for tekst in ("zielony samochód", "dom zielony", "zielonydom"):
            self.assertEqual(trafienia_klientow(tekst, klienci), set(), tekst)

    def test_pozycja_listy_i_wzor(self):
        self.assertEqual(pozycja_listy("Zielony Dóm"), ("~", "zielony dom"))
        self.assertEqual(pozycja_listy("^rdzeń"), ("^", "rdzen"))
        self.assertEqual(pozycja_listy("# komentarz"), None)
        w = wzor_nazwy("~", "zielony dom")
        self.assertTrue(re.search(w, normalizuj("Zielony-Dom")) and re.search(w, "zielony_dom"))
        self.assertIsNone(re.search(w, "zielonydom"))

    def test_slowo_rdzen_i_rozdzielanie(self):
        klienci = {("=", 5, skrot("firma")), ("^", 4, skrot("czat"))}
        self.assertEqual(trafienia_klientow("Panel https://stok-FIRMA.example.com", klienci), {"firma"})
        self.assertEqual(trafienia_klientow("rozmowy z czatem", klienci), {"czatem"})
        self.assertEqual(trafienia_klientow("firmowy czas", klienci), set())     # „=” nie łapie dłuższego słowa

    def test_sklejka_i_stok(self):
        for zly in ("pojazdy abc-inna-org --agregaty", "pojazdy prawdziwy-stok"):
            ok = (re.search(r"[\w.]-inna-org\b|\binna-org-[\w]", zly) is None
                  and all(a.startswith("-") or a in STOK_PRZYKLADOWY
                          for a in re.findall(r"\bpojazdy +([^\s`\"|)]+)", zly)))
            self.assertFalse(ok, zly)
        self.assertIsNone(re.search(r"[\w.]-inna-org\b|\binna-org-[\w]", "sf-kit --org inna-org pomiar-stron x"))

    def test_pomija_skrypt_bez_rozszerzenia(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            k = Path(d)
            (k / "narzedzie").write_text("#!/bin/sh\necho SF-1\n", encoding="utf-8")
            (k / "opis.md").write_text("tekst\n", encoding="utf-8")
            (k / "testy").mkdir()
            (k / "testy" / "a.md").write_text("SF-1\n", encoding="utf-8")
            self.assertEqual([str(r) for r, _ in pliki_tekstowe(k)], ["opis.md"])


if __name__ == "__main__":
    unittest.main()

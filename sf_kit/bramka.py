"""Bramka wyjścia SF-7, etap E1 „cień” (ADVERTPR-1775; decyzje 26.12: Q1 TAK, Q3 = 16:00, Q4 = agent wołający + kopia
dla koordynatora przy obietnicy człowieka).

CO ROBI
═══════
Po KAŻDYM udanym wyjściu do kontrahenta (wpis/odpowiedź `external`/`public`, wpis z plikami, raport publiczny) Kit
przepuszcza treść przez wykrywacz henryka (reguły v14, `wykrywacz_v14.py`, bez sieci) i:
- obietnica NASZA z terminem → zadanie-bramka na tej samej sprawie: tytuł „Obietnica do DD.MM HH:MM: …”, `deadline` =
  termin, kategoria `obietnica`, priorytet `high`, wykonawca = agent wołający (Q4); w treści znacznik idempotencji
  `<!-- sf-kit:obietnica <id> -->`, id = uuid5(SPRAWA + znormalizowane zdanie + termin) — ponowiony wpis (nowy numer
  wpisu, ta sama treść) NIE zakłada dubla (1.1.0, watcher 77c076d8);
- zadania-bramki TYLKO w Organizacjach floty (`bramka_organizacje`, domyślnie advertpro-co, sf); u klientów sam ślad
  i uwaga (decyzja Agaty 26.12, 1.1.0);
- obietnica bez terminu → tylko ślad i linia na stderr (E2: ostrzeżenie przed wysłaniem, bez blokady);
- obietnica złożona w imieniu człowieka (`klient.na_rzecz`, profil asystent) → dodatkowo wiadomość do skrzynki
  koordynatora (`koordynator_skrzynka`, Q4);
- termin bez godziny → 16:00 tego dnia (Q3);
- każde wykrycie → wiersz `etap: wykryto` w `<katalog agenta>/bramka-slad.jsonl` (600) ZANIM Kit zawoła SF; przy
  zakładaniu zadania drugi wiersz `etap: wynik` (zadanie/uwaga, to samo `obietnica_id`) — 1.2.0.
`zlec` z terminem w treści, a bez `--termin` → wiersz w śladzie i ostrzeżenie.

CZEGO NIE ROBI (świadomie, E1)
══════════════════════════════
- NICZEGO NIE BLOKUJE i nigdy nie przerywa operacji: każdy błąd bramki = ostrzeżenie na stderr, operacja stoi.
- Obietnice „ich” (kontrahenta, cytaty `>`) pomija. Poczta (`poczta wyslij`) i zmiana widoczności nie niosą treści
  w wywołaniu — w E1 nie są analizowane (E2: odczyt treści szkicu / wpisu przed zmianą).
Tryb: `bramka_tryb` w config.json (`cien` | `wylaczona`; PUSTY = zależnie od profilu: `asystent` (klienci, np. Jose)
→ `wylaczona`, `worker`/`koordynator` (flota) → `cien`) albo env `SF_KIT_BRAMKA` (wygrywa).
Hak działa W TLE (`api.Klient`): numer wpisu wypisuje się od razu, przy wyjściu z procesu Kit czeka na bramkę najwyżej
`LIMIT_S` sekund (fail-open, 1.1.0).

E2 „OSTRZEGANIE” (1.4.0, Kit 0.25.59; progi: wpis 9df72de7 na sprawie toru)
════════════════════════════════════════════════════════════════════════
- tryb `ostrzegaj` (domyślny dla floty): PRZED wysłaniem do kontrahenta analiza treści; obietnica bez terminu →
  ostrzeżenie na stderr i wiersz `etap: ostrzezenie` w śladzie. Wiadomość WYCHODZI (blokada = osobna decyzja).
  Po wysłaniu jak w cieniu (zadania-bramki, ślad).
- `--bez-obietnicy` (wpis/odpowiedz/raport): wołający mówi „to fałszywy alarm” → wiersze `etap: oznaczone_falszywe`
  dla każdego wykrycia, bez ostrzeżenia i bez zadań-bramek. Miara do decyzji o blokadzie.
- wymienne reguły: `bramka_reguly` w config.json albo env `SF_KIT_BRAMKA_REGULY` = ścieżka do pliku wykrywacza
  z funkcjami `wykryj` i `terminy` (interfejs v14); wersja z `WERSJA_REGUL`/`WERSJA` modułu albo nazwy pliku idzie
  do śladu. Puste / `v14` = wbudowane v14. Błąd wczytania = wbudowane v14 + ostrzeżenie (fail-open).

- 1.5.0: `poczta … --wyslij` i `wpis-widocznosc … external` przechodzą przez bramkę (treść szkicu / wpisu czytana przed
  operacją); `--obietnica-do DATA` nadaje termin obietnicom bez terminu (a gdy reguły nic nie znalazły — pierwszemu
  zdaniu wiadomości), więc powstaje zadanie-bramka z tą datą.

@version 1.6.3 (27.12.2026, Kit 0.25.67 — regresja 0.25.66: „hasło to/jest/brzmi X”, „hasłem X” zawsze ukryte; watcher 95685904)
@version 1.6.2 (27.12.2026, Kit 0.25.66 — maskowanie bez dwukropka: „PIN to X”, „Hasło X”; watcher c6113b36)
@version 1.6.1 (27.12.2026, Kit 0.25.63 — maskowane tylko pola z treścią, UUID nietknięte, polskie odmiany hasła; watcher 14959bb9)
@version 1.6.0 (27.12.2026, Kit 0.25.62 — sekrety maskowane w śladzie przed zapisem; watcher bfd139ba)
@version 1.5.0 (27.12.2026, Kit 0.25.60 — poczta i zmiana widoczności przez bramkę, `--obietnica-do`)
@version 1.4.0 (27.12.2026, Kit 0.25.59 — E2: tryb ostrzegania, `--bez-obietnicy`, wymienne reguły)
@version 1.3.0 (26.12.2026, Kit 0.25.49 — wszystkie „wykryto” przed pierwszym wołaniem SF; tożsamość z `/me` z początku
  polecenia zamiast drugiego żądania; bramka 0.25.48 + decyzja Agaty)
@version 1.2.0 (26.12.2026, Kit 0.25.48 — ślad „wykryto” przed wołaniem SF, „wynik” osobno; watcher 7d74341c)
@version 1.1.0 (26.12.2026, Kit 0.25.47 — poprawki bramki watchera 77c076d8 i decyzja Agaty: id bez numeru wpisu, tło
  z limitem, zadania tylko w Organizacjach floty, asystent domyślnie wyłączony, treść zadań bez żargonu)
@version 1.0.0 (26.12.2026, Kit 0.25.46)
@author  ireneusz@localhost on claude-opus-5-5
"""
from __future__ import annotations

import json
import os
import re
import sys
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import wykrywacz_v14 as wykrywacz
from . import wykrywacz_v14 as _WBUDOWANY

STREFA = ZoneInfo("Europe/Warsaw")
#: 0.25.64: „+k1” = kopia v14 z poprawką Kita (czas przeszły nie daje sygnału 1. osoby; ADVERTPR-1775, dla henryka)
WERSJA_REGUL = "henryk-v14+k1"
WBUDOWANE_REGULY = WERSJA_REGUL
GODZINA_DOMYSLNA = "16:00"                                  # Q3 (Agata 26.12)
NAMESPACE = uuid.UUID("6f1c2d9e-7b1a-4c55-9a0e-1775b2a3c4d5")
ZNACZNIK = "<!-- sf-kit:obietnica {} -->"
NAZWA_SLADU = "bramka-slad.jsonl"
WYJSCIA = ("external", "public")
TRYBY = ("cien", "ostrzegaj", "wylaczona")
#: Opcje bieżącego polecenia (CLI ustawia po parsowaniu argumentów; jeden proces = jedno polecenie).
OPCJE: dict = {"bez_obietnicy": False, "obietnica_do": None}
ORGANIZACJE_FLOTY = ("advertpro-co", "sf")
PROFILE_FLOTY = ("worker", "koordynator")
LIMIT_S = 5.0
_CYTAT = re.compile(r"^[ \t]*>.*$", re.M)
#: 1.6.0: sekrety, które nie mogą trafić do śladu (zdanie wiadomości bywa z hasłem albo kluczem): klucze SF, Stripe,
#: Anthropic, JWT, Bearer, hasła w adresach, wartość po słowach hasło/klucz/token/…, długie ciągi losowe.
_SEKRETY = [
    (re.compile(r"\b(?:sfk|sk_live|sk_test|rk_live|pk_live)_[A-Za-z0-9_\-]{4,}"), "[sekret]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}"), "[sekret]"),
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "[sekret]"),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]{5,}"), "[sekret]"),
    (re.compile(r"(?i)\b(bearer)\s+\S+"), r"\1 [sekret]"),
    (re.compile(r"(?i)\b(\w+://[^:/\s]+:)[^@\s]+@"), r"\1[sekret]@"),
    # słowo-klucz (z odmianą i przedrostkiem, np. DB_PASSWORD, hasła, tokenem), do pięciu słów opisu bez przecinka
    # i kropki („hasło do panelu klienta: X”), potem `:` albo `=`; numer sprawy albo UUID jako wartość zostaje
    (re.compile(r"(?i)\b([A-Za-z0-9_]*(?:has[łl]\w*|password|passwd|pass|klucz\w*|key|token\w*|secret|sekret\w*|pin|"
                r"api[_-]?key)(?:\s+[^\s:=,.;]+){0,5}?\s*[:=]\s*)"
                r"(?![A-Z]{2,12}-\d+\b)(?![0-9a-f]{8}-[0-9a-f]{4}-)(\"[^\"]*\"|'[^']*'|\S+)"), r"\1[sekret]"),
    # „login jan / X”, „użytkownik: jan / X”, „user jan/X” — część po ukośniku to hasło
    (re.compile(r"(?i)\b((?:login|loginem|użytkownik|uzytkownik|user(?:name)?)\s*[:=]?\s*\S+?\s*/\s*)(\S+)"), r"\1[sekret]"),
    # bez dwukropka, ZAWSZE (jak 0.25.65): „hasło to/jest/brzmi X”, „hasłem X”, „PIN to/jest X” — wprost zapowiedź wartości
    (re.compile(r"(?i)\b(has[łl]o\s+(?:to|jest|brzmi)\s+|has[łl]em\s+|pin\s+(?:to|jest)\s+)(?![:=\[])"
                r"(?![A-Za-z]{2,12}-\d+\b)(?![0-9a-fA-F]{8}-[0-9a-fA-F]{4}-)(\S+)"), r"\1[sekret]"),
    # bez dwukropka i bez „to/jest”: „Hasło X”, „PIN 4821”, „password X”, „klucz X”, „token X” — wartość maskowana tylko,
    # gdy wygląda na sekret (cyfra, _, znak spoza liter, wielka litera w środku): „hasło nie działa”, „klucz do sukcesu”
    # zostają; numer sprawy i UUID też (0.25.66, watcher c6113b36 i 95685904)
    (re.compile(r"(?i)\b((?:has[łl]o|has[łl]a|pin|password|passwd|klucz|kluczem|token)\s+(?:=\s+)?)(?![:=\[])"
                r"(?![A-Za-z]{2,12}-\d+\b)(?![0-9a-fA-F]{8}-[0-9a-fA-F]{4}-)"
                r"(?=\S*\d|\S*_|\S*[^\w\s.,;:!?)\]]|\S+?(?-i:[A-Z]))(\S+)"), r"\1[sekret]"),
    # długie ciągi losowe (≥ 32, cyfra i litera) — tylko w polach z treścią; UUID zostaje (to identyfikatory w zdaniu)
    (re.compile(r"\b(?![0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b)"
                r"(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{32,}\b"), "[sekret]"),
]
#: Maskowane są tylko pola z treścią; identyfikatory (sprawa, zrodlo_id, zadanie, obietnica_id) zostają nietknięte.
POLA_TRESCI = ("zdanie", "uwaga", "powod")


def maskuj(tekst):
    """Tekst bez sekretów (przed zapisem do śladu). Nie-tekst bez zmian."""
    if not isinstance(tekst, str) or not tekst:
        return tekst
    for wzorzec, zamiana in _SEKRETY:
        tekst = wzorzec.sub(zamiana, tekst)
    return tekst
_BLOK_KODU = re.compile(r"```.*?```", re.S)


@dataclass
class Obietnica:
    id: str
    zdanie: str
    termin: str | None                  # ISO ze strefą (Europe/Warsaw) albo None
    termin_zrodlo: str | None           # wyrazenie | domyslna_godzina | None
    pewnosc: float
    sygnaly: list = field(default_factory=list)


def tryb(konf=None) -> str:
    """Env `SF_KIT_BRAMKA` > `bramka_tryb` z config.json > profil (flota: `ostrzegaj`, inni — np. asystent klienta:
    `wylaczona`). Nieznana wartość = jak puste pole."""
    t = (os.environ.get("SF_KIT_BRAMKA") or getattr(konf, "bramka_tryb", "") or "").strip().lower()
    if t in TRYBY:
        return t
    return "ostrzegaj" if (getattr(konf, "profil", "") or "worker") in PROFILE_FLOTY else "wylaczona"


def wczytaj_reguly(zrodlo: str | None):
    """(moduł wykrywacza, wersja). Puste / `v14` / `wbudowane` → wbudowane v14. Inaczej ścieżka do pliku `.py` z funkcjami
    `wykryj(tekst, data_wpisu, autor_zewnetrzny=..., tryb=...)` i `terminy(tekst, wpis_utc)` (interfejs v14). Każdy błąd
    (brak pliku, wyjątek przy imporcie, brak funkcji) = wbudowane v14 i ostrzeżenie — bramka nigdy nie psuje polecenia.
    Plik wskazuje właściciel konfiguracji (jak każdy program, który sam uruchamia)."""
    z = (zrodlo or "").strip()
    if z.lower() in ("", "v14", "wbudowane", "henryk-v14", WBUDOWANE_REGULY):
        return _WBUDOWANY, WBUDOWANE_REGULY
    try:
        import importlib.util
        sciezka = Path(z).expanduser()
        spec = importlib.util.spec_from_file_location(f"sf_kit_wykrywacz_{abs(hash(str(sciezka)))}", sciezka)
        if spec is None or spec.loader is None or not sciezka.is_file():
            raise FileNotFoundError(str(sciezka))
        modul = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modul)
        brak = [f for f in ("wykryj", "terminy") if not callable(getattr(modul, f, None))]
        if brak:
            raise AttributeError("brak funkcji " + ", ".join(brak))
        wersja = str(getattr(modul, "WERSJA_REGUL", "") or getattr(modul, "WERSJA", "") or sciezka.stem)
        return modul, wersja
    except (Exception, SystemExit) as blad:                                  # noqa: BLE001 — fail-open
        print(f"bramka obietnic: reguł z {z} nie wczytałem ({type(blad).__name__}: {blad}) — działam na wbudowanych "
              f"{WBUDOWANE_REGULY}", file=sys.stderr)
        return _WBUDOWANY, WBUDOWANE_REGULY


def ustaw_reguly(konf=None) -> str:
    """Env `SF_KIT_BRAMKA_REGULY` > `bramka_reguly` z config.json > wbudowane. Zwraca wersję (trafia do śladu)."""
    global wykrywacz, WERSJA_REGUL
    zrodlo = os.environ.get("SF_KIT_BRAMKA_REGULY") or getattr(konf, "bramka_reguly", "") or ""
    wykrywacz, WERSJA_REGUL = wczytaj_reguly(zrodlo)
    return WERSJA_REGUL


def organizacje_floty(konf=None) -> tuple[str, ...]:
    surowe = (getattr(konf, "bramka_organizacje", "") or "").strip()
    return tuple(x.strip() for x in surowe.split(",") if x.strip()) if surowe else ORGANIZACJE_FLOTY


def _norm(zdanie: str) -> str:
    """Zdanie do identyfikatora: małe litery, jedna spacja, bez znaczników i końcowej interpunkcji."""
    z = re.sub(r"[*_`>#]+", " ", (zdanie or "").lower())
    return re.sub(r"\s+", " ", z).strip(" .,;:!?—-")


def identyfikator(sprawa: str, zdanie: str, termin: str | None) -> str:
    """uuid5(sprawa + zdanie + termin) — BEZ numeru wpisu: ponowiony wpis (nowy numer) = to samo id = bez dubla."""
    return str(uuid.uuid5(NAMESPACE, f"{sprawa}|{_norm(zdanie)}|{termin or ''}"))


def _bez_cytatow(tekst: str) -> str:
    """Cytaty (`> …`) i bloki kodu → spacje (te same pozycje): obietnica w cytowanym mailu klienta nie jest naszą."""
    t = _BLOK_KODU.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), tekst or "")
    return _CYTAT.sub(lambda m: " " * len(m.group(0)), t)


def _termin_iso(surowy: str | None) -> tuple[str | None, str | None]:
    """`YYYY-MM-DD` → dzień + 16:00 (Q3); `YYYY-MM-DDTHH:MM` → bez zmian; ze strefą Europe/Warsaw."""
    if not surowy:
        return None, None
    try:
        if "T" in surowy:
            d, zrodlo = datetime.fromisoformat(surowy), "wyrazenie"
        else:
            d, zrodlo = datetime.fromisoformat(f"{surowy}T{GODZINA_DOMYSLNA}"), "domyslna_godzina"
    except ValueError:
        return None, None
    return d.replace(tzinfo=STREFA).isoformat(timespec="minutes"), zrodlo


def analizuj(tekst: str, *, teraz: datetime | None = None, sprawa: str = "") -> list[Obietnica]:
    """Obietnice NASZE w tekście (reguły v14). Id = `identyfikator(sprawa, zdanie, termin)`."""
    teraz = teraz or datetime.now(timezone.utc)
    wynik = wykrywacz.wykryj(_bez_cytatow(tekst), teraz.isoformat(), autor_zewnetrzny=False, tryb="reguly")
    obietnice = []
    for z in wynik.get("zdania") or []:
        if z.get("etykieta") != "obietnica" or z.get("strona") == "ich":
            continue
        termin, skad = _termin_iso(z.get("termin_obietnicy"))
        ident = identyfikator(sprawa, str(z.get("tekst") or ""), termin)
        obietnice.append(Obietnica(ident, str(z.get("tekst") or ""), termin, skad, float(z.get("pewnosc") or 0),
                                   list(z.get("sygnaly") or [])))
    return obietnice


def termin_z_flagi(wartosc: str, *, dzis=None) -> str:
    """`--obietnica-do`: `2026-10-02` / `2026-10-02 14:00` / `dziś` / `jutro` → ISO ze strefą Europe/Warsaw; dzień bez
    godziny = 16:00 (Q3). Zły zapis = `ValueError` z podpowiedzią (CLI zatrzymuje polecenie PRZED wysłaniem)."""
    from . import szukanie
    try:
        iso, caly_dzien = szukanie.due_at(wartosc, dzis=dzis, strefa=STREFA)
    except Exception as blad:                                  # noqa: BLE001 — ZleWejscie i inne
        raise ValueError(f"--obietnica-do: {blad}") from None
    d = datetime.fromisoformat(iso).astimezone(STREFA)
    if caly_dzien:
        g, m = (int(x) for x in GODZINA_DOMYSLNA.split(":"))
        d = d.replace(hour=g, minute=m)
    return d.replace(second=0, microsecond=0).isoformat(timespec="minutes")


def z_flagi(obietnice: list, tresc: str, sprawa: str) -> list:
    """`--obietnica-do` (1.5.0): obietnice bez terminu dostają datę z flagi (`termin_zrodlo: flaga`). Gdy reguły nie
    znalazły żadnej obietnicy, wołający i tak mówi, że jest — obietnicą staje się pierwsze zdanie wiadomości."""
    termin = OPCJE.get("obietnica_do")
    if not termin:
        return obietnice
    if not obietnice:
        zdanie = next((z for z in re.split(r"(?<=[.!?])\s+|\n+", _bez_cytatow(tresc or "")) if z.strip()), "")
        zdanie = zdanie.strip()[:160] or "obietnica z wiadomości"
        return [Obietnica(identyfikator(sprawa, zdanie, termin), zdanie, termin, "flaga", 1.0, ["flaga"])]
    wynik = []
    for o in obietnice:
        if o.termin:
            wynik.append(o)
        else:
            wynik.append(Obietnica(identyfikator(sprawa, o.zdanie, termin), o.zdanie, termin, "flaga", o.pewnosc,
                                   list(o.sygnaly) + ["flaga"]))
    return wynik


def terminy_przyszle(tekst: str, *, teraz: datetime | None = None) -> list[str]:
    """Daty przyszłe w treści (kickoff `zlec`): ISO lokalne, bez przeszłych odniesień."""
    teraz = teraz or datetime.now(timezone.utc)
    return [t.data for t in wykrywacz.terminy(_bez_cytatow(tekst), teraz) if t.data and not t.przeszly]


def _krotko(termin_iso: str) -> str:
    d = datetime.fromisoformat(termin_iso)
    return d.strftime("%d.%m %H:%M")


def cialo_zadania(o: Obietnica, *, rodzaj: str, numer: str, na_rzecz: str | None) -> tuple[str, str]:
    """(tytuł, treść) zadania-bramki — zwykłym językiem, bez żargonu floty (decyzja Agaty 26.12)."""
    tytul = f"Obietnica do {_krotko(o.termin)}: {o.zdanie}"[:200]
    kto = f" (w imieniu {na_rzecz})" if na_rzecz else ""
    godz = " (godzina przyjęta: 16:00)" if o.termin_zrodlo == "domyslna_godzina" else ""
    tresc = (f"{ZNACZNIK.format(o.id)}\nObietnica z wiadomości ({rodzaj}){kto} na sprawie {numer}:\n\n> {o.zdanie}\n\n"
             f"- termin: {_krotko(o.termin)}{godz}\n\nZamknij to zadanie, gdy obietnica zostanie spełniona.")
    return tytul, tresc


def sciezka_sladu() -> Path | None:
    try:
        from . import klucz
        return klucz.sciezka_konfiguracji() / NAZWA_SLADU
    except Exception:                                          # noqa: BLE001
        return None


def zapisz_slad(wiersz: dict, *, plik: Path | None = None) -> bool:
    """Dopisz wiersz śladu (prawa 600). Nigdy nie rzuca."""
    try:
        cel = plik or sciezka_sladu()
        if cel is None:
            return False
        cel.parent.mkdir(parents=True, exist_ok=True)
        nowy = not cel.exists()
        with cel.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "reguly": WERSJA_REGUL,
                                **{k: (maskuj(v) if k in POLA_TRESCI else v) for k, v in wiersz.items()}}, ensure_ascii=False) + "\n")
        if nowy:
            os.chmod(cel, 0o600)
        return True
    except Exception:                                          # noqa: BLE001
        return False


class Bramka:
    """Hak `api.Klient._po_wyjsciu` (E1 cień). Stan: id konta wołającego (leniwie z `GET /me`)."""

    def __init__(self, *, koordynator: str = "", plik_sladu: Path | None = None, wypisz=None,
                 organizacje: tuple[str, ...] = ORGANIZACJE_FLOTY, tryb: str = "cien"):
        self.tryb = tryb if tryb in TRYBY else "cien"
        self.koordynator = (koordynator or "").strip()
        self.plik_sladu = plik_sladu
        self.organizacje = tuple(organizacje)
        self._ja: str | None = None
        self._toz = None
        self.wypisz = wypisz or (lambda s: print(s, file=sys.stderr))

    def _tozsamosc(self, klient):
        """Tożsamość z `GET /me`, które Kit wykonał NA POCZĄTKU polecenia (`Klient.tozsamosc_odpowiedz`, 1.3.0) — bez
        drugiego żądania; dopiero gdy jej nie ma (np. worker), pyta SF."""
        if self._toz is None:
            from . import tozsamosc
            dane = getattr(klient, "tozsamosc_odpowiedz", None) or klient.kim_jestem()
            self._toz = tozsamosc.z_odpowiedzi(dane)
        return self._toz

    def _konto(self, klient) -> str | None:
        if self._ja is None:
            self._ja = self._tozsamosc(klient).konto_id or ""
        return self._ja or None

    def czy_flota(self, klient) -> bool:
        """Czy Organizacja klienta (X-Tenant-Id) jest na liście Organizacji floty — po slugu z `GET /me`."""
        uuid_org = str(getattr(klient, "organizacja", "") or "")
        if not uuid_org:
            return False
        for o in getattr(self._tozsamosc(klient), "organizacje", []) or []:
            if str(getattr(o, "uuid", "")) == uuid_org:
                return getattr(o, "slug", "") in self.organizacje
        return False

    def _juz_jest(self, klient, ticket_id: str, ident: str) -> str | None:
        znacznik = ZNACZNIK.format(ident)
        for z in klient.zadania_sprawy(ticket_id) or []:
            if znacznik in str(z.get("body_md") or ""):
                return str(z.get("id"))
        return None

    def po_wyjsciu(self, klient, *, rodzaj: str, ticket_id: str, tresc: str | None, zrodlo_id: str = "",
                   numer: str = "") -> list[dict]:
        """Analiza + zadania-bramki + ślad. Zwraca listę wyników (do testów i wydruku). Rzuca tylko w testach atrap —
        `api.Klient` łapie wszystko."""
        if not tresc:
            return []
        if OPCJE.get("bez_obietnicy"):
            return []                                           # 1.4.0: oznaczone w `przed_wyjsciem`, bez zadań
        obietnice = z_flagi(analizuj(tresc, sprawa=ticket_id), tresc, ticket_id)
        wyniki = []
        na_rzecz = getattr(klient, "na_rzecz", None)
        flota = None
        # 1.3.0 (bramka 0.25.48, decyzja Agaty): WSZYSTKIE wiersze „wykryto” najpierw, ZANIM Kit zawoła SF choćby raz
        # (`czy_flota` → `/me`, idempotencja, zadanie) — wolne SF nie zgubi wykrycia. Wynik idzie osobnym wierszem.
        wpisy = []
        for o in obietnice:
            w = {"rodzaj": rodzaj, "sprawa": ticket_id, "zrodlo_id": zrodlo_id, "obietnica_id": o.id, "zdanie": o.zdanie,
                 "termin": o.termin, "termin_zrodlo": o.termin_zrodlo, "pewnosc": o.pewnosc, "na_rzecz": na_rzecz,
                 "zadanie": None, "uwaga": None}
            zapisz_slad({**w, "etap": "wykryto"}, plik=self.plik_sladu)
            wpisy.append((o, w))
        for o, w in wpisy:
            if o.termin:
                w["etap"] = "wynik"
            if o.termin and flota is None:
                try:
                    flota = self.czy_flota(klient)
                except Exception as blad:                       # noqa: BLE001 — nie wiem = nie zakładam
                    flota, w["uwaga"] = False, f"Organizacji nie rozpoznałem ({blad})"
            if o.termin and not flota:
                w["uwaga"] = w["uwaga"] or "Organizacja spoza floty — w cieniu sam ślad, bez zadania"
                self.wypisz(f"bramka obietnic (cień): obietnica „{o.zdanie[:80]}” do {_krotko(o.termin)} — tylko ślad "
                            f"(Organizacja spoza floty)")
            elif o.termin:
                try:
                    istniejace = self._juz_jest(klient, ticket_id, o.id)
                    if istniejace:
                        w["zadanie"], w["uwaga"] = istniejace, "już zarejestrowana"
                    else:
                        ja = self._konto(klient)
                        tytul, tresc_z = cialo_zadania(o, rodzaj=rodzaj, numer=numer or ticket_id, na_rzecz=na_rzecz)
                        z = klient.zaloz_zadanie(tytul=tytul, agent_id=ja, ticket_id=ticket_id, tresc=tresc_z,
                                                 priorytet="high", termin=o.termin, kategoria="obietnica")
                        w["zadanie"] = str((z or {}).get("id") or "") or None
                except Exception as blad:                       # noqa: BLE001 — cień: nigdy nie przerywa
                    w["uwaga"] = f"zadania-bramki nie założyłem: {blad}"
                if na_rzecz and self.koordynator:
                    try:
                        klient.wiadomosc_do(self.koordynator, f"Kopia (bramka obietnic): obietnica w imieniu {na_rzecz} na "
                                            f"{numer or ticket_id}: „{o.zdanie}” — termin {o.termin}"
                                            + (f", zadanie-bramka {w['zadanie']}" if w["zadanie"] else ""))
                        w["kopia"] = self.koordynator
                    except Exception as blad:                   # noqa: BLE001
                        w["uwaga"] = (w["uwaga"] or "") + f"; kopii dla koordynatora nie wysłałem: {blad}"
                self.wypisz(f"bramka obietnic (cień): obietnica „{o.zdanie[:80]}” do {_krotko(o.termin)}"
                            + (f" → zadanie-bramka {w['zadanie']}" if w["zadanie"] else "")
                            + (f" ({w['uwaga']})" if w["uwaga"] else ""))
            else:
                w["uwaga"] = "obietnica bez terminu (podaj datę w treści albo `--bez-obietnicy`, gdy to fałszywy alarm)"
                if self.tryb != "ostrzegaj":                    # w E2 ostrzeżenie padło już przed wysłaniem
                    self.wypisz(f"bramka obietnic (cień): obietnica BEZ TERMINU „{o.zdanie[:80]}” — podaj datę w treści")
            if w.get("etap") == "wynik":
                zapisz_slad({"etap": "wynik", "obietnica_id": o.id, "sprawa": ticket_id, "zadanie": w["zadanie"],
                             "uwaga": w["uwaga"], "kopia": w.get("kopia")}, plik=self.plik_sladu)
            wyniki.append(w)
        return wyniki

    def przed_wyjsciem(self, *, rodzaj: str, ticket_id: str, tresc: str | None) -> list[dict]:
        """E2 (1.4.0): analiza PRZED wysłaniem. `ostrzegaj`: obietnica bez terminu → ostrzeżenie + ślad. `--bez-obietnicy`
        (w każdym trybie poza wyłączonym): wszystkie wykrycia → `oznaczone_falszywe`. Nic nie blokuje i nie woła SF."""
        if not tresc or (self.tryb != "ostrzegaj" and not OPCJE.get("bez_obietnicy")):
            return []
        wyniki = []
        for o in z_flagi(analizuj(tresc, sprawa=ticket_id), tresc, ticket_id):
            w = {"rodzaj": rodzaj, "sprawa": ticket_id, "obietnica_id": o.id, "zdanie": o.zdanie, "termin": o.termin,
                 "termin_zrodlo": o.termin_zrodlo, "pewnosc": o.pewnosc, "zadanie": None, "uwaga": None}
            if OPCJE.get("bez_obietnicy"):
                w["etap"] = "oznaczone_falszywe"
            elif not o.termin:
                w["etap"] = "ostrzezenie"
                self.wypisz(f"bramka obietnic: „{o.zdanie[:80]}” wygląda na obietnicę BEZ TERMINU. Wiadomość wychodzi; "
                            f"następnym razem podaj datę w treści (np. „do pt 16:00”). Jeśli to nie obietnica, "
                            f"dopisz przy takich wysyłkach `--bez-obietnicy`.")
            else:
                continue
            zapisz_slad(w, plik=self.plik_sladu)
            wyniki.append(w)
        return wyniki

    def kickoff(self, *, tresc: str | None, termin_podany: str | None, ticket_id: str, zadanie_id: str = "") -> list[str]:
        """`zlec`: termin w treści bez `--termin` → ślad + linia. Zwraca znalezione terminy."""
        znalezione = terminy_przyszle(tresc or "")
        if znalezione and not termin_podany:
            zapisz_slad({"rodzaj": "kickoff_bez_terminu", "sprawa": ticket_id, "zrodlo_id": zadanie_id,
                         "terminy": znalezione}, plik=self.plik_sladu)
            self.wypisz(f"bramka obietnic (cień): w treści zlecenia jest termin ({', '.join(znalezione[:3])}), a zadanie "
                        f"nie ma `--termin` — podaj go (`--termin`), żeby zadanie miało datę")
        return znalezione


def z_ustawien(konf) -> Bramka | None:
    """Bramka dla klienta Kita albo `None` (tryb `wylaczona`)."""
    t = tryb(konf)
    if t == "wylaczona":
        return None
    ustaw_reguly(konf)
    return Bramka(koordynator=getattr(konf, "koordynator_skrzynka", "") or "", organizacje=organizacje_floty(konf),
                  tryb=t)


# ── tło (1.1.0, watcher 77c076d8): wpis wraca od razu, bramka w wątku, przy wyjściu czekamy ≤ LIMIT_S ─────────────
import atexit as _atexit
import threading as _threading

_WATKI: list = []


def w_tle(praca) -> None:
    """Uruchom `praca()` w wątku (daemon). Wyjątek = linia na stderr. Pierwsze wywołanie rejestruje `czekaj` w atexit."""
    def _owijka():
        try:
            praca()
        except (Exception, SystemExit) as blad:                              # noqa: BLE001 — cień
            print(f"bramka obietnic (cień): analiza nie wyszła ({type(blad).__name__}: {blad}) — wpis JEST wysłany",
                  file=sys.stderr)
    if not _WATKI:
        _atexit.register(czekaj)
    t = _threading.Thread(target=_owijka, name="sf-kit-bramka", daemon=True)
    _WATKI.append(t)
    t.start()


def czekaj(limit_s: float | None = None) -> bool:
    """Poczekaj na bramki w tle łącznie najwyżej `limit_s` (domyślnie `LIMIT_S`). False = coś nie zdążyło (fail-open)."""
    import time as _time
    koniec = _time.monotonic() + (LIMIT_S if limit_s is None else limit_s)
    wszystkie = True
    for t in list(_WATKI):
        t.join(max(0.0, koniec - _time.monotonic()))
        if t.is_alive():
            wszystkie = False
        else:
            _WATKI.remove(t)
    if not wszystkie:
        print(f"bramka obietnic (cień): nie zdążyła w {LIMIT_S:.0f} s — wpis JEST wysłany, ślad tej wiadomości może być "
              f"niepełny", file=sys.stderr)
    return wszystkie

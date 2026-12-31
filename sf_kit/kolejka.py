"""Tryb `kolejka`: agent sam bierze następne zadanie po skończeniu poprzedniego (ADVERTPR-1488, Kit 0.23).

v0.3.0 (25.12.2026) - APro Agents / ireneusz-localhost · Kit 0.25.33 (ADVERTPR-1782, uwaga cezarego): `czy_biore` —
    JEDNA odpowiedź „czy `nastepne` wzięłoby to zadanie” dla `nastepne`, workera i czujki szarży (`kolejka
    --do-wziecia`); notka wstrzymania w najnowszym komentarzu zadania („czeka na”, „wstrzymane”, „do decyzji”);
    zależność z kwalifikatorem wykonawcy („E192 (Brama, k-general)”) nie jest spełniona cudzym E192 w tej sprawie.
v0.2.1 (29.12.2026) - APro Agents / cezary-dpakula · SF-779 (zgłoszenie k-generala): kod zadania z tytułu „SF-4 E6: …”
    (prefiks numeru sprawy/toru przed kodem) — dotąd `set()`, więc `[czeka: E6, E5]` przy E7 kończyło się „E6 (nie ma
    w sprawie)”, choć E6 i E5 są w sprawie (SF-622)
v0.2.0 (02.12.2026) - APro Agents / borys-sf · Kit 0.25.1 (ADVERTPR-1523 AU-1 pkt 8): pilność z `tryb` zadania (SF-121),
    nie z `priority=urgent`, którego zadanie w SF nie ma (`low/medium/high`) — do 0.25.0 instant-urgent nie szło
    pierwsze, a hamulec tempa zatrzymywał pilne
v0.1.0 (30.11.2026) - APro Agents / borys-sf · decyzja Damiana 30.11 01:0x: „agent może sam podejmować kolejne
zadanie, jeśli jest w takim trybie, a my tylko zmieniamy tryby agentów; Ty [Agata] dysponujesz kolejką, a oni
rozładowują kolejkę”.

TRZY TRYBY
══════════
  · `zlecenia` (domyślny, jak dotąd) — agent czeka na doręczenie (`zlec --dostarcz`, kickoff);
  · `kolejka`  — po `/end-task` hak woła `sf-kit nastepne --po-end-task`, które bierze kolejne zadanie;
  · `stop`     — nic nie bierze sam (także przy `--po-end-task`).
Skąd tryb (pierwsze, które jest): pole `tryb` agenta w rejestrze floty `agents.json` (koordynator „zmienia tryby
agentów”) → `tryb` w ustawieniach Kita tego agenta (`sf-kit tryb …`) → `zlecenia`.

KOLEJNOŚĆ
═════════
Tryb zadania SF-121 (instant-urgent > instant > zwykly > niski; w API `tryb` = instant > urgent > normal > low,
starsze SF bez kolumny: flaga `urgent`) → priorytet zadania (high > medium > low) → termin (wcześniejszy, bez
terminu na końcu) → priorytet sprawy (toru) → data zlecenia (starsze pierwsze). Priorytet sprawy dociągamy TYLKO dla remisu na czele listy — pytanie
o każdą sprawę kolejki kosztowałoby żądanie na zadanie.

HAMULEC TEMPA
═════════════
Plik czujki `tracking/tempo/<agent>.json` (`{"wolno": bool, "powod": str}`, pisze go klaudiusz-general). Brak pliku
albo nieczytelny = wolno (hamulec nie może zatrzymać floty awarią pliku). Zadanie pilne (tryb instant albo
instant-urgent, czyli „dziś”) przechodzi zawsze.

Ten moduł jest bez sieci — wołający (cli) podaje listy zadań i funkcję dociągania sprawy. Testy idą na nim.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

TRYBY = ("kolejka", "zlecenia", "stop")
DOMYSLNY_TRYB = "zlecenia"
#: Priorytet SPRAWY (sprawy w SF znają `urgent`); zadanie ma tylko `low/medium/high` — pilność zadania to `tryb`.
RANGA_PRIORYTETU = {"urgent": 0, "high": 1, "medium": 2, "low": 3}
#: SF-121 (`core/tryb.py`): wartość `tryb` w API → ranga. Nazwy Damiana (`tryb_wykonania`) → ta sama wartość.
RANGA_TRYBU = {"instant": 0, "urgent": 1, "normal": 2, "low": 3}
NAZWY_TRYBU = {"instant-urgent": "instant", "instant": "urgent", "zwykly": "normal", "niski": "low"}
#: Tryby „dziś” — omijają hamulec tempa (instant-urgent i instant).
PILNE_TRYBY = ("instant", "urgent")
#: Ile spraw z remisu na czele dociągamy po priorytet (bezpiecznik, nie limit projektowy).
SPRAW_DO_DOCIAGNIECIA = 10
_DALEKO = "9999-12-31T23:59:59"


def ranga(priorytet: str | None) -> int:
    return RANGA_PRIORYTETU.get(str(priorytet or "").strip().lower(), len(RANGA_PRIORYTETU))


def _czas(wartosc) -> str:
    """ISO jako napis do porównań; brak = „daleko” (na końcu)."""
    w = str(wartosc or "").strip()
    return w if w else _DALEKO


def tryb_zadania(z: dict) -> str:
    """Wartość `tryb` zadania (instant | urgent | normal | low). Kolejność źródeł: `tryb` → `tryb_wykonania` →
    flaga `urgent` (SF przed migracją kolumny) → dawne `priority=urgent` (zapisy sprzed 0.25.1) → normal."""
    t = str(z.get("tryb") or "").strip().lower()
    if t in RANGA_TRYBU:
        return t
    t = NAZWY_TRYBU.get(str(z.get("tryb_wykonania") or "").strip().lower(), "")
    if t:
        return t
    if z.get("urgent") is True or str(z.get("priority") or "").strip().lower() == "urgent":
        return "urgent"
    return "normal"


def pilne(z: dict) -> bool:
    return tryb_zadania(z) in PILNE_TRYBY


def klucz_bez_sprawy(z: dict) -> tuple:
    return (RANGA_TRYBU[tryb_zadania(z)], ranga(z.get("priority")), _czas(z.get("deadline") or z.get("due_date")))


def uloz(zadania: Iterable[dict], priorytet_sprawy: Callable[[dict], str | None] | None = None) -> list[dict]:
    """Zadania w kolejności brania. `priorytet_sprawy(zadanie)` → priorytet sprawy-matki albo None (nie wiem).

    Remis na czele (ten sam priorytet zadania i termin) rozstrzyga priorytet sprawy, potem data zlecenia."""
    lista = sorted(zadania, key=lambda z: (klucz_bez_sprawy(z), _czas(z.get("created_at"))))
    if not lista or priorytet_sprawy is None:
        return lista
    czolo = klucz_bez_sprawy(lista[0])
    remis = [z for z in lista if klucz_bez_sprawy(z) == czolo]
    if len(remis) < 2:
        return lista
    znane: dict[str, int] = {}
    for z in remis[:SPRAW_DO_DOCIAGNIECIA]:
        sprawa = str(z.get("ticket_id") or "")
        if sprawa and sprawa not in znane:
            znane[sprawa] = ranga(priorytet_sprawy(z))
    remis_uloz = sorted(remis, key=lambda z: (znane.get(str(z.get("ticket_id") or ""), len(RANGA_PRIORYTETU)),
                                              _czas(z.get("created_at"))))
    reszta = [z for z in lista if klucz_bez_sprawy(z) != czolo]
    return remis_uloz + reszta


def najpierw_tory(zadania: list[dict], tory: str | None) -> list[dict]:
    """ADVERTPR-1790: instant-urgent zawsze pierwsze, potem zadania ze spraw toru agenta, potem reszta — każda grupa
    w kolejności, którą już ustaliło `uloz` (tryb, priorytet, termin, sprawa, data). Tor = numery spraw
    (`ADVERTPR-1601`, porównanie z `ticket_ref` bez wielkości liter) albo uuid (`ticket_id`), po przecinku, średniku
    albo odstępie — z floty SF (`statki_floty.tory_agenta`) albo z ustawienia `tory`. Bez toru = kolejność bez zmian."""
    klucze = {t.lower() for t in re.split(r"[,;\s]+", tory or "") if t}
    if not klucze:
        return list(zadania)

    def _w_torze(z: dict) -> bool:
        return (str(z.get("ticket_ref") or "").strip().lower() in klucze
                or str(z.get("ticket_id") or "").strip().lower() in klucze)

    natychmiast = [z for z in zadania if tryb_zadania(z) == "instant"]          # instant-urgent: przed torem
    reszta = [z for z in zadania if tryb_zadania(z) != "instant"]
    return natychmiast + [z for z in reszta if _w_torze(z)] + [z for z in reszta if not _w_torze(z)]


#: Fotel, na którym agent „siedzi” (jak `statki_floty._STANY_ZAJETE`): zapięty albo zarezerwowany.
STANY_FOTELA_TORU = ("zapiety", "zarezerwowany")


def tory_ze_statkow(statki, slug: str) -> list[str]:
    """Sprawy torów (uuid `tor.sprawa_id`) statków, na których `slug` zajmuje fotel. Kolejność: priorytet statku
    (niższy = ważniejszy, brak na końcu), potem znak. Statek bez toru albo bez sprawy toru — pomijany."""
    if isinstance(statki, dict):
        statki = statki.get("items") or statki.get("statki") or []
    wynik: list[tuple] = []
    for st in statki or []:
        if not isinstance(st, dict):
            continue
        tor = st.get("tor") if isinstance(st.get("tor"), dict) else {}
        sprawa = str(tor.get("sprawa_id") or "").strip()
        if not sprawa or not slug:
            continue
        if any(isinstance(f, dict) and f.get("agent") == slug and f.get("stan") in STANY_FOTELA_TORU
               for f in st.get("fotele") or []):
            prio = st.get("priorytet")
            wynik.append((prio if isinstance(prio, int) else 99, str(st.get("znak") or ""), sprawa))
    widziane: list[str] = []
    for _, _, s in sorted(wynik):
        if s not in widziane:
            widziane.append(s)
    return widziane


# ── tryb ─────────────────────────────────────────────────────────────────────────────────────────────

@dataclass
class Tryb:
    tryb: str
    zrodlo: str            # "agents.json" | "ustawienia Kita" | "domyślny"
    uwaga: str | None = None


def sciezka_rejestru(jawna: str = "") -> Path:
    return Path(jawna or os.environ.get("SF_KIT_AGENTS_JSON") or Path.home() / "config" / "agents.json").expanduser()


def tryb_z_rejestru(slug: str, sciezka: Path) -> str | None:
    """Pole `tryb` wpisu agenta w `agents.json` (po `sf_agent_slug`, potem `id`). Brak pliku/pola/zła wartość = None."""
    try:
        dane = json.loads(sciezka.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    for wpis in (dane.get("agents") if isinstance(dane, dict) else None) or []:
        if not isinstance(wpis, dict):
            continue
        if slug and slug in {str(wpis.get("sf_agent_slug") or ""), str(wpis.get("id") or "")}:
            t = str(wpis.get("tryb") or "").strip().lower()
            return t if t in TRYBY else None
    return None


def ustal_tryb(slug: str, *, z_ustawien: str = "", rejestr: str = "") -> Tryb:
    z_rejestru = tryb_z_rejestru(slug, sciezka_rejestru(rejestr))
    lokalny = (z_ustawien or "").strip().lower()
    lokalny = lokalny if lokalny in TRYBY else ""
    if z_rejestru:
        uwaga = (f"ustawienia Kita mówią „{lokalny}”, ale rejestr floty (agents.json) — „{z_rejestru}”; "
                 f"wygrywa rejestr koordynatora") if lokalny and lokalny != z_rejestru else None
        return Tryb(z_rejestru, "agents.json", uwaga)
    if lokalny:
        return Tryb(lokalny, "ustawienia Kita")
    return Tryb(DOMYSLNY_TRYB, "domyślny")


# ── tempo ────────────────────────────────────────────────────────────────────────────────────────────

@dataclass
class Tempo:
    wolno: bool
    powod: str | None
    zrodlo: str            # ścieżka pliku albo „brak pliku”


def sciezka_tempa(slug: str, katalog: str = "") -> Path:
    baza = Path(katalog or os.environ.get("SF_KIT_TEMPO") or Path.home() / "tracking" / "tempo").expanduser()
    return baza / f"{slug}.json"


def tempo(slug: str, katalog: str = "") -> Tempo:
    p = sciezka_tempa(slug, katalog)
    try:
        dane = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Tempo(True, None, "brak pliku")
    except (OSError, ValueError):
        return Tempo(True, f"plik czujki {p} nieczytelny — traktuję jak „wolno”", str(p))
    if not isinstance(dane, dict):
        return Tempo(True, f"plik czujki {p} nie jest obiektem — traktuję jak „wolno”", str(p))
    wolno = dane.get("wolno")
    return Tempo(wolno is not False, str(dane.get("powod") or "").strip() or None, str(p))


def wolno_brac(zadanie: dict, t: Tempo) -> bool:
    """Hamulec tempa: zadanie pilne (instant / instant-urgent) przechodzi zawsze, reszta tylko przy `wolno`."""
    return t.wolno or pilne(zadanie)

# ── bramka startu (ADVERTPR-1615, 13.12.2026 - ireneusz) ───────────────────────────────────────────
#
# INCYDENT 12.12: `nastepne` (0.24.1) wzięło dariuszowi D05 przy ADVERTPR-1425, choć treść mówiła
# „CZEKA NA START: nie podejmuj, dopóki nie dostaniesz kickoffu od Agaty”. Odłożyć z powrotem się nie dało
# (403: `tasks:own` nie obejmuje powrotu na on_hold w tej konfiguracji) — więc zadanie utknęło w toku.
#
# POLE KANONICZNE: SF (PROD 08f91413) nie ma kolumny bramki w `tasks`; statusy to queued / in_progress /
# on_hold / completed / failed. Kanoniczne „nie bierz” = `status != queued` (on_hold). Bramka w TREŚCI jest
# dziś jedynym śladem „czeka na start” — heurystyka do czasu pola po stronie SF (wymaganie w wpisie na 1615).
#
# DLACZEGO „POCZĄTEK LINII”, A NIE „FRAZA GDZIEKOLWIEK”: opis samego ADVERTPR-1615 zawiera „CZEKA NA START”
# w cudzysłowie, w środku zdania. Szukanie frazy gdziekolwiek pominęłoby zadanie, które naprawia bramkę.
# W D05 fraza stoi w trzeciej linii, pogrubiona, pod nagłówkiem — stąd kilka pierwszych linii i zdjęcie znaczników.

FRAZA_BRAMKI = "czeka na start"
#: Ile pierwszych NIEPUSTYCH linii treści sprawdzamy (nagłówek + pusta + bramka w D05 = linia 2 niepusta).
LINII_BRAMKI = 5
_ZNACZNIKI_MD = re.compile(r"^[\s#>*_\-\[\]`~|]+")


def _normalizuj(tekst: str) -> str:
    bez_ogonkow = unicodedata.normalize("NFKD", tekst or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[\s_\-]+", " ", bez_ogonkow).strip().lower()


def bramka_startu(zadanie: dict) -> str | None:
    """Powód pominięcia albo `None`. Status ≠ queued też tu, bo `nastepne` ma brać TYLKO kolejkę."""
    status = str(zadanie.get("status") or "queued").strip().lower()
    if status != "queued":
        return f"status {status} — nie z kolejki"
    if _normalizuj(zadanie.get("external_id") or "").startswith(FRAZA_BRAMKI):
        return "bramka startu w identyfikatorze („czeka-na-start-…”)"
    tytul = _normalizuj(_ZNACZNIKI_MD.sub("", zadanie.get("title") or ""))
    if tytul.startswith(FRAZA_BRAMKI):
        return "bramka startu w tytule („[czeka na start] …”)"
    niepuste = [l for l in (zadanie.get("body_md") or "").splitlines() if l.strip()][:LINII_BRAMKI]
    for nr, linia in enumerate(niepuste, 1):
        if _normalizuj(_ZNACZNIKI_MD.sub("", linia)).startswith(FRAZA_BRAMKI):
            return f"bramka startu w treści (linia {nr}: „{linia.strip()[:80]}”)"
    return None


# ── zależności (SF-637, wpis dariusza 8ebd2eb6; decyzja Agaty 14.12 05:2x: „sprawdzaj stan”) ─────────
#
# INCYDENT: sześć zadań ADVERTPR-1420 przydzielonych i wziętych mimo niespełnionych zależności; O6 miał w tytule
# tylko „(Z6, Z7)”, a w treści „**Zależy od:** Z6, Z7, W4 · **Bramka:** brak · …” — W4 = queued. Dwie luki:
#   1. `[czeka: E4, E5]` na początku tytułu (konwencja floty) — Kit znał tylko `[czeka na start]`;
#   2. pole „Zależy od:” w treści — Kit go nie czytał.
# ZASADA: kody (E4, W4, Z6, E023, E5v) szukamy wśród zadań TEJ SAMEJ sprawy po początku tytułu („W4 · …”,
# „1420 E5v · …”). Bierzemy, gdy każdy kod ma zadanie `completed` i żadne jego zadanie nie jest otwarte.
# Kod nieznany w sprawie, pozycja `[czeka: …]` niebędąca kodem („opinia prawnika”) albo lista sprawy nieczytelna
# = pomijamy z powodem. Lepiej nie wziąć niż wziąć zadanie, którego nie da się zrobić — odłożyć `tasks:own` nie umie.

#: Kod zadania w planie: 1–3 wielkie litery, cyfry, opcjonalna mała litera wariantu (E5v).
_KOD = r"[A-Z]{1,3}\d{1,4}[a-z]?"
_KOD_RE = re.compile(rf"(?<![\w/-]){_KOD}(?![\w])")
_ZAKRES_RE = re.compile(rf"^({_KOD})\s*[–—-]\s*({_KOD})$")
_CZEKA_TYTUL_RE = re.compile(r"^\[\s*czeka\s*:\s*([^\]]*)\]", re.IGNORECASE)
#: „Zależy od:” (z ogonkami albo bez, w pogrubieniu) — segment do „ · ”, końca zdania albo linii.
_ZALEZY_RE = re.compile(r"zale[żz]y\s+od\s*[*_]*\s*:\s*[*_]*\s*(.+?)(?=\s+·\s+|\.\s|\.$|$)", re.IGNORECASE | re.MULTILINE)
#: ADVERTPR-1782: kod z dopiskiem w nawiasie — „E192 (Brama, k-general)”. Dopisek może nazywać wykonawcę.
_KOD_Z_DOPISKIEM_RE = re.compile(rf"(?<![\w/-])({_KOD})\s*\(([^)]*)\)")
#: Slug agenta w dopisku: małe litery z łącznikiem (`k-general`, `borys-sf`, `cezary-dpakula`). Jednowyrazowe słowo
#: („model”, „Brama”) slugiem jest tylko wtedy, gdy taki wykonawca występuje wśród zadań sprawy.
_SLUG_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)+$")
OTWARTE = ("queued", "in_progress", "on_hold")


def _rozwin(pozycja: str) -> list[str] | None:
    """`E9–E18` → [E9 … E18] (ta sama litera); pojedynczy kod → [kod]; inaczej `None` (to nie kod)."""
    p = pozycja.strip().strip("*_` ")
    if re.fullmatch(_KOD, p):
        return [p]
    m = _ZAKRES_RE.match(p)
    if m:
        a, b = m.group(1), m.group(2)
        la, lb = re.match(r"[A-Z]+", a).group(), re.match(r"[A-Z]+", b).group()
        na, nb = int(re.search(r"\d+", a).group()), int(re.search(r"\d+", b).group())
        if la == lb and na <= nb and nb - na <= 50:
            return [f"{la}{n}" for n in range(na, nb + 1)]
    return None


def dopiski_zaleznosci(zadanie: dict) -> dict[str, set[str]]:
    """`{KOD: {słowa dopisku}}` z „zależy od: E192 (Brama, k-general), P1 (model)” — ADVERTPR-1782. Kody bez dopisku
    nie mają wpisu. Słowa małymi literami, bez pustych."""
    wynik: dict[str, set[str]] = {}
    for seg in _ZALEZY_RE.findall(zadanie.get("body_md") or ""):
        for kod, dopisek in _KOD_Z_DOPISKIEM_RE.findall(seg):
            slowa = {w.strip().lower() for w in re.split(r"[,;/\s]+", dopisek) if w.strip()}
            if slowa:
                wynik.setdefault(kod.upper(), set()).update(slowa)
    return wynik


def zaleznosci(zadanie: dict) -> tuple[list[str], list[str]]:
    """(kody zadań, pozycje opisowe z `[czeka: …]`). Kody z tytułu i z pola „Zależy od:” treści, bez powtórzeń."""
    kody: list[str] = []
    opisowe: list[str] = []
    tytul = re.sub(r"^[\s#>*_`~|]+", "", zadanie.get("title") or "")
    m = _CZEKA_TYTUL_RE.match(tytul)
    if m and _normalizuj(m.group(1)) != FRAZA_BRAMKI:
        for poz in re.split(r"[,;]", m.group(1)):
            if not poz.strip() or poz.strip() in ("…", "..."):
                continue
            rozwiniete = _rozwin(poz)
            if rozwiniete is None:
                opisowe.append(poz.strip())
            else:
                kody += rozwiniete
    for seg in _ZALEZY_RE.findall(zadanie.get("body_md") or ""):
        seg = _KOD_Z_DOPISKIEM_RE.sub(lambda m: m.group(1), seg)      # „E192 (Brama, k-general)” → „E192”
        for poz in re.split(r"[,;/]|\si\s", seg):
            rozwiniete = _rozwin(poz)
            kody += rozwiniete if rozwiniete is not None else _KOD_RE.findall(poz)
    return list(dict.fromkeys(kody)), opisowe


#: Przed kodem może stać numer (`1420 E5v`) albo prefiks sprawy/toru `SF-4 E6:`, `ADVERTPR-1601 E3:` (SF-779).
_GLOWA_RE = re.compile(rf"^(?:\d+\s+|[A-Z][A-Z0-9]*-\d+\s+)?((?:{_KOD})(?:\s*[/+]\s*{_KOD})*)(?=\s*[·:\-–—(]|\s|$)")


def _kody_zadania(z: dict) -> set[str]:
    """Kody, które zadanie WYKONUJE — z głowy tytułu: „W4 · …”, „1420 E5v · …”, „SF-4 E6: …” (SF-779), „TOR Nowy sklep · E002: …”,
    „TOR · E028/E029 …”. Głowa = początek pierwszego albo drugiego segmentu „ · ”. Wzmianki dalej („odbiór E139a”,
    „przegląd … przed E139b”) to inne zadania — nie liczą się (1420: 924 zadania, przegląd 14.12)."""
    t = re.sub(r"^[\s#>*_`~|]+", "", z.get("title") or "")
    t = _CZEKA_TYTUL_RE.sub("", t).strip()
    for seg in re.split(r"\s+·\s+", t)[:2]:
        m = _GLOWA_RE.match(seg.strip())
        if m:
            return set(re.findall(_KOD, m.group(1)))
    return set()


def niespelnione_zaleznosci(zadanie: dict, rodzenstwo: list[dict] | None, *, blad: str | None = None) -> str | None:
    """Powód pominięcia albo `None` (zależności spełnione albo brak). `rodzenstwo` = zadania tej samej sprawy."""
    kody, opisowe = zaleznosci(zadanie)
    if opisowe:
        return f"czeka: {', '.join(opisowe)} (nie zadanie — znacznik zdejmuje koordynator)"
    if not kody:
        return None
    if rodzenstwo is None:
        return f"zależy od {', '.join(kody)}, a zadań sprawy nie odczytałem ({blad or 'brak sprawy'})"
    po_kodzie: dict[str, list[dict]] = {}
    wykonawcy = {str(z.get("assigned_agent_slug") or "").lower() for z in rodzenstwo} - {""}
    for z in rodzenstwo:
        if str(z.get("id")) == str(zadanie.get("id")):
            continue
        for k in _kody_zadania(z):
            po_kodzie.setdefault(k.lower(), []).append(z)
    dopiski = dopiski_zaleznosci(zadanie)
    braki: list[str] = []
    for kod in kody:
        lista = po_kodzie.get(kod.lower(), [])
        # ADVERTPR-1782: „E192 (Brama, k-general)” — liczy się E192 TEGO wykonawcy. Na 1420 E192 borysa (inny tor)
        # był completed i P11 cezarego przeszło, choć E192 k-generala nie było. Kod się powtarza między torami.
        kogo = {w for w in dopiski.get(kod.upper(), set()) if _SLUG_RE.match(w) or w in wykonawcy}
        if kogo and lista:
            swoje = [z for z in lista if str(z.get("assigned_agent_slug") or "").lower() in kogo]
            if not swoje:
                inni = sorted({str(z.get("assigned_agent_slug") or "?") for z in lista})
                braki.append(f"{kod} (w sprawie jest {kod} wykonawcy {', '.join(inni)}, a zależność wskazuje "
                             f"{', '.join(sorted(kogo))})")
                continue
            lista = swoje
        stany = [str(z.get("status") or "") for z in lista]
        if not lista:
            braki.append(f"{kod} (nie ma w sprawie)")
        elif any(s in OTWARTE for s in stany) or "completed" not in stany:
            braki.append(f"{kod} ({'/'.join(sorted(set(stany)))})")
    return f"czeka na {', '.join(braki)}" if braki else None


def _klucz_pamieci(ticket_id: str, kody: list[str]) -> tuple[str, tuple[str, ...]]:
    """Klucz pamięci odczytu zadań sprawy: sprawa + KODY. 0.25.31 (SF-755) czyta tylko zadania z kodami zależności
    (`zadania_z_kodami`), więc wynik dla P11 (E192, P1, M4) nie jest listą sprawy dla P15 (M3, P2, P13, Z4) — sama
    sprawa jako klucz dawała P15 fałszywe „nie ma w sprawie” (znalezione na PROD 25.12, poprawka 0.25.33)."""
    return ticket_id, tuple(sorted({k.upper() for k in kody}))


def zadania_z_kodami(klient, ticket_id: str, zadanie: dict) -> dict:
    """Zadania sprawy do sprawdzenia zależności `zadanie` — SF-755: tylko te z kodami zależności w tytule
    (`Klient.zadania_sprawy_dla_kodow`), nie cała lista sprawy co takt. Klient bez tej metody (atrapa, starszy
    Kit w integracji) → pełna lista, jak dotąd."""
    po_kodach = getattr(klient, "zadania_sprawy_dla_kodow", None)
    if callable(po_kodach):
        return po_kodach(ticket_id, zaleznosci(zadanie)[0])
    return klient.zadania_sprawy_stronami(ticket_id)


def odsiej_zaleznosci(zadania: Iterable[dict], zadania_sprawy) -> tuple[list[dict], list[tuple[dict, str]]]:
    """(do wzięcia, [(pominięte, powód)]). `zadania_sprawy(z)` → (lista|None, błąd|None); woła się tylko dla zadań
    z zależnościami i raz na sprawę (wynik w pamięci)."""
    pamiec: dict[str, tuple[list[dict] | None, str | None]] = {}
    brac: list[dict] = []
    pominiete: list[tuple[dict, str]] = []
    for z in zadania:
        kody, opisowe = zaleznosci(z)
        rodzenstwo, blad = None, None
        if kody and not opisowe:
            tid = str(z.get("ticket_id") or "")
            if tid:
                klucz = _klucz_pamieci(tid, kody)
                if klucz not in pamiec:
                    pamiec[klucz] = zadania_sprawy(z)
                rodzenstwo, blad = pamiec[klucz]
        powod = niespelnione_zaleznosci(z, rodzenstwo, blad=blad)
        if powod:
            pominiete.append((z, powod))
        else:
            brac.append(z)
    return brac, pominiete


# ── notka wstrzymania (ADVERTPR-1782) ────────────────────────────────────────────────────────────────
#
# INCYDENT 25.12: zadanie queued wstrzymane słownie przez koordynatora (9c7866c1) i oddane z notką „czeka na decyzje”
# (191ae33a, SF-629) — `nastepne` je brało, czujka szarży liczyła je jako pracę („stoisz X min”). Koordynator nie ma
# w SF pola „wstrzymane w kolejce”; ślad zostaje w KOMENTARZU zadania (`--notka`, `odbierz`, wpis wykonawcy).
# ZASADA: liczy się NAJNOWSZY komentarz — zdjęcie wstrzymania to po prostu nowszy komentarz.
# 0.25.35 (bramka f0f7a476, pkt 2 watchera): słowa w dowolnym miejscu łapały zdania o przeciwnym sensie („nie jest już
# wstrzymane”, „Nie czeka na nikogo”, „PILNE: klient czeka na wynik”, „żeby nie brać danych do logów”). Teraz:
#   1. jawny znacznik na POCZĄTKU komentarza: `WSTRZYMANE:` = nie biorę, `WZNOWIONE:` = biorę (wygrywa ze słowami);
#   2. bez znacznika — słowo wstrzymania tylko NA POCZĄTKU ZDANIA („Czeka na decyzję…”, „czeka: P4” (SF-786: tak odkłada
#      zadanie wykonawca, który nie ma `on_hold`), „Wstrzymane do…”, „STOP, …”,
#      „Poczekaj…”, „Na razie odłóż”); „Nie czeka na…” przeciwnie (zdanie zaczyna się od „nie”, a nie od frazy).
_ZNACZNIK_RE = re.compile(r"^(WSTRZYMAN[EO]|WZNOWION[EO])\b", re.IGNORECASE)
_POCZATEK_WSTRZYMANIA_RE = re.compile(
    r"^(?:czeka\s*:|czeka(?:j[aą])?\s+na\b|wstrzyma\w*|do\s+decyzji\b|nie\s+bra[ćc]\b|nie\s+bierz\b|zablokowan\w*|stop\b|"
    r"poczekaj\w*|od[łl][óo][żz]\w*|na\s+razie\s+(?:od[łl][óo][żz]|nie\s+bra[ćc]|nie\s+bierz|wstrzyma)\w*)",
    re.IGNORECASE)
_ZNACZNIKI_ZDANIA = re.compile(r"^[\s*_>#`~\-–—•]+")


def _zdania(tresc: str) -> list[str]:
    return [_ZNACZNIKI_ZDANIA.sub("", z) for z in re.split(r"(?<=[.!?;:])\s+|\n+", tresc) if z.strip()]


def czy_wstrzymane(tresc: str) -> bool:
    """Czy komentarz wstrzymuje zadanie (znacznik albo fraza na początku zdania) — patrz zasada wyżej."""
    poczatek = _ZNACZNIKI_ZDANIA.sub("", tresc or "")
    znacznik = _ZNACZNIK_RE.match(poczatek)
    if znacznik:
        return znacznik.group(1).upper().startswith("WSTRZYMAN")
    return any(_POCZATEK_WSTRZYMANIA_RE.match(z) for z in _zdania(tresc or ""))


def komentarze_z_odpowiedzi(odp) -> list[dict]:
    """Lista komentarzy ze szczegółu zadania (`GET /tasks/{id}` → `comments`); cokolwiek innego = pusta lista."""
    lista = odp.get("comments") if isinstance(odp, dict) else None
    return [k for k in lista if isinstance(k, dict)] if isinstance(lista, list) else []


# ── karencja oddania (SF-783, Kit 0.25.71) ───────────────────────────────────────────────────────────────
#
# ZGŁOSZENIE: wykonawca oddaje zadanie do kolejki z notką („E14 — wraca po zakończeniu P4”, „oddaję, bo …”), a
# `nastepne` podaje mu je z powrotem od razu — notka nie zaczynała się frazą wstrzymania, więc nic jej nie łapało.
# ZASADA: `zadanie --status queued --notka X` zapisuje komentarz `ODDANE: X`. Najnowszy komentarz `ODDANE:` młodszy
# niż KARENCJA_ODDANIA_H = nie biorę (oddanie to decyzja „nie teraz”, bez względu na słowa). Po karencji działa zwykła
# reguła wyżej — „ODDANE: czeka na decyzję” dalej wstrzymuje bez terminu, „ODDANE: wraca po P4” wraca do kolejki.
# Kit nigdy nie bierze zadania wcześniej niż przed 0.25.71. Wybór zamiast `on_hold` przez wykonawcę: SF daje `on_hold`
# tylko prowadzącemu (`tasks:own` = 403), a odłożone tak zadanie ktoś musiałby ręcznie przywrócić.
ZNACZNIK_ODDANIA = "ODDANE:"
KARENCJA_ODDANIA_H = 24
_ODDANIE_RE = re.compile(r"^ODDAN[EO]\s*:", re.IGNORECASE)


def czy_oddanie(zadanie: dict, slug: str | None) -> bool:
    """Czy `--status queued` to ODDANIE: wykonawca (`slug`) odkłada własne zadanie, które ma w toku albo w kolejce.
    Koordynator na cudzym zadaniu i powrót z `on_hold`/`completed` to wznowienie — bez karencji (zwykła reguła notki)."""
    return bool(slug) and zadanie.get("assigned_agent_slug") == slug and zadanie.get("status") in ("in_progress", "queued")


def notka_oddania(notka: str) -> str:
    """Treść komentarza przy oddaniu do kolejki: `ODDANE: <notka>`; notka z jawnym znacznikiem zostaje bez zmian."""
    tekst = (notka or "").strip()
    if _ODDANIE_RE.match(tekst) or _ZNACZNIK_RE.match(tekst) or _CZEKA_DO_RE.match(tekst):
        return tekst
    return f"{ZNACZNIK_ODDANIA} {tekst}"


# ── termin „nie wcześniej niż” (ADVERTPR-1822, 31.12.2026) ──────────────────────────────────────────────────────
#
# ZGŁOSZENIE: zadanie z częścią „wieczorem, po 20:05” — rano po części 1 czujka szarży budziła agenta („stoisz 35 min,
# a masz zadanie w toku”), a oddanie do kolejki (`ODDANE:`) dawało karencję 24 h, czyli powrót PO terminie.
# ZASADA: `zadanie <id> --status queued --czekaj-do CZAS --notka X` zapisuje komentarz `CZEKA DO: <ISO UTC> · X`.
# Najnowszy taki komentarz = nie biorę do CZAS, potem biorę od razu (bez karencji oddania i bez czytania słów notki).
# Bez pola w SF: znacznik w komentarzu, jak `ODDANE:` i `czeka:` — ta sama reguła w `nastepne`, workerze i czujce
# szarży (`powod_notki` → `czy_biore`). Nieczytelny czas w ręcznie wpisanym znaczniku = nie biorę (z powodem).
ZNACZNIK_CZEKA_DO = "CZEKA DO:"
_CZEKA_DO_RE = re.compile(r"^CZEKA\s+DO\s*:\s*(\S+)", re.IGNORECASE)


def notka_czekaj_do(kiedy, notka: str) -> str:
    """Komentarz `CZEKA DO: <ISO UTC, minuty> · <notka>`; `kiedy` = datetime ze strefą."""
    from datetime import timezone
    czas = kiedy.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    tekst = " ".join((notka or "").split())
    return f"{ZNACZNIK_CZEKA_DO} {czas}" + (f" · {tekst}" if tekst else "")


#: Najdalej tyle dni naprzód sięga `--czekaj-do` — dalszy termin to praca na później: on_hold u prowadzącego.
CZEKAJ_DO_MAKS_DNI = 14


def czas_czekania(tekst: str, teraz=None):
    """`--czekaj-do`: „20:05” (dziś), „dziś 20:05”, „jutro 9:00”, „2026-12-31 20:05” albo ISO ze strefą → datetime
    w strefie Europe/Warsaw. Przeszły, dalej niż CZEKAJ_DO_MAKS_DNI albo nieczytelny = ValueError z przykładem."""
    from datetime import datetime, timedelta, timezone
    from zoneinfo import ZoneInfo
    strefa = ZoneInfo("Europe/Warsaw")
    teraz = (teraz or datetime.now(timezone.utc)).astimezone(strefa)
    w = " ".join((tekst or "").strip().lower().split())
    przyklad = "Podaj np. „20:05” (dziś), „jutro 9:00” albo „2026-12-31 20:05” (czas polski)."
    dzien = teraz.date()
    for slowo, przesun in (("dziś ", 0), ("dzis ", 0), ("dzisiaj ", 0), ("jutro ", 1)):
        if w.startswith(slowo):
            dzien, w = dzien + timedelta(days=przesun), w[len(slowo):].strip()
            if not re.fullmatch(r"\d{1,2}:\d{2}", w):         # „jutro 2027-01-05 10:00” — dwa różne dni naraz
                raise ValueError(f"--czekaj-do: nie rozumiem „{tekst}”. {przyklad}")
            break
    kiedy = None
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", w)
    if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
        kiedy = datetime(dzien.year, dzien.month, dzien.day, int(m.group(1)), int(m.group(2)), tzinfo=strefa)
    elif re.fullmatch(r"\d{4}-\d{2}-\d{2}[ t]\d{1,2}:\d{2}(:\d{2})?([+-]\d{2}:?\d{2}|z)?", w):
        try:
            w = re.sub(r"[ t](\d):", r"T0\1:", w)            # „2027-01-05 9:00” jak „jutro 9:00”
            kiedy = datetime.fromisoformat(w.upper().replace(" ", "T").replace("Z", "+00:00"))
        except ValueError:
            kiedy = None
        if kiedy is not None and kiedy.tzinfo is None:
            kiedy = kiedy.replace(tzinfo=strefa)
    if kiedy is None:
        raise ValueError(f"--czekaj-do: nie rozumiem „{tekst}”. {przyklad}")
    if kiedy <= teraz:
        raise ValueError(f"--czekaj-do: {kiedy.astimezone(strefa):%d.%m %H:%M} już minęło. {przyklad}")
    if kiedy - teraz > timedelta(days=CZEKAJ_DO_MAKS_DNI):
        raise ValueError(f"--czekaj-do: najdalej {CZEKAJ_DO_MAKS_DNI} dni naprzód; dłuższe czekanie — poproś "
                         f"koordynatora o on_hold.")
    return kiedy.astimezone(strefa)


def czekaj_do_z_komentarza(tresc: str):
    """(czy znacznik, datetime albo None) z komentarza zaczynającego się od `CZEKA DO:`."""
    m = _CZEKA_DO_RE.match(_ZNACZNIKI_ZDANIA.sub("", tresc or ""))
    if not m:
        return False, None
    return True, _czas_iso(m.group(1).rstrip(".,;·"))


def _najnowszy_komentarz(komentarze: Iterable[dict] | None) -> dict | None:
    lista = [k for k in komentarze or [] if isinstance(k, dict) and (k.get("content") or "").strip()]
    return max(lista, key=lambda k: str(k.get("created_at") or "")) if lista else None


def powod_notki(komentarze: Iterable[dict] | None, teraz=None, karencja_h: int = KARENCJA_ODDANIA_H) -> str | None:
    """Powód pominięcia z najnowszego komentarza: karencja oddania (SF-783) albo notka wstrzymania (1782); `None` = biorę."""
    from datetime import datetime, timedelta, timezone
    najnowszy = _najnowszy_komentarz(komentarze)
    if najnowszy is None:
        return None
    surowa = str(najnowszy.get("content"))
    tresc = " ".join(surowa.split())
    # ADVERTPR-1822: `CZEKA DO:` wygrywa z karencją oddania i ze słowami notki — przed terminem nie biorę, po nim biorę.
    jest, do_kiedy = czekaj_do_z_komentarza(surowa)
    if jest:
        if do_kiedy is None:
            return f"znacznik „CZEKA DO” bez czytelnego czasu — nie biorę, popraw go nowym --czekaj-do: „{tresc[:120]}”"
        if (teraz or datetime.now(timezone.utc)) < do_kiedy:
            from zoneinfo import ZoneInfo                  # serwery floty stoją w UTC, a termin podano po polsku
            return f"czeka do {do_kiedy.astimezone(ZoneInfo('Europe/Warsaw')):%d.%m %H:%M} czasu polskiego (potem wraca od razu): „{tresc[:120]}”"
        return None
    # SF-786 (bramka 29.12): „ODDANE: czeka: …” czeka BEZ terminu — nie obiecujemy „wraca po …” z karencji oddania.
    if _ODDANIE_RE.match(_ZNACZNIKI_ZDANIA.sub("", surowa)) and not czy_wstrzymane(surowa):
        kiedy = _czas_iso(najnowszy.get("created_at"))
        if kiedy is not None:
            powrot = kiedy + timedelta(hours=karencja_h)
            if (teraz or datetime.now(timezone.utc)) < powrot:
                return (f"oddane do kolejki {kiedy.astimezone():%d.%m %H:%M} — wraca po {powrot.astimezone():%d.%m %H:%M} "
                        f"(karencja {karencja_h} h): „{tresc[:120]}”")
    return f"notka: „{tresc[:140]}”" if czy_wstrzymane(surowa) else None


def notka_wstrzymania(komentarze: Iterable[dict] | None) -> str | None:
    """Treść najnowszego komentarza zadania, gdy go wstrzymuje (`czy_wstrzymane`); inaczej `None`."""
    najnowszy = _najnowszy_komentarz(komentarze)
    if najnowszy is None:
        return None
    tresc = " ".join(str(najnowszy.get("content")).split())
    return tresc[:140] if czy_wstrzymane(str(najnowszy.get("content"))) else None


# ── blokery z pola zależności SF (ADVERTPR-1778, uwaga k-przystani cb873928; Kit 0.25.43) ─────────────────────
#
# `zlec --po ID` zapisuje relację SF-399 „ID blokuje zadanie”. Dotąd Kit czytał zależności tylko z tytułu
# (`[czeka: X]`) i treści („Zależy od:”) — zadanie z relacją bez dopisku w treści szło do `nastepne` i do licznika
# czujki szarży. Zasada: NAJPIERW pole SF (relacja), treść pomocniczo. Bloker = zadanie, które nie jest `completed`
# ani `cancelled`; bloker niewidoczny dla klucza = nie biorę (nie wiem, czy skończony). Błąd ODCZYTU relacji nie
# blokuje (zostają zależności z treści) — chwilowa awaria SF nie może zatrzymać całej floty.

RODZAJ_BLOKUJE = "blokuje"
TYPY_ZADANIA = ("task", "zadanie")
BLOKER_ZROBIONY = ("completed", "cancelled", "canceled")


def niespelnione_blokery(zadanie: dict, relacje: list[dict] | None, status_zadania) -> str | None:
    """Powód albo `None`. `relacje` = pozycje `GET /relacje?byt=task:<id>`; `status_zadania(id)` → (status, tytuł)."""
    tid = str(zadanie.get("id") or "")
    czekam: list[str] = []
    for r in relacje or []:
        cel, zr = r.get("cel") or {}, r.get("zrodlo") or {}
        if r.get("rodzaj") != RODZAJ_BLOKUJE or str(cel.get("id")) != tid or cel.get("typ") not in TYPY_ZADANIA:
            continue
        if zr.get("typ") not in TYPY_ZADANIA:
            continue
        if zr.get("dostepny") is False:
            czekam.append(f"{str(zr.get('id'))[:8]} (niewidoczne dla klucza)")
            continue
        try:
            status, tytul = status_zadania(str(zr.get("id")))
        except Exception as blad:                  # noqa: BLE001 — bloker nieczytelny = nie wiem, czy skończony
            if getattr(blad, "kod", None) == 404:
                # 0.25.44 (watcher 7a490834): bloker SKASOWANY — relacja wisi, ale nie ma na co czekać; inaczej zadanie
                # byłoby pomijane na stałe. Nie blokuje (relację zdejmie koordynator przy okazji).
                continue
            czekam.append(f"{str(zr.get('id'))[:8]} (nie odczytałem: {blad})")
            continue
        if status not in BLOKER_ZROBIONY:
            czekam.append(f"„{(tytul or zr.get('etykieta') or str(zr.get('id'))[:8])[:60]}” ({status or 'status nieznany'})")
    return f"czeka na zadanie (relacja „blokuje” w SF): {'; '.join(czekam)}" if czekam else None


def blokery_klientem(klient):
    """Funkcja `z → powód|None` dla `powod_niebrania(blokery=…)`: relacje zadania i status każdego blokera przez Kit."""
    def _sprawdz(z: dict) -> str | None:
        org = z.get("_org")
        kl = klient.w_organizacji(org.uuid) if org is not None and hasattr(klient, "w_organizacji") else klient
        czytaj = getattr(kl, "relacje_bytu", None)
        if not callable(czytaj) or not z.get("id"):
            return None
        try:
            relacje = czytaj("task", str(z["id"]))
        except Exception:                          # noqa: BLE001 — błąd odczytu relacji nie blokuje (patrz wyżej)
            return None

        def _status(ident: str):
            d = kl.zadanie(ident) or {}
            d = d.get("zadanie") if isinstance(d.get("zadanie"), dict) else d
            return d.get("status"), d.get("title")
        return niespelnione_blokery(z, relacje, _status)
    return _sprawdz


# ── martwe zadania (SF-771; reguła 1:1 z dyspozytorem floty `wez_nastepne` 1.2.0, ADVERTPR-1488; Kit 0.25.69) ──────
#
# `nastepne` wybrałoby zadanie URGENT „deploy na PROD” ze sprawy rozwiązanej dwa miesiące wcześniej. Zadanie w kolejce
# jest MARTWE, gdy (1) jego sprawa ma status `resolved` albo `closed`, albo (2) zadanie jest starsze niż
# `martwe_wiek_dni` (data z końcówki external_id `…-RRRRMMDD`, gdy jej nie ma — `created_at`) i na sprawie nie ma wpisu
# od `martwe_cisza_dni` (albo nie ma żadnego). Martwe pomijamy z powodem w wypisie — decyzję (zamknąć / odświeżyć)
# podejmuje koordynator, nie agent. Nieudany odczyt sprawy = fail-open: bierzemy jak dotąd (awaria SF nie może
# zatrzymać floty). Zadanie bez sprawy nie jest martwe (nie ma czego sprawdzić).

STATUSY_SPRAWY_ZAMKNIETE = ("resolved", "closed")
MARTWE_WIEK_DNI = 30
MARTWE_CISZA_DNI = 14
_DATA_EXT = re.compile(r"(20\d{6})$")


def _czas_iso(wartosc):
    from datetime import datetime, timezone
    if not wartosc:
        return None
    try:
        d = datetime.fromisoformat(str(wartosc).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def data_zadania(zadanie: dict):
    """Data zadania jak u dyspozytora: końcówka external_id `RRRRMMDD` (północ czasu lokalnego), inaczej `created_at`."""
    from datetime import datetime
    m = _DATA_EXT.search(str(zadanie.get("external_id") or ""))
    if m:
        try:
            return datetime.strptime(m.group(1), "%Y%m%d").astimezone()
        except ValueError:
            pass
    return _czas_iso(zadanie.get("created_at"))


def _numer_sprawy(karta: dict) -> str:
    if karta.get("ticket_number"):
        return f"{karta.get('ticket_prefix') or ''}-{karta.get('ticket_number')}".strip("-")
    return str(karta.get("id") or "?")[:8]


def _ostatni_wpis(klient, ticket_id: str, karta: dict):
    """(znane, czas|None): czas najnowszego wpisu sprawy; `znane=False` = nie wiadomo (wtedy fail-open).
    Okno karty na sprawie dłuższej niż `SUFIT_KARTY` jest z NAJSTARSZYCH wpisów (watcher baf41a02) — wtedy ogon dziennika."""
    from . import kontekst
    wpisy = [w for w in karta.get("entries") or [] if isinstance(w, dict)]
    strona = karta.get("wpisy_strona") if isinstance(karta.get("wpisy_strona"), dict) else {}
    if strona.get("kursor_wczesniej") and int(strona.get("razem") or 0) > kontekst.SUFIT_KARTY:
        wpisy = kontekst._ogon_dziennika(klient, ticket_id, 1)
        if wpisy is None:
            return False, None
    if not wpisy and int(strona.get("razem") or 0) > 0:      # bramka 29.12: wpisy są, tylko nie widać ich w oknie (ukryte)
        wpisy = kontekst._ogon_dziennika(klient, ticket_id, 1)
        if not wpisy:
            return False, None                               # nie wiemy, kiedy był ruch → fail-open, nie „brak wpisów”
    czasy = [c for c in (_czas_iso(w.get("created_at") or w.get("kiedy")) for w in wpisy) if c]
    if wpisy and not czasy:
        return False, None
    return True, (max(czasy) if czasy else None)


def powod_martwego(zadanie: dict, karta: dict | None, ostatni_wpis, teraz, *, wiek_dni: int = MARTWE_WIEK_DNI,
                   cisza_dni: int = MARTWE_CISZA_DNI) -> str | None:
    """Powód pominięcia albo `None`. `karta` = pola sprawy (None = nie odczytano → fail-open); `ostatni_wpis` =
    funkcja `() → (znane, czas|None)`, wołana TYLKO dla zadania starszego niż `wiek_dni` (oszczędza żądania)."""
    from datetime import timedelta
    if not karta:
        return None
    numer = _numer_sprawy(karta)
    status = str(karta.get("status") or "").strip().lower()
    if status in STATUSY_SPRAWY_ZAMKNIETE:
        return f"sprawa {numer} {status}"
    data = data_zadania(zadanie)
    if data is None or data >= teraz - timedelta(days=wiek_dni):
        return None
    znane, ost = ostatni_wpis()
    if not znane:
        return None
    if ost is None or ost < teraz - timedelta(days=cisza_dni):
        kiedy = f"{ost.astimezone():%d.%m}" if ost else "brak"
        return f"zadanie > {wiek_dni} dni, sprawa {numer} bez wpisu od {kiedy}"
    return None


#: SF-783/P2 (0.25.73): rodzaje powodów pominięcia — do podsumowania `status --kolejka --do-wziecia` (czujka, koordynator).
RODZAJE_POWODU = ("martwe", "oddane", "wstrzymane", "czeka", "nieczytelne")


def rodzaj_powodu(powod: str | None) -> str | None:
    """`martwe` (sprawa zamknięta / stare bez ruchu) · `oddane` (karencja oddania) · `wstrzymane` (notka) · `czeka`
    (zależności, relacje „blokuje”, bramka startu) · `nieczytelne` (nie odczytałem — ostrożnie nie biorę); None = biorę."""
    if not powod:
        return None
    if czy_martwy_powod(powod):
        return "martwe"
    if powod.startswith("oddane do kolejki"):
        return "oddane"
    if powod.startswith("notka:"):
        return "wstrzymane"
    if "nie odczytałem" in powod or "niekompletna" in powod or powod.startswith("nie sprawdziłem"):
        return "nieczytelne"
    return "czeka"


def podsumowanie_pominietych(powody) -> str:
    """„Pominięte (nie do wzięcia): 4 — martwe 2, oddane w karencji 1, wstrzymane 1” albo pusty napis."""
    licz = {r: 0 for r in RODZAJE_POWODU}
    for p in powody:
        r = rodzaj_powodu(p)
        if r:
            licz[r] += 1
    razem = sum(licz.values())
    if not razem:
        return ""
    etykiety = {"martwe": "martwe (do zamknięcia albo odświeżenia)", "oddane": "oddane w karencji",
                "wstrzymane": "wstrzymane notką", "czeka": "czeka na inne zadanie albo start",
                "nieczytelne": "nie dało się sprawdzić"}
    return (f"Pominięte (nie do wzięcia): {razem} — "
            + ", ".join(f"{etykiety[r]} {n}" for r, n in licz.items() if n))


def czy_martwy_powod(powod: str | None) -> bool:
    """Czy powód pominięcia pochodzi z reguły martwego zadania (do licznika w komunikacie)."""
    return bool(powod) and bool(_POWOD_MARTWEGO.match(powod))


_POWOD_MARTWEGO = re.compile(r"^(sprawa \S+ (resolved|closed)|zadanie > \d+ dni, sprawa \S+ bez wpisu od \S+)$")


def martwe_klientem(klient, *, wiek_dni: int = MARTWE_WIEK_DNI, cisza_dni: int = MARTWE_CISZA_DNI,
                    karty: dict | None = None, teraz=None):
    """Funkcja `z → powód|None` dla `powod_niebrania(martwe=…)`. Karta sprawy z oknem jednego wpisu, w pamięci
    `karty` (ticket_id → karta|None) — `nastepne` czyta tę samą kartę po priorytet, więc drugiego żądania nie ma."""
    from datetime import datetime, timezone
    from . import kontekst
    pamiec_kart = {} if karty is None else karty

    def _sprawdz(z: dict) -> str | None:
        tid = str(z.get("ticket_id") or "")
        if not tid:
            return None
        org = z.get("_org")
        kl = klient.w_organizacji(org.uuid) if org is not None and hasattr(klient, "w_organizacji") else klient
        if tid not in pamiec_kart:
            try:
                pamiec_kart[tid] = kontekst.karta(kl, tid, ostatnie=1)
            except Exception:                      # noqa: BLE001 — fail-open: sprawy nie odczytałem, biorę jak dotąd
                pamiec_kart[tid] = None
        karta = pamiec_kart[tid] if isinstance(pamiec_kart[tid], dict) else None

        def _ost():
            try:
                return _ostatni_wpis(kl, tid, karta or {})
            except Exception:                      # noqa: BLE001 — fail-open
                return False, None
        return powod_martwego(z, karta, _ost, teraz or datetime.now(timezone.utc),
                              wiek_dni=wiek_dni, cisza_dni=cisza_dni)
    return _sprawdz


def progi_martwych(konf) -> dict:
    """`martwe_wiek_dni` / `martwe_cisza_dni` z konfiguracji (te same nazwy co u dyspozytora floty)."""
    def _dni(nazwa: str, domyslne: int) -> int:
        try:
            v = int(getattr(konf, nazwa, None) or domyslne)
        except (TypeError, ValueError):
            return domyslne
        return v if v > 0 else domyslne
    return {"wiek_dni": _dni("martwe_wiek_dni", MARTWE_WIEK_DNI), "cisza_dni": _dni("martwe_cisza_dni", MARTWE_CISZA_DNI)}


def powod_niebrania(zadanie: dict, zadania_sprawy, pamiec: dict, komentarze=None, blokery=None,
                    martwe=None) -> str | None:
    """Bramka startu (1615), martwe zadanie (SF-771), blokery z relacji SF (1778), niespełnione zależności z treści
    (SF-637) albo notka wstrzymania (1782) — powód albo `None`.
    `zadania_sprawy(z)` → (lista|None, błąd|None), wołane tylko przy zależnościach; `pamiec` = wyniki per sprawa.
    `martwe(z)` → powód|None (sprawa resolved/closed, stare bez ruchu; `None` = bez tej kontroli).
    `blokery(z)` → powód|None (relacje „blokuje”; `None` = bez tej kontroli).
    `komentarze(z)` → lista komentarzy zadania (wołane NA KOŃCU, gdy reszta przepuszcza; `None` = bez tej kontroli)."""
    powod = bramka_startu(zadanie)
    if powod:
        return powod
    if martwe is not None:
        powod = martwe(zadanie)
        if powod:
            return powod
    if blokery is not None:
        powod = blokery(zadanie)
        if powod:
            return powod
    kody, opisowe = zaleznosci(zadanie)
    rodzenstwo, blad = None, None
    if kody and not opisowe:
        tid = str(zadanie.get("ticket_id") or "")
        if tid:
            klucz = _klucz_pamieci(tid, kody)
            if klucz not in pamiec:
                pamiec[klucz] = zadania_sprawy(zadanie)
            rodzenstwo, blad = pamiec[klucz]
    powod = niespelnione_zaleznosci(zadanie, rodzenstwo, blad=blad)
    if powod or komentarze is None:
        return powod
    try:
        return powod_notki(komentarze(zadanie))       # SF-783: karencja oddania + notka wstrzymania (1782)
    except Exception as blad_k:                    # noqa: BLE001 — nieczytelne komentarze = nie biorę (jak zależności)
        return f"komentarzy zadania nie odczytałem ({blad_k}) — nie wiem, czy nie jest wstrzymane"


def czy_biore(zadanie: dict, *, zadania_sprawy, komentarze=None, pamiec: dict | None = None,
              blokery=None, martwe=None) -> str | None:
    """ADVERTPR-1782: czy `sf-kit nastepne` wzięłoby to zadanie (bez hamulca tempa, który jest per maszyna) — powód
    pominięcia albo `None`. Ta sama odpowiedź dla `nastepne`, workera i czujki szarży (`kolejka --do-wziecia`)."""
    return powod_niebrania(zadanie, zadania_sprawy, {} if pamiec is None else pamiec, komentarze, blokery, martwe)


def czy_biore_klientem(klient, zadanie: dict, pamiec: dict | None = None, *, progi: dict | None = None,
                       karty: dict | None = None) -> str | None:
    """`czy_biore` z odczytami przez klienta Kita: zadania sprawy po kodach zależności, komentarze ze szczegółu
    zadania (`GET /tasks/{id}` — lista zadań komentarzy nie niesie). Dla skryptów floty (czujka szarży)."""
    def _sprawy(z: dict):
        wynik = zadania_z_kodami(klient, str(z.get("ticket_id")), z)
        if not wynik.get("kompletne", True):
            return None, f"lista zadań sprawy niekompletna ({len(wynik.get('zadania') or [])} z {wynik.get('razem')})"
        return wynik.get("zadania") or [], None

    def _sprawy_bezpiecznie(z: dict):
        try:
            return _sprawy(z)
        except Exception as blad:                  # noqa: BLE001
            return None, str(blad)

    return czy_biore(zadanie, zadania_sprawy=_sprawy_bezpiecznie,
                     komentarze=lambda z: komentarze_z_odpowiedzi(klient.zadanie(str(z["id"]))),
                     pamiec=pamiec, blokery=blokery_klientem(klient),
                     martwe=martwe_klientem(klient, karty=karty, **(progi or {})))


def rownoleglosc() -> int:
    """`SF_KIT_ROWNOLEGLE` (1–16), domyślnie 3 (pomiar 30.12: SF przy większej równoległości sam zwalnia); zła wartość = 3."""
    try:
        n = int(os.environ.get("SF_KIT_ROWNOLEGLE") or 3)
    except ValueError:
        return 3
    return max(1, min(16, n))


def czy_biore_wiele(klient, zadania: list[dict], pamiec: dict | None = None, *, karty: dict | None = None,
                    progi: dict | None = None, watki: int | None = None) -> list[str | None]:
    """`czy_biore_klientem` dla wielu zadań naraz (pula wątków) → powody w KOLEJNOŚCI `zadania`.
    Kontrole czekają tylko na SF, więc równoległość skraca przebieg (pomiar 30.12: 79 żądań po ~230 ms = 18 s po kolei).
    Wspólne `pamiec`/`karty`: wyścig najwyżej powtórzy odczyt (zapis do słownika jest atomowy) — wynik ten sam.
    Błąd jednej kontroli nie wywraca reszty: dla tego zadania powód „nie sprawdziłem (…)” — ostrożnie nie biorę."""
    pamiec = {} if pamiec is None else pamiec
    karty = {} if karty is None else karty
    n = watki or rownoleglosc()

    def _jedno(z: dict) -> str | None:
        try:
            return czy_biore_klientem(klient, z, pamiec, progi=progi, karty=karty)
        except Exception as blad:                  # noqa: BLE001 — jedna kontrola nie zatrzymuje całej kolejki
            return f"nie sprawdziłem ({type(blad).__name__}: {blad}) — ostrożnie nie biorę"

    if n <= 1 or len(zadania) <= 1:
        return [_jedno(z) for z in zadania]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(n, len(zadania))) as pula:
        return list(pula.map(_jedno, zadania))


def pierwsze_do_wziecia(zadania: Iterable[dict], zadania_sprawy,
                        komentarze=None, blokery=None, martwe=None) -> tuple[dict | None, list[tuple[dict, str]]]:
    """Demon `worker` (uwaga watchera 14.12, bramka 99baeb5): pierwsze zadanie bez bramki startu i z zależnościami
    spełnionymi — LENIWIE: kończymy na pierwszym do wzięcia, więc listy spraw dalszych kandydatów nie czytamy.
    → (zadanie|None, [(pominięte, powód)] — tylko te sprawdzone przed wziętym)."""
    pamiec: dict = {}
    pominiete: list[tuple[dict, str]] = []
    for z in zadania:
        powod = powod_niebrania(z, zadania_sprawy, pamiec, komentarze, blokery, martwe)
        if powod is None:
            return z, pominiete
        pominiete.append((z, powod))
    return None, pominiete


def odsiej_bramki(zadania: Iterable[dict]) -> tuple[list[dict], list[tuple[dict, str]]]:
    """(do wzięcia, [(pominięte, powód)]) — kolejność zachowana."""
    brac: list[dict] = []
    pominiete: list[tuple[dict, str]] = []
    for z in zadania:
        powod = bramka_startu(z)
        if powod:
            pominiete.append((z, powod))
        else:
            brac.append(z)
    return brac, pominiete

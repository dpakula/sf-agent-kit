"""Tryb `kolejka`: agent sam bierze następne zadanie po skończeniu poprzedniego (ADVERTPR-1488, Kit 0.23).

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

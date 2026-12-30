"""Podzadania (lista kontrolna) zadania — `sf-kit zadanie <id> --podzadanie | --zrobione | --niezrobione` (ADVERTPR-1777 #6).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

Trasy PROD (`modules/tasks/router.py`): `POST /tasks/{id}/subtasks {title}` (nowe na końcu listy), `PATCH
/tasks/{id}/subtasks/{sid} {title?, completed?}`; karta zadania (`GET /tasks/{id}`) niesie `subtasks` posortowane po
`order_key` (bez usuniętych). Usuwania (`DELETE`) Kit świadomie nie ma — zapis usuwający, do osobnej decyzji.
Podzadanie wskazujemy numerem z listy (1, 2, …, kolejność z karty) albo początkiem id (≥ 8 znaków). Bez sieci.
"""
from __future__ import annotations

import re

MAKS_TYTULU = 500
_POCZATEK_ID = re.compile(r"^[0-9a-f]{8}[0-9a-f-]*$", re.I)


class ZleWskazanie(ValueError):
    """Podzadania nie ma albo wskazanie pasuje do kilku — kod 1 / 2 w CLI."""


def lista(zadanie: dict | None) -> list[dict]:
    """Podzadania z karty w kolejności SF (`order_key`); brak pola = []."""
    pozycje = [s for s in (zadanie or {}).get("subtasks") or [] if isinstance(s, dict)]
    return sorted(pozycje, key=lambda s: (s.get("order_key") is None, s.get("order_key") or 0))


def ma_liste(zadanie: dict | None) -> bool:
    """Czy to karta z `subtasks` (pozycja z listy zadań ich nie ma — trzeba dociągnąć kartę)."""
    return isinstance((zadanie or {}).get("subtasks"), list)


def tytul(tekst: str) -> str:
    """Tytuł podzadania: jedna linia, niepusty, ≤ MAKS_TYTULU. Zły = ZleWskazanie (kod 2 w CLI)."""
    t = " ".join(str(tekst or "").split())
    if not t:
        raise ZleWskazanie("--podzadanie: pusty tytuł.")
    if len(t) > MAKS_TYTULU:
        raise ZleWskazanie(f"--podzadanie: tytuł dłuższy niż {MAKS_TYTULU} znaków.")
    return t


def znajdz(zadanie: dict, wskazanie: str) -> dict:
    """Podzadanie po numerze z listy (1…) albo początku id (≥ 8 znaków). Brak/kilka = ZleWskazanie ze zdaniem."""
    pozycje = lista(zadanie)
    w = str(wskazanie or "").strip()
    if w.isdigit():
        n = int(w)
        if 1 <= n <= len(pozycje):
            return pozycje[n - 1]
        raise ZleWskazanie(f"Nie ma podzadania nr {n} (lista ma {len(pozycje)}). Lista: sf-kit zadanie <id>")
    if _POCZATEK_ID.match(w):
        trafione = [s for s in pozycje if str(s.get("id") or "").lower().startswith(w.lower())]
        if len(trafione) == 1:
            return trafione[0]
        if trafione:
            raise ZleWskazanie(f"„{w}” pasuje do {len(trafione)} podzadań — podaj numer z listy.")
    raise ZleWskazanie(f"Nie znalazłem podzadania „{w}” — podaj numer z listy (1, 2, …) albo początek id (≥ 8 znaków).")


def linie(zadanie: dict | None) -> list[str]:
    """Do karty zadania: `podzadania (1/3):` i `  [x] 1. tytuł` / `  [ ] 2. tytuł`; brak podzadań = []."""
    pozycje = lista(zadanie)
    if not pozycje:
        return []
    zrobione = sum(1 for s in pozycje if s.get("completed"))
    wynik = [f"podzadania ({zrobione}/{len(pozycje)}):"]
    for i, s in enumerate(pozycje, 1):
        wynik.append(f"  [{'x' if s.get('completed') else ' '}] {i}. {s.get('title') or '(bez tytułu)'}")
    return wynik

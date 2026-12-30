"""Zegar czasu pracy zadania — `sf-kit zadanie <id> --start | --stop` (ADVERTPR-1777 #5).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

Trasy PROD (`modules/tasks/router.py`): `POST /tasks/{id}/time-entries/start` otwiera wpis czasu (`ended_at = NULL`,
jeden otwarty na zadanie i osobę — drugi start = 409), `POST …/stop` domyka najnowszy otwarty wpis wołającego i
przelicza `actual_hours` (brak otwartego = 404). Karta zadania (`GET /tasks/{id}`, TaskDetailOut) niesie `time_entries`.

Pułapka, którą Kit zamyka: OTWARTY wpis nie wlicza się do `actual_hours`. Zamknięcie zadania z biegnącym zegarem
wymagałoby `--godziny` (drugi wpis czasu), a zegar zostałby otwarty na zawsze (kolejny `stop` = podwójny czas).
Dlatego `--status completed` najpierw zatrzymuje biegnący zegar wołającego. Bez sieci: tylko odczyt karty i zdania.
"""
from __future__ import annotations

from datetime import datetime, timezone


def otwarte(zadanie: dict | None) -> list[dict]:
    """Otwarte wpisy czasu (`ended_at` puste) z karty zadania; brak `time_entries` = []."""
    return [w for w in (zadanie or {}).get("time_entries") or [] if isinstance(w, dict) and not w.get("ended_at")]


def ma_wpisy(zadanie: dict | None) -> bool:
    """Czy karta w ogóle niesie `time_entries` (pozycja z listy zadań ich nie ma — trzeba dociągnąć kartę)."""
    return isinstance((zadanie or {}).get("time_entries"), list)


def _od(iso) -> datetime | None:
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def trwa(wpis: dict, *, teraz: datetime | None = None) -> str:
    """Ile biegnie otwarty wpis: `12 min` / `2 h 5 min`; zła data = `?`."""
    od = _od(wpis.get("started_at"))
    if od is None:
        return "?"
    if od.tzinfo is None:
        od = od.replace(tzinfo=timezone.utc)
    minuty = max(0, int(((teraz or datetime.now(timezone.utc)) - od).total_seconds() // 60))
    return f"{minuty} min" if minuty < 60 else f"{minuty // 60} h" + (f" {minuty % 60} min" if minuty % 60 else "")


def linia_stanu(zadanie: dict | None, *, teraz: datetime | None = None) -> str | None:
    """Linia do karty zadania, gdy zegar biegnie: `zegar: biegnie od 10:05 (25 min) · kto`; inaczej None."""
    lista = otwarte(zadanie)
    if not lista:
        return None
    czesci = []
    for w in lista:
        od = _od(w.get("started_at"))
        godz = od.astimezone().strftime("%d.%m %H:%M") if od else "?"
        czesci.append(f"od {godz} ({trwa(w, teraz=teraz)})" + (f" · {w['created_by']}" if w.get("created_by") else ""))
    return "zegar: biegnie " + "; ".join(czesci)


def minuty_wpisu(wpis: dict | None) -> str:
    """Czas domkniętego wpisu (`duration_sec`) po ludzku; brak = `?`."""
    try:
        s = int((wpis or {}).get("duration_sec"))
    except (TypeError, ValueError):
        return "?"
    m = s // 60
    return f"{m} min" if m < 60 else f"{m // 60} h" + (f" {m % 60} min" if m % 60 else "")

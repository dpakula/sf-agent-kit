"""Lokalny ślad zmian statusu zadań — do przypisania kosztu pracy do zadania (kolejka toru floty C5, warstwa 2).

v0.1 (16.12.2026) - APro Agents / ireneusz-localhost · ADVERTPR-1220, C5 (koszt per zadanie)

PO CO
═════
Kolektor kosztów floty (`scripts/costs/collect-transcripts.py`) przypisuje koszt każdej wiadomości agenta do zadania,
nad którym agent wtedy pracował. Warstwa 1 bierze przedziały z `task.yml` tablicy agenta; praca zlecona przez SF i
wykonana Kitem (worker, `nastepne`, `zadanie --status`) nie ma `task.yml`, więc jej koszt był „bez zadania”
(15.12: 56 % kosztu tygodnia). Kolektor działa bez sieci, więc Kit zostawia mu ślad na dysku: jedna linia JSON na
udaną zmianę statusu, w katalogu konfiguracji agenta (`<sf-kit>/<agent>/slad-zadan.jsonl`, prawa 600).

Co jest w linii: czas UTC, id zadania, nowy status, id sprawy i tytuł zadania, gdy SF je oddał. Bez treści opisu,
bez klucza. Plik rośnie ok. 150 B na zmianę statusu; przycinamy do ostatnich `LIMIT_LINII` przy zapisie.

Zasada twarda: ślad NIGDY nie psuje zmiany statusu — każdy błąd zapisu jest połykany (to pomiar, nie praca).
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

NAZWA = "slad-zadan.jsonl"
LIMIT_LINII = 20000


def sciezka() -> Path | None:
    try:
        from . import klucz
        return klucz.sciezka_konfiguracji() / NAZWA
    except Exception:
        return None


def zapisz(task_id: str, status: str, odpowiedz: dict | None = None, *, plik: Path | None = None,
           teraz: datetime | None = None) -> bool:
    """Dopisz zmianę statusu. Zwraca True przy zapisie; nigdy nie rzuca."""
    try:
        cel = plik or sciezka()
        if cel is None or not task_id or not status:
            return False
        o = odpowiedz if isinstance(odpowiedz, dict) else {}
        wiersz = {"ts": (teraz or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  "zadanie": str(task_id), "status": str(status)}
        for pole_sf, pole in (("ticket_id", "sprawa_id"), ("ticket_number", "sprawa"), ("title", "tytul")):
            if o.get(pole_sf):
                wiersz[pole] = str(o[pole_sf])[:200]
        cel.parent.mkdir(parents=True, exist_ok=True)
        nowy = not cel.exists()
        with cel.open("a", encoding="utf-8") as f:
            f.write(json.dumps(wiersz, ensure_ascii=False, separators=(",", ":")) + "\n")
        if nowy:
            os.chmod(cel, 0o600)
        _przytnij(cel)
        return True
    except Exception:
        return False


def _przytnij(cel: Path) -> None:
    if cel.stat().st_size < LIMIT_LINII * 60:          # linia ma ≥ 60 B — tańszy próg niż liczenie linii
        return
    linie = cel.read_text(encoding="utf-8").splitlines()
    if len(linie) > LIMIT_LINII:
        tmp = cel.with_suffix(".tmp")
        tmp.write_text("\n".join(linie[-LIMIT_LINII:]) + "\n", encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(cel)

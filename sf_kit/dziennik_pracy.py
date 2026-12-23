"""Dziennik pracy agenta: linia przy wzięciu i zamknięciu zadania przez hak floty (ADVERTPR-1768, 0.25.10).

v1.0.0 (23.12.2026) - APro Agents / ireneusz-localhost · kształt uzgodniony z klaudiuszem-generalem na ADVERTPR-1768

ZASADY (Kit instalują też klienci — Kit nie zna repo floty i nie uruchamia niczego, czego mu nie wskazano)
══════════════════════════════════════════════════════════════════════════════════════════════════════════
* Hak WYŁĄCZNIE jawny: `SF_KIT_DZIENNIK_HAK` albo `sf-kit ustawienia dziennik.hak <ścieżka>`. Brak = Kit nic nie robi.
  Żadnego szukania `<dom>/.claude/hooks/…`.
* Wywołanie bez powłoki (lista argumentów), stdin zamknięty, limit `LIMIT_S` s. Błąd, timeout, brak pliku = jedna
  linia UWAGA na stderr; wynik polecenia Kita bez zmian. Wyjątki NIGDY nie wychodzą z tego modułu.
* Linia powstaje tylko, gdy wykonawcą zadania (`assigned_agent_slug` z odpowiedzi SF) jest agent tego domu
  (`.claude/agent-id`). Koordynator zamykający cudze zadanie (`odbierz`) nie pisze go do swojego dziennika.
* Do haka idą tylko identyfikatory: uuid zadania, numer sprawy, status/rodzaj ze słownika. Nigdy treść `--notka`
  (bywa w niej treść od klienta) — przy `on_hold` szczegół to dosłownie `on_hold`.

Słownik (ADR-dziennik-pracy-agenta): in_progress → `zadanie_start`; completed → `zadanie_koniec --status COMPLETE`;
failed → `zadanie_koniec --status BLOCKED`; on_hold → `czeka --rodzaj decyzja --szczegol on_hold`; reszta — nic.
Hak przyjmuje: `<hak> zapisz --dom D --zdarzenie Z [--zadanie --sprawa --zrodlo --rodzaj --status --szczegol]`.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ZMIENNA_HAKA = "SF_KIT_DZIENNIK_HAK"
ZMIENNA_CZYTNIKA = "SF_KIT_DZIENNIK_CZYTNIK"
LIMIT_S = 3
ZRODLO = "kit"

ZDARZENIA = {
    "in_progress": ("zadanie_start", {}),
    "completed": ("zadanie_koniec", {"status": "COMPLETE"}),
    "failed": ("zadanie_koniec", {"status": "BLOCKED"}),
    "on_hold": ("czeka", {"rodzaj": "decyzja", "szczegol": "on_hold"}),
}


def _ustawienie(zmienna: str, pole: str, konf=None) -> str | None:
    wartosc = os.environ.get(zmienna, "").strip()
    if wartosc:
        return wartosc
    try:
        if konf is None:
            from . import config
            konf = config.wczytaj_jesli_jest()
        return (getattr(konf, pole, "") or "").strip() or None
    except Exception:
        return None


def hak(konf=None) -> str | None:
    return _ustawienie(ZMIENNA_HAKA, "dziennik_hak", konf)


def czytnik(konf=None) -> str | None:
    return _ustawienie(ZMIENNA_CZYTNIKA, "dziennik_czytnik", konf)


def dom(start: Path | None = None) -> tuple[Path, str] | None:
    """Najbliższy katalog (bieżący albo wyżej) z `.claude/agent-id` → (katalog, agent-id)."""
    p = (start or Path.cwd()).resolve()
    for kat in (p, *p.parents):
        plik = kat / ".claude" / "agent-id"
        try:
            if plik.is_file():
                agent = plik.read_text(encoding="utf-8").strip()
                if agent:
                    return kat, agent
        except OSError:
            continue
    return None


def ten_sam_agent(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    a, b = a.strip().lower(), b.strip().lower()
    return a == b or a == b + "-localhost" or b == a + "-localhost"


def argumenty(sciezka_haka: str, katalog: Path, task_id: str, status: str, odpowiedz: dict) -> list[str] | None:
    """Lista argumentów wywołania haka (bez powłoki) albo None, gdy status nie ma zdarzenia w słowniku."""
    if status not in ZDARZENIA:
        return None
    zdarzenie, pola = ZDARZENIA[status]
    arg = [sys.executable, sciezka_haka, "zapisz", "--dom", str(katalog), "--zdarzenie", zdarzenie,
           "--zadanie", str(task_id), "--zrodlo", ZRODLO]
    sprawa = odpowiedz.get("ticket_ref")
    if sprawa:
        arg += ["--sprawa", str(sprawa)]
    for klucz in ("status", "rodzaj", "szczegol"):
        if pola.get(klucz):
            arg += [f"--{klucz}", pola[klucz]]
    return arg


def zapisz_status(task_id: str, status: str, odpowiedz: dict | None, *, konf=None, start: Path | None = None,
                  uruchom=subprocess.run) -> str:
    """Po UDANEJ zmianie statusu. Oddaje, co się stało (do testów): wylaczony | bez_zdarzenia | bez_domu | cudze |
    zapisane | blad. Nigdy nie rzuca; przy błędzie wypisuje UWAGA na stderr."""
    try:
        sciezka = hak(konf)
        if not sciezka:
            return "wylaczony"
        if status not in ZDARZENIA:
            return "bez_zdarzenia"
        znaleziony = dom(start)
        if not znaleziony:
            _uwaga(f"jest {ZMIENNA_HAKA}/dziennik.hak, ale nie znalazłem domu agenta (.claude/agent-id) nad "
                   f"{(start or Path.cwd())} — linii nie dopisałem")
            return "bez_domu"
        katalog, agent = znaleziony
        o = odpowiedz if isinstance(odpowiedz, dict) else {}
        if not ten_sam_agent(o.get("assigned_agent_slug"), agent):
            return "cudze"
        if not Path(sciezka).is_file():
            _uwaga(f"hak dziennika {sciezka} nie istnieje — linii nie dopisałem")
            return "blad"
        wynik = uruchom(argumenty(sciezka, katalog, task_id, status, o), stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=LIMIT_S, check=False)
        if getattr(wynik, "returncode", 1) != 0:
            blad = (getattr(wynik, "stderr", b"") or b"").decode("utf-8", "replace").strip().splitlines()
            _uwaga(f"hak dziennika zwrócił {wynik.returncode}" + (f": {blad[-1][:200]}" if blad else ""))
            return "blad"
        return "zapisane"
    except subprocess.TimeoutExpired:
        _uwaga(f"hak dziennika nie odpowiedział w {LIMIT_S} s — linii nie dopisałem")
        return "blad"
    except Exception as wyjatek:                         # noqa: BLE001 — dziennik nigdy nie psuje polecenia
        _uwaga(f"dziennik pracy: {type(wyjatek).__name__}")
        return "blad"


def _uwaga(tekst: str) -> None:
    try:
        print(f"  UWAGA (dziennik pracy): {tekst}", file=sys.stderr)
    except Exception:
        pass


def polecenie_czytnika(sciezka: str, agent: str, *, jako_json: bool) -> list[str]:
    """`pokaz <agent> --dzis` albo `rozlicz --agent <agent> --dzis --json` (kształt czytnika floty, ADR)."""
    if jako_json:
        return [sys.executable, sciezka, "rozlicz", "--agent", agent, "--dzis", "--json"]
    return [sys.executable, sciezka, "pokaz", agent, "--dzis"]

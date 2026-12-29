"""Pamięć „numer sprawy → identyfikator” na dysku agenta (SF-755).

v1.0.0 (25.12.2026) - APro Agents / ireneusz-localhost · SF-755 (watcher 74cabb94)

PO CO
═════
Każde `sf-kit sprawa ADVERTPR-1601` to nowy proces. Do 0.25.30 numer rozwiązywała trasa `by-number`, która oddaje
PEŁNĄ kartę (1601: 422 KB), a zaraz potem Kit pobierał tę samą kartę po identyfikatorze — 2 × 422 KB, zanim
cokolwiek wypisał (nginx PROD 25.12: `by-number` 223 MB, `/tickets/{id}` 188 MB w 9 h, wszystko Kit).
Para numer → id się nie zmienia (sprawa nosi prefiks, z którym powstała), więc wystarczy ją znać raz.

CO TU JEST, A CZEGO NIE
═══════════════════════
Tylko identyfikatory (bez tytułów, treści, danych klienta). Klucz = adres SF + Organizacja + numer, więc dwie
Organizacje z tym samym prefiksem się nie mieszają. Sprawa usunięta → odczyt po id da 404, a `zapomnij` zdejmuje
wpis (wołający pyta wtedy serwer od nowa). Każdy błąd pliku = brak pamięci, nigdy błąd polecenia.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

PLIK = "numery-spraw.json"
#: Sufit wpisów — starsze wypadają (kolejność wstawienia). 2000 × ~90 B ≈ 180 KB.
NAJWYZEJ = 2000


def _sciezka() -> Path | None:
    try:
        from .klucz import sciezka_konfiguracji
        return sciezka_konfiguracji() / PLIK
    except Exception:                              # noqa: BLE001 — brak katalogu = brak pamięci
        return None


def _klucz(baza: str, organizacja: str, numer: str) -> str:
    return f"{(baza or '').rstrip('/')}|{organizacja or ''}|{numer.strip().upper()}"


def _wczytaj(sciezka: Path) -> dict[str, str]:
    try:
        dane = json.loads(sciezka.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): str(v) for k, v in dane.items()} if isinstance(dane, dict) else {}


def _zapisz(sciezka: Path, dane: dict[str, str]) -> None:
    try:
        if len(dane) > NAJWYZEJ:
            dane = dict(list(dane.items())[-NAJWYZEJ:])
        sciezka.parent.mkdir(parents=True, exist_ok=True)
        tymczasowy = sciezka.with_name(sciezka.name + f".{os.getpid()}")
        tymczasowy.write_text(json.dumps(dane, ensure_ascii=False), encoding="utf-8")
        os.replace(tymczasowy, sciezka)
    except OSError:
        pass


def znajdz(baza: str, organizacja: str, numer: str) -> str | None:
    sciezka = _sciezka()
    return _wczytaj(sciezka).get(_klucz(baza, organizacja, numer)) if sciezka else None


def zapamietaj(baza: str, organizacja: str, numer: str, ticket_id: str) -> None:
    sciezka = _sciezka()
    if not sciezka or not ticket_id:
        return
    dane = _wczytaj(sciezka)
    klucz = _klucz(baza, organizacja, numer)
    if dane.get(klucz) == str(ticket_id):
        return
    dane.pop(klucz, None)
    dane[klucz] = str(ticket_id)
    _zapisz(sciezka, dane)


def zapomnij(baza: str, organizacja: str, numer: str) -> None:
    sciezka = _sciezka()
    if not sciezka:
        return
    dane = _wczytaj(sciezka)
    if dane.pop(_klucz(baza, organizacja, numer), None) is not None:
        _zapisz(sciezka, dane)

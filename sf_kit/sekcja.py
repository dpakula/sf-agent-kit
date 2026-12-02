"""Sekcja Kita między znacznikami w cudzym pliku instrukcji — bez utraty tekstu użytkownika (ADVERTPR-1523, AU-1 U1).

v1.0.0 (02.12.2026) - APro Agents / borys-sf · Kit 0.25.1

PO CO
═════
Kit dopisuje swoją sekcję do plików, które należą do człowieka albo agenta: `CLAUDE.md`/`AGENTS.md`
w katalogu pracy (`sf-kit start`, `start --odswiez` odpalany przez `update`) i globalne `AGENTS.md`
Codexa i Kimi. Do 0.25.0 podmiana szła „od pierwszego startu do pierwszego końca”. Gdy `sf-kit:end`
zniknął (ręczna edycja, szablon floty), 1. przebieg dopisywał nową sekcję na końcu, a 2. kasował
wszystko od starego znacznika do końca nowej sekcji — z notatkami człowieka (odtworzone 02.12).

ZASADA
══════
Podmieniamy wyłącznie przy DOKŁADNIE jednej parze znaczników w dobrej kolejności. Brak obu = dopisanie
na końcu. Każdy inny układ = `NiespojneZnaczniki`: plik zostaje bajt w bajt, człowiek dostaje opis,
co poprawić. Przed zmianą pliku zostaje kopia `<plik>.sf-kit-bak`, zapis jest atomowy (plik obok + rename).
"""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

PRZYROSTEK_KOPII = ".sf-kit-bak"


class NiespojneZnaczniki(Exception):
    """Znaczniki sekcji Kita są osierocone, zdublowane albo odwrócone — nie zgadujemy, co jest czyje."""


def sprawdz(tekst: str, start: str, koniec: str) -> bool:
    """`True` = jest jedna poprawna para; `False` = brak obu. Inaczej `NiespojneZnaczniki`."""
    ile_s, ile_k = tekst.count(start), tekst.count(koniec)
    if ile_s == 0 and ile_k == 0:
        return False
    if ile_s == 1 and ile_k == 1 and tekst.find(start) < tekst.find(koniec):
        return True
    if ile_s > ile_k:
        powod = f"jest znacznik początku sekcji Kita bez znacznika końca `{_krotko(koniec)}`"
    elif ile_k > ile_s:
        powod = f"jest znacznik końca `{_krotko(koniec)}` bez znacznika początku sekcji Kita"
    elif ile_s > 1:
        powod = f"sekcja Kita występuje {ile_s} razy"
    else:
        powod = "znacznik końca sekcji Kita stoi przed znacznikiem początku"
    raise NiespojneZnaczniki(powod)


def wstaw(tekst: str, sekcja: str, start: str, koniec: str) -> str:
    """Podmiana sekcji między znacznikami albo dopisanie jej na końcu; reszta tekstu bajt w bajt."""
    if not sprawdz(tekst, start, koniec):
        return (tekst.rstrip("\n") + "\n\n" if tekst.strip() else "") + sekcja
    poczatek = tekst.find(start)
    po = tekst.find(koniec) + len(koniec)
    if tekst[po:po + 1] == "\n":
        po += 1
    if not sekcja.endswith("\n") and po < len(tekst):
        sekcja += "\n"
    return tekst[:poczatek] + sekcja + tekst[po:]


def zapisz(plik: Path, nowy: str, stary: str | None) -> None:
    """Kopia poprzedniej treści (jeśli była) + zapis atomowy. Woła się tylko, gdy `nowy != stary`."""
    if stary is not None and plik.exists():
        shutil.copy2(plik, plik.with_name(plik.name + PRZYROSTEK_KOPII))
    fd, tymczasowy = tempfile.mkstemp(prefix=f".{plik.name}.", suffix=".tmp", dir=plik.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(nowy)
        if plik.exists():
            shutil.copymode(plik, tymczasowy)
        os.replace(tymczasowy, plik)
    except BaseException:
        Path(tymczasowy).unlink(missing_ok=True)
        raise


def jak_naprawic(start: str, koniec: str) -> str:
    return (f"popraw ręcznie: zostaw jedną parę `{_krotko(start)}` … `{_krotko(koniec)}` "
            f"(albo usuń oba znaczniki), potem powtórz polecenie")


def _krotko(znacznik: str) -> str:
    """`<!-- sf-kit:start — tę sekcję … -->` → `<!-- sf-kit:start` (czytelnie w komunikacie)."""
    return znacznik.split(" — ", 1)[0] + " -->" if " — " in znacznik else znacznik

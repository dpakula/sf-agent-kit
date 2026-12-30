"""Porównanie czerwonych testów z listą znanych artefaktów zegara — dla `uruchamianie/testy-zegar.sh`.

v1.1.0 (30.12.2026) - APro Agents / ireneusz-localhost · podtesty (sufiks „(…)”) i nierozpoznana czerwień liczone, nie gubione
v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

Użycie: python3 -B porownaj.py LOG_TESTOW ZNANE_ARTEFAKTY
Wypisuje nowe czerwone testy (bomby czasowe), po jednym na linię jako `moduł.Klasa.metoda`. Kod: 0 = brak nowych,
1 = są nowe, 2 = nie da się odczytać plików. Artefakt, który przestał padać, nie jest błędem (np. naprawiony test).
"""
from __future__ import annotations

import re
import sys

#: `FAIL: test_x (test_mod.Klasa.test_x)` — format unittest od Pythona 3.11; starszy: `FAIL: test_x (test_mod.Klasa)`.
#: Podtest dokłada sufiks: ` (dni=33)`, ` (opcja='x')` albo ` [opis]` — v1.1.0: dopuszczony (v1.0.0 go gubił; bramka 8744591b
#: i bieg 30.12 na eb41f39b). Wzorzec sufiksu z łatki bramki (szerszy: dowolny tekst po spacji).
_WZOR = re.compile(r"^(?:FAIL|ERROR): (\S+) \(([^)\s]+)\)(?: .*)?$")
_CZERWONA = re.compile(r"^(?:FAIL|ERROR):")


def czerwone(log: str) -> set[str]:
    """Identyfikatory `moduł.Klasa.metoda` testów FAIL/ERROR z logu unittest (oba formaty nawiasu, także podtesty).

    v1.1.0 (bieg 30.12 na eb41f39b): linia czerwona, której wzór nie rozpozna, NIE jest pomijana — wchodzi jako
    surowy tekst, więc liczy się jako nowa. Cicho zgubiona czerwień = przepuszczona bomba (dokładnie to, przed czym
    to narzędzie chroni)."""
    wynik = set()
    for linia in log.splitlines():
        tekst = linia.strip()
        m = _WZOR.match(tekst)
        if not m:
            if _CZERWONA.match(tekst):
                wynik.add(tekst)
            continue
        metoda, nawias = m.groups()
        wynik.add(nawias if nawias.endswith("." + metoda) else f"{nawias}.{metoda}")
    return wynik


def znane(tekst: str) -> set[str]:
    """Lista artefaktów: linie bez `#` i pustych."""
    return {l.strip() for l in tekst.splitlines() if l.strip() and not l.lstrip().startswith("#")}


def nowe(log: str, lista: str) -> list[str]:
    return sorted(czerwone(log) - znane(lista))


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(next(l for l in __doc__.splitlines() if l.startswith("Użycie:")), file=sys.stderr)
        return 2
    try:
        log = open(argv[1], encoding="utf-8", errors="replace").read()
        lista = open(argv[2], encoding="utf-8").read()
    except OSError as blad:
        print(f"Nie odczytałem: {blad}", file=sys.stderr)
        return 2
    wynik = nowe(log, lista)
    for test in wynik:
        print(test)
    return 1 if wynik else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

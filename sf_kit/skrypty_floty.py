"""`sf-kit flota stan | wstan` — przelotki do skryptów floty (ADVERTPR-1601, zad. 432d76a2).

Kit NIE ma tu własnej logiki: woła skrypt z repozytorium floty (`<korzeń>/scripts/flota/…`, korzeń ze zmiennej
`ZMIENNA_KORZENIA`) z tymi samymi argumentami i oddaje jego kod wyjścia 1:1 (`wstan`: 0 = usługa uruchomiona, 2 = złe argumenty / brak drogi,
3 = usługa niezainstalowana + linia dla człowieka, 4 = maszyna nieosiągalna). `wstan` nigdy nie woła `tmux` przez
ssh — prosi usługę startową maszyny docelowej; to robi skrypt, nie Kit.

Bez tej zmiennej (maszyna spoza floty, instalacja u klienta) nic nie jest uruchamiane: komunikat i kod 2.

Wyjście skryptu idzie przez `sys.stdout` / `sys.stderr` Kita, nie wprost do deskryptorów: przy `--json` Kit buforuje
stdout i sam dopisuje JSON błędu, a stderr trafia do `ostatni-blad.json` (`sf-kit uwaga`). Proces potomny piszący
z pominięciem tych strumieni dawałby dwa JSON-y na stdout przy kodzie ≠ 0.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

#: Nazwę ustalają skrypty floty (jej repozytorium), nie Kit — dlatego wyjątek w test_paczka_bez_nazw_0558.
ZMIENNA_KORZENIA = "APROAGENTS_ROOT"

#: polecenie Kita → (interpreter, ścieżka skryptu względem korzenia repozytorium floty)
SKRYPTY = {
    "stan": ("python3", "scripts/flota/flota-stan.py"),
    "wstan": ("bash", "scripts/flota/flota-wstan-zdalnie.sh"),
}

KOD_POZA_FLOTA = 2


def korzen_floty() -> Path | None:
    surowy = (os.environ.get(ZMIENNA_KORZENIA) or "").strip()
    return Path(surowy).expanduser() if surowy else None


def uruchom(co: str, argumenty: list[str]) -> int:
    """Uruchom skrypt floty dla `co` (`stan` | `wstan`) z `argumenty`; oddaj jego kod wyjścia."""
    interpreter, wzgledna = SKRYPTY[co]
    korzen = korzen_floty()
    if korzen is None:
        print(f"sf-kit flota {co}: polecenie działa tylko na maszynie floty (brak zmiennej {ZMIENNA_KORZENIA}) — "
              f"nic nie uruchomiono.", file=sys.stderr)
        return KOD_POZA_FLOTA
    skrypt = korzen / wzgledna
    if not skrypt.is_file():
        print(f"sf-kit flota {co}: nie ma skryptu {skrypt} — skrypty floty nie są wgrane na tej maszynie "
              f"(albo {ZMIENNA_KORZENIA} wskazuje zły katalog). Nic nie uruchomiono.", file=sys.stderr)
        return KOD_POZA_FLOTA
    try:
        wynik = subprocess.run([interpreter, str(skrypt), *argumenty], stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    except OSError as blad:
        print(f"sf-kit flota {co}: nie udało się uruchomić {interpreter} {skrypt}: {blad}", file=sys.stderr)
        return KOD_POZA_FLOTA
    for strumien, dane in ((sys.stdout, wynik.stdout), (sys.stderr, wynik.stderr)):
        if dane:
            strumien.write(dane.decode("utf-8", errors="replace"))
            strumien.flush()
    kod = wynik.returncode
    return 128 - kod if kod < 0 else kod           # zabity sygnałem N → 128+N, jak w powłoce

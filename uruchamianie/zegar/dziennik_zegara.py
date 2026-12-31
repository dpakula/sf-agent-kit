"""Linia `- testy-zegar: …` w rekordzie wydania (dziennik wydań) — zapis z `wydaj.sh`, kontrola w `ustaw-wersje.sh`.

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost

Po co: `wydaj.sh` 1.6.0 pilnuje zegara, ale ręczny tag albo stara kopia `wydaj.sh` go omijały, a `ustaw-wersje.sh`
ogłaszał wersję bez pytania o zegar. Teraz `wydaj.sh` zapisuje wynik zegara (zielony albo jawne pominięcie z powodem)
w rekordzie wersji, a `ustaw-wersje.sh` bez takiej linii dla tego commitu nie ogłasza — to zamyka ogłoszenie dla
każdej drogi do tagu.

Użycie:
  python3 -B dziennik_zegara.py zapisz  DZIENNIK WERSJA SHA (--zielony KTO | --pominiety KTO POWÓD) [--sucho]
  python3 -B dziennik_zegara.py sprawdz DZIENNIK WERSJA SHA
  python3 -B dziennik_zegara.py dlugosc TEKST          # liczba ZNAKÓW (nie bajtów) po ściśnięciu odstępów
Kody: 0 = zrobione / linia jest; 1 = brak dziennika, rekordu, rekord innego commitu, brak linii, nieudany zapis;
2 = złe wywołanie.
Rekord commitu = PIERWSZY SHA w linii `- commit:` (nie „gdziekolwiek w rekordzie” — skrót poprzedniego kandydata
w nawiasie się nie liczy). Dziennik jako dowiązanie: zapis idzie do pliku docelowego; prawa pliku bez zmian.
"""
from __future__ import annotations

import datetime
import os
import re
import sys
import tempfile

_SHA = re.compile(r"\b([0-9a-f]{7,40})\b", re.I)
_ZIELONY = re.compile(r"^- testy-zegar:\s*kod 0\b.*?\b([0-9a-f]{7,40})\b", re.I)
_POMINIETY = re.compile(r"^- testy-zegar:\s*POMINIĘTE\b.*?\b([0-9a-f]{7,40})\b", re.I)


def _rekord(linie: list[str], wersja: str) -> tuple[int, int] | None:
    try:
        i = linie.index(f"## {wersja}")
    except ValueError:
        return None
    j = i + 1
    while j < len(linie) and not linie[j].startswith("## "):
        j += 1
    return i, j


def _commit(linie: list[str], i: int, j: int) -> str:
    for linia in linie[i + 1:j]:
        if linia.startswith("- commit:"):
            m = _SHA.search(linia.split(":", 1)[1])
            return m.group(1).lower() if m else ""
    return ""


def _zgodny(a: str, b: str) -> bool:
    a, b = a.lower(), b.lower()
    return len(a) >= 7 and len(b) >= 7 and (a.startswith(b) or b.startswith(a))


def _czytaj(dziennik: str, wersja: str, sha: str) -> tuple[list[str], tuple[int, int]] | str:
    if not dziennik or not os.path.isfile(dziennik):
        return ("podaj SF_KIT_WYDANIA=<plik dziennika wydań>" + (f" (nie ma pliku {dziennik})" if dziennik else ""))
    linie = open(dziennik, encoding="utf-8").read().split("\n")
    zakres = _rekord(linie, wersja)
    if zakres is None:
        return f"w dzienniku {dziennik} nie ma rekordu ## {wersja}"
    c = _commit(linie, *zakres)
    if not _zgodny(c, sha):
        return f"rekord ## {wersja}: pierwszy SHA w „- commit:” to {c[:7] or 'brak'}, a wydawany commit to {sha[:7]}"
    return linie, zakres


def zapisz(dziennik: str, wersja: str, sha: str, linia: str, sucho: bool) -> int:
    wynik = _czytaj(dziennik, wersja, sha)
    if isinstance(wynik, str):
        print(wynik)
        return 1
    linie, (i, j) = wynik
    k = j
    while k > i + 1 and not linie[k - 1].strip():
        k -= 1
    if sucho:
        print(f"zapisałbym w rekordzie ## {wersja}: {linia}")
        return 0
    linie.insert(k, linia)
    cel = os.path.realpath(dziennik)                 # dowiązanie: piszemy do pliku docelowego, dowiązanie zostaje
    tryb = os.stat(cel).st_mode & 0o7777
    fd, tmp = tempfile.mkstemp(prefix=".wydaj-", dir=os.path.dirname(cel))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(linie))
        os.chmod(tmp, tryb)
        os.replace(tmp, cel)
    except OSError as blad:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        print(f"nie zapisałem dziennika: {blad}")
        return 1
    print(f"dziennik: rekord ## {wersja} ← {linia}")
    return 0


def sprawdz(dziennik: str, wersja: str, sha: str) -> int:
    wynik = _czytaj(dziennik, wersja, sha)
    if isinstance(wynik, str):
        print(wynik)
        return 1
    linie, (i, j) = wynik
    for linia in linie[i + 1:j]:
        for wzor, opis in ((_ZIELONY, "zegar zielony"), (_POMINIETY, "zegar pominięty jawnie")):
            m = wzor.match(linia)
            if m and _zgodny(m.group(1), sha):
                print(f"{opis}: {linia}")
                return 0
    print(f"rekord ## {wersja} nie ma linii „- testy-zegar: kod 0 …” ani „POMINIĘTE …” dla {sha[:7]} — "
          "wydanie poza wydaj.sh (ręczny tag albo stara kopia); puść zegar i dopisz wynik")
    return 1


def _teraz() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "dlugosc":
        print(len(" ".join(" ".join(argv[1:]).split())))
        return 0
    if len(argv) >= 4 and argv[0] == "sprawdz":
        return sprawdz(argv[1], argv[2], argv[3])
    if len(argv) >= 6 and argv[0] == "zapisz":
        dz, w, sha, rodzaj = argv[1], argv[2], argv[3], argv[4]
        reszta = [a for a in argv[5:] if a != "--sucho"]
        sucho = "--sucho" in argv[5:]
        if rodzaj == "--zielony" and len(reszta) == 1:
            linia = f"- testy-zegar: kod 0 ({_teraz()}, {sha[:7]}, wydaj.sh, {reszta[0]})"
        elif rodzaj == "--pominiety" and len(reszta) == 2:
            powod = " ".join(reszta[1].split())
            linia = f"- testy-zegar: POMINIĘTE ({_teraz()}, {sha[:7]}, wydaj.sh --bez-zegara, {reszta[0]}): {powod}"
        else:
            print(__doc__.split("Użycie:")[1].split("Kody:")[0], file=sys.stderr)
            return 2
        return zapisz(dz, w, sha, linia, sucho)
    print(__doc__.split("Użycie:")[1].split("Kody:")[0], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

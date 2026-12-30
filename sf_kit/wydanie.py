"""Commit wydania jednym poleceniem — `python3 -m sf_kit.wydanie <wersja> --zakres "…" [--sucho] [--klon .]`.

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost · propozycja z pustej kolejki (wpis 42702025), GO koordynatora

PO CO
═════
Commit wydania to dotąd pięć ręcznych kroków: numer w czterech plikach, `pakiet --zapisz`, `zmiany --zapisz`,
`opcje_wersje --zapisz` i zakres dopisywany ręką. Bramka 082afe13 pokazała lukę: wpis w `ZMIANY.md` powstawał bez
zakresu, a sprawdzenie mówiło „zgodny”. To polecenie robi wszystkie kroki po kolei i każdy sprawdza.

CO ROBI (w podanym klonie Kita)
═══════════════════════════════
1. numer: `sf_kit/__init__.py` (WERSJA), `install.sh`, `install.ps1`, `.claude-plugin/marketplace.json`;
2. `python3 -m sf_kit.pakiet --zapisz` (wtyczki Claude/Codex/Gemini/Kimi z nowym numerem);
3. `python3 -m sf_kit.zmiany <wersja> --zapisz --zakres "…"` (cofnięcie do najnowszego wydanego tagu, zakres autora);
4. `python3 -m sf_kit.opcje_wersje --zapisz` (mapa opcji z nową wersją);
5. kontrole: `pakiet --sprawdz`, `zmiany --sprawdz`, `opcje_wersje --sprawdz` — każda musi przejść.
Kroki 2–5 idą w osobnych procesach: każdy czyta świeżo zapisaną WERSJĘ.
NIE commituje, NIE taguje, NIE wypycha. Commit z `-F plik` robi człowiek albo agent, potem `wydaj.sh --sucho`.

`--sucho`: te same kroki w tymczasowym drzewie gita (`git worktree`, ten sam commit), lista zmienionych plików i wynik
kontroli; prawdziwe drzewo nietknięte. Bez `--sucho` drzewo musi być czyste (także bez plików nieśledzonych) — commit
wydania ma zawierać tylko wydanie. Wydawanej wersji nie może być na origin, a obecna musi tam być (`--pomin-niewydana`).
Kody: 0 = gotowe do commita, 1 = krok albo kontrola nie przeszła, 2 = złe wejście (wersja, zakres, tagi, brudne drzewo).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

_WERSJA = re.compile(r"^\d+\.\d+\.\d+$")


def _klucz(w: str) -> tuple[int, ...]:
    return tuple(int(x) for x in w.split("."))


def ustaw_numer(klon: Path, wersja: str) -> list[str]:
    """Numer w czterech plikach; zwraca listę zmienionych. ValueError, gdy któregoś wzorca nie ma (zmieniony plik)."""
    zmiany = []
    wzorce = [
        ("sf_kit/__init__.py", r'^(WERSJA = ")(\d+\.\d+\.\d+)(")', re.M),
        ("install.sh", r'(SF_KIT_REF:-v)(\d+\.\d+\.\d+)(\})', 0),
        ("install.ps1", r"(else \{ 'v)(\d+\.\d+\.\d+)(' \})", 0),
    ]
    for plik, wzor, flagi in wzorce:
        p = klon / plik
        tekst = p.read_text(encoding="utf-8")
        nowy, ile = re.subn(wzor, lambda m: m.group(1) + wersja + m.group(3), tekst, count=1, flags=flagi)
        if ile != 1:
            raise ValueError(f"{plik}: nie znalazłem miejsca na numer wersji")
        if nowy != tekst:
            p.write_text(nowy, encoding="utf-8")
            zmiany.append(plik)
    p = klon / ".claude-plugin/marketplace.json"
    dane = json.loads(p.read_text(encoding="utf-8"))
    wtyczki = dane.get("plugins") or []
    if not wtyczki:
        raise ValueError(".claude-plugin/marketplace.json: brak listy plugins")
    if any(w.get("version") != wersja for w in wtyczki):
        tekst = p.read_text(encoding="utf-8")
        nowy = re.sub(r'("version":\s*")(\d+\.\d+\.\d+)(")', lambda m: m.group(1) + wersja + m.group(3), tekst)
        p.write_text(nowy, encoding="utf-8")
        zmiany.append(".claude-plugin/marketplace.json")
    return zmiany


def _tag_na_origin(klon: Path, wersja: str) -> bool | None:
    """Czy `v<wersja>` jest na origin; None = nie wiadomo (brak sieci albo origin)."""
    r = subprocess.run(["git", "ls-remote", "--tags", "origin", f"refs/tags/v{wersja}"], cwd=klon, capture_output=True, text=True)
    return bool(r.stdout.strip()) if r.returncode == 0 else None


def _uruchom(klon: Path, *argi: str) -> tuple[int, str]:
    r = subprocess.run([sys.executable, "-B", "-m", *argi], cwd=klon, capture_output=True, text=True,
                       env={**__import__("os").environ, "PYTHONDONTWRITEBYTECODE": "1", "SF_KIT_MAPA_OPCJI": "0"})
    return r.returncode, (r.stdout + r.stderr).strip()


def _git(klon: Path, *argi: str) -> str:
    # bez `strip()` z lewej: `status --porcelain` zaczyna się od spacji („ M plik”), a lista plików bierze [3:]
    return subprocess.run(["git", *argi], cwd=klon, capture_output=True, text=True, check=True).stdout.rstrip("\n")


def zloz(klon: Path, wersja: str, zakres: str, *, klon_tagow: Path | None = None, mow=print) -> int:
    """Kroki 1–5 w `klon`. `klon_tagow` = gdzie czytać tagi wydań (przy --sucho prawdziwy klon, nie worktree)."""
    tagi = str(klon_tagow or klon)
    try:
        zmienione = ustaw_numer(klon, wersja)
    except (OSError, ValueError) as blad:
        mow(f"NIE: numer wersji — {blad}")
        return 1
    mow(f"tak: numer {wersja} ({', '.join(zmienione) or 'już był'})")
    kroki = [
        ("pakiet --zapisz", ("sf_kit.pakiet", "--zapisz")),
        ("zmiany --zapisz", ("sf_kit.zmiany", wersja, "--zapisz", "--zakres", zakres, "--klon", tagi,
                             "--plik", str(klon / "ZMIANY.md"))),
        ("opcje_wersje --zapisz", ("sf_kit.opcje_wersje", "--zapisz")),
        ("pakiet --sprawdz", ("sf_kit.pakiet", "--sprawdz")),
        ("zmiany --sprawdz", ("sf_kit.zmiany", wersja, "--sprawdz", "--klon", tagi, "--plik", str(klon / "ZMIANY.md"))),
        ("opcje_wersje --sprawdz", ("sf_kit.opcje_wersje", "--sprawdz")),
    ]
    zle = 0
    for nazwa, argi in kroki:
        kod, wyjscie = _uruchom(klon, *argi)
        ostatnia = wyjscie.splitlines()[-1] if wyjscie else ""
        if kod == 0:
            mow(f"tak: {nazwa} — {ostatnia}")
        else:
            zle += 1
            mow(f"NIE: {nazwa} (kod {kod})")
            for linia in wyjscie.splitlines()[-8:]:
                mow(f"    {linia}")
    return 1 if zle else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python3 -m sf_kit.wydanie",
                                description="Commit wydania jednym poleceniem (bez commita, tagu i wypchnięcia).")
    p.add_argument("wersja", help="wydawana wersja, np. 0.25.79")
    p.add_argument("--zakres", required=True, metavar="TEKST", help="co weszło (wpis w ZMIANY.md, bez nazw floty)")
    p.add_argument("--klon", default=".", help="klon Kita z remote origin (tagi wydań); domyślnie .")
    p.add_argument("--pomin-niewydana", action="store_true",
                   help="obecna wersja nie wyszła i nie wyjdzie: jej wpis znika z ZMIANY.md (świadoma decyzja)")
    p.add_argument("--sucho", action="store_true", help="w tymczasowym drzewie gita; prawdziwe drzewo nietknięte")
    a = p.parse_args(argv)
    if not _WERSJA.match(a.wersja):
        print(f"wersja ma postać X.Y.Z, nie „{a.wersja}”", file=sys.stderr)
        return 2
    if len(" ".join(a.zakres.split())) < 10:
        print("--zakres: opisz, co weszło (co najmniej kilka słów) — ten tekst czytają klienci w ZMIANY.md",
              file=sys.stderr)
        return 2
    klon = Path(a.klon).resolve()
    try:
        obecna = re.search(r'^WERSJA = "(\d+\.\d+\.\d+)"', (klon / "sf_kit/__init__.py").read_text(encoding="utf-8"),
                           re.M).group(1)
    except (OSError, AttributeError):
        print(f"{klon} nie wygląda na drzewo Kita (brak sf_kit/__init__.py z WERSJA)", file=sys.stderr)
        return 2
    if _klucz(a.wersja) < _klucz(obecna):
        print(f"{a.wersja} jest starsza niż obecna {obecna} — numer wydania nie cofa się", file=sys.stderr)
        return 2
    jest = _tag_na_origin(klon, a.wersja)
    if jest is None:
        print("nie odczytałem tagów z origin — bez nich nie wiem, co już wyszło; nic nie zmieniłem", file=sys.stderr)
        return 2
    if jest:
        print(f"{a.wersja} już wyszła (tag v{a.wersja} jest na origin) — podaj następny numer", file=sys.stderr)
        return 2
    if obecna != a.wersja and not a.pomin_niewydana and not _tag_na_origin(klon, obecna):
        print(f"{obecna} nie ma tagu na origin — jej wpis zniknąłby z ZMIANY.md, a cofnięcie wskazałoby starszą wersję. "
              f"Najpierw wydaj {obecna}; jeśli nigdy nie wyjdzie: --pomin-niewydana", file=sys.stderr)
        return 2
    if not a.sucho:
        # także pliki nieśledzone: podpowiadane `git add -A` wrzuciłoby je do publicznego repo
        brudne = _git(klon, "status", "--porcelain")
        if brudne:
            print("Drzewo ma niezapisane zmiany albo obce pliki — commit wydania ma zawierać tylko wydanie:\n"
                  + brudne, file=sys.stderr)
            return 2
        kod = zloz(klon, a.wersja, a.zakres)
        print("GOTOWE DO COMMITA WYDANIA — git add -A && git commit -F <plik>; potem uruchamianie/wydaj.sh --sucho"
              if kod == 0 else "NIEGOTOWE — popraw kroki z „NIE:” (zmiany zostały w drzewie, `git checkout -- .` cofa)")
        return kod
    drzewo = Path(tempfile.mkdtemp(prefix="sf-kit-wydanie-"))
    try:
        _git(klon, "worktree", "add", "-q", "--detach", str(drzewo), "HEAD")
        kod = zloz(drzewo, a.wersja, a.zakres, klon_tagow=klon)
        pliki = _git(drzewo, "status", "--porcelain")
        lista = [l[3:] for l in pliki.splitlines()]
        reczne = [f for f in lista if not re.match(r"^(codex|gemini|plugin|kimi)/", f)]
        print(f"Na sucho: zmieniłoby się {len(lista)} plików — {', '.join(reczne)}"
              + (f" + {len(lista) - len(reczne)} plików wtyczek" if len(lista) > len(reczne) else ""))
        print("GOTOWY DO COMMITA WYDANIA (na sucho)" if kod == 0 else "NIEGOTOWE (na sucho) — kroki z „NIE:” wyżej")
        return kod
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(drzewo)], cwd=klon, capture_output=True)


if __name__ == "__main__":
    sys.exit(main())

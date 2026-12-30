"""`ZMIANY.md` z tagów wydań — `python3 -m sf_kit.zmiany <wersja> [--zapisz | --sprawdz]` (Kit 0.25.74).

v1.1.0 (30.12.2026) - APro Agents / ireneusz-localhost · `--sprawdz`: wpis wydawanej wersji bez zakresu = błąd (bramka
  082afe13: nowy wpis powstawał bez linii „zakres”, a sprawdzenie mówiło „zgodny”); `--zapisz --zakres TEKST`
v1.0.0 (29.12.2026) - APro Agents / ireneusz-localhost · propozycja z pustej kolejki, akcept koordynatora 29.12

PO CO
═════
`ZMIANY.md` ma w paczce tylko wersje WYDANE i cofnięcie do wydanej. Przy każdej zmianie kolejności wydań trzeba było
ręcznie przestawiać wpisy i cel cofnięcia (29.12: 0.25.70 wychodzi przed 0.25.71, a plik zakładał odwrotnie).
Źródłem prawdy są tagi `vX.Y.Z` na origin, nie pamięć autora.

CO ROBI
═══════
* `--zapisz` (przy budowie commita wydania, jak `python3 -m sf_kit.pakiet --zapisz`): pierwszy wpis = `<wersja>`,
  „jak cofnąć” = najnowszy wydany tag starszy od niej; wpisy wersji niewydanych (poza `<wersja>`) znikają; brakujący
  wpis wydanej wersji (nowszej niż najstarszy wpis pliku) wraca z `ZMIANY.md` w jej własnym tagu, z datą tagu.
* `--sprawdz` (w `uruchamianie/wydaj.sh`, na treści z wydawanego commita): to samo bez zapisu — rozjazd = kod 1 i lista.
  `wydaj.sh` NIE poprawia pliku: tag ma trafić na commit, który przeszedł bramkę.
Wpis bieżącej wersji (data, zakres) pisze autor; narzędzie zmienia w nim tylko „jak cofnąć”. Nowa wersja bez wpisu
przejmuje wpis niewydanej linii (najnowszy wpis nowszy od ostatniego wydania), więc zakres się nie gubi; jeśli zakres
zaczyna się dosłownie od zakresu ostatniej wydanej wersji, ten powtórzony początek znika.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

from . import wydania

_WERSJA = re.compile(r"^\d+\.\d+\.\d+$")
_NAGLOWEK_WPISU = re.compile(r"^## (\d+\.\d+\.\d+)\s*$", re.M)
_CEL = re.compile(r"do (\d+\.\d+\.\d+)")
POLA = ("data", "zakres", "jak cofnąć")


def klucz(wersja: str) -> tuple[int, ...]:
    return tuple(int(x) for x in wersja.split("."))


def cofniecie(cel: str) -> str:
    return f"do {cel} (`SF_KIT_REF=v{cel}`)"


def glowa(tekst: str) -> str:
    """Wszystko przed pierwszym wpisem `## X.Y.Z` (nagłówek, opis, komentarz z formatem)."""
    m = _NAGLOWEK_WPISU.search(tekst)
    return tekst[:m.start()] if m else tekst.rstrip("\n") + "\n\n"


def wpis_tekst(r: dict) -> str:
    linie = [f"## {r['wersja']}"] + [f"- {p}: {r[p]}" for p in POLA if r.get(p)]
    linie += [f"- {p}: {v}" for p, v in r.items() if p not in POLA and p != "wersja"]
    return "\n".join(linie) + "\n"


def uloz(tekst: str, wersja: str, wydane: dict[str, dict], nowy_zakres: str | None = None) -> tuple[str, list[str]]:
    """(nowy tekst, braki). `wydane` = {wersja: {"data": "RRRR-MM-DD"|None, "wpis": rekord z ZMIANY.md tagu|None}}.
    Braki = wydane wersje bez wpisu w pliku i w tagu (do dopisania ręcznie)."""
    rekordy = {r["wersja"]: r for r in wydania.czytaj(tekst)}
    starsze_wydane = sorted((w for w in wydane if klucz(w) < klucz(wersja)), key=klucz, reverse=True)
    biezacy = dict(rekordy.get(wersja) or {})
    if not biezacy:
        # nowa wersja bez wpisu: przejmuje wpis niewydanej linii (najnowszy wpis nowszy od ostatniego wydania) — zakres
        # się nie gubi; inaczej szkielet do uzupełnienia
        pierwszy = next(iter(rekordy.values()), None)
        if pierwszy and pierwszy["wersja"] not in wydane and \
                (not starsze_wydane or klucz(pierwszy["wersja"]) > klucz(starsze_wydane[0])):
            biezacy = dict(pierwszy)
        else:
            biezacy = {"zakres": ""}
        biezacy.update({"wersja": wersja, "data": f"dzień tagu v{wersja}"})
    if starsze_wydane:
        biezacy["jak cofnąć"] = cofniecie(starsze_wydane[0])
        # zakres linii niewydanej powtarza na początku zakres właśnie wydanej wersji (opis był zbiorczy) — zostaje tylko
        # to, co doszło (uwaga z przeglądu 29.12: inaczej wpis powtarza poprzedni)
        poprzedni = (rekordy.get(starsze_wydane[0]) or wydane[starsze_wydane[0]].get("wpis") or {}).get("zakres") or ""
        zakres = biezacy.get("zakres") or ""
        if poprzedni and zakres.startswith(poprzedni) and len(zakres) > len(poprzedni):
            biezacy["zakres"] = zakres[len(poprzedni):].lstrip(" ;,").strip()
    if nowy_zakres is not None and nowy_zakres.strip():
        biezacy["zakres"] = " ".join(nowy_zakres.split())       # jawny zakres autora wydania zastępuje przejęty
    najstarszy_wpis = min((klucz(w) for w in rekordy), default=klucz(wersja))
    wynik, braki = [biezacy], []
    for w in starsze_wydane:
        if klucz(w) < najstarszy_wpis and w not in rekordy:
            continue                                     # starsze niż historia pliku — nie dokładamy wstecz
        r = dict(rekordy.get(w) or (wydane[w].get("wpis") or {}))
        if not r:
            braki.append(w)
            continue
        r["wersja"] = w
        if (not re.match(r"^\d{4}-\d{2}-\d{2}$", r.get("data", ""))) and wydane[w].get("data"):
            r["data"] = wydane[w]["data"]                 # „dzień tagu …” w tagu → data tagu
        wynik.append(r)
    tresc = glowa(tekst) + "\n".join(wpis_tekst(r) for r in wynik)
    return tresc, braki


def sprawdz(tekst: str, wersja: str, wydane: dict[str, dict]) -> list[str]:
    """Rozjazdy pliku względem tagów (puste = zgodny). Cztery reguły jak w `uloz`."""
    problemy = []
    rekordy = wydania.czytaj(tekst)
    wpisy = {r["wersja"]: r for r in rekordy}
    if not rekordy or rekordy[0]["wersja"] != wersja:
        problemy.append(f"pierwszy wpis to {rekordy[0]['wersja'] if rekordy else 'brak'}, a wydawana wersja to {wersja}")
    starsze_wydane = sorted((w for w in wydane if klucz(w) < klucz(wersja)), key=klucz, reverse=True)
    if rekordy and rekordy[0]["wersja"] == wersja and not (wpisy[wersja].get("zakres") or "").strip():
        problemy.append(f"{wersja}: brak zakresu — dopisz „- zakres: …” (co weszło), np. "
                        f"`python3 -m sf_kit.zmiany {wersja} --zapisz --zakres \"…\"`")
    m = _CEL.search((wpisy.get(wersja) or {}).get("jak cofnąć", ""))
    if starsze_wydane and (not m or m.group(1) != starsze_wydane[0]):
        problemy.append(f"{wersja}: cofnięcie powinno iść do {starsze_wydane[0]} (najnowszy wydany tag), "
                        f"jest {m.group(1) if m else 'brak'}")
    najstarszy_wpis = min((klucz(w) for w in wpisy), default=klucz(wersja))
    for w in starsze_wydane:
        if klucz(w) < najstarszy_wpis and w not in wpisy:
            continue
        if w not in wpisy:
            problemy.append(f"brak wpisu wydanej {w}" + ("" if wydane[w].get("wpis") else " (dopisz ręcznie — brak w tagu)"))
        elif not re.match(r"^\d{4}-\d{2}-\d{2}$", wpisy[w].get("data", "")):
            problemy.append(f"{w}: data powinna być datą tagu ({wydane[w].get('data') or '?'}), jest „{wpisy[w].get('data')}”")
    problemy += [f"{w}: wpis wersji niewydanej (poza {wersja}) — nie należy do ZMIANY.md"
                 for w in wpisy if w != wersja and w not in wydane]
    return problemy


def _git(klon: Path, *args: str) -> str:
    w = subprocess.run(["git", "-C", str(klon), *args], capture_output=True, text=True, timeout=60,
                       stdin=subprocess.DEVNULL)
    if w.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {w.stderr.strip()}")
    return w.stdout


def wydane_z_gita(klon: Path) -> dict[str, dict]:
    """Tagi `vX.Y.Z` na origin + data i wpis `ZMIANY.md` z każdego tagu (pobiera brakujące tagi)."""
    tagi = set()
    for linia in _git(klon, "ls-remote", "--tags", "origin").splitlines():
        ref = linia.split("\t")[-1]
        m = re.match(r"^refs/tags/v(\d+\.\d+\.\d+)$", ref)
        if m:
            tagi.add(m.group(1))
    if tagi:
        _git(klon, "fetch", "-q", "origin", *[f"refs/tags/v{t}:refs/tags/v{t}" for t in sorted(tagi, key=klucz)])
    wynik = {}
    for t in tagi:
        data = _git(klon, "log", "-1", "--format=%cs", f"v{t}").strip() or None
        try:
            rekordy = wydania.czytaj(_git(klon, "show", f"v{t}:ZMIANY.md"))
        except RuntimeError:
            rekordy = []
        wynik[t] = {"data": data, "wpis": next((r for r in rekordy if r["wersja"] == t), None)}
    return wynik


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python3 -m sf_kit.zmiany", description=__doc__.split("\n\n")[0])
    p.add_argument("wersja", help="wydawana wersja, np. 0.25.74")
    p.add_argument("--klon", default=".", help="klon repozytorium Kita z remote origin (tagi wydań); domyślnie .")
    p.add_argument("--plik", default=None, help="ZMIANY.md (domyślnie <klon>/ZMIANY.md)")
    p.add_argument("--z-commita", default=None, metavar="SHA", help="przy --sprawdz: treść ZMIANY.md z tego commita")
    tryb = p.add_mutually_exclusive_group(required=True)
    tryb.add_argument("--zapisz", action="store_true", help="ułóż plik według tagów i zapisz")
    tryb.add_argument("--sprawdz", action="store_true", help="tylko sprawdź (kod 1 = rozjazd)")
    p.add_argument("--zakres", default=None, metavar="TEKST", help="przy --zapisz: zakres wydawanej wersji (zastępuje "
                                                                   "przejęty z linii); bez niego --sprawdz da błąd")
    a = p.parse_args(argv)
    if a.zakres is not None and not a.zapisz:
        print("--zakres tylko z --zapisz", file=sys.stderr)
        return 2
    if not _WERSJA.match(a.wersja):
        print(f"wersja ma postać X.Y.Z, nie „{a.wersja}”", file=sys.stderr)
        return 2
    klon = Path(a.klon)
    plik = Path(a.plik) if a.plik else klon / "ZMIANY.md"
    try:
        wydane = wydane_z_gita(klon)
        tekst = _git(klon, "show", f"{a.z_commita}:ZMIANY.md") if a.z_commita else plik.read_text(encoding="utf-8")
    except (RuntimeError, OSError) as blad:
        print(f"nie odczytałem tagów albo pliku: {blad}", file=sys.stderr)
        return 2
    if a.sprawdz:
        problemy = sprawdz(tekst, a.wersja, wydane)
        for pr in problemy:
            print(f"ZMIANY.md: {pr}")
        if not problemy:
            print(f"ZMIANY.md zgodny z tagami (wydane: {', '.join(sorted(wydane, key=klucz)[-3:]) or 'brak'})")
        return 1 if problemy else 0
    nowy, braki = uloz(tekst, a.wersja, wydane, nowy_zakres=a.zakres)
    if not (next((r for r in wydania.czytaj(nowy) if r["wersja"] == a.wersja), {}).get("zakres") or "").strip():
        print(f"UWAGA: wpis {a.wersja} nie ma zakresu — dopisz go (--zakres \"…\"), inaczej --sprawdz da błąd",
              file=sys.stderr)
    for w in braki:
        print(f"UWAGA: wydana {w} nie ma wpisu ani w pliku, ani w swoim tagu — dopisz ręcznie", file=sys.stderr)
    if nowy != tekst:
        plik.write_text(nowy, encoding="utf-8")
        print(f"ZMIANY.md ułożony według tagów: {plik}")
    else:
        print("ZMIANY.md już zgodny z tagami")
    return 1 if braki else 0


if __name__ == "__main__":
    sys.exit(main())

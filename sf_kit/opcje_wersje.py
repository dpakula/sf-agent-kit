"""Od której wersji Kita jest polecenie albo opcja — podpowiedź przy błędzie użycia.

v1.0 (30.12.2026) - APro Agents / ireneusz-localhost

PO CO
═════
Instrukcje bywają pisane pod nowszego Kita niż ten, który stoi na maszynie. Wtedy argparse mówi tylko
„unrecognized arguments: --opcja” (kod 2) i nie wiadomo, czy to literówka, czy za stary Kit. Teraz przy takim
błędzie Kit dopisuje jedno zdanie: „`--opcja` w `sf-kit polecenie` jest w Kicie od X, masz Y — `sf-kit update`”
albo „nie ma jej w żadnym wydanym Kicie (najnowszy: X)”.

SKĄD STARY KIT WIE O NOWYCH OPCJACH
═══════════════════════════════════
Z mapy `opcje_wersje.json`, którą każde wydanie niesie w paczce. Przy błędzie użycia Kit czyta mapę NAJNOWSZEGO
wydania z gałęzi `main` publicznego repozytorium (to, co instaluje `install.sh`): pamięć na dobę, limit 3 s, żadnych
danych w żądaniu. Bez sieci — pamięć sprzed doby albo mapa z własnej paczki. Nic nie jest pobierane przy poprawnym
poleceniu. `SF_KIT_MAPA_OPCJI=0` wyłącza podpowiedź, `SF_KIT_MAPA_OPCJI=<plik>` wskazuje mapę wprost.

UKŁAD MAPY
══════════
`{"wersja": "0.25.78", "polecenia": {"": {"od": "…", "opcje": {"--org": "…"}}, "kolejka": {"od": "…", "opcje": {…}}}}`
Klucz polecenia to ścieżka podpoleceń (`"konsola blok"`), `""` = opcje globalne. Wersja = pierwsze wydanie, w którym
polecenie/opcja była. Mapę uzupełnia commit wydania (`python3 -m sf_kit.opcje_wersje --zapisz`): nowe wpisy dostają
bieżącą WERSJĘ, istniejące zostają. `--sprawdz` (w `wydaj.sh --sucho`) = mapa ma tę wersję i cały parser.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
import urllib.request
from pathlib import Path

PLIK = Path(__file__).with_name("opcje_wersje.json")
ADRES = "https://raw.githubusercontent.com/dpakula/sf-agent-kit/main/sf_kit/opcje_wersje.json"
LIMIT_S = 3
WAZNOSC_S = 24 * 3600
PRZERWA_PO_BLEDZIE_S = 600   # bez sieci nie czekamy LIMIT_S przy każdym kolejnym błędzie użycia
PLIK_PAMIECI = "opcje-wersje.json"


# ── drzewo parsera ───────────────────────────────────────────────────────────────────────────────────────────────


def drzewo(parser: argparse.ArgumentParser, sciezka: str = "") -> dict[str, list[str]]:
    """`{"": [opcje globalne], "kolejka": [...], "konsola blok": [...]}` — każda nazwa i alias polecenia osobno."""
    wynik: dict[str, list[str]] = {sciezka: []}
    for akcja in parser._actions:
        if isinstance(akcja, argparse._SubParsersAction):
            for nazwa, pod in akcja.choices.items():
                wynik.update(drzewo(pod, f"{sciezka} {nazwa}".strip()))
        elif akcja.option_strings and not isinstance(akcja, argparse._HelpAction):
            wynik[sciezka].extend(akcja.option_strings)
    return wynik


def uzupelnij(mapa: dict | None, drzewo_: dict[str, list[str]], wersja: str) -> dict:
    """Dopisz brakujące polecenia i opcje z `wersja`; istniejące wpisy zostają (to pierwsza wersja, nie ostatnia)."""
    mapa = json.loads(json.dumps(mapa or {}))
    polecenia = mapa.setdefault("polecenia", {})
    for polecenie, opcje in drzewo_.items():
        wpis = polecenia.setdefault(polecenie, {"od": wersja, "opcje": {}})
        for opcja in opcje:
            wpis["opcje"].setdefault(opcja, wersja)
    mapa["wersja"] = wersja
    mapa["polecenia"] = {k: {"od": v["od"], "opcje": dict(sorted(v["opcje"].items()))} for k, v in sorted(polecenia.items())}
    return mapa


def braki(mapa: dict, drzewo_: dict[str, list[str]]) -> list[str]:
    """Polecenia i opcje parsera, których mapa nie zna."""
    polecenia = (mapa or {}).get("polecenia") or {}
    wynik = []
    for polecenie, opcje in drzewo_.items():
        if polecenie not in polecenia:
            wynik.append(f"polecenie „{polecenie}”")
            continue
        wynik.extend(f"{polecenie or '(globalna)'} {o}" for o in opcje if o not in polecenia[polecenie].get("opcje", {}))
    return wynik


# ── odczyt mapy przy błędzie ─────────────────────────────────────────────────────────────────────────────────────


def _wczytaj(plik: Path) -> dict | None:
    try:
        dane = json.loads(plik.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return dane if isinstance(dane, dict) and isinstance(dane.get("polecenia"), dict) else None


def _plik_pamieci() -> Path:
    from .aktualizacje import plik_pamieci
    return plik_pamieci().with_name(PLIK_PAMIECI)


def mapa_najnowsza(*, teraz: float | None = None, pobierz=None) -> dict | None:
    """Mapa najnowszego wydania: env → świeża pamięć → `main` (3 s) → stara pamięć → własna paczka."""
    env = os.environ.get("SF_KIT_MAPA_OPCJI", "").strip()
    if env == "0":
        return None
    if env:
        return _wczytaj(Path(env).expanduser())
    teraz = time.time() if teraz is None else teraz
    try:
        pamiec = _plik_pamieci()
    except Exception:  # noqa: BLE001 — konfiguracja nieczytelna: bez pamięci
        pamiec = None
    zapamietana = _wczytaj(pamiec) if pamiec else None
    if zapamietana and teraz - float(zapamietana.get("_pobrano", 0)) < WAZNOSC_S:
        return zapamietana
    if zapamietana and 0 <= teraz - float(zapamietana.get("_proba", 0)) < PRZERWA_PO_BLEDZIE_S:
        return zapamietana
    pobrana = None
    try:
        tresc = (pobierz or _pobierz)(ADRES)
        dane = json.loads(tresc)
        if isinstance(dane, dict) and isinstance(dane.get("polecenia"), dict):
            pobrana = dane
    except Exception:  # noqa: BLE001 — sieć, timeout, zła treść: podpowiedź jest dodatkiem, nie warunkiem
        pobrana = None
    wynik = pobrana or zapamietana or _wczytaj(PLIK)
    if pamiec and wynik:
        znacznik = {"_pobrano": teraz} if pobrana else {"_proba": teraz}
        try:
            pamiec.parent.mkdir(parents=True, exist_ok=True)
            pamiec.write_text(json.dumps({**wynik, **znacznik}, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    return wynik


def _pobierz(adres: str) -> str:
    """Treść spod adresu w LIMIT_S łącznie. `timeout` urllib liczy się na operację gniazda (i nie obejmuje DNS), więc
    sącząca się odpowiedź trzymała błąd użycia kilkanaście sekund — całość pilnuje wątek w tle."""
    wynik: list[str] = []

    def _czytaj() -> None:
        try:
            with urllib.request.urlopen(adres, timeout=LIMIT_S) as odp:
                wynik.append(odp.read(2_000_000).decode("utf-8"))
        except Exception:  # noqa: BLE001 — brak wyniku = TimeoutError niżej
            pass

    watek = threading.Thread(target=_czytaj, daemon=True)
    watek.start()
    watek.join(LIMIT_S)
    if not wynik:
        raise TimeoutError(f"mapa opcji: brak odpowiedzi w {LIMIT_S} s")
    return wynik[0]


# ── podpowiedź ───────────────────────────────────────────────────────────────────────────────────────────────────


def _polecenie_z_argv(argv: list[str], drzewo_: dict[str, list[str]], do_slowa: str | None = None) -> str:
    """Najdłuższa ścieżka polecenia ze słów argv. Słowa, które ścieżki nie przedłużają (wartości opcji, argumenty),
    pomijamy — `sf-kit --org moja-org kolejka` to polecenie `kolejka`, nie zatrzymanie na `moja-org`."""
    sciezka = ""
    for slowo in (a for a in argv if not a.startswith("-")):
        if slowo == do_slowa:
            break   # słowo odrzucone przez parser („invalid choice”) — ścieżka kończy się przed nim
        kandydat = f"{sciezka} {slowo}".strip()
        if kandydat in drzewo_:
            sciezka = kandydat
    return sciezka


def _opcje_z_komunikatu(komunikat: str) -> list[str]:
    m = re.search(r"unrecognized arguments: (.+)$", komunikat.strip().splitlines()[-1] if komunikat.strip() else "")
    if not m:
        return []
    return [t.split("=", 1)[0] for t in m.group(1).split() if t.startswith("-") and len(t) > 1]


def podpowiedz(argv: list[str], komunikat: str, drzewo_: dict[str, list[str]], wersja: str, *, mapa=None) -> str | None:
    """Jedno zdanie do błędu użycia albo None (brak mapy, brak czego podpowiadać)."""
    from .aktualizacje import porownaj_wersje
    opcje = _opcje_z_komunikatu(komunikat)
    wybor = re.search(r"invalid choice: '([^']+)'", komunikat)
    if not opcje and not wybor:
        return None
    mapa = mapa_najnowsza() if mapa is None else mapa
    if not mapa:
        return None
    znane = mapa.get("polecenia") or {}
    najnowszy = str(mapa.get("wersja") or "?")
    sciezka = _polecenie_z_argv(argv, drzewo_, wybor.group(1) if wybor else None)
    zdania = []
    if wybor:
        slowo = wybor.group(1)
        pelne = f"{sciezka} {slowo}".strip()
        od = (znane.get(pelne) or {}).get("od")
        if od and porownaj_wersje(od, wersja) > 0:
            zdania.append(f"`sf-kit {pelne}` jest w Kicie od {od}, masz {wersja} — `sf-kit update`.")
        elif not od:
            zdania.append(f"`sf-kit {pelne}` nie ma w żadnym wydanym Kicie (najnowszy: {najnowszy}) — lista: `sf-kit pomoc`.")
    for opcja in opcje:
        w_tym = (znane.get(sciezka) or {}).get("opcje", {}).get(opcja) or (znane.get("") or {}).get("opcje", {}).get(opcja)
        gdzie = f"`sf-kit {sciezka}`" if sciezka else "`sf-kit`"
        if w_tym and porownaj_wersje(w_tym, wersja) > 0:
            zdania.append(f"`{opcja}` w {gdzie} jest w Kicie od {w_tym}, masz {wersja} — `sf-kit update`.")
            continue
        if w_tym:
            continue  # opcja jest i u nas: błąd ma inną przyczynę (np. miejsce w poleceniu)
        inne = sorted(k for k, v in znane.items() if opcja in (v.get("opcje") or {}) and k)
        if inne:
            lista = ", ".join(f"`{k}`" for k in inne[:3]) + (" …" if len(inne) > 3 else "")
            zdania.append(f"`{opcja}` nie należy do {gdzie} — ma ją: {lista}.")
        else:
            pomoc = f"`sf-kit pomoc {sciezka.split()[0]}`" if sciezka else "`sf-kit pomoc`"
            zdania.append(f"`{opcja}` nie ma w żadnym wydanym Kicie (najnowszy: {najnowszy}) — opcje: {pomoc}.")
    return " ".join(zdania) or None


# ── wiersz poleceń (commit wydania, wydaj.sh) ────────────────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    from . import WERSJA
    from .cli import zbuduj_parser
    p = argparse.ArgumentParser(prog="python3 -m sf_kit.opcje_wersje",
                                description="Mapa polecenie/opcja → pierwsza wersja Kita (przy commicie wydania).")
    tryb = p.add_mutually_exclusive_group(required=True)
    tryb.add_argument("--zapisz", action="store_true", help="dopisz nowe polecenia i opcje z bieżącą WERSJĄ")
    tryb.add_argument("--sprawdz", action="store_true", help="mapa ma WERSJĘ i cały parser (kod 1 = nie)")
    a = p.parse_args(argv)
    d = drzewo(zbuduj_parser())
    mapa = _wczytaj(PLIK)
    if a.zapisz:
        nowa = uzupelnij(mapa, d, WERSJA)
        PLIK.write_text(json.dumps(nowa, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{PLIK.name}: {WERSJA}, poleceń {len(nowa['polecenia'])}")
        return 0
    problemy = []
    if not mapa:
        problemy.append(f"brak albo nieczytelny {PLIK.name}")
    else:
        if mapa.get("wersja") != WERSJA:
            problemy.append(f"mapa ma wersję {mapa.get('wersja')}, Kit {WERSJA}")
        problemy.extend(f"brak w mapie: {b}" for b in braki(mapa, d)[:20])
    if problemy:
        print("\n".join(problemy) + f"\npoprawka przed commitem wydania: python3 -m sf_kit.opcje_wersje --zapisz",
              file=sys.stderr)
        return 1
    print(f"{PLIK.name} zgodny: {WERSJA}, poleceń {len(mapa['polecenia'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

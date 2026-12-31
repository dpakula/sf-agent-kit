#!/usr/bin/env python3
"""uruchamianie/rozwin.py — instalacja WYDANEGO Kita na maszynach organizacji jednym poleceniem (po `wydaj.sh`).

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost

PO CO
Po każdym wydaniu ktoś instalował Kita na kilku maszynach ręcznie: pobranie instalatora z tagu, porównanie sumy
z plikiem z tagu, kopia na serwer, suma na serwerze, czekanie aż żadne wywołanie Kita nie trwa, instalacja z HOME
właściciela instalacji, wersje przed i po, workery (tylko bezczynne): checkout tagu, restart, heartbeat. Każdy krok
to okazja do pomyłki (instalacja do domu agenta zamiast wspólnej, pusty plik sumy). Ten skrypt składa te kroki.

UŻYCIE
  bash uruchamianie/rozwin.sh [--sucho] [--maszyny PLIK] [--czekaj-workery S] <wersja> <klon> [MASZYNA …]
  · <klon>: klon sf-agent-kit z origin (tagi wydań) — ten sam, co dla wydaj.sh;
  · MASZYNA: nazwy z pliku konfiguracji (domyślnie wszystkie);
  · --maszyny PLIK albo env SF_KIT_MASZYNY: konfiguracja maszyn (JSON, POZA repo Kita — adresy i ścieżki są
    sprawą organizacji; przykład: uruchamianie/maszyny.przyklad.json);
  · --sucho: wszystkie kontrole i wersje „przed”, bez instalacji i bez restartu workerów.

KODY: 0 = wszystkie wybrane maszyny na wersji (albo --sucho bez problemów), 3 = któraś maszyna STOP / worker
pominięty (reszta poszła), 1 = STOP całości (instalator niezgodny z tagiem, zła konfiguracja), 2 = złe argumenty.
Wynik: tabela „maszyna · przed · po · uwagi” (Markdown) na stdout — gotowa do wpisu.

ZASADY (każda to lekcja z ręcznych instalacji 31.12.2026)
· instalator: plik z sieci == `git show v<wersja>:install.sh` i domyślny REF == v<wersja>; inaczej STOP całości;
· suma sprawdzana na maszynie dwa razy: po kopii i tuż przed uruchomieniem; `SF_KIT_REF` ze środowiska nie działa;
· trwające wywołanie Kita (`pgrep` na ścieżce wspólnej) — czekamy do 60 s, potem STOP tej maszyny;
· HOME = właściciel instalacji z konfiguracji (nie dom agenta, w którym skrypt bywa uruchamiany);
· po instalacji KAŻDA ścieżka z konfiguracji musi mówić <wersja> — inaczej STOP tej maszyny;
· worker: tylko bezczynny (DOKŁADNIE jeden proces w usłudze), checkout tagu w jego klonie, restart, po odczekaniu musi
  być: aktywny, bez restartów, heartbeat świeży (inaczej kod 3); zajęty albo zatrzymany = pominięty z uwagą (kod 3);
· maszyna z polem `wstrzymana` = pominięta z powodem (bez połączenia).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

WZOR_WERSJI = re.compile(r"^\d+\.\d+\.\d+$")


@dataclass
class Worker:
    usluga: str
    klon: str
    heartbeat: str = ""


@dataclass
class Maszyna:
    nazwa: str
    ssh: str = ""                     # puste = ta maszyna (lokalnie)
    home: str = ""
    sciezki: list[str] = field(default_factory=list)
    python: str = "python3"
    workery: list[Worker] = field(default_factory=list)
    wstrzymana: str = ""


@dataclass
class Wynik:
    nazwa: str
    przed: str = "—"
    po: str = "—"
    uwagi: list[str] = field(default_factory=list)
    stop: bool = False


class Blad(Exception):
    """STOP całości (kod 1)."""


def wczytaj_maszyny(sciezka: str) -> list[Maszyna]:
    try:
        dane = json.loads(Path(sciezka).expanduser().read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Blad(f"konfiguracja maszyn {sciezka}: {e}") from None
    wynik = []
    for m in (dane.get("maszyny") if isinstance(dane, dict) else None) or []:
        if not isinstance(m, dict) or not m.get("nazwa"):
            raise Blad(f"konfiguracja maszyn {sciezka}: każda maszyna musi mieć „nazwa”")
        if not m.get("wstrzymana") and (not m.get("home") or not m.get("sciezki")):
            raise Blad(f"maszyna {m['nazwa']}: potrzebne „home” (właściciel instalacji) i „sciezki” (polecenia sf-kit)")
        wynik.append(Maszyna(
            nazwa=str(m["nazwa"]), ssh=str(m.get("ssh") or ""), home=str(m.get("home") or ""),
            sciezki=[str(s) for s in m.get("sciezki") or []], python=str(m.get("python") or "python3"),
            workery=[Worker(usluga=str(w["usluga"]), klon=str(w["klon"]), heartbeat=str(w.get("heartbeat") or ""))
                     for w in m.get("workery") or []],
            wstrzymana=str(m.get("wstrzymana") or "")))
    if not wynik:
        raise Blad(f"konfiguracja maszyn {sciezka}: pusta lista „maszyny”")
    return wynik


def sha256(dane: bytes) -> str:
    return hashlib.sha256(dane).hexdigest()


def repo_z_origin(klon: str) -> str:
    """`wlasciciel/repo` z adresu origin klonu (SSH albo HTTPS GitHub)."""
    url = subprocess.run(["git", "-C", klon, "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()
    m = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", url)
    if not m:
        raise Blad(f"origin klonu {klon} nie wskazuje repozytorium na GitHubie: {url or '(brak)'}")
    return m.group(1)


def pobierz(url: str) -> bytes:                       # osobna funkcja: testy podmieniają ją atrapą
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def instalator(wersja: str, klon: str) -> bytes:
    """Plik instalatora z tagu, sprawdzony: z sieci == z tagu, REF == v<wersja>. Inaczej `Blad`."""
    z_tagu = subprocess.run(["git", "-C", klon, "show", f"v{wersja}:install.sh"], capture_output=True)
    if z_tagu.returncode != 0:
        raise Blad(f"w klonie {klon} nie ma tagu v{wersja} z install.sh (git fetch --tags?)")
    url = f"https://raw.githubusercontent.com/{repo_z_origin(klon)}/v{wersja}/install.sh"
    try:
        z_sieci = pobierz(url)
    except Exception as e:                        # noqa: BLE001 — każdy błąd sieci = STOP z powodem
        raise Blad(f"nie pobrałem instalatora {url}: {e}") from None
    if sha256(z_sieci) != sha256(z_tagu.stdout):
        raise Blad(f"instalator z sieci ({sha256(z_sieci)[:12]}) ≠ instalator z tagu ({sha256(z_tagu.stdout)[:12]})")
    if f'REF="${{SF_KIT_REF:-v{wersja}}}"' not in z_sieci.decode("utf-8", "replace"):
        raise Blad(f"instalator nie wskazuje domyślnie v{wersja} (linia REF)")
    return z_sieci


def z_home(sciezka: str, home: str) -> str:
    """„~/x” → „<home>/x”. `~` NIE jest zostawiane powłoce: lokalnie (sesja agenta) wskazywałoby dom agenta — tak 31.12
    instalacja poszła do domu agenta zamiast do wspólnej."""
    return home.rstrip("/") + sciezka[1:] if sciezka == "~" or sciezka.startswith("~/") else sciezka


def skrypt_maszyny(m: Maszyna, wersja: str, suma: str, plik: str, *, sucho: bool, czekaj_workery: int) -> str:
    """Skrypt bash wykonywany NA maszynie (przez `ssh … bash -s` albo lokalnie). Wynik w liniach `WYNIK|klucz|treść`."""
    q = shlex.quote
    sciezki = " ".join(q(z_home(s, m.home)) for s in m.sciezki)
    linie = [
        "set -u",
        f"PLIK={q(plik)}; SUMA={q(suma)}; WERSJA={q(wersja)}; HOME_W={q(m.home)}",
        "wersje() { for p in " + sciezki + "; do "
        "v=$(\"$p\" --version 2>/dev/null | head -1 | grep -oE '[0-9]+\\.[0-9]+\\.[0-9]+' || true); "
        "printf '%s=%s ' \"$p\" \"${v:-brak}\"; done; }",
        "koniec() { rm -f \"$PLIK\"; exit \"$1\"; }",
        "suma() { s=$( (sha256sum \"$PLIK\" 2>/dev/null || shasum -a 256 \"$PLIK\") | cut -d' ' -f1); "
        "[ \"$s\" = \"$SUMA\" ] || { echo \"WYNIK|stop|suma instalatora na maszynie niezgodna (${s:0:12})\"; koniec 4; }; }",
        "suma",
        "for i in $(seq 1 30); do pgrep -f '[s]hare/sf-kit/app/sf-kit' >/dev/null || break; sleep 2; done",
        "pgrep -f '[s]hare/sf-kit/app/sf-kit' >/dev/null && { echo 'WYNIK|stop|trwa wywołanie Kita (60 s) — nie instaluję'; koniec 3; }",
        "echo \"WYNIK|przed|$(wersje)\"",
    ]
    if sucho:
        linie += ["echo 'WYNIK|uwaga|na sucho — bez instalacji'"]
        for w in m.workery:
            linie += [f"n=$(systemctl --user show {q(w.usluga)} -p TasksCurrent --value 2>/dev/null || echo ?); "
                      f"echo \"WYNIK|uwaga|{w.usluga}: procesów $n, klon "
                      f"$(git -C {q(z_home(w.klon, m.home))} describe --tags 2>/dev/null || echo ?)\""]
        linie += ["koniec 0"]
        return "\n".join(linie) + "\n"
    linie += [
        "suma",      # drugi raz, tuż przed uruchomieniem: czekanie na koniec wywołań trwa do 60 s, a plik leży w /tmp
        "env -u SF_KIT_REF HOME=\"$HOME_W\" sh \"$PLIK\" >/tmp/sf-kit-rozwin-$WERSJA.log 2>&1 || "
        "{ echo \"WYNIK|stop|instalator zakończył się błędem (log /tmp/sf-kit-rozwin-$WERSJA.log)\"; koniec 5; }",
        "po=$(wersje); echo \"WYNIK|po|$po\"",
        "for para in $po; do [ \"${para##*=}\" = \"$WERSJA\" ] || { echo \"WYNIK|stop|po instalacji ${para}\"; koniec 6; }; done",
    ]
    for w in m.workery:
        u, k = q(w.usluga), q(z_home(w.klon, m.home))
        hb = f"find {q(z_home(w.heartbeat, m.home))} -mmin -3 2>/dev/null | head -1" if w.heartbeat else "echo -"
        linie += [
            # Bezczynny = DOKŁADNIE jeden proces. „[not set]”, puste i 0 to usługa zatrzymana albo nieznana — restart by ją włączył.
            f"procesy() {{ systemctl --user show {u} -p TasksCurrent --value 2>/dev/null; }}; n=$(procesy)",
            "case \"$n\" in",
            f"1) ;; [2-9]|[1-9][0-9]*) echo \"WYNIK|pominiety|{w.usluga}: zajęty ($n procesów) — nie restartuję\" ;;",
            f"*) echo \"WYNIK|pominiety|{w.usluga}: nie działa albo nieznany stan (${{n:-pusto}}) — nie uruchamiam\" ;;",
            "esac",
            "if [ \"$n\" = 1 ]; then",
            f"  przedw=$(git -C {k} describe --tags 2>/dev/null || echo ?)",
            # fetch trwa — worker mógł w tym czasie wziąć zadanie, więc stan sprawdzamy jeszcze raz przed zmianą kodu.
            f"  if ! git -C {k} fetch -q origin --tags; then echo \"WYNIK|pominiety|{w.usluga}: fetch nie wyszedł\"",
            f"  elif n=$(procesy); [ \"$n\" != 1 ]; then echo \"WYNIK|pominiety|{w.usluga}: zajęty ($n procesów) — nie restartuję\"",
            f"  elif git -C {k} -c advice.detachedHead=false checkout -q \"v$WERSJA\" && systemctl --user restart {u}; then",
            f"    sleep {int(czekaj_workery)}",
            f"    akt=$(systemctl --user is-active {u}); nr=$(systemctl --user show {u} -p NRestarts --value); hb=$({hb}); k=worker",
            "    { [ \"$akt\" = active ] && [ \"${nr:-0}\" = 0 ] && [ -n \"$hb\" ]; } || k=niesprawny",
            f"    echo \"WYNIK|$k|{w.usluga}: $przedw → $(git -C {k} describe --tags) · $akt · restartów $nr · "
            f"heartbeat ${{hb:-BRAK}}\"",
            f"  else echo \"WYNIK|pominiety|{w.usluga}: checkout albo restart nie wyszedł\"; fi",
            "fi",
        ]
    linie += ["koniec 0"]
    return "\n".join(linie) + "\n"


def wykonaj(m: Maszyna, skrypt: str, plik_lokalny: str, plik_cel: str) -> tuple[int, str]:
    """Kopia instalatora na maszynę i skrypt przez `bash -s`. Osobna funkcja: testy podmieniają ssh/scp atrapami."""
    if m.ssh:
        kopia = subprocess.run(["scp", "-q", "-o", "BatchMode=yes", plik_lokalny, f"{m.ssh}:{plik_cel}"],
                               capture_output=True, text=True)
        if kopia.returncode != 0:
            return 7, f"WYNIK|stop|kopia instalatora nie wyszła: {(kopia.stderr or '').strip()[:160]}"
        r = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", m.ssh, "bash -s"],
                           input=skrypt, capture_output=True, text=True)
    else:
        if plik_lokalny != plik_cel:
            Path(plik_cel).write_bytes(Path(plik_lokalny).read_bytes())
        r = subprocess.run(["bash", "-s"], input=skrypt, capture_output=True, text=True)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def wersja_z(linia: str, wersja_docelowa: str) -> str:
    """„~/.local/bin/sf-kit=0.25.86 /usr/local/bin/sf-kit=0.25.86 ” → „0.25.86” (różne → „a / b”)."""
    v = [p.split("=", 1)[1] for p in linia.split() if "=" in p]
    return " / ".join(dict.fromkeys(v)) if v else "—"


def rozwin_maszyne(m: Maszyna, wersja: str, dane: bytes, *, sucho: bool, czekaj_workery: int) -> Wynik:
    w = Wynik(m.nazwa)
    if m.wstrzymana:
        w.uwagi.append(f"WSTRZYMANA: {m.wstrzymana}")
        return w
    suma = sha256(dane)
    plik_cel = f"/tmp/sf-kit-install-{wersja}-{os.urandom(4).hex()}.sh"     # losowo: dwa wgrania naraz nie dzielą pliku
    with tempfile.NamedTemporaryFile("wb", suffix=".sh", delete=False) as f:
        f.write(dane)
        lokalny = f.name
    try:
        kod, wyj = wykonaj(m, skrypt_maszyny(m, wersja, suma, plik_cel, sucho=sucho, czekaj_workery=czekaj_workery),
                           lokalny, plik_cel)
    finally:
        os.unlink(lokalny)
    for linia in wyj.splitlines():
        if not linia.startswith("WYNIK|"):
            continue
        _, klucz, tresc = (linia.split("|", 2) + [""])[:3]
        if klucz == "przed":
            w.przed = wersja_z(tresc, wersja)
        elif klucz == "po":
            w.po = wersja_z(tresc, wersja)
        elif klucz == "stop":
            w.stop = True
            w.uwagi.append(f"STOP: {tresc}")
        elif klucz == "niesprawny":
            w.stop = True
            w.uwagi.append(f"PO RESTARCIE NIESPRAWNY — {tresc}")
        elif klucz == "pominiety":
            w.stop = True
            w.uwagi.append(f"pominięty — {tresc}")
        else:
            w.uwagi.append(tresc)
    if kod != 0 and not w.stop:
        w.stop = True
        ostatnia = (wyj.strip().splitlines() or ["(brak wyjścia)"])[-1][:160]
        w.uwagi.append(f"STOP: połączenie albo skrypt zakończony kodem {kod}: {ostatnia}")
    return w


def tabela(wersja: str, wyniki: list[Wynik], *, sucho: bool) -> str:
    glowa = f"| Maszyna | Przed | {'Po (na sucho: bez zmian)' if sucho else 'Po'} | Uwagi |\n|---|---|---|---|"
    wiersze = [f"| {w.nazwa} | {w.przed} | {'—' if sucho else ('**' + w.po + '**' if w.po == wersja else w.po)} | "
               f"{'; '.join(w.uwagi) or ''} |" for w in wyniki]
    return "\n".join([glowa, *wiersze])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="rozwin.sh", description="Instalacja wydanego Kita na maszynach organizacji.")
    p.add_argument("wersja")
    p.add_argument("klon")
    p.add_argument("maszyna", nargs="*", help="nazwy z konfiguracji (domyślnie wszystkie)")
    p.add_argument("--maszyny", default=os.environ.get("SF_KIT_MASZYNY", ""), help="plik JSON z maszynami (poza repo)")
    p.add_argument("--sucho", action="store_true", help="kontrole i wersje „przed”, bez instalacji")
    p.add_argument("--czekaj-workery", type=int, default=70, dest="czekaj_workery",
                   help="ile sekund po restarcie workera czekać na pierwszy obieg (domyślnie 70)")
    a = p.parse_args(argv)
    if not WZOR_WERSJI.match(a.wersja):
        print(f"rozwin: wersja „{a.wersja}” — podaj X.Y.Z", file=sys.stderr)
        return 2
    if not a.maszyny:
        print("rozwin: podaj --maszyny PLIK albo SF_KIT_MASZYNY (konfiguracja maszyn poza repo Kita)", file=sys.stderr)
        return 2
    try:
        maszyny = wczytaj_maszyny(a.maszyny)
        nieznane = [n for n in a.maszyna if n not in {m.nazwa for m in maszyny}]
        if nieznane:
            raise Blad(f"nie ma w konfiguracji: {', '.join(nieznane)} (są: {', '.join(m.nazwa for m in maszyny)})")
        wybrane = [m for m in maszyny if not a.maszyna or m.nazwa in a.maszyna]
        dane = instalator(a.wersja, a.klon)
    except Blad as e:
        print(f"STOP: {e}", file=sys.stderr)
        return 1
    print(f"instalator v{a.wersja}: sha256 {sha256(dane)} = plik z tagu", file=sys.stderr)
    wyniki = []
    for m in wybrane:
        print(f"== {m.nazwa}{' (na sucho)' if a.sucho else ''}", file=sys.stderr)
        wyniki.append(rozwin_maszyne(m, a.wersja, dane, sucho=a.sucho, czekaj_workery=a.czekaj_workery))
    print(tabela(a.wersja, wyniki, sucho=a.sucho))
    return 3 if any(w.stop for w in wyniki) else 0


if __name__ == "__main__":
    sys.exit(main())

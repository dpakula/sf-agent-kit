"""Treść „zjedzona” przez powłokę — ślady w treści wpisu, zanim Kit ją wyśle (ADVERTPR-1825).

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost

SKĄD TO SIĘ WZIĘŁO
══════════════════
Treść złożona `--tresc "$(cat <<EOF … EOF)"` (heredoc BEZ cudzysłowu) albo w cudzysłowie `"…"` przechodzi przez powłokę:
wszystko między znakami `` ` `` oraz `$(…)` jest WYKONYWANE, a w treść trafia wynik. Wpisy floty z natury niosą polecenia
w backtickach, więc gotowe polecenie dla człowieka (np. z `--wykonaj`) wykonuje się przy składaniu wpisu. „command not
found” idzie na stderr — do treści nie trafia nic poza dziurami. Kit nie widzi treści sprzed powłoki, widzi tylko dziury.

JAKIE ŚLADY (zmierzone na prawdziwych wpisach floty i na próbie bash/zsh)
══════════════════════════════════════════════════════════════════════
Po podstawieniu znikają backticki RAZEM z zawartością. Zostaje proza z dziurami:
* `**Klasyfikacja **` — pogrubienie otwarte albo zamknięte spacją (znaczniki parowane po kolei w linii, jak Markdown);
* `(commit )`, `( )`, `md5 , plik` — nawias z dziurą albo pusty, spacja przed przecinkiem;
* `GO 1.1.0 : CZERWONA` — spacja przed dwukropkiem/średnikiem;
* `oraz  uruchamiasz`, `zmienna  i` — dwie spacje w zdaniu;
* błędy powłoki wklejone w treść (`zsh: command not found: x`, `bash: x: command not found`), pusty blok ``` i pusty
  kod w linii — te dwa zdarzają się, gdy część backticków była escapowana.
Proza = treść BEZ bloków kodu, kodu w linii, tabel i wcięć: tam podwójne spacje i nawiasy są normalne.
Pomiar bramki 31.12: 9172 wpisy z 13 spraw floty — 5 trafień; 2858 z nich „zjedzonych” symulacją — 96 % wykrytych.

CO ROBI KIT (nawyki.tresc → `sprawdz`)
════════════════════════════════════
Ślady → `--tak`: zapis z ostrzeżeniem na stderr; terminal (stdin i stderr to tty): pytanie [t/N]; bez terminala: odmowa,
kod 2, nic nie wysłane. Odmowa podaje bezpieczną drogę: `--tresc plik.md`, `--tresc - <<'EOF'` albo `--opis plik.md`.
"""
from __future__ import annotations

import re
import sys

#: `--tak` (świadomie: treść jest taka, jak ma być) — ustawia `cli._uruchom`.
OPCJE: dict = {"tak": False}

_BLEDY = re.compile(
    r"(?im)(?:(?:zsh|bash|sh|dash|ksh)(?::\s*line\s*\d+|:\d+)?:\s*(?:\S+:\s*)?"
    r"(?:command not found|no such file or directory|bad substitution|parse error)|"
    r"command not found:\s*\S+|(?<!\S)\S{1,80}:\s*command not found\b)")
_PUSTY_BLOK = re.compile(r"(?m)^[ \t]*```[\w+-]*[ \t]*\n(?:[ \t]*\n)*[ \t]*```[ \t]*$")
_PODWOJNY_KOD = re.compile(r"``(?!`).+?(?<!`)``(?!`)")
_PUSTY_KOD = re.compile(r"(?<![`\w])`[ \t]*`(?![`\w])")
_PUSTY_NAWIAS = re.compile(r"\((?:[^()\n]*?[^\s(])?[ \t]+\)|(?<![\w.\]])\(\s*\)|[^\s(,][ \t]+,(?=\s)")
#: „GO 1.1.0 : CZERWONA”, „**za** .” — spacja przed znakiem po słowie, pogrubieniu albo nawiasie
#: Bez średnika: listy składane przez automaty z uciętych nazw („… paczka poprawek ; agent@M1: …”) dały 6 z 11 fałszywych
#: trafień na 9172 wpisach (bramka 1825); bez niego wykrywa tyle samo zjedzonych (96,1 %).
_PRZED_ZNAKIEM = re.compile(r"(?<=[\w*)])[ \t]+[:.,](?=\s|$)", re.M)
_DZIURA = re.compile(r"(?<=[\w,).])[ ]{2,}(?=[\w(@])")


def _bez_kodu(t: str, *, kod_w_linii: bool) -> str:
    """Treść bez bloków kodu, tabel, cytatów („> ” = cudzy tekst 1:1) i wcięć; `kod_w_linii` = także kod w linii (→ „x”)."""
    t = re.sub(r"(?ms)^[ \t]*(```|~~~).*?^[ \t]*\1[^\n]*$", "", t)
    t = _PODWOJNY_KOD.sub("x", t)
    if kod_w_linii:
        t = re.sub(r"`[^`\n]+`", "x", t)
    return "\n".join(linia for linia in t.splitlines()
                     if not linia.lstrip().startswith(("|", ">")) and not linia.startswith(("    ", "\t")))


def _proza(t: str) -> str:
    return _bez_kodu(t, kod_w_linii=True)


def _pogrubienia(p: str):
    for m in re.finditer(r"[^\n]+", p):
        linia = m.group(0)
        poz = [z.start() for z in re.finditer(r"(?<!\*)\*\*(?!\*)", linia)]
        for a, b in zip(poz[0::2], poz[1::2]):
            srodek = linia[a + 2:b]
            if not srodek.strip() or srodek[0] in " \t" or srodek[-1] in " \t":
                yield m.start() + a, m.start() + b + 2


def _fragment(t: str, s: int, e: int) -> str:
    """Wycinek do pokazania; dwie i więcej spacji jako „␣␣” (inaczej zwinięcie białych znaków ukryłoby dziurę)."""
    wycinek = re.sub(r" {2,}", lambda m: "␣" * len(m.group(0)), t[max(0, s - 30):e + 30])
    return " ".join(wycinek.split())


def slady(tresc: str | None, ile: int = 4) -> list[str]:
    """Fragmenty z dziurą po powłoce (do pokazania); pusta lista = czysto."""
    t = tresc or ""
    if not t.strip():
        return []
    wynik: list[str] = []
    p = _proza(t)
    for m in _BLEDY.finditer(p):                  # tylko proza: log w bloku albo w `…` to zwykły opis usterki
        wynik.append(f"błąd powłoki w treści: „{m.group(0).strip()[:80]}”")
    for m in _PUSTY_BLOK.finditer(t):
        wynik.append("pusty blok kodu ```")
    bez_blokow = _bez_kodu(t, kod_w_linii=False)
    for m in _PUSTY_KOD.finditer(bez_blokow):
        wynik.append(f"pusty kod w linii: „{_fragment(bez_blokow, m.start(), m.end())}”")
    for wzor, opis in ((_PUSTY_NAWIAS, "nawias albo przecinek z dziurą"), (_PRZED_ZNAKIEM, "spacja przed znakiem"),
                       (_DZIURA, "dwie spacje w zdaniu")):
        for m in wzor.finditer(p):
            poprzednie = p[:m.start()].rsplit(None, 1)[-1] if p[:m.start()].strip() else ""
            if "://" in poprzednie:                # „https://… .” — spacja, żeby kropka nie weszła do adresu
                continue
            wynik.append(f"{opis}: „{_fragment(p, m.start(), m.end())}”")
    for s, e in _pogrubienia(p):
        wynik.append(f"pogrubienie ze spacją: „{_fragment(p, s, e)}”")
    return wynik[:ile]


class TrescZPowloki(ValueError):
    """Treść wygląda na zjedzoną przez powłokę, bez `--tak` i bez terminala — nic nie wysłano (kod 2)."""


RADA = ("Polecenia w `…` i $(…) w treści mogły się WYKONAĆ przy składaniu jej przez powłokę (heredoc <<EOF bez "
        "cudzysłowu albo \"…\"). Składaj treść plikiem (`--tresc plik.md`, `--opis plik.md`) albo `--tresc -` z "
        "<<'EOF' (w apostrofach). Jeśli treść jest dobra, powtórz z `--tak`.")


def sprawdz(tresc: str | None, *, stdin=None, stderr=None, pytaj=None) -> list[str]:
    """Ślady → `--tak`: ostrzeżenie; terminal: pytanie [t/N] (nie = `TrescZPowloki`); bez terminala: `TrescZPowloki`."""
    znalezione = slady(tresc)
    if not znalezione:
        return []
    stdin, stderr = stdin or sys.stdin, stderr or sys.stderr
    lista = "\n".join(f"  · {z}" for z in znalezione)
    if OPCJE.get("tak"):
        print(f"UWAGA: treść wygląda, jakby przeszła przez powłokę ({OPCJE['tak'] if isinstance(OPCJE['tak'], str) else 'wysyłam, bo --tak'}):\n{lista}", file=stderr)
        return znalezione
    naglowek = f"Treść wygląda, jakby przeszła przez powłokę i straciła fragmenty:\n{lista}\n{RADA}"
    terminal = all(getattr(s, "isatty", lambda: False)() for s in (stdin, stderr))
    if terminal:
        print(naglowek, file=stderr)
        try:
            odp = (pytaj or input)("Wysłać mimo to? [t/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):      # Ctrl-D po `--tresc -`, Ctrl-C = nie
            odp = ""
        if odp in ("t", "tak", "y", "yes"):
            return znalezione
    raise TrescZPowloki(f"NIC NIE WYSŁAŁEM. {naglowek}")

"""`sf-kit start` — przygotuj bieżący katalog do pracy z asystentem (ADVERTPR-987, 0.15.1).

v1.5.0 (24.12.2026) - APro Agents / ireneusz-localhost · Kit 0.25.15 (spec. dariusza, ADVERTPR-1435/1601): `start` nie nadpisuje
  CUDZEJ tożsamości. Przed zapisem: właściciel katalogu z istniejącej sekcji Kita („Piszesz jako …” / „Konto w
  SalesForge: …”) i z `.claude/agent-id`; różny od konta klucza = odmowa (obejście: `--wymuszam`). Pusty / nowy katalog
  bez zmian. Incydent: seweryn 23.12 07:01 — `start --katalog` w pętli po 8 cudzych domach wpisał im swoją tożsamość.
v1.4.0 (16.12.2026) - APro Agents / arek-sf · Kit 0.25.3 (SF-678): tożsamość z danych konta pod nagłówkiem sekcji
    (`plik_startowy`), także `GEMINI.md`; odprawa przy starcie sesji Claude Code — hook `SessionStart` z `whoami`
v1.3.0 (02.12.2026) - APro Agents / borys-sf · Kit 0.25.1 (ADVERTPR-1523 AU-1 U1): niespójne znaczniki = odmowa
    zapisu tego pliku zamiast kasowania tekstu człowieka; kopia `.sf-kit-bak` i zapis atomowy
v1.2.0 (12.11.2026) - APro Agents / arek · Kit 0.20.2 (SF-486 pkt 18): w sekcji przegląd Kita generowany z parsera,
    nagłówek zależny od profilu (asystent / agent), zapamiętane katalogi → `start --odswiez` po `update`
v1.1.0 (09.10.2026) - APro Agents / borys-sf · instrukcja dla agenta = AGENT.md (SF-282)
v1.0.0 (30.09.2026) - APro Agents / borys-sf

PO CO
═════
Do 0.15.0 człowiek po `sf-kit init` uruchamiał `claude` i WKLEJAŁ tekst startowy z README.
Nowicjusz na szkoleniu (Windows, pierwszy raz w terminalu) gubi się na tym kroku najczęściej:
nie wie, co skopiować, zapomina wpisać slug Organizacji, a potem Claude Code przy KAŻDYM
poleceniu Kita pyta „Do you want to proceed?”. `start` zapisuje w katalogu pracy trzy pliki,
które Claude Code i Codex czytają same:

- `CLAUDE.md` (Claude Code) i `AGENTS.md` (Codex, Kimi): krótka instrukcja asystenta
  z wpisaną Organizacją i ścieżką do instrukcji dla agenta (AGENT.md; do SF-282 README),
- `.claude/settings.json`: reguła `Bash(sf-kit:*)`, dzięki której polecenia Kita nie wymagają
  potwierdzenia. Reguła obejmuje WYŁĄCZNIE `sf-kit`, a to, co Kit może zrobić, i tak
  rozstrzygają uprawnienia klucza po stronie SalesForge.

CUDZA TREŚĆ ZOSTAJE
═══════════════════
Nasza sekcja siedzi między znacznikami `<!-- sf-kit:start -->` i `<!-- sf-kit:end -->`.
Ponowne `start` podmienia tylko ją; resztę pliku zostawia bajt w bajt. Niespójne znaczniki = plik
bez zmian i komunikat; przed zmianą kopia `CLAUDE.md.sf-kit-bak` (0.25.1, moduł `sekcja`). `settings.json`
czytamy i dopisujemy regułę; zepsutego JSON-a NIE nadpisujemy (człowiek mógł tam mieć
coś ważnego) — mówimy, co dopisać ręcznie.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import sekcja as _sekcja

ZNACZNIK_START = "<!-- sf-kit:start — tę sekcję zapisuje `sf-kit start`; zmiany w niej nadpisze -->"
ZNACZNIK_KONIEC = "<!-- sf-kit:end -->"
#: Claude Code ma DWA narzędzia powłoki i reguły są osobne (dokumentacja „permissions”, sekcja
#: PowerShell): na Windows bez Git for Windows polecenia idą przez PowerShell i `Bash(…)` ich nie
#: obejmuje — kursant ForMarketing dostałby pytanie przy każdym poleceniu Kita (0.15.2).
REGULY = ("Bash(sf-kit:*)", "PowerShell(sf-kit *)")
#: SF-678: GEMINI.md — Gemini CLI czyta go z katalogu pracy tak jak Claude Code CLAUDE.md (Codex i Kimi: AGENTS.md).
PLIKI_INSTRUKCJI = ("CLAUDE.md", "AGENTS.md", "GEMINI.md")


def instrukcja(*, org_slug: str, org_nazwa: str, readme: Path, agent: str | None,
               kim_pisze: str | None = None, podpis: str | None = None,
               profil: str | None = None, przeglad: str = "", tozsamosc: str = "") -> str:
    """Sekcja Kita: nagłówek zależny od profilu + tożsamość (SF-678) + przegląd Kita (poziom 1, z parsera)."""
    if profil in (None, "asystent"):
        tekst = _instrukcja_asystenta(org_slug=org_slug, org_nazwa=org_nazwa, readme=readme, agent=agent,
                                      kim_pisze=kim_pisze, podpis=podpis)
    else:
        tekst = _instrukcja_agenta(org_slug=org_slug, org_nazwa=org_nazwa, agent=agent, profil=profil,
                                   kim_pisze=kim_pisze, podpis=podpis)
    if tozsamosc:
        # SF-678: zaraz pod nagłówkiem „# Praca w SalesForge…” — to pierwsze, co narzędzie przeczyta po /clear.
        naglowek = tekst.index("\n", tekst.index("\n# ") + 1) + 1
        tekst = tekst[:naglowek] + "\n" + tozsamosc.rstrip("\n") + "\n" + tekst[naglowek:]
    if przeglad:
        tekst = tekst.replace(ZNACZNIK_KONIEC, "\n" + przeglad.rstrip("\n") + "\n" + ZNACZNIK_KONIEC)
    return tekst


def _instrukcja_agenta(*, org_slug: str, org_nazwa: str, agent: str | None, profil: str,
                       kim_pisze: str | None, podpis: str | None) -> str:
    """Agent floty (worker / koordynator): bez tabeli „człowiek mówi”, za to z przeglądem całego Kita."""
    k = "sf-kit" + (f" --agent {agent}" if agent else "") + f" --org {org_slug}"
    kto = f"- **Podpis:** {kim_pisze}. {podpis}\n" if kim_pisze and podpis else ""
    return f"""{ZNACZNIK_START}
# Praca w SalesForge (SF Agent Kit, profil: {profil})

W SalesForge działasz WYŁĄCZNIE poleceniem `sf-kit`: nie wołasz API ręcznie i nie wchodzisz na stronę SF.
Kontekst zadania (sprawa, wpisy, załączniki) czytasz Kitem: `{k} sprawa <link|numer> --wszystkie`.

- **Organizacja domyślna:** {org_nazwa} (`--org {org_slug}`). Pracujesz w Organizacji z linku sprawy.
{kto}- **Na starcie:** `{k} whoami` (kim jesteś, uprawnienia), potem `{k} tasks` (Twoje zadania).
{ZNACZNIK_KONIEC}
"""


def _instrukcja_asystenta(*, org_slug: str, org_nazwa: str, readme: Path, agent: str | None,
                          kim_pisze: str | None = None, podpis: str | None = None) -> str:
    """Treść sekcji — dla Claude Code, Codexa i Kimi ta sama.

    `kim_pisze` i `podpis` liczy `tozsamosc` z `GET /me` (0.15.3): na kluczu osobistym SF
    podpisuje wpisy imieniem człowieka, więc asystent ma to wiedzieć i oznaczać swoje teksty."""
    k = "sf-kit" + (f" --agent {agent}" if agent else "") + f" --org {org_slug}"
    kto = f"- **Podpis:** {kim_pisze}. {podpis}\n" if kim_pisze and podpis else ""
    return f"""{ZNACZNIK_START}
# Praca w SalesForge (SF Agent Kit)

Jesteś asystentem człowieka, który z Tobą rozmawia. W SalesForge działasz WYŁĄCZNIE poleceniem
`sf-kit` — nie wchodzisz na stronę SF i nie wołasz API ręcznie.

- **Organizacja:** {org_nazwa} — w każdym poleceniu podawaj `--org {org_slug}` (przed nazwą polecenia).
{kto}- **Pełna instrukcja:** `sf-kit pomoc <polecenie|temat>` (szczegóły), `sf-kit readme --tresc` (całość; plik: `{readme}`).
  Gdy nie wiesz, jak coś zrobić — przeczytaj ją tym poleceniem, nie zgaduj. Czytaj ją poleceniem, nie z pliku:
  plik leży poza tym katalogiem i Claude Code pytałby człowieka o zgodę na odczyt.
- **Na początku rozmowy** uruchom `{k} whoami` i powiedz człowiekowi zwykłym językiem, kim jesteś w SF i co możesz.

## Człowiek mówi → Ty robisz

| człowiek mówi | polecenie |
|---|---|
| „pokaż sprawy” | `{k} sprawy` (ostatnie sprawy całej Organizacji, nie tylko tej osoby — tak to powiedz) |
| „co jest w sprawie <link albo numer>” | `{k} sprawa <link albo numer>` (na końcu „Do Ciebie”: otwarte pytania z konsoli do tego konta — powiedz o nich najpierw; odpowiedź: `{k} odpowiedz <link> --blok '#numer' --opis -`) |
| „zgłoś sprawę: …” | `{k} zglos --tytul "…" --opis -` + treść (niżej); „ważne” → `--priorytet high`, „na jutro” → `--termin jutro` |
| „zgłoś uwagę do Kita: …”, „Kit nie działa”, „czegoś w Kicie brakuje” | `{k} uwaga "…"` (wersja, system i ostatni błąd dołączą się same; zrzut: `--plik`); NIE `zglos` |
| „odpowiedz w tej sprawie: …” | `{k} odpowiedz <link> --opis -` (wiadomość widoczna na zewnątrz) albo z `--wewn` (notatka dla zespołu) |
| „dopisz postęp / notatkę” | `{k} wpis <link> --opis -` |
| „wyślij raport / SITREP” | `{k} raport <link> plik.md` (Markdown z blokami ```energia/kpi/status/tabela; błędy bloków SF zwraca z numerem linii — popraw plik, nie omijaj zwykłym wpisem) |
| „załącz plik” | `{k} zalacz <link> plik [plik…]` |
| „dodaj X jako obserwującego” | `{k} obserwujacy <link> --dodaj adres@… [adres…]` (po ADRESIE e-mail; przy nowej sprawie: `zglos … --obserwujacy adres@…`) |

**Treść podawaj przez standardowe wejście, w tym samym poleceniu** — bez zakładania plików
(każdy nowy plik Claude Code każe człowiekowi osobno zatwierdzić):

```
{k} zglos --tytul "Ankieta po szkoleniu" --opis - <<'EOF'
## Co trzeba zrobić
…
EOF
```

W PowerShellu (Windows bez Git Bash) heredoc nie istnieje — ten sam tekst podaj rurą:

```
@'
## Co trzeba zrobić
…
'@ | {k} zglos --tytul "Ankieta po szkoleniu" --opis -
```

## Zasady

1. Człowiek podał link do sprawy → pracujesz w TEJ sprawie. Nową zakładasz tylko, gdy żadnej nie ma.
2. **Zanim cokolwiek zapiszesz w SF** (sprawa, odpowiedź, wpis, załącznik), pokaż człowiekowi,
   co wyślesz, i zapytaj o zgodę. Przy `odpowiedz` zapytaj też: do klienta czy notatka dla zespołu (`--wewn`)?
3. Po zapisie podaj człowiekowi numer i link, które wypisał Kit.
4. Nie pytaj o klucz i nie proś o wklejenie go w rozmowie — klucz wpisuje człowiek sam w `sf-kit init`.
5. Kit odmówił (brak uprawnienia, brak Organizacji)? Powiedz zwykłym językiem, czego brakuje
   i kogo poprosić. Nie obchodź odmowy innym poleceniem.
{ZNACZNIK_KONIEC}
"""


def wstaw_sekcje(istniejacy: str | None, sekcja: str) -> str:
    """Plik z naszą sekcją: podmiana między znacznikami albo dopisanie na końcu.

    Niespójne znaczniki (osierocony start, zdublowana sekcja) → `sekcja.NiespojneZnaczniki`: do 0.25.0 drugi
    przebieg kasował tu tekst człowieka od starego znacznika do końca nowej sekcji (AU-1 U1, ADVERTPR-1523).
    """
    return _sekcja.wstaw(istniejacy or "", sekcja, ZNACZNIK_START, ZNACZNIK_KONIEC)


class ZepsutyPlik(Exception):
    """`settings.json` istnieje, ale nie jest obiektem JSON — nie nadpisujemy go."""


#: Nasz hook odprawy: polecenie Kita (gołe `sf-kit` albo ścieżka kończąca się na `sf-kit`) + ` whoami` na końcu.
#: Cudzy hook z podobną końcówką (`./narzedzie whoami`) nie pasuje i zostaje nietknięty (bramka 0.25.3, żółte N6).
_NASZA_ODPRAWA = re.compile(r'(?:^|[\s/\\"])sf-kit"?(?:\s+--agent\s+\S+)?\s+whoami$')


def polecenie_kita() -> str:
    """`sf-kit`, gdy jest w PATH; inaczej Python + pełna ścieżka skryptu Kita — hook musi się wykonać bez PATH
    (bramka 0.25.3, żółte 2: `./sf-kit` z `_jak_wolac` nie zadziała z katalogu pracy)."""
    import shutil
    import sys
    if shutil.which("sf-kit"):
        return "sf-kit"
    from . import instalacja
    return f'"{sys.executable}" "{instalacja.katalog_tego_kodu() / "sf-kit"}"'


def odprawa(agent: str | None, kit: str | None = None) -> str:
    """SF-678: polecenie hooka `SessionStart` — wynik `whoami` trafia do kontekstu każdej nowej sesji Claude Code."""
    return (kit or polecenie_kita()) + (f" --agent {agent}" if agent else "") + " whoami"


def dopisz_regule(istniejacy: str | None, *, agent: str | None = None, odprawa_sesji: bool = False) -> tuple[str, bool]:
    """`(nowa treść, czy coś zmieniono)`. Rzuca `ZepsutyPlik`, gdy nie umiemy bezpiecznie dopisać."""
    if istniejacy is None or not istniejacy.strip():
        dane: dict = {}
    else:
        try:
            dane = json.loads(istniejacy)
        except ValueError:
            raise ZepsutyPlik("to nie jest poprawny JSON") from None
        if not isinstance(dane, dict):
            raise ZepsutyPlik("oczekiwałem obiektu JSON")
    uprawnienia = dane.setdefault("permissions", {})
    if not isinstance(uprawnienia, dict):
        raise ZepsutyPlik("pole `permissions` nie jest obiektem")
    dozwolone = uprawnienia.setdefault("allow", [])
    if not isinstance(dozwolone, list):
        raise ZepsutyPlik("pole `permissions.allow` nie jest listą")
    brakujace = [r for r in REGULY if r not in dozwolone]
    dozwolone.extend(brakujace)
    zmiana = bool(brakujace)
    if odprawa_sesji:
        zmiana = _dopisz_odprawe(dane, odprawa(agent)) or zmiana
    if not zmiana:
        return istniejacy or "", False
    return json.dumps(dane, ensure_ascii=False, indent=2) + "\n", True


def _dopisz_odprawe(dane: dict, polecenie: str) -> bool:
    """Hook `SessionStart` z naszym poleceniem — raz. Cudze hooki zostają; nasz poznajemy po `sf-kit … whoami`.
    Zły kształt `hooks` = nie ruszamy (jak przy `permissions`), bo to cudza konfiguracja."""
    hooki = dane.setdefault("hooks", {})
    if not isinstance(hooki, dict):
        raise ZepsutyPlik("pole `hooks` nie jest obiektem")
    start = hooki.setdefault("SessionStart", [])
    if not isinstance(start, list):
        raise ZepsutyPlik("pole `hooks.SessionStart` nie jest listą")
    for wpis in start:
        for h in (wpis.get("hooks") or []) if isinstance(wpis, dict) else []:
            komenda = str(h.get("command") or "") if isinstance(h, dict) else ""
            if _NASZA_ODPRAWA.search(komenda):
                if komenda == polecenie:
                    return False
                h["command"] = polecenie          # inny agent w tym katalogu → nasze polecenie, bez dubla
                return True
    start.append({"hooks": [{"type": "command", "command": polecenie}]})
    return True


PLIK_KATALOGOW = "start-katalogi.json"


def zapamietaj_katalog(katalog_konfiguracji: Path | None, katalog: Path) -> None:
    """Katalog, w którym zrobiono `start` → lista obok konfiguracji agenta; `update` odświeży w nich przegląd."""
    if katalog_konfiguracji is None:
        return
    import tempfile
    # Katalog tymczasowy (testy, próby) znika sam — nie ma czego odświeżać, a lista nie ma rosnąć śmieciami.
    tmp = Path(tempfile.gettempdir()).resolve()
    if katalog.resolve() == tmp or tmp in katalog.resolve().parents:
        return
    plik = katalog_konfiguracji / PLIK_KATALOGOW
    lista = [k for k in zapamietane_katalogi(katalog_konfiguracji) if Path(k).is_dir()]
    if str(katalog) not in lista:
        lista.append(str(katalog))
        try:
            plik.write_text(json.dumps(lista, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass


def zapamietane_katalogi(katalog_konfiguracji: Path | None) -> list[str]:
    if katalog_konfiguracji is None:
        return []
    try:
        dane = json.loads((katalog_konfiguracji / PLIK_KATALOGOW).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [str(x) for x in dane if isinstance(x, str)] if isinstance(dane, list) else []


_EMAIL_W_SEKCJI = re.compile(r"(?:Piszesz jako|Konto w SalesForge:)\s+([\w.+-]+@[\w-]+(?:\.[\w-]+)+)", re.I)


def _sekcja_kita(tekst: str) -> str:
    a = tekst.find(ZNACZNIK_START)
    b = tekst.find(ZNACZNIK_KONIEC, a + 1) if a >= 0 else -1
    return tekst[a:b] if a >= 0 and b > a else ""


def wlasciciel_katalogu(katalog: Path) -> dict:
    """Czyj to katalog: e-maile z NASZEJ sekcji w CLAUDE.md/AGENTS.md/GEMINI.md i `.claude/agent-id` (domy floty).
    Pusty słownik = nikt (nowy katalog) — wtedy zapis jak dotąd."""
    emaile: set[str] = set()
    for nazwa in PLIKI_INSTRUKCJI:
        try:
            sekcja = _sekcja_kita((katalog / nazwa).read_text(encoding="utf-8"))
        except OSError:
            continue
        emaile |= {m.lower() for m in _EMAIL_W_SEKCJI.findall(sekcja)}
    wynik: dict = {}
    if emaile:
        wynik["emaile"] = sorted(emaile)
    try:
        agent_id = (katalog / ".claude" / "agent-id").read_text(encoding="utf-8").strip()
    except OSError:
        agent_id = ""
    if agent_id:
        wynik["agent_id"] = agent_id
    return wynik


def _ten_sam(a: str, b: str) -> bool:
    a, b = a.strip().lower(), b.strip().lower()
    return bool(a and b) and (a == b or a == b + "-localhost" or b == a + "-localhost")


def kolizja_tozsamosci(katalog: Path, *, email: str | None, agent: str | None) -> str | None:
    """Zdanie odmowy, gdy katalog należy do KOGOŚ INNEGO niż konto klucza; None = wolno pisać.

    Konto klucza: `email` (z `GET /me`) i `agent` (`--agent`); lokalna część e-maila też liczy się jako nazwa agenta
    (`arek@dpakula.pl` ↔ `.claude/agent-id` = `arek`). Gdy nie wiemy, kim jest wołający (brak e-maila i agenta),
    a katalog ma właściciela — też odmowa: lepiej zapytać niż nadpisać."""
    wl = wlasciciel_katalogu(katalog)
    if not wl:
        return None
    ja_email = (email or "").strip().lower()
    ja_nazwy = {n for n in (ja_email.split("@")[0] if ja_email else "", (agent or "").strip().lower()) if n}
    obcy = []
    for e in wl.get("emaile", []):
        if e != ja_email:
            obcy.append(e)
    if wl.get("agent_id") and not any(_ten_sam(wl["agent_id"], n) for n in ja_nazwy):
        obcy.append(f"agent-id {wl['agent_id']}")
    if not obcy:
        return None
    kim = ja_email or (agent or "(nieznane konto)")
    return (f"katalog {katalog} ma już tożsamość {', '.join(obcy)}, a Twój klucz to {kim} — nie nadpisuję. "
            f"Popraw `--katalog` (każdy agent robi `sf-kit start` WŁASNYM kluczem we własnym katalogu) albo, jeśli to "
            f"naprawdę zamierzone, dodaj `--wymuszam`.")


def ma_sekcje(katalog: Path) -> bool:
    """Czy w katalogu jest nasza sekcja (odświeżamy tylko tam, gdzie człowiek jej nie usunął)."""
    for nazwa in PLIKI_INSTRUKCJI:
        try:
            if ZNACZNIK_START in (katalog / nazwa).read_text(encoding="utf-8"):
                return True
        except OSError:
            continue
    return False


def przygotuj(katalog: Path, *, org_slug: str, org_nazwa: str, readme: Path,
              agent: str | None, kim_pisze: str | None = None,
              podpis: str | None = None, profil: str | None = None, przeglad: str = "",
              tozsamosc: str = "") -> list[str]:
    """Zapisz pliki w `katalog`. Zwraca linie raportu dla człowieka (co zrobiono)."""
    raport: list[str] = []
    sekcja = instrukcja(org_slug=org_slug, org_nazwa=org_nazwa, readme=readme, agent=agent,
                        kim_pisze=kim_pisze, podpis=podpis, profil=profil, przeglad=przeglad, tozsamosc=tozsamosc)
    for nazwa in PLIKI_INSTRUKCJI:
        plik = katalog / nazwa
        stary = plik.read_text(encoding="utf-8") if plik.exists() else None
        try:
            nowy = wstaw_sekcje(stary, sekcja)
        except _sekcja.NiespojneZnaczniki as blad:
            raport.append(f"  {nazwa:<22} NIE ZMIENIONY ({blad}) — "
                          f"{_sekcja.jak_naprawic(ZNACZNIK_START, ZNACZNIK_KONIEC)}")
            continue
        if nowy != stary:
            _sekcja.zapisz(plik, nowy, stary)
        raport.append(f"  {nazwa:<22} {'zapisany' if stary is None else ('bez zmian' if nowy == stary else 'zaktualizowana sekcja Kita')}")

    ustawienia = katalog / ".claude" / "settings.json"
    stary = ustawienia.read_text(encoding="utf-8") if ustawienia.exists() else None
    try:
        nowy, zmiana = dopisz_regule(stary, agent=agent, odprawa_sesji=bool(tozsamosc))
    except ZepsutyPlik as blad:
        raport.append(f"  .claude/settings.json  NIE ZMIENIONY ({blad}) — dopisz ręcznie "
                      f"do \"permissions\": {{\"allow\": [...]}} reguły {', '.join(chr(34) + r + chr(34) for r in REGULY)}")
        return raport
    if zmiana:
        ustawienia.parent.mkdir(parents=True, exist_ok=True)
        ustawienia.write_text(nowy, encoding="utf-8")
    raport.append(f"  .claude/settings.json  {'zaktualizowane: reguły ' + ', '.join(REGULY) + (' i odprawa przy starcie sesji' if tozsamosc else '') if zmiana else 'reguły już były' + (' (odprawa też)' if tozsamosc else '')}")
    return raport

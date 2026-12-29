# sf_kit/wykrywacz_v14.py — wykrywacz terminów i obietnic henryka, reguły v14 (ADVERTPR-1775, paczka sf7-reguly-v14 / v14.zip,
# wpis cb39e8bf, sha256 paczki cc12a66f…). Kopia BEZ ZMIAN treści (cmp z v14.zip/wykrywacz.py = identyczny), żeby Kit
# działał bez sieci (E1 bramki wyjścia, decyzja Q1 26.12). Nowa wersja reguł = nowa kopia pliku, nie poprawki w miejscu.
# Używa: sf_kit/bramka.py (tryb „reguly”; ModelDA/ONNX nieużywane — import numpy/onnxruntime tylko wewnątrz klasy).
"""SF-7 · wykrywacz terminów i obietnic (PoC) · henryk · 25.12.2026 · ADVERTPR-1775

Wejście: tekst wpisu + data wpisu (ISO, UTC albo ze strefą) [+ czy autor jest spoza floty].
Wyjście (JSON): zdania z etykietą (obietnica / termin / inne), pewnością, terminami znormalizowanymi do daty lokalnej
(Europe/Warsaw) i stroną obietnicy (nasza / ich).

Warstwa 1, terminy: reguły PL + normalizacja względem daty wpisu (dziś, jutro, rano, wieczorem, dni tygodnia, 25.12, do 12:00,
po świętach, następnego dnia, za N dni, do końca tygodnia). Czas przeszły (data albo godzina przed chwilą wpisu) = odniesienie,
nie termin.
Warstwa 2, obietnice: reguły (czasowniki zobowiązania w 1. os. lp./lm., 3. os. z wykonawcą floty i terminem, „dostaniesz”),
opcjonalnie model DistilBERT dialogue-act (klasa commissive, ONNX) jako drugi głos.

Użycie:
  python wykrywacz.py --data 2026-12-24T21:39:00Z < wpis.txt
  python wykrywacz.py --data ... --model model-cache/da-int8.onnx < wpis.txt
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

STREFA = ZoneInfo("Europe/Warsaw")

# ---------------------------------------------------------------- segmentacja
ZNACZNIKI = re.compile(r"\*\*|__|`")


def zdania(tekst: str) -> list[tuple[int, int, str]]:
    """Zdania/człony z pozycjami w tekście: dzielimy na nowych liniach, po [.;!?] + spacja (nie w 25.12) i po „ · ”."""
    wynik = []
    for m in re.finditer(r"[^\n]+", tekst):
        poz = m.start()
        for cz in re.split(r"(?<=[.;!?])\s+(?=\S)|\s+·\s+", m.group(0)):
            if not cz:
                continue
            p = tekst.find(cz, poz)
            poz = p + len(cz)
            if cz.strip(" -*#|>"):
                wynik.append((p, p + len(cz), cz))
    return wynik


# ---------------------------------------------------------------- terminy
DNI = {"pn": 0, "pon": 0, "poniedziałek": 0, "poniedziałku": 0, "wt": 1, "wtorek": 1, "wtorku": 1, "śr": 2, "środa": 2, "środę": 2,
       "środy": 2, "czw": 3, "czwartek": 3, "czwartku": 3, "pt": 4, "piątek": 4, "piątku": 4, "sob": 5, "sobota": 5,
       "sobotę": 5, "soboty": 5, "nd": 6, "niedziela": 6, "niedzielę": 6, "niedzieli": 6}
PORA = {"rano": time(9), "rana": time(9), "przed południem": time(11), "w południe": time(12), "po południu": time(15),
        "wieczorem": time(20), "wieczór": time(20), "w nocy": time(23), "nocą": time(23)}

_dzien = r"(?:" + "|".join(sorted(map(re.escape, DNI), key=len, reverse=True)) + r")"
_pora = r"(?:" + "|".join(sorted(map(re.escape, PORA), key=len, reverse=True)) + r")"
ATOMY = [
    ("data", re.compile(r"(?<![\w.:/-])(\d{1,2})\.(0[1-9]|1[0-2])(?:\.(\d{4}))?(?![\d%]|\.\d|\s?%)")),   # miesiąc 2 cyfry: nie 2.2 (wersja), nie 17.3 %
    ("godz", re.compile(r"(?<![\d.:])([01]?\d|2[0-3]):([0-5]\d)(?![\dx]|:\d)")),   # bez 18:4x i bez sekund (znaczniki zdarzeń)
    ("wzgl", re.compile(r"\b(dziś|dzisiaj|dzisiejsz\w*|jutro|jutrzejsz\w*|pojutrze|następnego dnia|nazajutrz|wczoraj)\b", re.I)),
    ("pora", re.compile(r"(?<!\w)" + _pora + r"(?!\w)", re.I)),
    ("dzien", re.compile(r"(?<!\w)(?:w |we |do |od |na |przed |po )?(?:(?:pon|wt|śr|czw|pt|sob|nd)\.(?!\d)|" + _dzien + r"(?!\w))", re.I)),   # kropka tylko po skrócie
    ("swieta", re.compile(r"\bpo świętach\b|\bprzed świętami\b|\bpo Nowym Roku\b", re.I)),
    ("tydz", re.compile(r"\bdo końca (tygodnia|dnia|miesiąca)\b|\bw przyszłym tygodniu\b|\bw tym tygodniu\b", re.I)),
    ("za", re.compile(r"(?<!przepraszam )\b(?:za|w ciągu|do) (\d+|dwa|trzy|dwie) (dni|dzień|godzin\w*|tygodni\w*|min\b|minut\w*)\b", re.I)),
    # v14 (25.12): miesiące słownie — „7 stycznia 2027”, „do 5 stycznia”
    ("mies", re.compile(r"\b(\d{1,2})\s+(stycznia|lutego|marca|kwietnia|maja|czerwca|lipca|sierpnia|września|października|listopada|grudnia)(?:\s+(\d{4}))?\b", re.I)),
]
MIESIACE = {m: i + 1 for i, m in enumerate("stycznia lutego marca kwietnia maja czerwca lipca sierpnia września października listopada grudnia".split())}
LACZNIK = re.compile(r"^[\s,]*(?:do|o|od|na|przed|ok\.|około|godz\.|r\.)?[\s,]*$", re.I)
SLOWNE = {"dwa": 2, "dwie": 2, "trzy": 3}


@dataclass
class Termin:
    start: int
    end: int
    tekst: str
    data: str | None              # YYYY-MM-DD albo YYYY-MM-DDTHH:MM (czas lokalny)
    przeszly: bool = False
    pewnosc: float = 0.8
    atomy: list = field(default_factory=list)


def _rok(d: int, m: int, wpis: date) -> int:
    """Rok dla daty bez roku: ten, przy którym data jest najbliżej wpisu (5.01 we wpisie z grudnia = styczeń następnego roku)."""
    kand = []
    for r in (wpis.year - 1, wpis.year, wpis.year + 1):
        try:
            kand.append((abs((date(r, m, d) - wpis).days), r))
        except ValueError:
            pass
    return min(kand)[1] if kand else wpis.year


def _po_swietach(wpis: date) -> date:
    d = date(wpis.year if wpis.month == 12 else wpis.year - 1, 12, 27)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def _normalizuj(grupa: list, wpis_lok: datetime) -> tuple[date | None, time | None, bool]:
    """Grupa sąsiadujących atomów → (data, godzina, czy_godzina_jawna)."""
    d0, dzien, godz, jawna, pora = wpis_lok.date(), None, None, False, None
    for rodzaj, m in grupa:
        s = m.group(0).lower()
        if rodzaj == "mies":
            dd, mm = int(m.group(1)), MIESIACE[m.group(2).lower()]
            rok = int(m.group(3)) if m.group(3) else _rok(dd, mm, d0)
            try:
                dzien = date(rok, mm, dd)
            except ValueError:
                pass
            continue
        if rodzaj == "data":
            dd, mm = int(m.group(1)), int(m.group(2))
            if not (1 <= dd <= 31 and 1 <= mm <= 12):
                continue
            rr = m.group(3)
            rok = (int(rr) + 2000 if rr and len(rr) == 2 else int(rr)) if rr else _rok(dd, mm, d0)
            try:
                dzien = date(rok, mm, dd)
            except ValueError:
                continue
        elif rodzaj == "godz":
            godz, jawna = time(int(m.group(1)), int(m.group(2))), True
        elif rodzaj == "wzgl":
            if s.startswith(("dziś", "dzisiaj", "dzisiejsz")):
                dzien = dzien or d0
            elif s.startswith(("jutro", "jutrzejsz", "następnego", "nazajutrz")):
                dzien = dzien or d0 + timedelta(days=1)
            elif s == "pojutrze":
                dzien = dzien or d0 + timedelta(days=2)
            elif s == "wczoraj":
                dzien = dzien or d0 - timedelta(days=1)
        elif rodzaj == "pora":
            pora = PORA.get(s, time(12))
        elif rodzaj == "dzien":
            nazwa = re.sub(r"^(w|we|do|od|na|przed|po)\s+", "", s).rstrip(".")   # „czw.” → „czw”
            if dzien is None and nazwa in DNI:
                dzien = d0 + timedelta(days=(DNI[nazwa] - d0.weekday()) % 7)
        elif rodzaj == "swieta":
            dzien = _po_swietach(d0) if "po świętach" in s else (date(d0.year, 12, 23) if "przed" in s else date(d0.year + (d0.month == 12), 1, 2))
        elif rodzaj == "tydz":
            if "dnia" in s:
                dzien = d0
            elif "miesiąca" in s:
                dzien = (date(d0.year + (d0.month == 12), d0.month % 12 + 1, 1) - timedelta(days=1))
            elif "przyszłym" in s:
                dzien = d0 + timedelta(days=7 - d0.weekday())
            else:
                dzien = d0 + timedelta(days=max(0, 4 - d0.weekday()))
        elif rodzaj == "za":
            n = m.group(1)
            n = int(n) if n.isdigit() else SLOWNE.get(n, 1)
            jedn = m.group(2)
            if jedn.startswith("min"):
                t = wpis_lok + timedelta(minutes=n)
                dzien, godz, jawna = t.date(), t.time().replace(second=0, microsecond=0), True
            elif jedn.startswith("godzin"):
                t = wpis_lok + timedelta(hours=n)
                dzien, godz, jawna = t.date(), t.time().replace(second=0, microsecond=0), True
            elif jedn.startswith("tygodni"):
                dzien = d0 + timedelta(weeks=n)
            else:
                dzien = d0 + timedelta(days=n)
    if pora is not None and godz is None:
        godz = pora
        if dzien is None:
            # samo „rano” po południu = jutro rano; „wieczorem”, „w nocy” = dziś
            dzien = d0 + timedelta(days=1) if (pora < time(12) and wpis_lok.time() >= time(12)) else d0
    if dzien is None and godz is not None:
        dzien = d0
    return dzien, godz, jawna


def terminy(tekst: str, wpis_utc: datetime) -> list[Termin]:
    wpis_lok = wpis_utc.astimezone(STREFA)
    atomy = []
    for rodzaj, wz in ATOMY:
        for m in wz.finditer(tekst):
            atomy.append((m.start(), m.end(), rodzaj, m))
    atomy.sort(key=lambda a: (a[0], -a[1]))
    # usuń atomy zawarte w innych (np. „pt” w „pt 18.12” zostaje osobno, ale „rano” w „jutro rano” łączymy niżej)
    czyste = []
    for a in atomy:
        if czyste and a[0] < czyste[-1][1]:
            continue
        czyste.append(a)
    grupy, akt = [], []
    for a in czyste:
        # łączymy sąsiadów („czw 25.12 do 12:00”, „jutro rano”), ale nie dwa atomy tego samego rodzaju („18.12 i 19.12” to dwa terminy)
        if akt and LACZNIK.match(tekst[akt[-1][1]:a[0]]) and a[2] not in {r for _, _, r, _ in akt}:
            akt.append(a)
        else:
            if akt:
                grupy.append(akt)
            akt = [a]
    if akt:
        grupy.append(akt)
    wynik = []
    for g in grupy:
        s, e = g[0][0], g[-1][1]
        dzien, godz, jawna = _normalizuj([(r, m) for _, _, r, m in g], wpis_lok)
        if dzien is None:
            continue
        rodzaje = {r for _, _, r, _ in g}
        # sama godzina z „x” (18:4x) nie łapie się wcale; sama godzina bez kontekstu przed chwilą wpisu = znacznik przeszły
        przed = tekst[max(0, s - 16):s].lower()
        po = tekst[e:e + 8]
        przysz = bool(re.search(r"\b(do|przed|na|najpóźniej|termin\w*|w|we|godz\.)\s*$", przed))
        if jawna:
            chwila = datetime.combine(dzien, godz, STREFA)
            # v14: „(ignacy, do 02:00)” we wpisie z 23:25 = 02:00 jutro, nie przeszłość
            if rodzaje == {"godz"} and przysz and chwila < wpis_lok and wpis_lok.hour >= 18 and godz.hour <= 6:
                chwila += timedelta(days=1)
            przeszly = chwila <= wpis_lok + timedelta(minutes=5) and not ("wzgl" in rodzaje and dzien > wpis_lok.date())
            iso = chwila.strftime("%Y-%m-%dT%H:%M")
        else:
            przeszly = dzien < wpis_lok.date()
            iso = dzien.isoformat()
        # Odniesienia, nie terminy: „mail z 23:51”, „wysłane o 00:13”, „(02:47: …”, „~01:00”, zakresy 18–22.12 i 23:53–00:49,
        # „23.12 01:0x” (zdarzenie z przybliżoną godziną), „z dziś”, „Nie dziś”, data dnia wpisu bez „do/przed/na” (podpis, decyzja).
        if not przysz and not (rodzaje & {"wzgl"} and re.match(r"(jutr|pojutrze|następn)", tekst[s:e].lower())):
            przym = re.match(r"(dzisiejsz|jutrzejsz)", tekst[s:e].lower())       # „z dzisiejszym wgraniem” = przyszłość
            # v14: „o 16:00 sprawdzę” — przyimek „o” rozstrzyga porównanie z chwilą wpisu, nie sam przyimek;
            # zakres „czw 25.12 20:00–22:00” przy dacie albo dniu to termin, nie znacznik
            zakres_ok = bool(rodzaje & {"data", "dzien", "wzgl", "mies"})
            if (re.search(r"(\bz|\bod|~|\(|trwał\w*|wysłan\w*|zlecenie|ustało|alert od|\d{4}-\d\d-\d\d)\s*$", przed) and not przym) \
                    or (re.match(r"\s?[–-]\s?\d", po) and not zakres_ok) or re.match(r"\s\d{1,2}:\dx", po) \
                    or ("godz" in rodzaje and re.match(r":\s", po)) \
                    or re.search(r"[–-]\s?$", przed) \
                    or re.search(r"\bnie\s*$", przed):
                przeszly = True
            elif rodzaje == {"data"} and dzien == wpis_lok.date():
                przeszly = True
        pewn = 0.9 if rodzaje & {"data", "godz"} else 0.75
        wynik.append(Termin(s, e, tekst[s:e], iso, przeszly, pewn, sorted(rodzaje)))
    return wynik


# ---------------------------------------------------------------- obietnice (reguły)
AGENCI = r"(?:agata|seweryn\w*|dariusz\w*|grzegorz\w*|henryk\w*|eryk\w*|ignac\w*|arek(?:-sf)?|ark\w*-sf|franek|frank\w*|radosław\w*|klaudiusz[\w-]*|borys[\w-]*|kamil\w*|karin\w*)"
OBIETNICA_1OS = re.compile(
    r"\b(\w+(?:ę|emy|imy|amy|ymy)|"                         # wyślę, zrobimy, poprawiamy, zakładamy
    r"(?:zakładam|przenoszę|kieruję|wydaję|sprawdzam|dopisuję|poprawiam|wgrywam|dam znać|damy znać|odezwę się|odezwiemy się))\b", re.I)
CZASOWNIKI_ZOB = re.compile(
    r"\b(wyśl|wysył|napisz|dopisz|dopisuj|sprawdz|popraw|zrob|zał[oó]ż|zakład|przekaż|poda|podam|wgra|uruchom|nada|zapras|włącz|"
    r"wyda|prześl|dostarcz|przygotuj|odpisz|odpowi|potwierdz|bierz|przenos|kieruj|spisz|spisuj|dam|damy|zajm|dokończ|domkn|ustaw|"
    r"wpisz|dodam|dodamy|zgłosz|wróc|odezw|podeślę|dośl|urucham|pisze|piszę|wydaj|nadaj|weryfik|wysyła)\w*", re.I)
DOSTANIESZ = re.compile(r"\b(dostaniesz|dostajesz|otrzymasz|dostaniecie|otrzymacie|będzie gotow\w*|wyślemy|dam(y)? znać)\b", re.I)
ROZKAZ = re.compile(r"^\W*(sprawdź|napraw|dopisz|wyślij|potwierdź|zdecyduj|pisz|zrób|daj|ustaw|przygotuj|uruchom|odpisz|wróć|podaj|zgłoś|załóż|dodaj|usuń|przekaż)\b", re.I)
PRZESZLY = re.compile(r"\b\w*[aeiyouąę](?:łem|łam|łeś|łaś|liśmy|łyśmy|ło|ła|li|ły|ł)\b", re.I)   # „zrobił”, nie „hasła”, „szczegóły”
NIE_CZASOWNIKI = {"się", "mnie", "sobie", "tę", "naszę", "chwilę", "kolejną", "każdę", "dlatego", "pierwszę", "proszę", "przepraszam",
                  "dziękuję", "potrzebuję", "uwagę", "rolę", "stronę", "wersję", "sprawę", "listę", "zmianę", "pracę", "próbę",
                  "decyzję", "godzinę", "odpowiedź", "treść", "kopię", "domenę", "środę", "sobotę", "niedzielę", "łódź", "my",
                  "przyjmujemy", "mamy", "jesteśmy", "możemy", "musimy", "wiemy", "widzimy", "chcemy", "rozumiemy", "dziękujemy",
                  "przypominamy", "nie", "zgodnie", "samy", "tymy", "dalej", "aby", "wszystkimi", "innymi", "takimi", "nimi",
                  "dobrymi", "twoimi", "naszymi", "nowymi", "starymi", "wspólnymi", "osobnymi", "imy", "emy", "amy", "ymy",
                  "akceptuję", "rozumiem", "przyjmuję", "zostaje", "zostają", "uwaga", "nazwę", "całę", "inną", "drugą"}
STRONA_ICH = re.compile(r"\[osoba\]|\bklient\w*|\bwłaściciel\w*|\bpan(?:i)?\b|\bMG\b|\bdealer\w*|\bsalon\w*|\bSztorm\b|\bMedia Cyfrowe\b", re.I)
CZAS_3OS = re.compile(r"\b\w+(?:uje|a|i|y|e)\b")


@dataclass
class Zdanie:
    start: int
    end: int
    tekst: str
    etykieta: str = "inne"
    pewnosc: float = 0.0
    strona: str | None = None
    terminy: list = field(default_factory=list)
    sygnaly: list = field(default_factory=list)
    model: float | None = None


RZECZOWNIK = re.compile(r"(enie|enia|eniu|eniem|edź|edzi|ania|anie|aniu|aniem|ność|cja|cji|cję|sję|zję|ka|ki|kę|ków|ek|ów|owi|ie|tę|wę|bę|gę)$", re.I)

# v14 (25.12): 1. osoba poza słownikiem, po końcówce. -ę tylko w odmianach typowych dla czasowników (powtórzę, dołożę, wezmę,
# biorę, zacznę, dorobię, koduję, wkleję, wyślę); rzeczowniki biernika (stronę, wersję, bazę, kopię, wysyłkę) odpadają.
KONC_1OS_LP = re.compile(r"\w+(?:rzę|żę|szę|czę|dzę|ślę|alę|ielę|rócę|iorę|[^aeiouyąęó]nę|zmę|jmę|bię|wię|pię|nię|mię|[aeiouy]ję|uję)$", re.I)
KONC_1OS_LP_AM = re.compile(r"(?:wgr|wykon|dod|pod|d|zbier|podsył|scal|włącz|sprawdz|zaczyn|odpal|puszcz|wrzuc|zamyk|otwier|zgłasz|urucham|"
                            r"przejm|zmieni|wypełni|dokład|przygotow|wstawi|zostawi|dosył|dopisuj|zajm|biorę|wysył|wpis|przekaz|przesył|"
                            r"podmieni|poprawi|wydaj|nada|zapisz|zapis|ustawi|przejd)\w*am$", re.I)
NIE_1OS = {"widzę", "sądzę", "myślę", "proponuję", "polecam", "rekomenduję", "potrzebuję", "dziękuję", "przepraszam", "proszę",
           "akceptuję", "przyjmuję", "zgadzam", "pamiętam", "obawiam", "czekam", "uważam", "rozumiem", "jestem", "mam", "wiem",
           "liczę", "zakładam", "dziwię", "cieszę", "boję", "chcę", "mogę", "muszę", "lubię", "zgłaszam", "nazwę", "linię", "kopię",
           "historię", "kategorię", "regułę", "ścieżkę", "uwagę", "maszynę", "godzinę", "zmianę", "stronę", "cenę", "scenę",
           "domenę", "sesję", "wersję", "decyzję", "koleję", "kolejkę", "nadzieję", "szyję", "linijkę", "wiedzę", "władzę",
           "granicę", "tablicę", "różnicę", "pracę", "kasę", "bazę", "fazę", "frazę", "drogę", "stopę", "grupę", "mapę", "pozycję",
           "funkcję", "akcję", "opcję", "sekcję", "instrukcję", "konfigurację", "integrację", "migrację", "rotację", "aplikację",
           "edycję", "publikację", "kopie", "platformę", "formę", "normę", "firmę", "strukturę", "procedurę", "rodzinę", "cukiernię",
           "kawiarnię", "pralnię", "firmę", "skrzynię", "ziemię", "pamięć", "chwilę", "rolę", "kontrolę", "tabelę", "szkołę", "niedzielę",
           "kolej", "pomoc", "panią", "nią", "tę", "się", "mię", "cię", "kolumnę", "jesień", "pieśń"}
NIE_1OS_LM = {"mamy", "jesteśmy", "możemy", "musimy", "wiemy", "widzimy", "chcemy", "rozumiemy", "dziękujemy", "czekamy", "potrzebujemy",
              "prosimy", "przepraszamy", "proponujemy", "polecamy", "przyjmujemy", "uważamy", "sądzimy", "myślimy", "pamiętamy",
              "zgadzamy", "liczymy", "obawiamy", "nimi", "takimi", "innymi", "wszystkimi", "naszymi", "twoimi", "waszymi", "nowymi",
              "starymi", "dobrymi", "osobnymi", "wspólnymi", "samymi", "tymi", "którymi", "jakimi", "swoimi", "moimi", "dalszymi",
              "kolejnymi", "pierwszymi", "ostatnimi", "pozostałymi", "zwykłymi", "polskimi", "testowymi", "prawdziwymi", "ludźmi",
              "dziećmi", "pieniędzmi", "przypominamy", "traktujemy", "nazywamy", "zakładamy", "ymy", "imy", "emy", "amy", "bramy", "ramy",
              "tamy", "reklamy", "dramy", "gamy", "plamy", "znamy", "słyszymy", "mówimy", "uczymy", "dziekujemy", "zostajemy"}
NASZE_ROLE = r"(?:\[agent\][\w-]*|\[szef\]|\[koordynator\]|" + AGENCI + r")"
ICH_ROLE = r"(?:\[kontrahent\]|\[wspólnik\]|kontrahent\w*|wspólnik\w*)"
CZ_3OS = (r"(?:przekaże|potwierdzi|wyśle|wysyła|dośle|zrobi|robi|poda|ustawi|zostawi|zostawia|zadzwoni|odpisze|sprawdzi|sprawdza|"
          r"przygotuje|przygotowuje|wykona|wykonuje|wgra|wgrywa|uruchomi|uruchamia|spisuje|spisze|dopisze|dopiszą|dołoży|złoży|"
          r"poprawi|poprawia|podmieni|nada|nadaje|zapowiedział\w*|obiecał\w*|zajmie|weźmie|bierze|przejmie|przejmuje|dostarczy|"
          r"opublikuje|publikuje|zamknie|naprawi|naprawia|odpowie|zadecyduje|decyduje|wyda|wydaje|składa|złoży|pokaże|ustali|przyśle)")


def _czasowniki_1os(z: str) -> list[str]:
    """1. osoba lp./lm. po końcówce (v14): słowa, które wyglądają na czasownik w 1. osobie."""
    out = []
    for w in re.findall(r"[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż]+", z):
        lw = w.lower()
        if len(lw) < 4 or lw in NIE_1OS or lw in NIE_1OS_LM:
            continue
        # k1 (Kit 0.25.64, ADVERTPR-1775): czas przeszły („dopisałam”, „podałam”) to relacja, nie zapowiedź — kara
        # `PRZESZLY` w `_ocena_regul` nie działa przy pojedynczym sygnale 0,6, więc wykluczamy go już tutaj
        if PRZESZLY.fullmatch(lw):
            continue
        if lw.endswith("ę") and KONC_1OS_LP.match(lw):
            out.append(w)
        elif len(lw) >= 6 and re.search(r"(amy|emy|imy|ymy)$", lw) and not re.search(r"(ami|kimi|nymi|ymi)$", lw):
            out.append(w)
        elif KONC_1OS_LP_AM.match(lw):
            out.append(w)
    return out


def _czasowniki_zob(z: str) -> list[str]:
    """Słowa z rdzeniem zobowiązania, które nie wyglądają na rzeczownik („odpowiedź”, „potwierdzenie”, „wysyłka” odpadają)."""
    return [m.group(0) for m in CZASOWNIKI_ZOB.finditer(z) if not RZECZOWNIK.search(m.group(0)) and not PRZESZLY.fullmatch(m.group(0))]


def _ocena_regul(z: str, terminy_zd: list[Termin]) -> tuple[float, list[str]]:
    sygn, wynik = [], 0.0
    jest_termin = any(not t.przeszly for t in terminy_zd)
    if z.rstrip().endswith("?"):
        return 0.0, ["pytanie"]
    if ROZKAZ.search(z):
        return 0.05, ["tryb rozkazujący"]
    # zaprzeczenie przy czasowniku („nie dopisujemy”, „nie wydajemy”) — zasada, nie obietnica
    bez_neg = re.sub(r"\bnie\s+\w+", " ", z, flags=re.I)
    # v14: zdanie podrzędne warunku/czasu („Jeśli sprawdzę X, …”, „gdy [agent] potwierdzi …”) to nie zobowiązanie
    bez_neg = re.sub(r"\b(jeśli|jeżeli|gdyby|gdy|kiedy|dopóki|zanim|aż|o ile|chyba że)\b[^,;:.]*", " ", bez_neg, flags=re.I)
    pierwsza = [w for w in OBIETNICA_1OS.findall(bez_neg) if w.lower() not in NIE_CZASOWNIKI]
    zob_1os = [w for w in pierwsza if _czasowniki_zob(w) or w.lower() in ("dam znać", "damy znać")]
    zob_1os += [w for w in _czasowniki_1os(bez_neg) if w not in zob_1os]
    mnoga = [w for w in pierwsza if re.search(r"(emy|imy|amy|ymy)$", w, re.I)]     # „-ę” bez słownika to zwykle rzeczownik
    # relacja z przeszłości („napisałaś, że … dostanę”) — cudza zapowiedź sprzed chwili
    relacja = bool(re.search(r"\b\w+(łaś|łeś|ła|ł|li)\b,? że\b", z, re.I))
    if relacja:
        sygn.append("relacja z przeszłości")
    if zob_1os and not relacja:
        wynik += 0.6
        sygn.append("1. os.: " + ", ".join(zob_1os[:3]))
    elif mnoga and jest_termin and not relacja:
        wynik += 0.4
        sygn.append("1. os. + termin: " + ", ".join(mnoga[:2]))
    if DOSTANIESZ.search(bez_neg):
        wynik += 0.5
        sygn.append("dostaniesz/damy znać")
    agent = re.search(r"\(" + AGENCI + r"(?:[^()]*)\)|\b" + AGENCI + r"\b", z, re.I)
    czas_zob = _czasowniki_zob(bez_neg)
    if agent and (jest_termin or czas_zob):
        wynik += 0.5 if (jest_termin or czas_zob) else 0.3
        sygn.append("wykonawca floty" + (" + termin" if jest_termin else " + czasownik"))
    elif re.search(r"\[osoba\]", z) and czas_zob and not PRZESZLY.search(z) and not re.search(r"\b(prośba|proszę)\b", z, re.I):
        wynik += 0.5
        sygn.append("[osoba] + czasownik zobowiązania")
    # v14: 3. osoba tylko z podmiotem-rolą (nasz wykonawca albo kontrahent), także po czasowniku („wykonuje [agent]”);
    # ogólne „cukiernia zadzwoni”, „klient potwierdzi” to opis, nie zobowiązanie
    if re.search(NASZE_ROLE + r"[^.;:]{0,40}?\b" + CZ_3OS + r"\b|\b" + CZ_3OS + r"\b[^.;:]{0,30}?" + NASZE_ROLE, bez_neg, re.I) \
            or re.search(ICH_ROLE + r"[^.;:]{0,40}?\b" + CZ_3OS + r"\b|\b" + CZ_3OS + r"\b[^.;:]{0,30}?" + ICH_ROLE, bez_neg, re.I):
        wynik += 0.5
        sygn.append("3. os. z rolą")
    elif re.search(r"\b(dopiszą|wychodzą|zostają nietknięte)\b", z, re.I):
        wynik += 0.5
        sygn.append("3. os. przyszła")
    if re.search(r"\bdo (domknięcia|zrobienia|poprawy)\b", z, re.I):
        wynik += 0.5
        sygn.append("do domknięcia")
    # zapowiedź bez czasownika z terminem: „Naprawa przebudowy rano”, „Wynik dziś wieczorem tutaj”
    if not wynik and jest_termin and not PRZESZLY.search(z) and len(z) < 160 \
            and re.match(r"\W*(wynik|naprawa|poprawka|odpowiedź|wpis|lista|wgranie|kontrola|test|odczyt|raport|dziś:|rano)\b", z, re.I) \
            and not re.search(r"\b(proszę|prośba|potrzebuję|mają być|musi)\b", z, re.I):
        wynik += 0.5
        sygn.append("zapowiedź z terminem")
    # v14: zapowiedź bez czasownika bez terminu: „Wpis po publikacji.”, „Wynik tutaj.”, „Raport po bramce.”
    if not wynik and len(z) < 90 and not PRZESZLY.search(z) \
            and re.match(r"\W*(wynik|wpis|raport|odpowiedź|lista|poprawka|zrzuty|szczegóły|link|potwierdzenie)\b[^.]{0,40}\b(po\s+\w+|tutaj|tu|wkrótce|osobno|niżej)\b", z, re.I):
        wynik += 0.5
        sygn.append("zapowiedź bez czasownika")
    if jest_termin and wynik:
        wynik += 0.15
    if PRZESZLY.search(z) and not jest_termin and wynik < 0.6:
        wynik -= 0.2
        sygn.append("czas przeszły")
    return max(0.0, min(1.0, wynik)), sygn


def _strona(z: str, autor_zewnetrzny: bool) -> str:
    """Nasza, gdy mówi flota (1. os., wykonawca floty); ich, gdy podmiotem jest kontrahent albo autor jest spoza floty."""
    trzecia_ich = re.search(r"(\[osoba\]|klient\w*|właściciel\w*|Sztorm IT|Media Cyfrowe|dealer\w*)[^.;]{0,40}?\b(przekaże|potwierdzi|wyśle|dośle|zrobi|poda|ustawi|zostawia|zadzwoni|odpisze|sprawdzi|potwierdz\w*)\b"
                            r"|\b(przekaże|potwierdzi|wyśle|dośle|zrobi|poda|ustawi|zostawia|odpisze|sprawdzi)\b[^.;]{0,30}?(\[osoba\]|klient\w*|właściciel\w*)"
                            r"|\((właściciel|klient)\w* potwierdzi\)|^\W*Zostawia\b", z, re.I)
    # v14: podmiot-rola kontrahenta przy czasowniku 3. os. („[kontrahent] przygotuje”, „składa [kontrahent]”)
    if re.search(ICH_ROLE + r"[^.;:]{0,40}?\b" + CZ_3OS + r"\b|\b" + CZ_3OS + r"\b[^.;:]{0,30}?" + ICH_ROLE, z, re.I) \
            and not re.search(NASZE_ROLE + r"[^.;:]{0,20}?\b" + CZ_3OS + r"\b", z, re.I):
        return "ich"
    if autor_zewnetrzny:
        return "ich" if not re.search(r"\b(dostaniesz|zrobimy po naszej)\b", z, re.I) else "nasza"
    return "ich" if trzecia_ich else "nasza"


# ---------------------------------------------------------------- model (opcjonalny)
class ModelDA:
    """DistilBERT multilingual dialogue-act (WSHAPER), ONNX: p(commissive) na zdanie."""

    def __init__(self, sciezka_onnx: str, sciezka_tok: str):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self.np = np
        o = ort.SessionOptions()
        o.intra_op_num_threads = 4
        self.sesja = ort.InferenceSession(sciezka_onnx, o, providers=["CPUExecutionProvider"])
        self.tok = Tokenizer.from_file(sciezka_tok + "/tokenizer.json")
        self.tok.enable_truncation(128)
        self.tok.enable_padding()

    def commissive(self, teksty: list[str]) -> list[float]:
        if not teksty:
            return []
        np = self.np
        enc = self.tok.encode_batch(teksty)
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        maska = np.array([e.attention_mask for e in enc], dtype=np.int64)
        logity = self.sesja.run(["logits"], {"input_ids": ids, "attention_mask": maska})[0]
        p = np.exp(logity - logity.max(axis=1, keepdims=True))
        p /= p.sum(axis=1, keepdims=True)
        return [float(x) for x in p[:, 0]]       # 0 = commissive (label_map.json)


# ---------------------------------------------------------------- całość
def wykryj(tekst: str, data_wpisu: str, autor_zewnetrzny: bool = False, model: ModelDA | None = None,
           tryb: str = "reguly", prog: float = 0.5) -> dict:
    """tryb: reguly | model | oba (średnia reguł i modelu) | lub (reguły albo model ≥ 0.8)."""
    wpis = datetime.fromisoformat(data_wpisu.replace("Z", "+00:00"))
    if wpis.tzinfo is None:
        wpis = wpis.replace(tzinfo=ZoneInfo("UTC"))
    czysty = ZNACZNIKI.sub(lambda m: " " * len(m.group(0)), tekst)        # te same pozycje, bez ** i `
    wszystkie_t = terminy(czysty, wpis)
    wynik = []
    segm = zdania(czysty)
    p_model = model.commissive([s for _, _, s in segm]) if (model and tryb != "reguly") else [None] * len(segm)
    for (s, e, z), pm in zip(segm, p_model):
        tz = [t for t in wszystkie_t if s <= t.start < e]
        pr, sygn = _ocena_regul(z, tz)
        if tryb == "reguly":
            p = pr
        elif tryb == "model":
            p = pm
        elif tryb == "oba":
            p = (pr + pm) / 2
        else:
            p = max(pr, pm if pm >= 0.8 else 0.0)
        zd = Zdanie(s, e, tekst[s:e].strip(), pewnosc=round(p, 3), sygnaly=sygn, model=None if pm is None else round(pm, 3))
        zd.terminy = [{"tekst": t.tekst.strip(), "data": t.data, "przeszly": t.przeszly, "pewnosc": t.pewnosc} for t in tz]
        if p >= prog:
            zd.etykieta = "obietnica"
            zd.strona = _strona(z, autor_zewnetrzny)
        elif any(not t.przeszly for t in tz):
            zd.etykieta = "termin"
            zd.pewnosc = max(t.pewnosc for t in tz if not t.przeszly)
        wynik.append(zd)
    # termin obietnicy: własny (pierwszy przyszły), a gdy brak — pierwszy przyszły z tej samej linii tekstu
    # („seweryn uruchamia … Termin: czw 25.12 do 12:00” to dwa człony jednej linii); bramka dostaje jedną datę albo null
    for i, z in enumerate(wynik):
        if z.etykieta != "obietnica":
            continue
        wlasne = [t["data"] for t in z.terminy if not t["przeszly"]]
        if wlasne:
            z.termin_obietnicy = wlasne[0]
            continue
        koniec_linii = tekst.find("\n", z.end)
        koniec_linii = len(tekst) if koniec_linii < 0 else koniec_linii
        dalej = [t["data"] for nz in wynik[i + 1:] if nz.start < koniec_linii for t in nz.terminy if not t["przeszly"]]
        z.termin_obietnicy = dalej[0] if dalej else None
    return {"data_wpisu": wpis.astimezone(STREFA).isoformat(timespec="minutes"),
            "zdania": [{"start": z.start, "end": z.end, "tekst": z.tekst, "etykieta": z.etykieta, "pewnosc": z.pewnosc,
                        "strona": z.strona, "termin_obietnicy": getattr(z, "termin_obietnicy", None), "terminy": z.terminy,
                        "sygnaly": z.sygnaly, "p_model": z.model}
                       for z in wynik if z.etykieta != "inne"]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="data wpisu ISO, np. 2026-12-24T21:39:00Z")
    ap.add_argument("--zewnetrzny", action="store_true", help="autor spoza floty (poczta przychodząca)")
    ap.add_argument("--model", help="ścieżka do da-int8.onnx (opcjonalnie)")
    ap.add_argument("--tryb", default="reguly", choices=["reguly", "model", "oba", "lub"])
    a = ap.parse_args()
    m = ModelDA(a.model, a.model.rsplit("/", 1)[0] + "/tok") if a.model else None
    print(json.dumps(wykryj(sys.stdin.read(), a.data, a.zewnetrzny, m, a.tryb), ensure_ascii=False, indent=2))

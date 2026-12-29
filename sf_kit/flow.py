"""Flow odpowiedzi i treści w wersjach (SF-51, ADVERTPR-948).

v0.1 (25.09.2026) - APro Agents / kimi-autor-dpakula

PO CO TEN MODUŁ
Kontrakt: wpis borysa 7d7767ce na SF-51 (gałąź backendu `borys/sf51-publikacja-zgoda`).
Powód powstania jest incydent, nie wygodnik: 25.09 Wójt, prowadząc sprawę FMXA-1, założył
NOWĄ sprawę w złej Organizacji zamiast odpowiedzieć w istniejącej. Stąd trzy twarde reguły:

1. ZAPIS WYMAGA JAWNEJ ORGANIZACJI. Żadnej domyślnej z pliku, żadnej „jedyna z nadaniami".
   Dwie jedyne drogi: flaga `--org <slug>` albo Organizacja wyciągnięta z linku do sprawy
   (`?org=`). Wybór Organizacji przy zapisie zapada po stronie człowieka, nie Kitu.
2. LINK DO SPRAWY TO ADRES, POD KTÓRYM COŚ JUŻ ISTNIEJE. Kto prowadzi rozmowę w sprawie,
   odpowiada w niej (`sf-kit odpowiedz <link>`), a nie zakłada obok drugą.
3. TREŚĆ IDZIE W WERSJACH. Długi opis na sprawie nie jest aktualizowany w miejscu —
   kolejne wersje idą jako załączniki `nazwa-vN.md` z wpisem „co się zmieniło", a strażnik
   pilnuje, żeby nikt nie nadpisał opisu dłuższego niż 1500 znaków, gdy sprawa już opis ma.

CO TU SIEDZI
Wyłącznie reguły czyste (parsowanie linków, numeracja wersji, diff, strażnik, szkic).
Wołania API są w `api.Klient`, wypisywanie na ekran w `cli`.
"""
from __future__ import annotations

import difflib
import re
from urllib.parse import parse_qs, urlparse

#: Zdanie, którym Kit ostrzega przy KAŻDYM zapisie na sprawie-brykie (pkt 6 kontraktu SF-51).
#: W brzmieniu z kontraktu — dosłownie, bo tak ma je zasłyszeć człowiek.
OSTRZEZENIE_SZKICU = ("UWAGA: to jest SZKIC — szkic nie wychodzi do obiegu; członkowie "
                      "Organizacji widzą go tylko po linku. Do publikacji: "
                      "`sf-kit publikuj --zgoda <wpis>` (koordynator) albo człowiek w panelu.")

#: Statusy, po których poznajemy sprawę w wersji roboczej. Szkic to WYŁĄCZNIE
#: `status == "draft"` (stała `TICKET_STATUS_DRAFT` po stronie serwera): osobnej flagi
#: nie ma i nie będzie (SF-4 — szkic to status, nie kolumna), więc zestawu nie rozszerzamy.
STATUSY_SZKICU = frozenset({"draft"})

_UUID = ("[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
         "[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
#: Link do sprawy w SF: host dowolny (makieta lokalna też), ścieżka `/tickets/<uuid>`,
#: query opcjonalne. Nie kotwiczymy na sf.dpakula.pl — testy i staging mają swoje hosty.
WZORZEC_LINKU = re.compile(rf"https?://[^\s/?#]+/tickets/(?P<id>{_UUID})(?P<query>[?][^\s#]*)?")

#: 0.20.3 (ADVERTPR-1395): link „po numerze”, który SF wydaje w powiadomieniach i na ekranie
#: sprawy: `/tickets/numer/FIRMA-329?org=…`. Niesie numer, nie identyfikator — numer rozwiązuje
#: `asystent.znajdz_sprawe` w Organizacji z `?org=` (slug albo uuid, `Organizacja.pasuje`).
WZORZEC_LINKU_NUMERU = re.compile(
    r"https?://[^\s/?#]+/tickets/numer/(?P<numer>[A-Za-z][A-Za-z0-9]*-\d+)/?(?P<query>[?][^\s#]*)?")

#: `nazwa.md` → (`nazwa`, `.md`). Koncówka z kropką, bo tak sklejamy nazwę wersji z powrotem.
WZORZEC_WERSJI = re.compile(r"^(?P<bazowa>.+)-v(?P<n>\d+)(?P<koncowka>(?:\.[A-Za-z0-9]+)*)$")

#: Strażnik opisu: dłuższy od limitu PATCH na sprawie, która już opis ma, to nie
#: aktualizacja — to zasłonięcie historii treści (pkt 4 kontraktu SF-51). Limit mieszka
#: w `config.json` (`straznik_opisu_max`, domyślnie 1500) i przechodzi tu jako parametr.


def link_z_tekstu(tekst: str) -> str | None:
    """Pierwszy link do sprawy SF w dowolnym tekście (kontekst zadania, wklejona rozmowa)."""
    trafienie = WZORZEC_LINKU.search(tekst or "")
    return trafienie.group(0) if trafienie else None


def sprawa_z_linku(tekst: str) -> str | None:
    """Identyfikator sprawy z linku — albo `None`, gdy tekst linkiem do sprawy nie jest."""
    trafienie = WZORZEC_LINKU.search(tekst or "")
    return trafienie.group("id") if trafienie else None


def organizacja_z_linku(tekst: str) -> str | None:
    """`?org=<slug>` z linku do sprawy. Link bez parametru daje `None` — to nie błąd,
    tylko informacja „jawności trzeba szukać gdzie indziej" (flaga --org)."""
    trafienie = WZORZEC_LINKU.search(tekst or "") or WZORZEC_LINKU_NUMERU.search(tekst or "")
    if not trafienie:
        return None
    query = parse_qs(urlparse("https://x" + (trafienie.group("query") or "")).query)
    wartosci = query.get("org") or []
    return wartosci[0].strip() or None if wartosci else None


def numer_z_linku(tekst: str) -> str | None:
    """`FIRMA-329` z linku `/tickets/numer/FIRMA-329?org=…` — albo `None`, gdy to nie ten link."""
    trafienie = WZORZEC_LINKU_NUMERU.fullmatch((tekst or "").strip())
    return trafienie.group("numer") if trafienie else None


def rozwin_link_numeru(args, pola: tuple[str, ...] = ("sprawa", "lead")) -> None:
    """Link po numerze w argumencie polecenia → sam numer + `--org` z linku (gdy nie podano).

    Jedno miejsce przed KAŻDYM poleceniem zamiast poprawek w trzydziestu: polecenia znają numer
    (`FM-12`) i link z uuid, a link po numerze przechodził przez nie jako „nie rozumiem”
    (ADVERTPR-1395, 20.11). Organizacja z linku działa jak jawne `--org` — dokładnie tak,
    jak `?org=` w linku z uuid; jawne `--org` ma pierwszeństwo.
    """
    for pole in pola:
        wartosc = getattr(args, pole, None)
        numer = numer_z_linku(wartosc) if isinstance(wartosc, str) else None
        if not numer:
            continue
        if not getattr(args, "org", None):
            org = organizacja_z_linku(wartosc)
            if org and hasattr(args, "org"):
                args.org = org
        setattr(args, pole, numer)


def czy_szkic(sprawa: dict) -> bool:
    """Czy karta sprawy mówi, że to wersja robocza — wyłącznie po `status`: `draft` i tyle."""
    return str(sprawa.get("status") or "").strip().lower() in STATUSY_SZKICU


def podziel_nazwe(plik: str) -> tuple[str, str]:
    """`raport.md` → (`raport`, `.md`). Bez rozszerzenia → koncówka pusta, nie `.md` zgadywane."""
    nazwa = str(plik).rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    if "." not in nazwa.lstrip("."):
        return nazwa, ""
    bazowa, _, koncowka = nazwa.rpartition(".")
    return bazowa, "." + koncowka


def nazwa_wersji(bazowa: str, koncowka: str, n: int) -> str:
    return f"{bazowa}-v{n}{koncowka}"


def nastepna_wersje(nazwy_zalacznikow: list[str], bazowa: str, koncowka: str) -> int:
    """Numer NASTĘPNEJ wersji: jeden powyżej najwyższej istniejącej `bazowa-vN.koncowka`.
    Pusta historia daje 1 — nie zgadujemy numeru po dacie, bo kolejność wersji jest liczbowa."""
    najwyzsza = 0
    for nazwa in nazwy_zalacznikow:
        trafienie = WZORZEC_WERSJI.match(str(nazwa or ""))
        if not trafienie:
            continue
        if trafienie.group("bazowa") == bazowa and trafienie.group("koncowka") == koncowka:
            najwyzsza = max(najwyzsza, int(trafienie.group("n")))
    return najwyzsza + 1


def podsumowanie_zmian(stara: str, nowa: str) -> str:
    """Jedno zdanie „co się zmieniło" liczone z różnicy względem poprzedniej wersji.

    `tresc-wersja` bez `--zmiany` ma i tak powiedzieć czytelnikowi coś prawdziwego — liczba
    dodanyych i usuniętych wierszy jest gorsza od ludzkiego opisu, ale lepsza od milczenia.
    """
    if stara == nowa:
        return "treść identyczna z poprzednią wersją"
    dodane = usuniete = 0
    for wiersz in difflib.unified_diff(stara.splitlines(), nowa.splitlines(), lineterm=""):
        if wiersz.startswith("+") and not wiersz.startswith("+++"):
            dodane += 1
        elif wiersz.startswith("-") and not wiersz.startswith("---"):
            usuniete += 1
    return f"+{dodane}/−{usuniete} wierszy względem poprzedniej wersji"


def straznik_opisu(obecny: str, nowy: str, *, limit: int) -> str | None:
    """Ostrzeżenie, gdy PATCH opisu zasłoniłby istniejącą treść — albo `None`, gdy przechodzi.

    Reguła jest celowo jednostronna: pusta sprawa może dostać długi opis (inicjalizacja
    treścią), ale sprawa, która opis MA, dostaje go już tylko w wersjach — nadpisanie
    długim tekstem ucina historię tego, co było, i nie daje się cofnąć. Limit (domyślnie
    1500) przychodzi z `config.json` (`straznik_opisu_max`) — to użytkownik Kita ustawia
    próg, nie kod.
    """
    if not (obecny or "").strip() or len(nowy or "") <= limit:
        return None
    return (f"Opis ma {len(nowy)} znaków (powyżej {limit}) i ta sprawa już opis "
            f"ma — nadpisanie go w całości ucina dotychczasową treść.\n"
            f"Oddawaj treść w wersjach: `sf-kit tresc-wersja <sprawa> <plik.md>` — plik pójdzie "
            f"jako załącznik `nazwa-vN.md` z wpisem «co się zmieniło», a opis zostaje "
            f"wskazówką do całości.\n"
            f"Gdy mimo wszystko opis ma zostać podmieniony, powtórz polecenie z `--mimo-to`.")

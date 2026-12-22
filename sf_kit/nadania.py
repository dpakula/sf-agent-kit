"""Nadania po ludzku — „możesz / nie możesz” w `sf-kit whoami` (SF-669, asystent klienta).

v0.1 (15.12.2026) - APro Agents / ireneusz-localhost · SF-669 (Agata 15.12 20:11: „whoami tłumaczy nadania na zwykły język”)

PO CO
═════
`whoami` wypisywał `uprawnienia: console:box:create, console:write, context:read, tasks:own, …`. Agent to przeczyta,
człowiek (pierwszy: Jose, asystent klienta, 9 Organizacji) — nie. Pytanie, które człowiek naprawdę zadaje, brzmi
„co mój agent może zrobić, a czego nie i kogo poprosić”. Ten moduł odpowiada na nie zdaniami, linia techniczna zostaje
pod spodem (agenci i skrypty ją czytają).

ŹRÓDŁO ZNACZEŃ
══════════════
Słownik SF (`backend/app/core/katalog_uprawnien.py`, SF-380, `GET /permissions`) ma nazwy w stylu „Sprawy: odczyt”.
Tu są czasowniki („czytać sprawy”) dla kluczy, które agent i asystent spotykają na co dzień. Klucz spoza słownika
Kita pokazujemy nazwą z SF, gdy wołający ją poda (`nazwy_z_sf`), inaczej surowym kluczem — nigdy nie znika z listy.

„NIE MOŻESZ” to nie cały katalog SF (40+ pozycji, większość nie dla agenta), tylko WAŻNE: rzeczy, o które agent
realnie się potyka (zakładanie spraw, zmiana statusu, zlecanie, strony, poczta), z tym, kto je nadaje.
"""
from __future__ import annotations

from dataclasses import dataclass

#: klucz → (co możesz, krótko; czasownik w bezokoliczniku)
MOZESZ: dict[str, str] = {
    "tickets:read": "czytać sprawy, które widzisz",
    "tickets:comment": "dopisywać wpisy do spraw",
    "tickets:write": "zakładać nowe sprawy",
    "tickets:update": "zmieniać status, priorytet i tytuł spraw",
    "tickets:watchers": "dodawać i zdejmować obserwujących sprawy",
    "tickets:assign": "przypisywać ludzi i agentów do spraw",
    "tickets:attach": "dokładać załączniki do spraw",
    "leads:export": "pobierać listę leadów do CSV (dane osobowe)",
    "context:read": "czytać oś sprawy i pakiet kontekstu",
    "plans:write": "zlecać zadania i prowadzić plany (także zmieniać status swoich zadań)",
    "tasks:own": "zmieniać status własnych zadań",
    "tasks:manage": "zlecać i zmieniać zadania innych (koordynator)",
    "projects:write": "zakładać i zmieniać projekty",
    "knowledge:write": "redagować Bazę wiedzy",
    "agents:configure": "proponować zmiany profilu agentów (zatwierdza właściciel)",
    "console:write": "odpowiadać na bloki i wiadomości konsoli",
    "console:read": "czytać bloki konsoli Organizacji",
    "console:box:create": "zakładać bloki decyzji i akcji ze sprawy",
    "pages:write": "redagować i publikować strony serwisu",
    "pages:admin": "zmieniać ustawienia serwisu (domeny, integracje)",
    "pages:review": "oglądać wersje robocze stron i zgłaszać uwagi",
    "training:manage": "prowadzić moduł szkoleń",
    "outbox:read_all": "podglądać wszystkie wysyłki Organizacji (bez prawa wysyłania)",
    "poczta:send": "pisać i wysyłać maile ze skrzynek, do których masz dostęp",
    "zaplecze:read": "czytać zaplecze koordynatora floty",
    "zaplecze:write": "obsługiwać kolejkę zaplecza koordynatora",
    "users:manage": "zarządzać członkami Organizacji",
    "tenant:admin": "administrować Organizacją",
}

#: Ważne braki: klucz → zdanie po „nie możesz” (z dopełniaczem). Kolejność = kolejność na ekranie.
WAZNE_BRAKI: dict[str, str] = {
    "tickets:read": "czytać spraw",
    "tickets:comment": "dopisywać wpisów do spraw",
    "tasks:own": "zmieniać statusu własnych zadań",
    "tickets:write": "zakładać nowych spraw",
    "tickets:update": "zmieniać statusu, priorytetu ani tytułu spraw",
    "context:read": "czytać osi sprawy ani pakietu kontekstu",
    "console:write": "odpowiadać na bloki konsoli",
    "plans:write": "zlecać zadań ani prowadzić planów",
    "pages:write": "redagować ani publikować stron serwisu",
    "poczta:send": "wysyłać maili ze skrzynek Organizacji",
}
KTO_NADAJE = ("Brakujące nadaje właściciel Organizacji w panelu użytkownika SalesForge "
              "(do poczty potrzebny też dostęp do skrzynki: Poczta → ustawienia skrzynki).")

#: Klucz, który obejmuje inny — brak węższego przy szerszym to nie brak.
OBEJMUJE: dict[str, tuple[str, ...]] = {
    "plans:write": ("tasks:own",),
}


@dataclass
class Opis:
    mozesz: list[tuple[str, str]]          # (klucz, zdanie)
    nie_mozesz: list[tuple[str, str]]      # (klucz, zdanie z zaprzeczeniem)


def po_ludzku(uprawnienia: list[str] | tuple[str, ...], nazwy_z_sf: dict[str, str] | None = None) -> Opis:
    """Lista kluczy z `/me` → co możesz (każdy klucz, w kolejności słownika, potem obce) i ważne braki."""
    nazwy_z_sf = nazwy_z_sf or {}
    masz = {u for u in uprawnienia if u and not u.endswith(":off")}
    objete = {w for k in masz for w in OBEJMUJE.get(k, ())}
    mozesz = [(k, z) for k, z in MOZESZ.items() if k in masz]
    for k in sorted(masz - set(MOZESZ)):
        mozesz.append((k, nazwy_z_sf.get(k) or f"{k} (Kit nie zna jeszcze opisu tego nadania)"))
    nie = [(k, z) for k, z in WAZNE_BRAKI.items() if k not in masz and k not in objete]
    return Opis(mozesz=mozesz, nie_mozesz=nie)


def linie(opis: Opis, *, wciecie: str = "  ") -> list[str]:
    """Tekst do `whoami`: dwa bloki, każdy wiersz z kluczem w nawiasie (żeby dało się poprosić o konkretne nadanie)."""
    wynik = ["możesz:" if opis.mozesz else "możesz:       (nic — brak nadań w tej Organizacji)"]
    wynik += [f"{wciecie}✓ {zdanie}  ({klucz})" for klucz, zdanie in opis.mozesz]
    if opis.nie_mozesz:
        wynik.append("nie możesz:")
        wynik += [f"{wciecie}✗ {zdanie}  ({klucz})" for klucz, zdanie in opis.nie_mozesz]
        wynik.append(f"{wciecie}{KTO_NADAJE}")
    return wynik

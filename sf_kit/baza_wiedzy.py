"""Zapis dokumentów Bazy wiedzy — `sf-kit kb dodaj | edytuj` (SF-780).

v1.0.1 (29.12.2026) - APro Agents / cezary-dpakula · r2, łatka z bramki 3219f11c (seweryn-watcher): kopia bez nadpisania
  (mikrosekundy, O_EXCL, 600), odsyłacz porównywany całą linią
v1.0.0 (29.12.2026) - APro Agents / cezary-dpakula · SF-780 (uwaga k-generala przy SF-623 E0: Kit tylko czytał KB)

Trasy z PROD, bez nowych tras i bez migracji (`knowledge:write`, inaczej 403):
- `GET /knowledge/documents?q=…&include_expired=true&limit=200` — kandydaci do kontroli dubla tytułu
  (`include_expired`: dokument z minioną ważnością też jest dublem; ACL — dokumentu, którego klucz nie widzi, Kit nie złapie);
- `POST /knowledge/documents` — nowy dokument (serwer NIE broni się przed dublem: `unique_slug` dokleja przyrostek);
- `GET /knowledge/documents/{id}` — odczyt przed (kopia) i po zapisie (kontrola, że zapisało się to, co wysłano);
- `PATCH /knowledge/documents/{id}` — tylko zmienione pola.

Schemat dokumentu NIE ma pola sprawy — `--sprawa` dopisuje link do sprawy na końcu treści (raz; drugi raz bez zmian).
Moduł jest czysty (bez sieci): rozpoznaje dokument, składa treść i porównuje stan po zapisie; zapytania robi `api.Klient`.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path

WZORZEC_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
WZORZEC_POCZATKU_ID = re.compile(r"^[0-9a-f]{8}[0-9a-f-]*$", re.I)
#: Te same listy co `knowledge/models.py` na PROD (`KNOWLEDGE_KINDS`, bez systemowych — tych ręcznie zakładać nie wolno).
RODZAJE = ("brochure", "bulletin", "price_list", "faq", "objection_script", "tech_spec", "competitor_intel")
RODZAJ_DOMYSLNY = "tech_spec"
MAKS_TYTULU = 300
MAKS_Q = 200                 # `q` w `GET /knowledge/documents` ma max_length=200
STRONA = 200                 # `limit` ≤ 200
MAKS_STRON = 25              # szukanie po początku id: najwyżej 5000 dokumentów


class ZleWejscie(ValueError):
    """Złe argumenty, dubel tytułu albo niejednoznaczne wskazanie — kod 2, nic nie zapisane."""


def normalny_tytul(tytul: str | None) -> str:
    """Do porównań: bez wielkości liter i nadmiarowych odstępów („Słownik  SF ” == „słownik sf”)."""
    return " ".join((tytul or "").split()).casefold()


def sprawdz_tytul(tytul: str | None) -> str:
    t = " ".join((tytul or "").split())
    if not t:
        raise ZleWejscie("Tytuł dokumentu nie może być pusty.")
    if len(t) > MAKS_TYTULU:
        raise ZleWejscie(f"Tytuł ma {len(t)} znaków — SF przyjmuje najwyżej {MAKS_TYTULU}.")
    return t


def zapytanie_o_tytul(tytul: str) -> str:
    """`q` dla serwera: słowa tytułu (każde musi wystąpić), przycięte do 200 znaków na granicy słowa.
    Serwer zawęża, a o dublu decyduje dopiero `o_tytule` — porównanie całego tytułu."""
    slowa: list[str] = []
    for s in tytul.split():
        if len(" ".join([*slowa, s])) > MAKS_Q:
            break
        slowa.append(s)
    return " ".join(slowa)


def o_tytule(dokumenty: list[dict], tytul: str, *, poza_id: str | None = None) -> list[dict]:
    """Dokumenty o DOKŁADNIE tym tytule (po `normalny_tytul`), z pominięciem `poza_id` (sam edytowany)."""
    szukany = normalny_tytul(tytul)
    return [d for d in dokumenty if normalny_tytul(d.get("title")) == szukany and str(d.get("id")) != str(poza_id or "")]


def opis_kandydatow(dokumenty: list[dict]) -> str:
    return "\n".join(f"  {str(d.get('id'))[:8]}  [{d.get('status', '?')}]  {d.get('title', '')}" for d in dokumenty)


def rodzaj_wskazania(wskazanie: str) -> str:
    """„uuid” (pełny id), „poczatek” (≥ 8 znaków szesnastkowych) albo „tytul”."""
    w = (wskazanie or "").strip()
    if not w:
        raise ZleWejscie("Podaj id dokumentu (pełny albo początek ≥ 8 znaków) albo jego dokładny tytuł.")
    if WZORZEC_UUID.match(w):
        return "uuid"
    if WZORZEC_POCZATKU_ID.match(w) and len(w) <= 36:
        return "poczatek"
    return "tytul"


def wybierz(dokumenty: list[dict], wskazanie: str) -> dict:
    """Jeden dokument po początku id albo dokładnym tytule. Zero = `LookupError`, kilka = `ZleWejscie` z listą."""
    w = wskazanie.strip()
    if rodzaj_wskazania(w) == "poczatek":
        trafione = [d for d in dokumenty if str(d.get("id", "")).lower().startswith(w.lower())]
        co = f"o id zaczynającym się od „{w}”"
    else:
        trafione = o_tytule(dokumenty, w)
        co = f"o tytule „{w}”"
    if not trafione:
        raise LookupError(f"Nie ma dokumentu {co} w Bazie wiedzy tej Organizacji (albo klucz go nie widzi). Sprawdź --org.")
    if len(trafione) > 1:
        raise ZleWejscie(f"Jest {len(trafione)} dokumentów {co} — wskaż jeden po id:\n{opis_kandydatow(trafione)}")
    return trafione[0]


def linia_odsylacza(tekst: str | None) -> str | None:
    if tekst is None:
        return None
    t = tekst.strip()
    if not t:
        raise ZleWejscie("--dopisz-na-poczatku: pusta linia.")
    if "\n" in t or "\r" in t:
        raise ZleWejscie("--dopisz-na-poczatku przyjmuje JEDNĄ linię (odsyłacz nad treścią). Dłuższą zmianę daj w --plik.")
    return t


def z_odsylaczem(tresc: str, linia: str) -> str:
    """Linia nad treścią i pusta linia. Gdy treść już się nią zaczyna — bez zmian (drugie wywołanie nie dubluje)."""
    if tresc.lstrip().split("\n", 1)[0].rstrip() == linia:      # cała linia, nie początek („SF-78” ≠ „SF-780”)
        return tresc
    return f"{linia}\n\n{tresc.lstrip()}" if tresc.strip() else linia


def z_linkiem_sprawy(tresc: str, *, numer: str, adres: str, sprawa_id: str) -> str:
    """Link do sprawy na końcu treści (schemat dokumentu nie ma pola sprawy). Gdy link do tej sprawy już jest — bez zmian."""
    if f"/tickets/{sprawa_id}" in tresc:
        return tresc
    return f"{tresc.rstrip()}\n\n---\nSprawa: [{numer or sprawa_id}]({adres})\n"


def roznice(wyslane: dict, po: dict) -> list[str]:
    """Pola, które po zapisie NIE mają wysłanej wartości (pusta lista = zapisało się dokładnie to)."""
    zle = []
    for pole, wartosc in wyslane.items():
        if po.get(pole) != wartosc:
            zle.append(pole)
    return zle


def zmiany(przed: dict, nowe: dict) -> dict:
    """Tylko pola, które się zmieniają — PATCH bez nich nie zaśmieca osi wpisem „zaktualizowano”."""
    return {k: v for k, v in nowe.items() if przed.get(k) != v}


def zapisz_kopie(katalog: Path, dokument: dict, *, teraz: datetime | None = None) -> Path:
    """Kopia dokumentu sprzed PATCH: `<katalog>/<id>-<RRRRMMDDTGGMMSS>-<mikrosekundy>.json` (cały dokument, jak go
    oddał SF). Prawa 600, istniejącej kopii nie nadpisuje (`O_EXCL`) — dwie poprawki w tej samej sekundzie to dwie kopie."""
    katalog.mkdir(parents=True, exist_ok=True)
    znacznik = (teraz or datetime.now()).strftime("%Y%m%dT%H%M%S-%f")
    plik = katalog / f"{dokument.get('id')}-{znacznik}.json"
    fd = os.open(plik, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(dokument, ensure_ascii=False, indent=2, default=str))
    return plik


def opis_zmian(przed: dict, cialo: dict) -> list[str]:
    """Linie „co się zmieni” dla --sucho i podsumowania (bez całej treści)."""
    linie = []
    for pole, wartosc in cialo.items():
        if pole == "body":
            stare = przed.get("body") or ""
            linie.append(f"  treść: {len(stare.splitlines())} → {len((wartosc or '').splitlines())} linii, "
                         f"{len(stare)} → {len(wartosc or '')} znaków")
        else:
            linie.append(f"  {pole}: {przed.get(pole)!r} → {wartosc!r}")
    return linie

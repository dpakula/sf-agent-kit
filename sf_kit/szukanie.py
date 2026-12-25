"""Szukanie w SF i termin na sprawie albo zadaniu — `sf-kit szukaj`, `sf-kit termin` (ADVERTPR-1775, tor SF-7, P7).

v1.0.0 (25.12.2026) - APro Agents / ignacy

PO CO
═════
Audyt 25.12 (ADVERTPR-1775): SF ma dwie wyszukiwarki i rejestr terminów, a Kit nie dawał do nich drogi.
  · `GET /api/v1/szukaj` — dosłowne: każde słowo musi wystąpić, rdzeń 5 znaków bez ogonków; sprawy, wpisy, KB;
  · `POST /api/v1/retrieval/szukaj` — po znaczeniu (pgvector, model lokalny). Klucz API bez `zrodla` szuka
    WYŁĄCZNIE w bazie wiedzy — Kit podaje źródła zawsze jawnie, żeby agent nie dostał ciszy zamiast spraw;
  · `POST /api/v1/calendar/terminy` — termin encji (`ticket` / `task`), idempotentny po (encja, rodzaj).
    `zglos --termin` dopisywał datę do opisu („sprawa nie ma pola terminu”) — to już nieprawda (`entity_deadlines`).

Czyste funkcje (źródła, ciało zapytania, linie wydruku, czas terminu) — polecenia w `cli.polecenie_szukaj` /
`cli.polecenie_termin`, HTTP w `api.Klient`.
"""
from __future__ import annotations

from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

from .kalendarz import ZleWejscie, _data, czas_wydarzenia

#: Rodzaje źródeł po polsku → nazwy obu tras. Dosłowne zna `sprawy,wpisy,kb`; wektorowe `ticket,entry,kb_document,ustalenie`.
ZRODLA = {
    "sprawy": ("sprawy", "ticket"),
    "wpisy": ("wpisy", "entry"),
    "kb": ("kb", "kb_document"),
    "ustalenia": (None, "ustalenie"),
}
ALIASY = {"ticket": "sprawy", "tickets": "sprawy", "sprawa": "sprawy", "entry": "wpisy", "wpis": "wpisy",
          "kb_document": "kb", "baza": "kb", "wiedza": "kb", "ustalenie": "ustalenia"}
#: Bez `--zrodla`: sprawy i wpisy. KB świadomie poza domyślką — tam szukają asystenci stron, nie agenci przy sprawach.
DOMYSLNE = ("sprawy", "wpisy")

RODZAJE_TERMINU = ("due", "reminder", "start")
ETYKIETA_RODZAJU = {"due": "termin", "reminder": "przypomnienie", "start": "start"}


def zrodla(tekst: str | None, *, wektorowo: bool) -> list[str]:
    """`--zrodla sprawy,wpisy` (albo nazwy API) → lista dla wybranej trasy. Nieznane / nieobsługiwane = `ZleWejscie`."""
    wynik: list[str] = []
    for kawalek in (tekst.split(",") if tekst else list(DOMYSLNE)):
        k = kawalek.strip().lower()
        if not k:
            continue
        k = ALIASY.get(k, k)
        if k not in ZRODLA:
            raise ZleWejscie(f"--zrodla: nieznane źródło „{kawalek.strip()}” (dozwolone: {', '.join(ZRODLA)})")
        nazwa = ZRODLA[k][1 if wektorowo else 0]
        if nazwa is None:
            raise ZleWejscie(f"--zrodla: „{k}” przeszukuje tylko szukanie po znaczeniu — dodaj --wektorowo")
        if nazwa not in wynik:
            wynik.append(nazwa)
    if not wynik:
        raise ZleWejscie("--zrodla: podaj co najmniej jedno źródło")
    return wynik


def cialo_wektorowe(fraza: str, *, zrodla_api: list[str], limit: int, sprawa_id: str | None,
                    min_wynik: float | None) -> dict:
    fraza = (fraza or "").strip()
    if not fraza:
        raise ZleWejscie("podaj frazę do szukania")
    if not 1 <= limit <= 50:
        raise ZleWejscie("--limit: od 1 do 50 (serwer odrzuci więcej)")
    cialo: dict = {"zapytanie": fraza, "limit": limit, "zrodla": zrodla_api}
    if sprawa_id:
        cialo["sprawa_id"] = sprawa_id
    if min_wynik is not None:
        cialo["min_wynik"] = min_wynik
    return cialo


def _numer(w: dict) -> str:
    s = w.get("sprawa")
    if isinstance(s, dict):
        return s.get("numer") or ""
    return str(s or w.get("numer") or "")


def _jedna_linia(tekst: str | None, ile: int) -> str:
    t = " ".join((tekst or "").split())
    return t if len(t) <= ile else t[: ile - 1] + "…"


def linie_doslowne(odp: dict, *, numer_sprawy: str | None = None) -> list[str]:
    """Wynik `/szukaj` → linie. `numer_sprawy` = zawężenie po stronie Kita (trasa dosłowna nie zna filtra sprawy)."""
    linie = []
    for w in odp.get("wyniki") or []:
        numer = _numer(w)
        if numer_sprawy and numer.lower() != numer_sprawy.lower():
            continue
        rodzaj = w.get("rodzaj") or "?"
        kiedy = (w.get("kiedy") or "")[:10]
        tytul = _jedna_linia(w.get("tytul"), 70)
        linie.append(f"[{rodzaj}] {numer or '—'} · {kiedy} · {tytul}")
        if w.get("fragment"):
            linie.append(f"    {_jedna_linia(w.get('fragment'), 160)}")
    return linie


def linie_wektorowe(odp: dict) -> list[str]:
    """Wynik `/retrieval/szukaj` → linie z wynikiem (podobieństwo + premia za słowa)."""
    linie = []
    for w in odp.get("wyniki") or []:
        zrodlo = w.get("zrodlo") or {}
        rodzaj = zrodlo.get("rodzaj") or "?"
        sprawa = w.get("sprawa") or {}
        numer = sprawa.get("numer") if isinstance(sprawa, dict) else ""
        tytul = sprawa.get("tytul") if isinstance(sprawa, dict) else ""
        wynik = w.get("wynik")
        linie.append(f"[{rodzaj}] {numer or '—'} · {wynik:.3f} · {_jedna_linia(tytul or zrodlo.get('tytul'), 60)}"
                     if isinstance(wynik, (int, float)) else f"[{rodzaj}] {numer or '—'}")
        linie.append(f"    {_jedna_linia(w.get('tresc'), 160)}")
    return linie


def stopka_wektorowa(odp: dict) -> list[str]:
    """Pewność, pominięte bez dostępu i `uwaga` — to, czego cisza w wynikach nie powie."""
    linie = []
    pewnosc = odp.get("pewnosc") or {}
    if pewnosc.get("poziom"):
        linie.append(f"pewność: {pewnosc['poziom']} · model: {odp.get('model') or '?'}")
    if odp.get("pominieto_bez_dostepu"):
        linie.append(f"pominięte bez dostępu: {odp['pominieto_bez_dostepu']}")
    if odp.get("uwaga"):
        linie.append(f"uwaga SF: {odp['uwaga']}")
    return linie


def czas_terminu(tekst: str, tz: ZoneInfo) -> tuple[str, bool]:
    """„RRRR-MM-DD” → cały dzień (południe UTC, ta sama data w każdej strefie); „RRRR-MM-DD HH:MM” → strefa Organizacji.

    Zwraca (`due_at` ISO, `all_day`)."""
    tekst = (tekst or "").strip()
    if len(tekst) == 10:
        dzien = _data(tekst, "DATA")
        return datetime.combine(dzien, time(12, 0), tzinfo=timezone.utc).isoformat(), True
    return czas_wydarzenia(tekst, "DATA", tz).isoformat(), False


def cialo_terminu(*, entity_type: str, entity_id: str, data: str, rodzaj: str, etykieta: str | None,
                  tz: ZoneInfo) -> dict:
    if entity_type not in ("ticket", "task"):
        raise ZleWejscie(f"termin: nieobsługiwany rodzaj encji „{entity_type}”")
    if rodzaj not in RODZAJE_TERMINU:
        raise ZleWejscie(f"--rodzaj: jedno z {', '.join(RODZAJE_TERMINU)}")
    due_at, caly_dzien = czas_terminu(data, tz)
    cialo = {"entity_type": entity_type, "entity_id": entity_id, "due_at": due_at, "kind": rodzaj,
             "all_day": caly_dzien}
    if etykieta:
        cialo["label"] = etykieta.strip()[:200]
    return cialo


def linia_terminu(t: dict, tz: ZoneInfo, *, nazwa: str) -> str:
    """„termin · ADVERTPR-1775 · pt 26.12.2026 12:00 (Europe/Warsaw) · etykieta”."""
    rodzaj = ETYKIETA_RODZAJU.get(t.get("kind") or "", t.get("kind") or "termin")
    try:
        kiedy = datetime.fromisoformat(str(t.get("due_at")).replace("Z", "+00:00"))
    except ValueError:
        kiedy = None
    if kiedy is None:
        czas = str(t.get("due_at"))
    elif t.get("all_day"):
        czas = kiedy.date().strftime("%d.%m.%Y") + " (cały dzień)"
    else:
        czas = kiedy.astimezone(tz).strftime("%d.%m.%Y %H:%M") + f" ({tz.key})"
    etykieta = f" · {t['label']}" if t.get("label") else ""
    return f"{rodzaj} · {nazwa} · {czas}{etykieta}"

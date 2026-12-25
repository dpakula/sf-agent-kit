"""`sf-kit szukaj` i `sf-kit termin` — czyste funkcje (bez sieci): zakresy, wydruk wyników, termin → `due_at`.

v1.0.0 (25.12.2026) - APro Agents / ireneusz-localhost · audyt ignacego na ADVERTPR-1775 (luki Kita), polecenie Agaty

Trasy SF (linia PROD po SF-751):
- `GET /api/v1/szukaj?q=&zakres=sprawy,wpisy,kb&limit=&offset=` — szukanie DOSŁOWNE (każde słowo, rdzeń 5 znaków)
  po sprawach, wpisach i Bazie wiedzy; tylko to, co widzi klucz; limit 30/min i 1000/dobę na klucz (429).
  Odpowiedź `{q, zakres, organizacja, wyniki: [{rodzaj, id, tytul, fragment, sprawa, autor, kiedy, link, w_tytule}],
  razem, liczniki, pominieto}`.
- `POST /api/v1/retrieval/szukaj {zapytanie, limit, zrodla, sprawa_id, min_wynik}` — szukanie WEKTOROWE (znaczeniowe);
  POST celowo (pytanie nie trafia do logów adresów). Źródła: kb_document, ticket, entry, ustalenie. Odpowiedź
  `{zapytanie, model, czas_ms, pominieto_bez_dostepu, pominieto_powody, wyniki: [{tresc, wynik, widocznosc,
  zrodlo: {rodzaj, id, tytul, link…}, sprawa: {id, numer, tytul}}], uwaga?}`.
- `POST /api/v1/calendar/terminy {entity_type: ticket, entity_id, due_at, kind: due|reminder|start, all_day, label}` —
  termin sprawy w kalendarzu SF (tabela `entity_deadlines`); idempotentne po (sprawa, rodzaj) = nadaj albo przesuń.
"""
from __future__ import annotations

import datetime as _dt
from zoneinfo import ZoneInfo

STREFA = ZoneInfo("Europe/Warsaw")

#: Nazwy w Kicie (jak w `/szukaj`) → nazwy źródeł wyszukiwania wektorowego.
ZRODLA_DOSLOWNE = ("sprawy", "wpisy", "kb")
ZRODLA_WEKTOROWE = {"sprawy": "ticket", "wpisy": "entry", "kb": "kb_document", "ustalenia": "ustalenie"}
RODZAJE_TERMINU = ("due", "reminder", "start")
#: Aliasy źródeł (z P7 ignacego, przegląd 25.12): nazwy API i liczba pojedyncza też przechodzą.
ALIASY_ZRODEL = {"ticket": "sprawy", "tickets": "sprawy", "sprawa": "sprawy", "entry": "wpisy", "wpis": "wpisy",
                 "kb_document": "kb", "baza": "kb", "wiedza": "kb", "ustalenie": "ustalenia"}


class ZleWejscie(ValueError):
    """Złe argumenty — kod 2, bez zapytania do SF."""


def zrodla(wartosc: str | None, *, wektorowo: bool) -> list[str]:
    """`--zrodla sprawy,wpisy` → lista dla danej trasy. Pusto = wszystkie (dosłownie bez `ustalenia`)."""
    nazwy = list(dict.fromkeys(ALIASY_ZRODEL.get(z.strip().lower(), z.strip().lower())
                               for z in (wartosc or "").split(",") if z.strip()))
    if not nazwy:
        return list(ZRODLA_WEKTOROWE.values()) if wektorowo else list(ZRODLA_DOSLOWNE)
    dozwolone = list(ZRODLA_WEKTOROWE) if wektorowo else list(ZRODLA_DOSLOWNE)
    zle = [n for n in nazwy if n not in dozwolone]
    if zle:
        dopisek = " (`ustalenia` tylko z --wektorowo)" if "ustalenia" in zle and not wektorowo else ""
        raise ZleWejscie(f"Nieznane źródło: {', '.join(zle)}; dozwolone: {', '.join(dozwolone)}{dopisek}.")
    return [ZRODLA_WEKTOROWE[n] for n in nazwy] if wektorowo else nazwy


def _jedna_linia(tekst: str | None, n: int = 160) -> str:
    t = " ".join(str(tekst or "").split())
    return t if len(t) <= n else t[: n - 1] + "…"


def linie_doslowne(odp: dict, *, sprawa_id: str | None = None) -> list[str]:
    wyniki = odp.get("wyniki") or []
    if sprawa_id:
        wyniki = [w for w in wyniki if (w.get("sprawa") or {}).get("id") == sprawa_id]
    razem = odp.get("razem", len(wyniki))
    naglowek = f"Szukanie dosłowne „{odp.get('q', '')}” ({', '.join(odp.get('zakres') or [])}): {razem} trafień"
    if sprawa_id:
        naglowek += f"; w tej sprawie {len(wyniki)} z pobranych"
    linie = [naglowek + "."]
    for w in wyniki:
        s = w.get("sprawa") or {}
        gdzie = s.get("numer") or ("Baza wiedzy" if w.get("rodzaj") == "kb" else "")
        linie.append(f"- [{w.get('rodzaj')}] {gdzie} {_jedna_linia(w.get('tytul'), 80)}".rstrip()
                     + f" · {str(w.get('kiedy') or '')[:10]}")
        if w.get("fragment"):
            linie.append(f"    {_jedna_linia(w['fragment'])}")
    if odp.get("pominieto"):
        linie.append(f"Pominięto: {', '.join(map(str, odp['pominieto']))}")
    if not wyniki:
        linie.append("Brak trafień. Spróbuj --wektorowo (szukanie po znaczeniu, nie po słowach).")
    return linie


def linie_wektorowe(odp: dict) -> list[str]:
    wyniki = odp.get("wyniki") or []
    linie = [f"Szukanie wektorowe „{odp.get('zapytanie', '')}” (model {odp.get('model', '?')}, "
             f"{odp.get('czas_ms', '?')} ms): {len(wyniki)} fragmentów."]
    if odp.get("uwaga"):
        linie.append(f"UWAGA SF: {odp['uwaga']}")
    pewnosc = odp.get("pewnosc") or {}
    if pewnosc.get("poziom"):
        # Kontrakt retrieval 1.2.0: podpowiedź tonu, nie bramka (wyniki bywają wysokie mimo braku trafienia).
        linie.append(f"Pewność SF: {pewnosc['poziom']} (najlepszy {pewnosc.get('najlepszy', '?')}, "
                     f"margines {pewnosc.get('margines', '?')})")
    for w in wyniki:
        z, s = w.get("zrodlo") or {}, w.get("sprawa") or {}
        gdzie = s.get("numer") or z.get("tytul") or z.get("rodzaj")
        linie.append(f"- {float(w.get('wynik', 0)):.2f} [{z.get('rodzaj')}] {_jedna_linia(gdzie, 80)}")
        linie.append(f"    {_jedna_linia(w.get('tresc'))}")
    pom = odp.get("pominieto_bez_dostepu") or 0
    if pom:
        powody = ", ".join(f"{k}: {v}" for k, v in (odp.get("pominieto_powody") or {}).items())
        linie.append(f"Pominięte bez dostępu: {pom}" + (f" ({powody})" if powody else ""))
    if not wyniki:
        linie.append("Brak fragmentów powyżej progu dopasowania.")
    return linie


def due_at(wartosc: str, *, dzis: _dt.date | None = None, strefa: ZoneInfo = STREFA) -> tuple[str, bool]:
    """`2026-10-02` / `2026-10-02 14:00` / `dziś` / `jutro` → (ISO z czasem i strefą, cały_dzien).

    Dzień bez godziny idzie jako 12:00 czasu polskiego z `all_day=True`. Północ w jednej strefie bywa poprzednim
    dniem w drugiej, a południe zostaje tym samym dniem w każdej strefie Europy.
    """
    dzis = dzis or _dt.datetime.now(strefa).date()
    w = wartosc.strip().lower()
    godzina: _dt.time | None = None
    if w in ("dziś", "dzis", "dzisiaj"):
        data = dzis
    elif w == "jutro":
        data = dzis + _dt.timedelta(days=1)
    else:
        try:
            if len(w) > 10:
                chwila = _dt.datetime.fromisoformat(w.replace(" ", "T"))
                data, godzina = chwila.date(), chwila.time().replace(second=0, microsecond=0)
            else:
                data = _dt.date.fromisoformat(w)
        except ValueError:
            raise ZleWejscie(f"Nie rozumiem terminu „{wartosc}”. Podaj np. 2026-10-02, „2026-10-02 14:00”, "
                             f"„dziś” albo „jutro”.") from None
    if data < dzis:
        raise ZleWejscie(f"Termin {data.isoformat()} jest w przeszłości.")
    chwila = _dt.datetime.combine(data, godzina or _dt.time(12, 0), strefa)
    return chwila.isoformat(timespec="minutes"), godzina is None

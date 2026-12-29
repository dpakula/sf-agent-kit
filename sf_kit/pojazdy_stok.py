"""Stok aut z CRM dealera — `sf-kit pojazdy <serwis>` (SF-751, 0.25.11).

v1.1.0 (29.12.2026) - APro Agents / arek-sf · SF-751 G4/G7: „stan na” w czasie polskim (tekst; JSON bez zmian, UTC),
  statusy w agregatach etykietami SF (`ETYKIETY_STATUSU`)
v1.0.0 (24.12.2026) - APro Agents / arek-sf · SF-751 (DEALER-77: asystent Jose czyta stok dealera kluczem Kita)

Czyta jedną trasę SF: `GET /api/v1/pojazdy/{serwis}` (kontrakt `docs/API-POJAZDY-STOK-SF751.md` w repo SF). Dane z tabel
SF (odczyt CRM domyślnie co 30 min, pamięć odpowiedzi 5 min), bez VIN-u i danych klientów. Dostęp: członek Organizacji źródła stoku albo
Organizacji, której właściciel udostępnił stok (stok dealera: zrodlo → dealer). Każdy inny przypadek SF zwraca 404,
taki sam jak dla nieznanego serwisu.
"""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

STATUSY = ("od_reki", "w_drodze", "rezerwacja", "wszystkie")
LIMIT_MIN, LIMIT_MAX = 1, 500
_STATUS_PO_LUDZKU = {"od_reki": "od ręki", "w_drodze": "w drodze", "rezerwacja": "rezerwacja"}
#: Etykiety statusu jak w SF (`modules/zrodla/pojazdy.py` ETYKIETY_STATUSU), po kluczach API trasy
#: (`stok.py` STATUSY: od_reki=available, w_drodze=w_drodze, rezerwacja=booked). `ordered` („Zamówiony”) trasa pomija.
ETYKIETY_STATUSU = {"od_reki": "Dostępny od ręki", "w_drodze": "W drodze do salonu", "rezerwacja": "Zarezerwowany"}


class ZleWejscie(ValueError):
    """Złe argumenty — kod 2, bez żądania do SF."""


def parametry(*, status: list[str] | None, model: str | None, salon: str | None, rocznik: int | None,
              paliwo: str | None, cena_do: float | None, limit: int, strona: int, agregaty: bool) -> dict:
    """Argumenty CLI → parametry zapytania. Sprawdzane w Kicie, zanim pójdzie żądanie (te same granice co SF)."""
    st = [x.strip() for w in (status or []) for x in w.split(",") if x.strip()]
    zle = [x for x in st if x not in STATUSY]
    if zle:
        raise ZleWejscie(f"--status: nieznane {', '.join(zle)}. Dozwolone: {', '.join(STATUSY)}.")
    if not LIMIT_MIN <= limit <= LIMIT_MAX:
        raise ZleWejscie(f"--limit: od {LIMIT_MIN} do {LIMIT_MAX}.")
    if strona < 1:
        raise ZleWejscie("--strona: od 1.")
    if cena_do is not None and cena_do < 0:
        raise ZleWejscie("--cena-do nie może być ujemna.")
    p: dict = {"limit": limit, "strona": strona, "agregaty": "tak" if agregaty else "nie"}
    if st:
        p["status"] = ",".join(st)
    for klucz, wartosc in (("model", model), ("salon", salon), ("rocznik", rocznik), ("paliwo", paliwo),
                           ("cena_do", cena_do)):
        if wartosc not in (None, ""):
            p[klucz] = wartosc
    return p


def _kwota(w) -> str:
    if w is None:
        return "—"
    return f"{float(w):,.0f} zł".replace(",", " ")


def linia_auta(p: dict) -> str:
    cena = _kwota(p.get("cena_aktualna"))
    if p.get("rabat"):
        cena += f" (katalog {_kwota(p.get('cena_katalogowa'))})"
    czesci = [f"{p.get('model') or '—'} {p.get('wersja') or ''}".strip(), p.get("kolor"), p.get("paliwo"),
              str(p.get("rok_modelowy") or "") or None, _STATUS_PO_LUDZKU.get(p.get("status"), p.get("status")),
              p.get("salon"), cena]
    return "  · " + " · ".join(c for c in czesci if c) + f"  [{p.get('id', '')[:8]}]"


def _etykieta(status) -> str:
    return ETYKIETY_STATUSU.get(status, str(status))


def czas_polski(iso: str | None) -> str | None:
    """`stan_na` z SF (ISO, UTC) → „29.12.2026 18:05” w czasie polskim (Europe/Warsaw), bez sekund.

    Czas bez strefy traktujemy jak UTC (tak zapisuje SF). Nieczytelny napis wraca bez zmian, a brak bazy stref czasu
    (Windows bez `tzdata`) daje czas UTC z dopiskiem — lepiej jawnie UTC niż po cichu zła godzina."""
    if not iso:
        return None
    try:
        czas = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return str(iso)
    if czas.tzinfo is None:
        czas = czas.replace(tzinfo=timezone.utc)
    try:
        return czas.astimezone(ZoneInfo("Europe/Warsaw")).strftime("%d.%m.%Y %H:%M")
    except ZoneInfoNotFoundError:
        return czas.astimezone(timezone.utc).strftime("%d.%m.%Y %H:%M UTC")


def linie_agregatow(a: dict) -> list[str]:
    out = ["Modele (razem · od ręki · w drodze · rezerwacja · cena od–do):"]
    for m in a.get("model_status") or []:
        out.append(f"  {m['model']}: {m['razem']} · {m['od_reki']} · {m['w_drodze']} · {m['rezerwacja']} · "
                   f"{_kwota(m.get('cena_od'))}–{_kwota(m.get('cena_do'))}")
    for tytul, klucz in (("Status", "status"), ("Rocznik", "rocznik"), ("Paliwo", "paliwo")):
        pozycje = a.get(klucz) or []
        if pozycje:
            nazwa = _etykieta if klucz == "status" else str
            out.append(f"{tytul}: " + ", ".join(f"{nazwa(z['klucz'])} {z['ile']}" for z in pozycje))
    salony = a.get("salon_status") or []
    if salony:
        out.append("Salony:")
        for z in salony:
            # SF oddaje też `salon` i `status` osobno; `klucz` („salon · od_reki”) zostaje na wypadek starszej odpowiedzi.
            opis = f"{z['salon']} · {_etykieta(z['status'])}" if z.get("salon") and z.get("status") else z["klucz"]
            out.append(f"  {opis}: {z['ile']}")
    out.append(f"Z ceną ofertową: {a.get('z_cena_oferta', 0)}")
    return out


def naglowek(odp: dict) -> str:
    stan = czas_polski(odp.get("stan_na")) or "brak udanego odczytu"
    uwaga = "  ⚠ DANE NIEAKTUALNE (brak odczytu CRM od 30 min)" if odp.get("nieaktualne") else ""
    return f"Stok {odp.get('serwis')}: {odp.get('razem', 0)} aut · stan na {stan}{uwaga}"

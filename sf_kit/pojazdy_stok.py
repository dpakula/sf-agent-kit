"""Stok aut z CRM dealera — `sf-kit pojazdy <serwis>` (SF-751, 0.25.11).

v1.0.0 (24.12.2026) - APro Agents / arek-sf · SF-751 (AUTERA-77: asystent Jose czyta stok dealera kluczem Kita)

Czyta jedną trasę SF: `GET /api/v1/pojazdy/{serwis}` (kontrakt `docs/API-POJAZDY-STOK-SF751.md` w repo SF). Dane z tabel
SF (kolektor CRM co ok. 1 h, pamięć 5 min), bez VIN-u i danych klientów. Dostęp: członek Organizacji źródła stoku albo
Organizacji, której właściciel udostępnił stok (stok dealera: fixforum → autera). Każdy inny przypadek SF zwraca 404,
taki sam jak dla nieznanego serwisu.
"""
from __future__ import annotations

STATUSY = ("od_reki", "w_drodze", "rezerwacja", "wszystkie")
LIMIT_MIN, LIMIT_MAX = 1, 500
_STATUS_PO_LUDZKU = {"od_reki": "od ręki", "w_drodze": "w drodze", "rezerwacja": "rezerwacja"}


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


def linie_agregatow(a: dict) -> list[str]:
    out = ["Modele (razem · od ręki · w drodze · rezerwacja · cena od–do):"]
    for m in a.get("model_status") or []:
        out.append(f"  {m['model']}: {m['razem']} · {m['od_reki']} · {m['w_drodze']} · {m['rezerwacja']} · "
                   f"{_kwota(m.get('cena_od'))}–{_kwota(m.get('cena_do'))}")
    for tytul, klucz in (("Status", "status"), ("Rocznik", "rocznik"), ("Paliwo", "paliwo")):
        pozycje = a.get(klucz) or []
        if pozycje:
            out.append(f"{tytul}: " + ", ".join(f"{z['klucz']} {z['ile']}" for z in pozycje))
    salony = a.get("salon_status") or []
    if salony:
        out.append("Salony:")
        out.extend(f"  {z['klucz']}: {z['ile']}" for z in salony)
    out.append(f"Z ceną ofertową: {a.get('z_cena_oferta', 0)}")
    return out


def naglowek(odp: dict) -> str:
    stan = odp.get("stan_na") or "brak udanego odczytu"
    uwaga = "  ⚠ DANE NIEAKTUALNE (brak odczytu CRM od 30 min)" if odp.get("nieaktualne") else ""
    return f"Stok {odp.get('serwis')}: {odp.get('razem', 0)} aut · stan na {stan}{uwaga}"

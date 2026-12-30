"""Historia sprawy — `sf-kit sprawa <sprawa> --historia` (ADVERTPR-1777, luka pokrycia: historia sprawy).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

Źródło: `GET /tickets/{id}/historia-statusow` (SF-365, PROD; uprawnienie `tickets:read`). SF składa odcinki statusów
z czasem trwania, zmiany statusu (kto, skąd) i wykonawców (bieżący, zmiany, czas przypisania) z wpisów dziennika
WIDOCZNYCH dla klucza (`status_change` i `field_change` pola `przypisani`/`assigned_to`).

PUŁAPKA, którą Kit mówi wprost: SF liczy historię z jednego przebiegu dziennika z sufitem odczytu. Na sprawie obciętej
(licznik dziennika: `obcieto: true`, `okno_od`) zmiany sprzed okna NIE wchodzą — pierwszy odcinek zaczyna się wtedy
od założenia sprawy, a jego status bywa fałszywy (np. 1601: „in_progress od 10.12”, zmian 0, okno od 25.12). Sama
odpowiedź historii tego nie sygnalizuje, więc Kit dokłada jedno żądanie licznika (`entries?limit=1`).
Bez sieci: tylko formatowanie i ostrzeżenie (testowalne na atrapach).
"""
from __future__ import annotations

from datetime import datetime


def czas(sekundy) -> str:
    """Czas trwania po ludzku: `45 s`, `12 min`, `3 h 5 min`, `8 d 5 h`. Zła wartość = `?`."""
    try:
        s = int(sekundy)
    except (TypeError, ValueError):
        return "?"
    if s < 60:
        return f"{max(s, 0)} s"
    if s < 3600:
        return f"{s // 60} min"
    if s < 86400:
        h, m = divmod(s // 60, 60)
        return f"{h} h" + (f" {m} min" if m else "")
    d, h = divmod(s // 3600, 24)
    return f"{d} d" + (f" {h} h" if h else "")


def _kiedy(iso) -> str:
    """`2026-12-22T10:02:00+00:00` → `22.12.2026 11:02` w strefie maszyny; brak = `teraz`; zły zapis = surowy."""
    if not iso:
        return "teraz"
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone().strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return str(iso)[:16]


def ostrzezenie_okna(licznik: dict | None) -> str | None:
    """Zdanie, gdy dziennik sprawy jest obcięty (`obcieto: true`) — historia sięga tylko okna SF; inaczej None."""
    lic = licznik if isinstance(licznik, dict) else {}
    if lic.get("obcieto") is not True:
        return None
    return (f"⚠ Historia sięga tylko okna dziennika SF (od {_kiedy(lic.get('okno_od'))}; sprawa ma "
            f"{lic.get('razem', '?')} pozycji, w oknie {lic.get('w_oknie', '?')}). Zmiany statusu i wykonawców sprzed "
            f"okna nie są policzone, a pierwszy odcinek zaczyna się od założenia sprawy — jego status może być nieprawdziwy.")


def linie(h: dict, *, numer: str = "", licznik: dict | None = None) -> list[str]:
    """Tekst historii dla człowieka: odcinki, czas w statusach, zmiany statusu, wykonawcy, ostrzeżenie okna."""
    wynik = [f"Historia sprawy {numer or h.get('sprawa_id') or ''}".rstrip()
             + f" · status: {h.get('status_biezacy') or '?'} · od {_kiedy(h.get('od'))}"]
    ostrz = ostrzezenie_okna(licznik)
    if ostrz:
        wynik.append(ostrz)
    odcinki = [o for o in h.get("statusy") or [] if isinstance(o, dict)]
    wynik.append("Odcinki statusów:")
    for o in odcinki:
        wynik.append(f"  {str(o.get('status') or '?'):<12} {_kiedy(o.get('od'))} → {_kiedy(o.get('do'))}  "
                     f"{czas(o.get('sekundy'))}{'  (bieżący)' if o.get('biezacy') else ''}")
    if not odcinki:
        wynik.append("  (brak)")
    suma = h.get("czas_w_statusach") if isinstance(h.get("czas_w_statusach"), dict) else {}
    if suma:
        wynik.append("Czas w statusach: " + " · ".join(
            f"{st} {czas(s)}" for st, s in sorted(suma.items(), key=lambda kv: -(kv[1] or 0))))
    zmiany = [z for z in h.get("zmiany_statusu") or [] if isinstance(z, dict)]
    wynik.append(f"Zmiany statusu ({len(zmiany)}):")
    for z in zmiany:
        dopiski = "".join(f"  · {z[pole]}" for pole in ("kto", "zrodlo") if z.get(pole))
        wynik.append(f"  {_kiedy(z.get('kiedy'))}  {z.get('z') or '?'} → {z.get('na') or '?'}{dopiski}")
    wyk = h.get("wykonawcy") if isinstance(h.get("wykonawcy"), dict) else {}
    biezacy = [b.get("nazwa") or b.get("user_id") for b in wyk.get("biezacy") or [] if isinstance(b, dict)]
    wynik.append(f"Wykonawcy teraz: {', '.join(str(b) for b in biezacy) or '—'}")
    for z in [z for z in wyk.get("zmiany") or [] if isinstance(z, dict)]:
        wynik.append(f"  {_kiedy(z.get('kiedy'))}  {z.get('akcja') or '?'}: {z.get('nazwa') or z.get('user_id') or '?'}"
                     + (f"  · {z['kto']}" if z.get("kto") else ""))
    czasy = [c for c in wyk.get("czas_przypisania") or [] if isinstance(c, dict)]
    if czasy:
        wynik.append("Czas przypisania: " + " · ".join(
            f"{c.get('nazwa') or c.get('user_id')} {czas(c.get('sekundy'))}"
            + (" (sprzed rejestru)" if c.get("przed_rejestrem") else "") for c in czasy))
    if h.get("ukryte_wpisy"):
        wynik.append(f"(ponad poziom Twojego klucza: {h['ukryte_wpisy']} wpisów — mogą zawierać zmiany, których tu nie ma)")
    return wynik

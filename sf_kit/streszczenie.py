"""Streszczenie sprawy — `sf-kit sprawa <sprawa> --streszczenie` (ADVERTPR-1777 #4; tylko na jawne polecenie).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

Źródło: `GET /tickets/{id}/ai/recap?zakres=krotki|szeroki|wglad` (PROD; `tickets:read`). Trasa NIE woła modelu — oddaje
zapisany skrót, a gdy go brak albo jest nieaktualny, ZLECA przeliczenie (`state: liczy_sie`; koszt AI po stronie SF
ponosi to zlecenie). Dlatego Kit woła ją wyłącznie na jawne `--streszczenie` (decyzja koordynatora 30.12): nigdy
w `nastepne`, ramce kontekstu ani workerze. Ponawianie GET w oczekiwaniu na wynik nie zleca drugiego przeliczenia,
dopóki treść sprawy się nie zmieni (nowy wpis w trakcie = SF zleca przeliczenie nowej treści — bramka 2915e3f2).

Stany (`RecapOut.state`): `gotowy` · `liczy_sie` (`recap_md` bywa poprzednim skrótem z `stale: true`) · `blad` ·
`wylaczony` (Organizacja bez modułu Magic AI) · `brak_dostawcy` · `czeka_na_migracje`. Wariant `internal`/`public`
wybiera SF według poziomu czytającego. Bez sieci: tylko decyzja „czekać dalej?” i tekst.
"""
from __future__ import annotations

from datetime import datetime

ZAKRESY = ("krotki", "szeroki", "wglad")
#: Co ile sekund pytamy ponownie, gdy skrót się liczy (GET nie zleca kolejnego przeliczenia).
ODSTEP_S = 5
CZEKAJ_DOMYSLNIE_S = 60

_STANY = {
    "wylaczony": "Organizacja nie ma modułu Magic AI — streszczenie niedostępne.",
    "brak_dostawcy": "Ta instalacja SF nie ma dostawcy AI — streszczenie niedostępne.",
    "czeka_na_migracje": "SF nie ma jeszcze migracji skrótów spraw — streszczenie niedostępne.",
    "blad": "Model nie oddał skrótu po kilku próbach",
}


def czekac(odp: dict) -> bool:
    """Czy jest na co czekać: tylko `liczy_sie`."""
    return (odp or {}).get("state") == "liczy_sie"


def kod(odp: dict) -> int:
    """0 = jest skrót do pokazania (gotowy albo poprzedni przy przeliczaniu), 3 = liczy się bez skrótu, 1 = niedostępne."""
    stan = (odp or {}).get("state")
    if stan == "gotowy" or (stan == "liczy_sie" and odp.get("recap_md")):
        return 0
    return 3 if stan == "liczy_sie" else 1


def _kiedy(iso) -> str:
    try:
        return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone().strftime("%d.%m.%Y %H:%M")
    except (TypeError, ValueError):
        return "?"


def linie(odp: dict, *, numer: str = "", czekano_s: int = 0) -> list[str]:
    """Tekst dla człowieka: nagłówek (wariant, zakres, kiedy), skrót albo zdanie o stanie."""
    odp = odp or {}
    stan = odp.get("state") or "?"
    glowa = (f"Streszczenie sprawy {numer}".rstrip() + f" · {odp.get('zakres') or '?'} · wariant {odp.get('visibility') or '?'}")
    if odp.get("generated_at"):
        glowa += f" · z {_kiedy(odp['generated_at'])}"
    wynik = [glowa]
    if stan == "blad":
        wynik.append(f"{_STANY['blad']}" + (f" ({odp['blad_klasa']})" if odp.get("blad_klasa") else "") + ".")
    elif stan in _STANY:
        wynik.append(_STANY[stan])
    if odp.get("recap_md") and stan in ("gotowy", "liczy_sie", "blad"):
        if stan != "gotowy" or odp.get("stale"):
            wynik.append("(poprzedni skrót — SF liczy nowy; może nie obejmować ostatnich wpisów)")
        wynik += ["", str(odp["recap_md"]).strip()]
    elif stan == "liczy_sie":
        wynik.append(f"SF liczy skrót{f' (czekałem {czekano_s} s)' if czekano_s else ''} — ponów za chwilę: "
                     f"to samo polecenie (bez nowych wpisów kolejne zapytanie nie zleca drugiego przeliczenia).")
    wynik.append("(skrót z modelu AI — fakty i decyzje sprawdzaj na osi: sf-kit os <sprawa>)")
    return wynik

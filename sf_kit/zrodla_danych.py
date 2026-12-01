"""Źródła danych (reklamy, feedy, serwisy) — logika bez sieci dla `sf-kit zrodla` (SF-608, FM-118).

v1.0.0 (01.12.2026) - APro Agents / borys-sf

Polecenie czyta rejestr źródeł Organizacji (`GET /zrodla`) i na każde wskazane źródło CZTERY istniejące trasy:

- `GET /zrodla/{id}/kampanie?dni=`  — kampanie z Mety obok leadów SF dopasowanych po UTM (kontrakt §17),
- `GET /zrodla/{id}/dane?dni=`      — szereg dzienny i rozbicie na zasoby (kontrakt §11),
- `GET /zrodla/{id}/podzial?dni=`   — kampania → zestaw → reklama z historią dzienną (kontrakt §16),
- `GET /zrodla/{id}/przebiegi`      — przebiegi pobrań (dlaczego wykres ma dziurę).

Tylko odczyt. Trasy nie oddają treści leadów (same liczby). Z wyniku wypada to, co może wskazać osobę:
`created_by` (kto podpiął), `konto_maska` i `konto` (nazwa konta reklamowego bywa imieniem i nazwiskiem właściciela),
a adresy e-mail są wycinane z całości (`pomiar_stron.bez_adresow`). Identyfikatory kampanii zostają: to po nich
leady SF i pomiar stron (`utm_campaign`) łączą się z kampanią.
"""
from __future__ import annotations

import urllib.parse

from .pomiar_stron import ZleWejscie, bez_adresow

WERSJA_KSZTALTU = "zrodla-1.0.0"
CZESCI = ("kampanie", "dane", "podzial", "przebiegi")
#: `podglad.SUFIT_DNI` / `DOMYSLNE_DNI` po stronie SF.
MAKS_DNI = 90
DNI_DOMYSLNIE = 14
#: Pola, które mogą wskazać osobę — nie wychodzą z Kita na żadnym poziomie wyniku.
_POLA_OSOBY = frozenset({"created_by", "konto_maska", "konto"})


def bez_osob(wartosc):
    """Kopia bez pól wskazujących osobę (`_POLA_OSOBY`) i bez adresów e-mail — rekurencyjnie."""
    if isinstance(wartosc, dict):
        wartosc = {k: bez_osob(v) for k, v in wartosc.items() if k not in _POLA_OSOBY}
    elif isinstance(wartosc, list):
        wartosc = [bez_osob(v) for v in wartosc]
    return bez_adresow(wartosc)


def dni(tekst) -> int:
    """`--dni` 1–90 (sufit trasy). Brak = 14 jak panel. Zła wartość = ZleWejscie przed zapytaniem."""
    if tekst in (None, ""):
        return DNI_DOMYSLNIE
    try:
        n = int(tekst)
    except (TypeError, ValueError):
        raise ZleWejscie(f"--dni to liczba dni 1–{MAKS_DNI}, np. --dni 30") from None
    if not 1 <= n <= MAKS_DNI:
        raise ZleWejscie(f"--dni 1–{MAKS_DNI} (SF trzyma podgląd najwyżej {MAKS_DNI} dni)")
    return n


def czesci(tekst: str | None) -> tuple[str, ...]:
    """`--czesci kampanie,dane` → kolejność z CZESCI. Brak = wszystkie. Nieznana = ZleWejscie z listą."""
    if not tekst:
        return CZESCI
    wybrane = {c.strip().lower() for c in tekst.split(",") if c.strip()}
    zle = sorted(wybrane - set(CZESCI))
    if zle or not wybrane:
        raise ZleWejscie(f"nieznane części: {', '.join(zle) or '(puste)'}; dozwolone: {', '.join(CZESCI)}")
    return tuple(c for c in CZESCI if c in wybrane)


def wybierz_zrodla(zrodla: list[dict], wskazane: list[str], *, provider: str | None = None) -> tuple[list[dict], list[str]]:
    """Źródła po id albo DOKŁADNEJ nazwie (bez wielkości liter), w kolejności wskazań, bez dubli.

    `provider` zawęża (np. `meta`): bez wskazań = wszystkie źródła tego dostawcy. Fragment nazwy nie wystarcza.
    """
    pula = [z for z in zrodla if not provider or str(z.get("provider") or "").lower() == provider.lower()]
    if not wskazane:
        return pula, []
    trafione, brak, widziane = [], [], set()
    for w in wskazane:
        szukane = (w or "").strip().lower()
        if not szukane:
            continue
        pasujace = [z for z in pula if str(z.get("id", "")).lower() == szukane
                    or str(z.get("nazwa") or "").strip().lower() == szukane]
        if not pasujace:
            brak.append(w.strip())
        for z in pasujace:
            if str(z["id"]) not in widziane:
                widziane.add(str(z["id"]))
                trafione.append(z)
    return trafione, brak


def sciezki(source_id: str, n_dni: int) -> dict[str, str]:
    """Ścieżki tras (bez `/api/v1/`) — jedno miejsce dla klienta i testu."""
    sid = urllib.parse.quote(str(source_id), safe="")
    q = urllib.parse.urlencode({"dni": n_dni})
    return {"kampanie": f"zrodla/{sid}/kampanie?{q}", "dane": f"zrodla/{sid}/dane?{q}",
            "podzial": f"zrodla/{sid}/podzial?{q}", "przebiegi": f"zrodla/{sid}/przebiegi"}


def uwaga_bledu(czesc: str, kod) -> str:
    if kod == 403:
        return f"{czesc}: brak uprawnienia (403) — klucz nie ma dostępu do modułu Źródła w tej Organizacji"
    if kod == 404:
        return f"{czesc}: 404 — źródła nie ma w tej Organizacji"
    if kod == 503:
        return f"{czesc}: moduł Źródła nie jest gotowy w tej Organizacji (503)"
    return f"{czesc}: błąd {kod}"


def pozycja(zrodlo: dict, dane: dict) -> dict:
    """Wpis `zrodla[]`: opis źródła z rejestru (bez pól osoby) + odczytane części (dane albo `{"_blad": kod}`)."""
    return {**bez_osob(zrodlo), **{c: bez_osob(v) for c, v in dane.items()}}


def wynik(*, zebrano: str, n_dni: int, zrodla: list[dict], uwagi: list[str], organizacja: str = "",
          wersja_kita: str = "") -> dict:
    return {"wersja": WERSJA_KSZTALTU, "zrodlo": f"sf-kit {wersja_kita}".strip(), "organizacja": organizacja or None,
            "zebrano": zebrano, "dni": n_dni, "zrodla": zrodla, "uwagi": list(uwagi)}


def wiersz_rejestru(z: dict) -> str:
    """Jedna linia listy źródeł (bez argumentu)."""
    return (f"{z.get('provider') or '?'}\t{z.get('status') or '?'}\t{z.get('nazwa') or ''}\t{z.get('id')}"
            + ("" if z.get("enabled", True) else "\t(wyłączone)"))


def _liczba(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")
    return str(v)


def linie_podsumowania(z: dict) -> list[str]:
    """Kilka linii o jednym źródle do terminala. Szczegóły w `--json`."""
    linie = [f"{z.get('nazwa')}  ({z.get('provider')}, {z.get('status')}, id {z.get('id')})"]
    ka = z.get("kampanie")
    if isinstance(ka, dict):
        if "_blad" in ka:
            linie.append(f"  kampanie: niedostępne ({ka['_blad']})")
        else:
            lista = ka.get("kampanie") or []
            koszt = sum(float(k.get("koszt") or 0) for k in lista)
            linie.append(f"  kampanie: {len(lista)} · koszt {_liczba(round(koszt, 2))} · leady SF {ka.get('leady_sf_razem', 0)}"
                         f" (dopasowane {ka.get('leady_sf_dopasowane', 0)})"
                         + (f" · powód: {ka['powod']}" if ka.get("powod") else ""))
            for k in lista[:5]:
                linie.append(f"    {k.get('nazwa') or k.get('id')}: koszt {_liczba(k.get('koszt'))} · kliknięcia "
                             f"{_liczba(k.get('klikniecia'))} · leady Meta {_liczba(k.get('leady_meta'))} · leady SF "
                             f"{k.get('leady_sf', 0)}")
            if len(lista) > 5:
                linie.append(f"    … i {len(lista) - 5} więcej (--json)")
    da = z.get("dane")
    if isinstance(da, dict):
        if "_blad" in da:
            linie.append(f"  dane: niedostępne ({da['_blad']})")
        else:
            ze_suma = [m for m in (da.get("metryki") or []) if m.get("suma") is not None]
            sumy = ", ".join(f"{m.get('etykieta') or m.get('kod')} {_liczba(m.get('suma'))}" for m in ze_suma[:6])
            if len(ze_suma) > 6:
                sumy += f" … (+{len(ze_suma) - 6} metryk w --json)"
            linie.append(f"  dane: {len(da.get('dni') or [])} dni" + (f" — {sumy}" if sumy else "")
                         + (f" · powód: {da['powod']}" if da.get("powod") else ""))
    po = z.get("podzial")
    if isinstance(po, dict):
        if "_blad" in po:
            linie.append(f"  podział: niedostępny ({po['_blad']})")
        else:
            kamp = po.get("kampanie") or []
            zest = sum(len(k.get("zestawy") or []) for k in kamp)
            rekl = sum(len(s.get("reklamy") or []) for k in kamp for s in (k.get("zestawy") or []))
            linie.append(f"  podział: {len(kamp)} kampanii · {zest} zestawów · {rekl} reklam"
                         + (f" · powód: {po['powod']}" if po.get("powod") else ""))
    pr = z.get("przebiegi")
    if isinstance(pr, dict):
        if "_blad" in pr:
            linie.append(f"  przebiegi: niedostępne ({pr['_blad']})")
        else:
            poz = pr.get("pozycje") or []
            ost = poz[0] if poz else {}
            linie.append(f"  przebiegi: {len(poz)}" + (f" — ostatni {str(ost.get('started_at') or '')[:16]} "
                                                       f"{ost.get('status')}" + (f" ({ost['blad']})" if ost.get("blad") else "")
                                                       if poz else ""))
    return linie


__all__ = ["ZleWejscie", "bez_osob", "dni", "czesci", "wybierz_zrodla", "sciezki", "uwaga_bledu",
           "pozycja", "wynik", "wiersz_rejestru", "linie_podsumowania", "CZESCI", "WERSJA_KSZTALTU"]

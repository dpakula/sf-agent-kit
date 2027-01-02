"""Kontrola linków do SalesForge w tekście (SF-798 objaw, SF-580 zasada: linki wydaje wyłącznie SalesForge).

v1.0.0 (02.01.2027) - APro Agents / ireneusz-localhost

TO JEST KONTROLA ISTNIENIA, NIE GENERATOR. Kit nie składa adresów ze wzoru (SF-580): poprawny link da API linków SF
(`/api/v1/linki`, etap L6 — po wgraniu trasy). Tu tylko sprawdzamy adresy `…/tickets/…`, które ktoś wkleił:
host = baza Kita (inna domena = błąd), bez `?q=`, uuid sprawy (36 znaków) i sprawa istnieje, `?org=` obecne i równe
Organizacji sprawy (uuid albo jej slug), `#wpis-` = pełny uuid istniejącego WPISU tej sprawy — nie id bloku osi
(`id` w `sf-kit os --json`; z id bloku strona otwiera sprawę na opisie: 02.01.2027 i 01.12.2026).
Przy błędzie wynik niesie właściwe identyfikatory (`wpis_id`, `org_sprawy`), nie gotowy adres.
SF niedostępny = `sprawdzone: False` (hak przepuszcza z wpisem w śladzie — nie blokuje pracy).
"""
from __future__ import annotations

import re
from urllib.parse import parse_qs, urlsplit

UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
#: Adresy, które WYGLĄDAJĄ na SalesForge: ścieżka `/tickets/…` na dowolnym hoście z „forge” w nazwie albo na hoście bazy.
#: Kotwice strony sprawy, które SalesForge obsługuje obok `#wpis-` (tłumacz starych linków SF-580 L5).
KOTWICE_SPRAWY = re.compile(r"^(zalaczniki|pelny-opis|zalacznik-[0-9a-fA-F-]{36}|box-[0-9a-fA-F-]{36}|blok-\d{1,9})$")
ADRES = re.compile(r"https?://[^\s/<>\"'`)\]]+/tickets/[^\s<>\"'`)\]]*", re.I)


def adresy(tekst: str, baza: str) -> list[str]:
    host_bazy = (urlsplit(baza).hostname or "").lower()
    wynik = []
    for m in ADRES.finditer(tekst or ""):
        adres = m.group(0).rstrip(".,;:!?")
        host = (urlsplit(adres).hostname or "").lower()
        if host == host_bazy or "forge" in host:
            wynik.append(adres)
    return list(dict.fromkeys(wynik))


def _org_uuid(klient, org: str) -> str | None:
    """Uuid Organizacji ze slugu albo uuid (z tożsamości klucza); None = nieznana."""
    if UUID.match(org or ""):
        return org.lower()
    try:
        from . import tozsamosc
        dane = getattr(klient, "tozsamosc_odpowiedz", None) or klient.kim_jestem()
        for o in getattr(tozsamosc.z_odpowiedzi(dane), "organizacje", []) or []:
            if getattr(o, "slug", None) == org:
                return str(getattr(o, "uuid", "") or "").lower() or None
    except Exception:                                          # noqa: BLE001
        pass
    return None


def sprawdz(klient, adres: str, *, baza: str, karta_sprawy, wpis_natywny) -> dict:
    """Jeden adres → `{adres, ok, sprawdzone, bledy, wlasciwe: {wpis_id?, org_sprawy?}}`.

    `karta_sprawy(klient, sprawa_id, org_uuid|None) -> dict` i `wpis_natywny(klient, sprawa_id, wskazanie) -> str`
    (id WPISU; rzuca, gdy nie ma) wstrzykuje CLI — tu sama logika, żeby dała się testować bez sieci."""
    from .api import BladAPI, BrakOdpowiedzi

    bledy, wlasciwe = [], {}
    czesci = urlsplit(adres)
    host_bazy = (urlsplit(baza).hostname or "").lower()
    if (czesci.hostname or "").lower() != host_bazy:
        bledy.append(f"obca albo stara domena „{czesci.hostname}” (poprawna: {host_bazy})")
    zapytanie = parse_qs(czesci.query)
    if "q" in zapytanie:
        bledy.append("parametr ?q= (wyszukiwanie) w linku do sprawy")
    sprawa = czesci.path.rstrip("/").rsplit("/tickets/", 1)[-1].split("/")[0]
    org = (zapytanie.get("org") or [""])[0]
    kotwica = czesci.fragment
    if not UUID.match(sprawa):
        bledy.append(f"identyfikator sprawy „{sprawa[:40]}” nie jest pełnym uuid (36 znaków)")
    if not org:
        bledy.append("brak ?org= (Organizacja sprawy) — przy kilku Organizacjach strona pokaże 404")
    if kotwica and not kotwica.startswith("wpis-") and not KOTWICE_SPRAWY.match(kotwica):
        bledy.append(f"nieznana kotwica #{kotwica[:30]} (wpis: #wpis-<id wpisu>)")
    if not UUID.match(sprawa):
        return {"adres": adres, "ok": False, "sprawdzone": True, "bledy": bledy, "wlasciwe": wlasciwe}
    try:
        karta = karta_sprawy(klient, sprawa, _org_uuid(klient, org) if org else None)
    except BrakOdpowiedzi as blad:
        return {"adres": adres, "ok": not bledy, "sprawdzone": False, "bledy": bledy,
                "uwaga": f"SF nie odpowiedział ({blad}) — istnienia sprawy i wpisu nie sprawdziłem", "wlasciwe": wlasciwe}
    except BladAPI as blad:
        if getattr(blad, "kod", None) not in (403, 404):       # 5xx, 429, 401, brak połączenia: awaria to nie „sprawy nie ma”
            return {"adres": adres, "ok": not bledy, "sprawdzone": False, "bledy": bledy, "wlasciwe": wlasciwe,
                    "uwaga": f"SF nie dał odpowiedzi o sprawie ({getattr(blad, 'kod', None) or 'brak połączenia'})"}
        bledy.append(f"sprawy {sprawa} nie ma albo nie masz do niej dostępu ({getattr(blad, 'kod', '?')})")
        return {"adres": adres, "ok": False, "sprawdzone": True, "bledy": bledy, "wlasciwe": wlasciwe}
    tenant = str(karta.get("tenant_id") or "").lower()
    if org and tenant and _org_uuid(klient, org) not in (tenant,):
        bledy.append(f"?org={org} to nie Organizacja tej sprawy ({tenant})")
    if tenant:
        wlasciwe["org_sprawy"] = tenant
    if kotwica.startswith("wpis-"):
        wskazanie = kotwica[len("wpis-"):]
        try:
            natywny = str(wpis_natywny(klient, sprawa, wskazanie))
        except BrakOdpowiedzi as blad:
            return {"adres": adres, "ok": not bledy, "sprawdzone": False, "bledy": bledy, "wlasciwe": wlasciwe,
                    "uwaga": f"SF nie odpowiedział przy wpisie ({blad})"}
        except (BladAPI, ValueError, LookupError) as blad:
            if isinstance(blad, BladAPI) and getattr(blad, "kod", None) not in (403, 404):
                return {"adres": adres, "ok": not bledy, "sprawdzone": False, "bledy": bledy, "wlasciwe": wlasciwe,
                        "uwaga": f"SF nie dał odpowiedzi o wpisie ({getattr(blad, 'kod', None) or 'brak połączenia'})"}
            bledy.append(f"kotwica #wpis-{wskazanie[:36]} nie wskazuje wpisu tej sprawy ({blad})")
            natywny = None
        if natywny:
            if natywny.lower() != wskazanie.lower():
                bledy.append(f"kotwica #wpis-{wskazanie[:36]} to nie id WPISU (pewnie id bloku osi albo skrót) — "
                             f"wpis to {natywny}")
            wlasciwe["wpis_id"] = natywny
    if "blok" in zapytanie:
        blok = zapytanie["blok"][0]
        if not UUID.match(blok) and not blok.lstrip("#").isdigit():
            bledy.append(f"blok={blok[:20]} nie jest uuid ani numerem bloku")
    return {"adres": adres, "ok": not bledy, "sprawdzone": True, "bledy": bledy, "wlasciwe": wlasciwe}

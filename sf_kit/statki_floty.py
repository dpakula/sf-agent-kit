"""Flota w Kicie: statki, tory, fotele, zgłoszenie do pracy, decyzje dyspozytora (ADVERTPR-1506 E2 krok 3, kandydat 0.25).

v0.1 (02.12.2026) - APro Agents / borys-sf

Model (projekt v2.1, decyzje Damiana 02.12): statek jest procesorem swojego toru i sam typuje następne zadanie;
worker nie wybiera z kolejki, tylko ZGŁASZA SIĘ do pracy (`sf-kit nastepne`). Zapięty dostaje pracę swojego statku,
wolny idzie do dyspozytora (na start każdy przydział to blok decyzji do Damiana). Kit tylko zgłasza, czyta i wypisuje.

Do migracji E1 w SF trasy `/flota/*` oddają 503 (albo 404 poza Organizacjami floty) — wtedy `zglos()` zwraca None
i `nastepne` działa dokładnie jak w 0.23 (kolejka agenta).
"""
from __future__ import annotations

from .api import BladAPI

STANY_ZGLOSZENIA = ("przydzial", "czekaj", "brak_pracy", "na_pokladzie")

_POWODY = {
    "decyzja_u_damiana": "przydział czeka na decyzję (blok do Damiana)",
    "brak_kandydata": "żaden statek z Twoim miejscem nie czeka na załogę",
    "brak_dostepu": "statki czekają, ale nie masz dostępu do Organizacji ich zadań — dyspozytor to zgłosił",
    "statek_bez_zadania_dla_ciebie": "Twój statek nie ma teraz zadania dla Ciebie — czekasz na pokładzie",
    "brak_zadan": "Twój statek nie ma zadań — czekasz na pokładzie",
    "decyzja_nie_teraz": "decyzja: nie teraz",
    "zadanie_wziete_wczesniej": "jesteś na pokładzie, zadanie wziął ktoś wcześniej — następne dostaniesz w kolejnym obrocie",
}


def opisz_powod(powod: str | None) -> str:
    return _POWODY.get(powod or "", powod or "")


def zglos(klienci) -> tuple[dict, object] | None:
    """Zgłoszenie do pracy w PIERWSZEJ Organizacji floty, która odpowiada. `klienci` = [(org, klient), …].

    None = flota niedostępna wszędzie (404 poza Organizacjami floty, 503 przed migracją) → wołający robi jak 0.23.
    Inny błąd (401/403/500) nie jest „brakiem floty” — idzie dalej do wołającego.
    """
    for org, kl in klienci:
        zglos_ = getattr(kl, "flota_zglos", None)
        if zglos_ is None:              # klient bez floty (atrapa, starszy klient) = flota niedostępna
            continue
        try:
            return zglos_(), org
        except BladAPI as blad:
            if blad.kod in (404, 503):
                continue
            raise
    return None


#: ADVERTPR-1790: ile sekund worker trzyma odpowiedź „jaki mam tor” (jedno `GET /flota/statki` na kilka taktów).
PAMIEC_TORU_S = 300
_pamiec_toru: dict[str, tuple[float, tuple[str, str] | None]] = {}


def _tory_z_floty(klienci, slug: str) -> tuple[str, str] | None:
    """`(tory, źródło)` z `GET /flota/statki` albo None (floty nie ma, błąd, agent bez fotela na statku z torem).
    Pytamy KAŻDĄ Organizację (łatka bramki): `nastepne` bierze zadania ze wszystkich, a fotel bywa w drugiej — pierwsza
    flota bez fotela albo z odmową nie kończy szukania. Slug = ten z członkostwa danej Organizacji, bez niego z ustawień."""
    from . import kolejka
    tory, zrodla = [], []
    for org, kl in klienci:
        statki_ = getattr(kl, "flota_statki", None)
        if statki_ is None:
            continue
        try:
            sprawy = kolejka.tory_ze_statkow(statki_(), (getattr(org, "agent_slug", None) or "").strip() or slug)
        except Exception:                         # noqa: BLE001 — tor to podpowiedź kolejności, nie bramka (też 403/404/503)
            continue
        if sprawy:
            tory += [s for s in sprawy if s not in tory]
            zrodla.append(str(getattr(org, "slug", org)))
    return (", ".join(tory), f"flota SF ({', '.join(zrodla)})") if tory else None


def tory_agenta(klienci, slug: str, ustawienie: str = "", *, pamiec: bool = False) -> tuple[str, str]:
    """Tor agenta dla `nastepne` i workera (ADVERTPR-1790): `(tory, źródło)`; `("", "")` = brak toru.

    Kolejność źródeł (oba Kit już czyta, nowego nie ma):
      1. flota w SF — `GET /flota/statki`: sprawy torów statków, na których agent zajmuje fotel, ze wszystkich Organizacji
         (404/403/503 albo brak fotela = następna);
      2. ustawienie `tory` (tymczasowe, dopóki na PROD nie ma floty z torem statku).
    Odczyt floty nie zatrzymuje brania: każdy błąd = przejście do ustawienia (fail-open). `pamiec=True` (worker):
    odpowiedź FLOTY trzymana `PAMIEC_TORU_S` sekund na slug (demon nie pyta SF co takt); ustawienie czytane zawsze."""
    import time
    zapis = _pamiec_toru.get(slug) if pamiec else None
    if zapis and time.monotonic() - zapis[0] < PAMIEC_TORU_S:
        z_floty = zapis[1]
    else:
        z_floty = _tory_z_floty(klienci, slug)
        if pamiec:
            _pamiec_toru[slug] = (time.monotonic(), z_floty)
    if z_floty:
        return z_floty
    reczne = (ustawienie or "").strip()
    return (reczne, "ustawienie tory") if reczne.strip(" ,;") else ("", "")


def linia_statku(st: dict) -> str:
    l = st.get("liczniki") or {}
    biez = st.get("zadanie_biezace") or {}
    stan_zad = {"do_przyjecia": "zadanie do przyjęcia", "czeka_na_zaloge": "CZEKA NA ZAŁOGĘ"}.get(biez.get("stan"), "bezczynny")
    return (f"{st['znak']:<7} {st.get('stan', '?'):<10} {stan_zad:<22} "
            f"czekający {l.get('workerzy_czekajacy', 0)} · do przyjęcia {l.get('do_przyjecia', 0)} · "
            f"w kolejce {l.get('zakolejkowane', 0)} · presja {l.get('presja', 0)}")


def wypisz_statek(st: dict) -> list[str]:
    linie = [linia_statku(st)]
    tor = st.get("tor")
    linie.append(f"  tor: {tor['sprawa_id']} ({tor['stan']})" if tor else "  tor: — (statek bez toru)")
    for f in st.get("fotele") or []:
        kto = f.get("agent") or f.get("czlowiek") or "—"
        linie.append(f"  {f['miejsce']:<20} {f['stan']:<14} {kto}{'  (usługowy)' if f.get('uslugowy') else ''}")
    return linie


def wypisz_ja(ja: dict) -> list[str]:
    stan = {"zapiety": f"zapięty na {ja.get('zapiety_na')}", "w_locie": f"w locie na {(ja.get('lot') or {}).get('znak')}",
            "szuka_pracy": f"szuka pracy od {ja.get('zgloszony_od')}", "wolny": "wolny"}.get(ja.get("stan"), ja.get("stan"))
    rez = ", ".join(ja.get("rezerwacje") or []) or "—"
    return [f"{ja.get('slug')}: {stan}", f"  miejsca (rezerwacje): {rez}"]


def wypisz_decyzje(lista: list[dict]) -> list[str]:
    if not lista:
        return ["Brak decyzji."]
    out = []
    for d in lista:
        uz = d.get("uzasadnienie") or {}
        alt = ", ".join(uz.get("alternatywy") or []) or "—"
        out.append(f"#{d['id']:<5} {d.get('wynik'):<10} {d.get('rodzaj'):<14} {d.get('agent_slug') or '—':<16} "
                   f"→ {d.get('znak') or '—':<7} (tryb {d.get('tryb')}, polityka {d.get('polityka')}; alternatywy: {alt})")
    return out


# ── zadanie dla STATKU (ADVERTPR-1767, 0.25.9) ────────────────────────────────────────────────────────────────────
#: Znacznik w treści zadania statku — dosłownie ten, którego używa czujka kontrahentów (ADVERTPR-1601) i dyspozytor tica.
ZNACZNIK_STATKU = "adresat docelowy: statek {znak}"
#: Fotele, z których bierzemy adresata tymczasowego (`miejsce` = „rola:numer”, `stan` zajęty przez agenta).
_STANY_ZAJETE = ("zapiety", "zarezerwowany")


def oficer_statku(st: dict | None) -> str | None:
    """Slug agenta na fotelu oficera (najpierw zapięty, potem zarezerwowany, najniższy numer); None = brak oficera."""
    fotele = [f for f in (st or {}).get("fotele") or []
              if str(f.get("miejsce", "")).startswith("oficer:") and f.get("agent") and f.get("stan") in _STANY_ZAJETE]
    fotele.sort(key=lambda f: (_STANY_ZAJETE.index(f["stan"]), str(f.get("miejsce"))))
    return fotele[0]["agent"] if fotele else None


def znacznik_statku(tresc: str | None, znak: str, adresat: str) -> str:
    """Treść zadania z dopiskiem adresata docelowego (raz — drugi `zlec` z tą samą treścią nie dubluje dopisku)."""
    znacznik = ZNACZNIK_STATKU.format(znak=znak)
    tresc = (tresc or "").rstrip()
    if znacznik in tresc:
        return tresc
    dopisek = (f"{znacznik} (adresat tymczasowy w SF: {adresat} — SF nie przyjmuje jeszcze zadań bez wykonawcy, "
               f"ADVERTPR-1767; podjęcie obsługuje statek: dyspozytor rozdaje wolnym fotelom)")
    return f"{tresc}\n\n---\n{dopisek}" if tresc else dopisek


def brak_floty_404(org: str | None) -> str:
    """404 z `/flota/*`: SF nie zna tras floty w tej Organizacji. Nie zgadujemy, która z dwóch przyczyn."""
    gdzie = f"w Organizacji {org}" if org else "w tej Organizacji"
    return (f"SF nie ma tras floty (statki, fotele, tory — ADVERTPR-1506) {gdzie}: albo to nie jest Organizacja floty, "
            f"albo ta wersja SF nie ma jeszcze wgranej floty E1/E2.")


def bez_statku_w_sf(znak: str, powod: str) -> str:
    return (f"Nie znalazłem oficera statku {znak} w SF. {powod}\nZadania bez wykonawcy SF jeszcze nie przyjmuje "
            f"(luka ADVERTPR-1767 dla borys-sf). Dziś podaj adresata tymczasowego: "
            f"sf-kit zlec --statek {znak} --agent-slug <oficer statku> …")

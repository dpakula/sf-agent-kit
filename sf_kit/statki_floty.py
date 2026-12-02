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

"""Sprawdzenie formy wiadomości do klienta wobec profilu komunikacji (SF-622 E7, tor SF-4).

v1.0.0 (29.12.2026) - APro Agents / klaudiusz-general · SF-622 E7 (model v1.1 §3, kontrakt API v1.0 §6)

Kit NIE ocenia formy sam: jedna funkcja w SF (`POST /profile-komunikacji/sprawdz`, bez AI) porównuje szkic z profilem
rozstrzygniętym każdego adresata (para → osoba → Organizacja → domyślny platformy). Kit tylko pyta PRZED wysyłką
i stosuje wynik według trybu Organizacji:

  · `ok`           — wysyła bez słowa (przy osobie bez profilu: podpowiedź „zapytaj koordynatora”);
  · `ostrzezenie`  — drukuje uwagi z warstwą i podpowiedzią i WYSYŁA (tryb „ostrzeż”, od wdrożenia);
  · `odmowa`       — drukuje uwagi, NIC nie wysyła, kod wyjścia `KOD_ODMOWY` (tryb „odmów” per Organizacja, bramka B3).

Kiedy sprawdzenia nie da się zrobić, Kit mówi to wprost i wysyła (fail-open):
  · SF bez trasy `/sprawdz` (dziś PROD — wdrożenie E13): 404/405 albo 503 kodu E5 sprzed rewizji 622;
  · inny błąd SF (sieć, 5xx) — wiadomość ważniejsza niż ostrzeżenie; odmowę i tak egzekwuje dopiero B3.
Treść szkicu idzie tylko do SF (serwer jej nie zapisuje ani nie loguje — kontrakt §6) — Kit też jej nigdzie nie pisze.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .api import BladAPI, BrakTrasy

#: Kod wyjścia przy odmowie formy (tryb „odmów” Organizacji) — nic nie wyszło. 1/2/3 mają już znaczenie w tych poleceniach.
KOD_ODMOWY = 4

#: Warstwy, przy których osoba NIE ma własnego profilu (model §2.4: Kit pyta koordynatora o profil).
_BEZ_WLASNEGO = (None, "", "platforma", "organizacja")

_PRZED_E13 = ("Formy nie sprawdziłem: ten SF nie ma jeszcze sprawdzania profilu (SF-622, wdrożenie E13) — "
              "wysyłam bez sprawdzenia. Jak pisać do adresata: `sf-kit profil <adres>`.")


@dataclass
class Wynik:
    """Co Kit ma zrobić z wiadomością: `wolno` = wysłać; `linie` = komunikat dla piszącego (stderr)."""
    wolno: bool = True
    wynik: str | None = None            # ok | ostrzezenie | odmowa | None (nie sprawdzono)
    linie: list[str] = field(default_factory=list)
    bez_profilu: list[str] = field(default_factory=list)
    odpowiedz: dict | None = None

    def json(self) -> dict:
        """Dla `--json` — bez treści szkicu (jej tu nie ma), tylko werdykt i uwagi."""
        o = self.odpowiedz or {}
        return {"wynik": self.wynik, "tryb": o.get("tryb"), "dostep": o.get("dostep"), "uwagi": o.get("uwagi") or [],
                "bez_profilu": self.bez_profilu, "wyslano": self.wolno}


def adresaci_sprawy(obserwujacy: list[dict]) -> list[str]:
    """Adresy, do których SF wyśle wiadomość ze sprawy: obserwujący po stronie klienta (`kind = client`), z powiadomieniami.

    Zespół (`kind = team`) to my — nie sprawdzamy formy wobec siebie. Duplikaty i wielkość liter odpadają."""
    adresy: list[str] = []
    for o in obserwujacy or []:
        if not isinstance(o, dict) or (o.get("kind") or "client") == "team" or o.get("notify_on") == "none":
            continue
        a = (o.get("email") or "").strip().lower()
        if a and a not in adresy:
            adresy.append(a)
    return adresy


def _opis_uwagi(u: dict, wielu: bool) -> str:
    warstwa = u.get("warstwa") or "?"
    kto = f" · {u['odbiorca']}" if wielu and u.get("odbiorca") else ""
    tekst = f"  - [{u.get('kod') or '?'} · {warstwa}{kto}] {u.get('opis') or ''}".rstrip()
    if u.get("podpowiedz"):
        tekst += f" → {u['podpowiedz']}"
    return tekst


def ocen(odp: dict, odbiorcy: list[str]) -> Wynik:
    """Wynik `POST /sprawdz` → decyzja Kita i komunikat. Czysta funkcja (testy bez sieci)."""
    wynik = (odp or {}).get("wynik") or "ok"
    uwagi = list((odp or {}).get("uwagi") or [])
    w = Wynik(wolno=wynik != "odmowa", wynik=wynik, odpowiedz=odp)
    wielu = len(odbiorcy) > 1
    if wynik == "odmowa":
        w.linie.append("✗ Forma niezgodna z profilem komunikacji — Organizacja ma tryb „odmów”: NIC NIE WYSŁAŁEM.")
    elif wynik == "ostrzezenie":
        w.linie.append("UWAGA: forma niezgodna z profilem komunikacji (tryb „ostrzeż” — wysyłam mimo to):")
    w.linie += [_opis_uwagi(u, wielu) for u in uwagi] if wynik != "ok" else []
    if wynik == "odmowa":
        naglowek = next((u.get("podpowiedz") for u in uwagi if u.get("kod") == "naglowek" and u.get("podpowiedz")), None)
        w.linie.append("Popraw szkic" + (f" (zacznij od „{naglowek}”)" if naglowek else "")
                       + " i wyślij ponownie. Profil adresata: `sf-kit profil <adres>`.")
    if (odp or {}).get("dostep") == "brak":
        w.linie.append("UWAGA: brak dostępu do profili w tej Organizacji — sprawdziłem wg profilu domyślnego platformy "
                       "(profil adresata może istnieć, tylko go nie widzisz).")
        return w
    if not odbiorcy:
        w.linie.append("(Nie znam adresata wiadomości — sprawdziłem wg profilu Organizacji. Wskaż go: `--adresat ADRES`.)")
        return w
    profile = [p for p in ((odp or {}).get("profil") or {}).get("odbiorcy") or [] if isinstance(p, dict)]
    # Profil adresata po `email` z odpowiedzi; bez niego — po kolejności (serwer zachowuje kolejność `odbiorcy`).
    po_adresie = {(p.get("email") or "").strip().lower(): p for p in profile if p.get("email")}
    for i, adres in enumerate(odbiorcy):
        p = po_adresie.get(adres) or (profile[i] if i < len(profile) and not po_adresie else None)
        if not p or p.get("dostep") == "brak" or p.get("warstwa") not in _BEZ_WLASNEGO:
            continue
        w.bez_profilu.append(adres)
        w.linie.append(f"(Osoba {adres} nie ma własnego profilu komunikacji — piszesz wg warstwy "
                       f"{p.get('warstwa') or 'platforma'}. Zapytaj koordynatora o profil; ustawia: "
                       f"`sf-kit profil {adres} --naglowek \"…\"`.)")
    return w


def sprawdz(klient, tresc: str, odbiorcy: list[str], *, kanal: str | None = None, sprawa: str | None = None) -> Wynik:
    """`POST /sprawdz` przed wysyłką. Nadawca = konto klucza (serwer bierze je sam), więc para „ja × adresat” działa."""
    odbiorcy = list(dict.fromkeys(a.strip().lower() for a in odbiorcy if a and a.strip()))
    try:
        odp = klient.profil_sprawdz(tresc or "", odbiorcy, kanal=kanal, sprawa=sprawa)
    except BrakTrasy:
        return Wynik(linie=[f"({_PRZED_E13})"])
    except BladAPI as blad:
        return Wynik(linie=[f"UWAGA: nie sprawdziłem formy wiadomości ({blad}) — wysyłam bez sprawdzenia."])
    if not isinstance(odp, dict):
        return Wynik(linie=["UWAGA: SF nie zwrócił wyniku sprawdzenia formy — wysyłam bez sprawdzenia."])
    return ocen(odp, odbiorcy)

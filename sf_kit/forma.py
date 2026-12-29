"""Sprawdzenie formy wiadomości do klienta wobec profilu komunikacji (SF-622 E7, tor SF-4).

v1.1.0 (29.12.2026) - APro Agents / klaudiusz-general · SF-622 E7 r2 (bramka c0902608): 422 to nie awaria — błędny adres
        pomijam (ten sam wzorzec co E5), adresatów sprawdzam partiami po 20, 422 partii = adres po adresie; treść ponad
        50 000 znaków = sprawdzenie początku, a w trybie „odmów” czytelna odmowa; nic nie sprawdzone przez 422 = tryb
        Organizacji z `rozstrzygnij` („odmów” = nic nie wychodzi). `Wynik.powod` w `--json` (było samo `wynik: null`).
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
422 to NIE awaria, tylko nasz kształt (bramka c0902608): błędny adres odpada sam (reszta sprawdzona), za długa treść
albo 422 bez winnego adresu w trybie „odmów” = czytelna odmowa (`nie_sprawdzono`), w innym trybie — zdanie i wysyłka.
Treść szkicu idzie tylko do SF (serwer jej nie zapisuje ani nie loguje — kontrakt §6) — Kit też jej nigdzie nie pisze.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .api import BladAPI, BrakTrasy

#: Kod wyjścia przy odmowie formy (tryb „odmów” Organizacji) — nic nie wyszło. 1/2/3 mają już znaczenie w tych poleceniach.
KOD_ODMOWY = 4

#: Warstwy, przy których osoba NIE ma własnego profilu (model §2.4: Kit pyta koordynatora o profil).
_BEZ_WLASNEGO = (None, "", "platforma", "organizacja")

#: Granice `SprawdzIn` z E5 (`cf0d94f3`): ponad nie SF odrzuca całe sprawdzenie kodem 422.
LIMIT_ODBIORCOW = 20
LIMIT_TRESCI = 50_000
#: Ten sam wzorzec adresu co `schemas.normalizuj_email` w E5 (≤ 200 znaków) — adres spoza niego = 422 całej partii.
_ADRES = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_KOLEJNOSC = {"ok": 0, "ostrzezenie": 1, "odmowa": 2}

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
    #: Dlaczego `wynik` jest None albo niepełny (dla programu czytającego `--json`, który nie widzi stderr):
    #: przed_e13 · blad_sf · brak_wyniku · odrzucone (422) · za_dluga — None = sprawdzone w całości.
    powod: str | None = None
    pominiete: list[str] = field(default_factory=list)      # adresy, wobec których formy NIE sprawdzono

    def json(self) -> dict:
        """Dla `--json` — bez treści szkicu (jej tu nie ma), tylko werdykt i uwagi."""
        o = self.odpowiedz or {}
        return {"wynik": self.wynik, "powod": self.powod, "tryb": o.get("tryb"), "dostep": o.get("dostep"),
                "uwagi": o.get("uwagi") or [], "bez_profilu": self.bez_profilu, "pominiete": self.pominiete,
                "wyslano": self.wolno}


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


def poprawny_adres(adres: str) -> bool:
    """Czy SF przyjmie adres do sprawdzenia (wzorzec E5) — inaczej odrzuca całą partię kodem 422."""
    return bool(adres) and len(adres) <= 200 and bool(_ADRES.match(adres))


def polacz(odpowiedzi: list[dict]) -> dict:
    """Odpowiedzi kilku partii → jedna: najgorszy `wynik`, uwagi i profile adresatów po kolei, `dostep: brak` gdy
    choć jedna partia go miała. Tryb jest jeden na Organizację — z pierwszej odpowiedzi, która go podała."""
    if len(odpowiedzi) == 1:
        return odpowiedzi[0]
    wynik = max((o.get("wynik") or "ok" for o in odpowiedzi), key=lambda w: _KOLEJNOSC.get(w, 0))
    profil: dict = dict((odpowiedzi[0].get("profil") or {}))
    profil["odbiorcy"] = [p for o in odpowiedzi for p in ((o.get("profil") or {}).get("odbiorcy") or [])]
    return {"wynik": wynik, "tryb": next((o.get("tryb") for o in odpowiedzi if o.get("tryb")), None),
            "dostep": "brak" if any(o.get("dostep") == "brak" for o in odpowiedzi) else odpowiedzi[0].get("dostep"),
            "uwagi": [u for o in odpowiedzi for u in (o.get("uwagi") or [])], "profil": profil}


def tryb_organizacji(klient) -> str | None:
    """Tryb sprawdzania Organizacji z `GET /rozstrzygnij` (bez adresu = warstwa Organizacji; nigdy 403). None = nie wiem."""
    try:
        odp = klient.profil_rozstrzygnij(None)
    except BladAPI:
        return None
    return (odp or {}).get("tryb_sprawdzania") if isinstance(odp, dict) else None


def nie_sprawdzono(klient, przyczyna: str, *, powod: str, co_zrobic: str) -> Wynik:
    """Sprawdzenia nie dało się zrobić z przyczyny po NASZEJ stronie (422: kształt, limit, nieczytelny wpis).

    Tryb „odmów” Organizacji = czytelna odmowa (nic nie wychodzi, kod 4) — inaczej taki szkic omijałby odmowę.
    Tryb „ostrzeż”/„wyłącz” albo tryb nieznany (SF milczy) = jawne zdanie i wysyłka, jak przy braku trasy."""
    tryb = tryb_organizacji(klient)
    if tryb == "odmow":
        return Wynik(wolno=False, wynik=None, powod=powod, odpowiedz={"tryb": tryb},
                     linie=[f"✗ Formy nie sprawdziłem ({przyczyna}), a Organizacja ma tryb „odmów”: NIC NIE WYSŁAŁEM.",
                            co_zrobic])
    return Wynik(wynik=None, powod=powod, odpowiedz={"tryb": tryb} if tryb else None,
                 linie=[f"UWAGA: formy nie sprawdziłem ({przyczyna}) — wysyłam bez sprawdzenia."])


def _zapytaj(klient, tresc: str, partia: list[str], kanal, sprawa) -> dict:
    odp = klient.profil_sprawdz(tresc, partia, kanal=kanal, sprawa=sprawa)
    if not isinstance(odp, dict):
        raise _BrakWyniku()
    return odp


class _BrakWyniku(Exception):
    """SF odpowiedział 2xx, ale bez obiektu wyniku."""


def sprawdz(klient, tresc: str, odbiorcy: list[str], *, kanal: str | None = None, sprawa: str | None = None) -> Wynik:
    """`POST /sprawdz` przed wysyłką. Nadawca = konto klucza (serwer bierze je sam), więc para „ja × adresat” działa.

    Bramka c0902608: 422 to nie awaria. Błędny adres odpada przed siecią, adresaci idą partiami po `LIMIT_ODBIORCOW`,
    partia odrzucona 422 — adres po adresie (odrzucony adres = pominięty, z uwagą). Treść ponad `LIMIT_TRESCI` =
    sprawdzam początek; w trybie „odmów” czytelna odmowa (reszty nie sprawdził nikt)."""
    odbiorcy = list(dict.fromkeys(a.strip().lower() for a in odbiorcy if a and a.strip()))
    dobre = [a for a in odbiorcy if poprawny_adres(a)]
    pominiete = [a for a in odbiorcy if a not in dobre]
    tresc = tresc or ""
    za_dluga = len(tresc) > LIMIT_TRESCI
    tekst = tresc[:LIMIT_TRESCI]
    partie = [dobre[i:i + LIMIT_ODBIORCOW] for i in range(0, len(dobre), LIMIT_ODBIORCOW)] or [[]]
    odpowiedzi: list[dict] = []
    sprawdzeni: list[str] = []
    try:
        for partia in partie:
            try:
                odpowiedzi.append(_zapytaj(klient, tekst, partia, kanal, sprawa))
                sprawdzeni += partia
            except BladAPI as blad:
                if blad.kod != 422 or not partia:    # BrakTrasy ma kod 404; 422 bez adresatów = kształt (niżej)
                    raise
                if len(partia) == 1:
                    pominiete += partia              # jeden adres, który SF odrzucił — pomijam go, reszta idzie dalej
                    continue
                for adres in partia:                 # 422 partii: który adres? — po jednym
                    try:
                        odpowiedzi.append(_zapytaj(klient, tekst, [adres], kanal, sprawa))
                        sprawdzeni.append(adres)
                    except BladAPI as blad1:
                        if blad1.kod != 422:
                            raise
                        pominiete.append(adres)
    except BrakTrasy:
        return Wynik(powod="przed_e13", linie=[f"({_PRZED_E13})"])
    except _BrakWyniku:
        return Wynik(powod="brak_wyniku", linie=["UWAGA: SF nie zwrócił wyniku sprawdzenia formy — wysyłam bez sprawdzenia."])
    except BladAPI as blad:
        if blad.kod == 422:                          # bez adresata (albo z jednym) i mimo to 422: kształt, nie adres
            return nie_sprawdzono(klient, f"SF odrzucił sprawdzenie: {blad}", powod="odrzucone",
                                  co_zrobic="Sprawdź treść i adresatów (`sf-kit profil <adres>`) i wyślij ponownie.")
        return Wynik(powod="blad_sf", linie=[f"UWAGA: nie sprawdziłem formy wiadomości ({blad}) — wysyłam bez sprawdzenia."])

    if not odpowiedzi:                               # każdy adres odrzucony — nie wiemy nic o formie
        w = nie_sprawdzono(klient, "SF nie przyjął żadnego adresu: " + ", ".join(pominiete), powod="odrzucone",
                           co_zrobic="Popraw adresy (`--adresat ADRES` albo obserwujący sprawy) i wyślij ponownie.")
        w.pominiete = pominiete
        return w
    w = ocen(polacz(odpowiedzi), sprawdzeni)
    w.pominiete = pominiete
    if pominiete:
        w.powod = "odrzucone"
        w.linie.append(f"UWAGA: pominąłem w sprawdzeniu {len(pominiete)} "
                       f"{'adres' if len(pominiete) == 1 else 'adresy' if len(pominiete) < 5 else 'adresów'}, których "
                       f"SF nie przyjmuje ({', '.join(pominiete)}) — wobec nich formy nie sprawdziłem. "
                       "Popraw adres obserwującego albo podaj `--adresat`.")
    if za_dluga:
        w.powod = "za_dluga"
        tryb = (w.odpowiedz or {}).get("tryb")
        if tryb == "odmow" and w.wolno:
            w.wolno = False
            w.linie.append(f"✗ Wiadomość ma {len(tresc)} znaków, a sprawdzenie formy przyjmuje do {LIMIT_TRESCI}: "
                           "sprawdziłem tylko początek, a Organizacja ma tryb „odmów” — NIC NIE WYSŁAŁEM. "
                           "Skróć wiadomość albo podziel ją na części (długi materiał daj w załączniku).")
        else:
            w.linie.append(f"UWAGA: wiadomość ma {len(tresc)} znaków — formę sprawdziłem w pierwszych {LIMIT_TRESCI}.")
    return w

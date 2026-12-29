"""Profil komunikacji — `sf-kit profil <adres|org> [--jako NADAWCA]` pokaż / ustaw (SF-622, tor SF-4, etap E6).

v1.1.0 (29.12.2026) - APro Agents / klaudiusz-general · SF-622 E7 r2 (uwaga 1 bramki E6 4f4c5fbc): ta sama reguła
  jeszcze raz (`--regula`) włącza wyłączoną, jak zakazy — „reguła włączona” zamiast „nic do zmiany”.
v1.0.0 (29.12.2026) - APro Agents / cezary-dpakula · przeniesienie `kontakt` z gałęzi `borys/advertpr612-kit-kontakt`
  (e9a7b8c, borys-sf, ADVERTPR-612) do modelu warstwowego: kontrakt API v1.0 SF-622 (borys-sf, E3) i API E5
  (`borys/sf622-e5-api` cf0d94f3). Migracja LUDZIE.md (`kontakt migruj`) NIE tutaj — to E14/E16 (eksport z SF).

PO CO
═════
Jak piszemy do człowieka (forma, nagłówek, podpis, ton, zakazy) żyje w SF w trzech warstwach Organizacji odbiorcy:
**organizacja** (domyślnie dla jej ludzi) → **osoba** (adres) → **para** (TEN nadawca × TA osoba). SF rozstrzyga je
pole po polu (`GET /profile-komunikacji/rozstrzygnij`). Agent czyta profil PRZED każdą wiadomością
(`sf-kit profil ADRES`), koordynator albo człowiek go ustawia (`sf-kit profil ADRES --naglowek "Cześć Emil,"`).

CO TU SIEDZI
Czyste funkcje bez sieci: cel polecenia (org / osoba / para), zmiany z opcji → ciało POST/PATCH, „było → będzie”,
opis rozstrzygniętego profilu. Rozmowę z SF prowadzi `api.Klient`, polecenie — `cli.polecenie_profil`.

SŁOWNIKI = lustro `app/modules/profile_komunikacji/slowniki.py` (E5). Serwer i tak waliduje (422) — kopia łapie literówkę
przed siecią i przy `--sucho`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

RELACJE = ("zespol", "wspolnik", "klient", "dostawca", "partner", "inna")
FORMY_ZWROTU = ("ty", "wy", "pan", "pani", "panstwo", "pan_pani")
TONY = ("L1", "L2", "L3")
KANALY = ("email", "sf", "telefon", "sms", "whatsapp", "signal", "teams")
TRYBY_SPRAWDZANIA = ("ostrzez", "odmow", "wylacz")
POLITYKI_TERMINOW = ("najkrotsze", "standard")
MAKS_ZAKAZOW = 30
MAKS_PRZYKLADOW = 3
#: Słowo celu oznaczające profil Organizacji (`sf-kit profil org`).
ORG = "org"

#: Pola skalarne, które Kit porównuje i zapisuje (kolejność = kolejność w „było → będzie”). Listy osobno.
POLA = ("nazwa", "relacja", "relacja_opis", "forma_zwrotu", "zwrot", "naglowek", "podpis", "ton", "styl", "kto_pisze",
        "jezyk", "kanal_preferowany", "kanaly_dozwolone", "tryb_sprawdzania", "polityka_terminow", "notatki", "zrodlo",
        "ustalono_dnia", "party_id")
#: Tylko w profilu Organizacji (CHECK w SF).
POLA_ORGANIZACJI = ("tryb_sprawdzania", "polityka_terminow")
#: Pola dopiero z rewizją 622 (E13) — lustro `POLA_622` z E5; SF sprzed E13 odrzuca je kodem 422.
POLA_622 = ("naglowek", "podpis", "styl", "kto_pisze", "zakazy", "przyklady", "tryb_sprawdzania", "polityka_terminow")
#: Pola rozstrzygniętego profilu do wypisania (z warstwą z `zrodla`).
POLA_ROZSTRZYGNIETE = ("forma_zwrotu", "zwrot", "naglowek", "podpis", "ton", "styl", "kto_pisze", "jezyk",
                       "kanal_preferowany", "kanaly_dozwolone", "tryb_sprawdzania", "polityka_terminow")

_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_STRZALKA = re.compile(r"\s*(?:→|->|=>|⇒)\s*")


class BladProfilu(ValueError):
    """Zła wartość w poleceniu — komunikat dla człowieka, przed siecią."""


def to_uuid(wskazanie: str | None) -> bool:
    return bool(_UUID.match((wskazanie or "").strip()))


def normalizuj_email(adres: str) -> str:
    adres = (adres or "").strip().lower()
    if not _EMAIL.fullmatch(adres):
        raise BladProfilu(f"to nie jest adres e-mail: {adres!r} (profil Organizacji: `sf-kit profil {ORG}`)")
    return adres


@dataclass(frozen=True)
class Cel:
    """Który profil: `zakres` organizacja (bez adresu) / osoba (adres) / para (adres + nadawca z `--jako`)."""
    zakres: str
    email: str | None = None
    jako: str | None = None          # slug albo uuid nadawcy — rozwiązuje `cli` przez `GET /nadawcy`


def cel(wskazanie: str, jako: str | None = None) -> Cel:
    w = (wskazanie or "").strip()
    if w.lower() in (ORG, "organizacja"):
        if jako:
            raise BladProfilu("--jako dotyczy pary nadawca × osoba; profil Organizacji nie ma nadawcy")
        return Cel("organizacja")
    adres = normalizuj_email(w)
    return Cel("para", adres, jako.strip()) if (jako or "").strip() else Cel("osoba", adres)


def nadawca_z_listy(jako: str, nadawcy: list[dict]) -> dict:
    """`--jako` (slug, uuid albo nazwa) → konto z `GET /nadawcy`. Brak albo kilka trafień = odmowa z listą slugów."""
    j = jako.strip().lower()
    trafione = [n for n in nadawcy if j in (str(n.get("user_id") or "").lower(), str(n.get("slug") or "").lower())]
    if not trafione:
        trafione = [n for n in nadawcy if str(n.get("nazwa") or "").strip().lower() == j]
    if len(trafione) == 1:
        return trafione[0]
    znane = ", ".join(sorted(str(n.get("slug") or n.get("nazwa")) for n in nadawcy)) or "brak"
    if not trafione:
        raise BladProfilu(f"--jako {jako}: nie ma takiego nadawcy w tej Organizacji (znani: {znane})")
    raise BladProfilu(f"--jako {jako}: kilka kont pasuje — podaj slug albo uuid (znani: {znane})")


# ── polecenie „ustaw”: opcje → zmiany ─────────────────────────────────────────────────────────────

def _ze_slownika(wartosc: str, slownik: tuple, pole: str) -> str | None:
    """Pusty napis = wyczyść pole (serwer zamienia go na null)."""
    wartosc = wartosc.strip()
    if pole == "ton":
        wartosc = wartosc.upper()
    if wartosc and wartosc not in slownik:
        raise BladProfilu(f"{pole}: dozwolone {', '.join(slownik)} (pusty napis czyści pole)")
    return wartosc or None


def regula_z_napisu(napis: str) -> dict:
    """„warunek => działanie” (albo →, ->). Bez strzałki — odmowa: reguła bez warunku to nie reguła."""
    czesci = _STRZALKA.split(napis.strip(), maxsplit=1)
    if len(czesci) != 2 or not czesci[0].strip() or not czesci[1].strip():
        raise BladProfilu(f"reguła musi mieć postać „warunek => działanie”: {napis!r}")
    return {"warunek": czesci[0].strip(), "dzialanie": czesci[1].strip(), "aktywna": True}


def zakaz_z_napisu(napis: str) -> dict:
    """„fraza” albo „fraza :: powód”. Fraza dopasowywana w SF jako całe słowo, bez wielkości liter."""
    fraza, _, powod = napis.partition("::")
    fraza = fraza.strip()
    if not fraza or len(fraza) > 120:
        raise BladProfilu(f"zakaz: fraza 1–120 znaków (opcjonalnie „fraza :: powód”): {napis!r}")
    zakaz = {"fraza": fraza, "aktywny": True}
    if powod.strip():
        zakaz["powod"] = powod.strip()[:300]
    return zakaz


def _klucz_reguly(r: dict) -> tuple[str, str]:
    return (" ".join(str(r.get("warunek") or "").lower().split()), " ".join(str(r.get("dzialanie") or "").lower().split()))


def _klucz_zakazu(z: dict) -> str:
    return str(z.get("id")) if not z.get("fraza") else " ".join(str(z["fraza"]).lower().split())


def _usun_po_numerach(lista: list[dict], numery: list[int], *, aktywne_klucz: str, opcja: str) -> list[dict]:
    """Usuwa N-tą AKTYWNĄ pozycję — w numeracji, którą agent widzi w `sf-kit profil`."""
    aktywne = [x for x in lista if x.get(aktywne_klucz, True) and (x.get("fraza") or x.get("warunek"))]
    do_usuniecia = []
    for n in numery:
        if not 1 <= n <= len(aktywne):
            raise BladProfilu(f"{opcja} {n}: warstwa ma {len(aktywne)} aktywnych pozycji")
        do_usuniecia.append(id(aktywne[n - 1]))
    return [x for x in lista if id(x) not in do_usuniecia]


def zmiany_z_polecenia(args, obecny: dict | None, zakres: str) -> dict:
    """Opcje `sf-kit profil … --pole` → słownik zmian (tylko pola, które człowiek podał).

    `obecny` = surowa warstwa z serwera albo None (nowa). Listy: `--regula`/`--zakaz`/`--przyklad` DOKŁADAJĄ (bez
    dubli), `--zastap-*` zastępuje całą, `--usun-*` N usuwa N-tą aktywną. `--wylacz-zakaz ID` (tylko osoba/para) gasi
    zakaz z warstwy wyżej — SF sprawdza przy zapisie, że `id` tam istnieje (inaczej 422).
    """
    zmiany: dict = {}
    for pole in ("nazwa", "relacja_opis", "zwrot", "naglowek", "podpis", "styl", "kto_pisze", "notatki", "zrodlo"):
        wartosc = getattr(args, pole, None)
        if wartosc is not None:
            zmiany[pole] = wartosc.strip() or None
    for pole, atrybut, slownik in (("relacja", "relacja", RELACJE), ("forma_zwrotu", "forma", FORMY_ZWROTU),
                                   ("ton", "ton", TONY), ("kanal_preferowany", "kanal", KANALY),
                                   ("tryb_sprawdzania", "tryb", TRYBY_SPRAWDZANIA),
                                   ("polityka_terminow", "polityka_terminow", POLITYKI_TERMINOW)):
        wartosc = getattr(args, atrybut, None)
        if wartosc is not None:
            zmiany[pole] = _ze_slownika(wartosc, slownik, pole)
    if getattr(args, "kanaly", None) is not None:
        lista = [k.strip().lower() for k in args.kanaly.split(",") if k.strip()]
        for k in lista:
            _ze_slownika(k, KANALY, "kanaly")
        zmiany["kanaly_dozwolone"] = list(dict.fromkeys(lista))
    if getattr(args, "jezyk", None) is not None:
        jezyk = args.jezyk.strip().lower()
        if not re.fullmatch(r"[a-z]{2}", jezyk):
            raise BladProfilu("jezyk: dwuliterowy kod, np. pl, en")
        zmiany["jezyk"] = jezyk
    if getattr(args, "ustalono", None) is not None:
        try:
            zmiany["ustalono_dnia"] = date.fromisoformat(args.ustalono.strip()).isoformat() if args.ustalono.strip() else None
        except ValueError:
            raise BladProfilu("ustalono: data RRRR-MM-DD") from None
    if getattr(args, "party", None) is not None:
        party = args.party.strip()
        if party and not to_uuid(party):
            raise BladProfilu("party: uuid klienta z kartoteki SF (pusty napis odpina)")
        zmiany["party_id"] = party or None

    obecny = obecny or {}
    nowe = [regula_z_napisu(r) for r in (getattr(args, "regula", None) or [])]
    if nowe or getattr(args, "usun_regule", None) or getattr(args, "zastap_reguly", False):
        reguly = [] if getattr(args, "zastap_reguly", False) else [dict(r) for r in obecny.get("reguly") or []]
        reguly = _usun_po_numerach(reguly, getattr(args, "usun_regule", None) or [], aktywne_klucz="aktywna",
                                   opcja="--usun-regule")
        po_kluczu_r = {_klucz_reguly(r): r for r in reguly}
        for r in nowe:
            byla = po_kluczu_r.get(_klucz_reguly(r))
            if byla is None:
                reguly.append(r)
                po_kluczu_r[_klucz_reguly(r)] = r
            else:
                # Ta sama reguła jeszcze raz = włącz wyłączoną (bramka E6 4f4c5fbc, jak zakazy), a nie „nic do zmiany”.
                byla["aktywna"] = True
        zmiany["reguly"] = reguly

    nowe_z = [zakaz_z_napisu(z) for z in (getattr(args, "zakaz", None) or [])]
    wylacz = [w.strip() for w in (getattr(args, "wylacz_zakaz", None) or []) if w.strip()]
    if wylacz and zakres == "organizacja":
        raise BladProfilu("--wylacz-zakaz: tylko w profilu osoby albo pary (gasi zakaz z warstwy wyżej)")
    if nowe_z or wylacz or getattr(args, "usun_zakaz", None) or getattr(args, "zastap_zakazy", False):
        zakazy = [] if getattr(args, "zastap_zakazy", False) else [dict(z) for z in obecny.get("zakazy") or []]
        zakazy = _usun_po_numerach(zakazy, getattr(args, "usun_zakaz", None) or [], aktywne_klucz="aktywny",
                                   opcja="--usun-zakaz")
        po_kluczu = {_klucz_zakazu(z): z for z in zakazy}
        for z in nowe_z:
            byly = po_kluczu.get(_klucz_zakazu(z))
            if byly is None:
                zakazy.append(z)
                po_kluczu[_klucz_zakazu(z)] = z
                continue
            # Ten sam zakaz jeszcze raz = włącz wyłączony i weź nowy powód (bramka 74184e92), a nie „nic do zmiany”.
            byly["aktywny"] = True
            if z.get("powod"):
                byly["powod"] = z["powod"]
        zakazy += [{"id": i, "aktywny": False} for i in wylacz if i not in po_kluczu]
        if len(zakazy) > MAKS_ZAKAZOW:
            raise BladProfilu(f"zakazy: najwyżej {MAKS_ZAKAZOW} w jednej warstwie")
        zmiany["zakazy"] = zakazy

    nowe_p = [p.strip() for p in (getattr(args, "przyklad", None) or []) if p.strip()]
    if nowe_p or getattr(args, "zastap_przyklady", False):
        przyklady = [] if getattr(args, "zastap_przyklady", False) else list(obecny.get("przyklady") or [])
        przyklady += [p for p in nowe_p if p not in przyklady]
        if len(przyklady) > MAKS_PRZYKLADOW:
            raise BladProfilu(f"przykłady: najwyżej {MAKS_PRZYKLADOW} (--zastap-przyklady zaczyna od pustej listy)")
        zmiany["przyklady"] = przyklady

    if zakres != "organizacja":
        tylko_org = [p for p in POLA_ORGANIZACJI if p in zmiany]
        if tylko_org:
            raise BladProfilu(f"{', '.join(tylko_org)}: tylko w profilu Organizacji (`sf-kit profil {ORG}`)")
    return zmiany


def sprawdz_kanaly(stan: dict) -> str | None:
    """To samo, co SF sprawdza po scaleniu: preferowany musi być wśród dozwolonych (pusta lista = wszystkie)."""
    dozwolone = list(stan.get("kanaly_dozwolone") or [])
    pref = stan.get("kanal_preferowany")
    if dozwolone and pref and pref not in dozwolone:
        return f"kanał preferowany „{pref}” nie jest na liście dozwolonych ({', '.join(dozwolone)}) — SF odmówi"
    return None


# ── „było → będzie” ───────────────────────────────────────────────────────────────────────────────

def _pusty(w):
    return None if w in ("", [], None) else w


def pokaz_wartosc(wartosc) -> str:
    if _pusty(wartosc) is None:
        return "—"
    if isinstance(wartosc, list):
        return ", ".join(str(w) for w in wartosc)
    tekst = str(wartosc).replace("\n", " ⏎ ")
    return tekst if len(tekst) <= 120 else tekst[:117] + "…"


def _opis_zakazu(z: dict) -> str:
    if not z.get("fraza"):
        return f"wyłączony zakaz z warstwy wyżej ({z.get('id')})"
    return f"„{z['fraza']}”" + (f" — {z['powod']}" if z.get("powod") else "")


def roznice(obecny: dict | None, zmiany: dict) -> list[str]:
    """Linie „pole: było → będzie” — tylko to, co naprawdę się zmienia."""
    obecny = obecny or {}
    linie = [f"{pole}: {pokaz_wartosc(obecny.get(pole))} → {pokaz_wartosc(zmiany[pole])}"
             for pole in POLA if pole in zmiany and _pusty(obecny.get(pole)) != _pusty(zmiany[pole])]
    for pole, klucz, opis in (("reguly", _klucz_reguly, lambda r: f"Gdy: {r['warunek']} → {r['dzialanie']}"),
                              ("zakazy", _klucz_zakazu, _opis_zakazu)):
        if pole in zmiany:
            przed = {klucz(x): x for x in obecny.get(pole) or []}
            po = {klucz(x): x for x in zmiany[pole]}
            nazwa = "reguła" if pole == "reguly" else "zakaz"
            linie += [f"{nazwa} +: {opis(x)}" for k, x in po.items() if k not in przed]
            linie += [f"{nazwa} −: {opis(x)}" for k, x in przed.items() if k not in po]
            if pole == "reguly":
                linie += [f"reguła włączona: {opis(x)}" for k, x in po.items()
                          if k in przed and not przed[k].get("aktywna", True) and x.get("aktywna", True)]
            if pole == "zakazy":
                for k, x in po.items():
                    byl = przed.get(k)
                    if byl is not None and x.get("fraza") and not byl.get("aktywny", True) and x.get("aktywny", True):
                        linie.append(f"zakaz włączony: {opis(x)}")
                    elif byl is not None and x.get("fraza") and byl.get("powod") != x.get("powod"):
                        linie.append(f"zakaz „{x['fraza']}”, powód: {pokaz_wartosc(byl.get('powod'))} → "
                                     f"{pokaz_wartosc(x.get('powod'))}")
    if "przyklady" in zmiany and list(obecny.get("przyklady") or []) != zmiany["przyklady"]:
        linie.append(f"przykłady: {pokaz_wartosc(obecny.get('przyklady'))} → {pokaz_wartosc(zmiany['przyklady'])}")
    return linie


def tylko_zmienione(obecny: dict | None, zmiany: dict) -> dict:
    """Zmiany bez pól, które już mają tę wartość — PATCH nie podbija wersji dla niczego."""
    obecny = obecny or {}
    wynik = {}
    for pole, wartosc in zmiany.items():
        if pole in ("reguly", "zakazy"):
            klucz, flaga = (_klucz_reguly, "aktywna") if pole == "reguly" else (_klucz_zakazu, "aktywny")
            stare = obecny.get(pole) or []
            # Powód zakazu też jest zmianą — inaczej „ten sam zakaz z nowym powodem” = „nic do zmiany” (bramka 74184e92).
            stan = lambda x: (klucz(x), x.get(flaga, True), x.get("powod") if pole == "zakazy" else None)  # noqa: E731
            if [stan(x) for x in wartosc] != [stan(x) for x in stare]:
                wynik[pole] = wartosc
        elif _pusty(obecny.get(pole)) != _pusty(wartosc):
            wynik[pole] = wartosc
    return wynik


# ── opis rozstrzygniętego profilu ────────────────────────────────────────────────────────────────

_ETYKIETY = {"forma_zwrotu": "Forma", "zwrot": "Zwrot (wołacz)", "naglowek": "Nagłówek", "podpis": "Podpis",
             "ton": "Ton (szczerość)", "styl": "Styl", "kto_pisze": "Kto pisze", "jezyk": "Język",
             "kanal_preferowany": "Kanał preferowany", "kanaly_dozwolone": "Kanały dozwolone",
             "tryb_sprawdzania": "Sprawdzanie szkicu", "polityka_terminow": "Terminy"}


def opis_rozstrzygnietego(p: dict, *, kto: str | None = None) -> list[str]:
    """Linie dla człowieka i agenta: warstwa przy każdym polu, zakazy z warstwą, uwaga przy braku dostępu."""
    odbiorca = p.get("email") or "Organizacja (bez adresu)"
    linie = [f"Profil komunikacji: {odbiorca}" + (f" · pisze: {kto}" if kto else "")
             + f" · najbardziej szczegółowa warstwa: {p.get('warstwa') or 'platforma'}"]
    if p.get("dostep") == "brak":
        linie.append("UWAGA: brak dostępu do profili w tej Organizacji — poniżej profil domyślny platformy.")
    zrodla = p.get("zrodla") or {}
    for pole in POLA_ROZSTRZYGNIETE:
        if _pusty(p.get(pole)) is not None:
            linie.append(f"- {_ETYKIETY[pole]}: {pokaz_wartosc(p[pole])} [{zrodla.get(pole, '?')}]")
    zakazy = [z for z in p.get("zakazy") or [] if z.get("fraza")]
    if zakazy:
        linie.append("- Zakazy: " + "; ".join(f"„{z['fraza']}” [{z.get('warstwa', '?')}]" for z in zakazy))
    for i, r in enumerate([r for r in p.get("reguly") or [] if r.get("warunek")], 1):
        linie.append(f"- Reguła {i}: gdy {r['warunek']} → {r['dzialanie']} [{r.get('warstwa', '?')}]")
    for przyklad in p.get("przyklady") or []:
        linie.append(f"- Przykład: {przyklad}")
    return linie


def opis_warstwy(w: dict) -> list[str]:
    """Surowa warstwa (to, co `ustaw` zmienia): numeracja aktywnych zakazów i reguł jak w `--usun-*`."""
    nadawca = (w.get("nadawca") or {}).get("nazwa") if isinstance(w.get("nadawca"), dict) else None
    glowa = {"organizacja": "Organizacja", "osoba": w.get("email"), "para": f"{w.get('email')} × {nadawca or w.get('nadawca_user_id')}"}
    linie = [f"Warstwa {w.get('zakres')}: {glowa.get(w.get('zakres'), '?')} · wersja {w.get('wersja')} · id {w.get('id')}"]
    linie += [f"  {pole}: {pokaz_wartosc(w.get(pole))}" for pole in POLA if _pusty(w.get(pole)) is not None]
    aktywne = [z for z in w.get("zakazy") or [] if z.get("aktywny", True) and z.get("fraza")]
    linie += [f"  zakaz {i}: {_opis_zakazu(z)} (id {z.get('id')})" for i, z in enumerate(aktywne, 1)]
    linie += [f"  {_opis_zakazu(z)}" for z in w.get("zakazy") or [] if not z.get("fraza")]
    aktywne_r = [r for r in w.get("reguly") or [] if r.get("aktywna", True) and r.get("warunek")]
    linie += [f"  reguła {i}: gdy {r['warunek']} → {r['dzialanie']}" for i, r in enumerate(aktywne_r, 1)]
    linie += [f"  przykład: {p}" for p in w.get("przyklady") or []]
    return linie

"""Pomiar stron (moduł Strony SF) — logika bez sieci dla `sf-kit pomiar-stron` (SF-608).

v1.1.0 (15.12.2026) - APro Agents / borys-sf · SF-670 (Damian 15.12: „które podstrony są otwierane, które elementy
  klikane” — podstawowa analityka w Kicie): piąta część `zachowanie` (`GET /pomiar-stron/{id}/zachowanie`): top ekranów
  z odsłonami i średnim czasem, top klikniętych elementów z rozbiciem na ekrany, ścieżki do formularza, urządzenia,
  odsyłacze, rozmowy czatu serwisu (`czat`); SF bez tej trasy (404) = uwaga, nie błąd; `linie_zachowania()` dla `--zachowanie`
v1.0.0 (01.12.2026) - APro Agents / borys-sf

Polecenie czyta CZTERY istniejące trasy SF na każdą stronę i składa wynik w kształcie `pomiar-DATA.json`
(zbieracz SF-527 arka, `zbieracz-1.0.0`), żeby raport dla klienta dało się zrobić bez przeglądarki i bez ręcznego API:

- `GET /pomiar-stron/{id}/szereg`    — dzienny szereg (wejścia, kliknięcia, formularze, decyzje zgód, leady),
- `GET /pomiar-stron/{id}/kampanie`  — sumy per kampania (UTM) z rozbiciem na widgety,
- `GET /pomiar-stron/{id}/dziennik`  — zmiany ustawień pomiaru, zgód i publikacje (tylko redaktor stron),
- `GET /sites/{id}/zgody/statystyki` — decyzje z rejestru zgód (dzień × urządzenie, tryby banera),
- `GET /pomiar-stron/{id}/zachowanie` — (SF-670) ekrany, czas na ekranie, kliknięte elementy, ścieżki do formularza,
  urządzenia, odsyłacze; liczone tylko u osób ze zgodą analityczną (widget zgód ≥ 1.14.0).

Tylko odczyt. Dziennik pochodzi z wewnętrznej osi Organizacji i niesie „Imię Nazwisko <e-mail>” autora zmiany —
adresy e-mail wycinamy z CAŁEGO wyniku (zostaje imię albo część adresu przed @), identyfikator konta zlecającego
publikację (`zlecil_id`) wypada. Reszta tras zwraca same liczby.
"""
from __future__ import annotations

import re
import urllib.parse
from datetime import date, timedelta

#: Kształt wyniku: ten sam, który czyta deck SF-527 (`pomiar-DATA.json`). `meta` i `leady` zbieracza arka
#: (źródła Mety, leady po kolei) to inne trasy i inne polecenia (`leady`) — tu zostają puste, z uwagą.
WERSJA_KSZTALTU = "zbieracz-1.0.0"

#: Okno, które SF przyjmuje na trasach pomiaru (`pomiar.MAKS_DNI`), i domyślne (30 dni jak panel).
MAKS_DNI = 400
DNI_DOMYSLNIE = 30
#: `zgody/statystyki` liczy „ostatnie N dni” (1–90) od dziś — nie przyjmuje od/do.
MAKS_DNI_ZGOD = 90

CZESCI = ("szereg", "kampanie", "dziennik", "statystyki_zgod", "zachowanie")
#: Części, których brak (404) na starszym SF nie jest błędem polecenia — trasa przyszła później niż Kit.
CZESCI_NOWE = ("zachowanie",)

_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
# „Imię Nazwisko <adres@domena>” → „Imię Nazwisko”; sam adres → część przed @.
_NAZWA_Z_ADRESEM = re.compile(r"\s*<\s*[^<>@\s]+@[^<>\s]+\s*>")
_ADRES = re.compile(r"\b([A-Za-z0-9._%+-]+)@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
#: Pola z identyfikatorem konta osoby — nie wychodzą (zbieracz: „bez identyfikatorów kont”).
_POLA_KONTA = frozenset({"zlecil_id", "autor_user_id", "user_id"})


class ZleWejscie(ValueError):
    """Błąd argumentów — zdanie dla człowieka, bez zapytania do SF."""


def czysta_domena(tekst: str | None) -> str:
    """`https://www.Auto-Kielce.test/oferta?x=1` → `auto-kielce.test` (jak `czysta()` w zbieraczu)."""
    t = (tekst or "").strip().lower()
    t = re.sub(r"^[a-z][a-z0-9+.-]*://", "", t)
    t = re.sub(r"^www\.", "", t)
    return re.split(r"[/:?#]", t, maxsplit=1)[0]


def okno(od: str | None, do: str | None, *, dzis: date | None = None) -> tuple[date, date]:
    """Okno dni jak na serwerze: brak `do` = dziś, brak `od` = `do` − 29 dni; najwyżej 400 dni. Zły zapis = ZleWejscie."""
    dzis = dzis or date.today()
    try:
        d_do = date.fromisoformat(do) if do else dzis
        d_od = date.fromisoformat(od) if od else d_do - timedelta(days=DNI_DOMYSLNIE - 1)
    except ValueError:
        raise ZleWejscie("daty podaj jako RRRR-MM-DD, np. --od 2026-11-01 --do 2026-11-30") from None
    if d_od > d_do:
        raise ZleWejscie(f"--od ({d_od}) jest po --do ({d_do})")
    if (d_do - d_od).days + 1 > MAKS_DNI:
        raise ZleWejscie(f"okno najwyżej {MAKS_DNI} dni (SF odrzuci dłuższe)")
    return d_od, d_do


def dni_zgod(od: date, do: date | None = None, *, dzis: date | None = None) -> tuple[int, str | None]:
    """`zgody/statystyki` bierze „ostatnie N dni” do DZIŚ. Zwraca N (1–90) i uwagę, gdy okno się nie pokrywa."""
    dzis = dzis or date.today()
    dni = (dzis - od).days + 1
    if dni > MAKS_DNI_ZGOD:
        return MAKS_DNI_ZGOD, (f"statystyki zgód obejmują ostatnie {MAKS_DNI_ZGOD} dni (limit trasy), "
                               f"nie całe okno od {od.isoformat()} — decyzje dzień po dniu z okna są w `szereg.dzienne`")
    if dni < 1:
        return 1, "okno z przyszłości: statystyki zgód z dzisiejszego dnia"
    if do is not None and do < dzis:
        return dni, (f"statystyki zgód liczą od {od.isoformat()} do dziś ({dzis.isoformat()}), nie do "
                     f"{do.isoformat()} — decyzje dzień po dniu z okna są w `szereg.dzienne`")
    return dni, None


def wybierz_strony(strony: list[dict], wskazane: list[str]) -> tuple[list[dict], list[str]]:
    """Strony z listy `/sites` pasujące do wskazań (id, domena, adres z http, slug, nazwa). Kolejność wskazań.

    Zwraca (trafione bez dubli, wskazania bez trafienia). Domena porównywana po `czysta_domena` po obu stronach,
    więc `www.`, protokół i ścieżka nie przeszkadzają. Nazwa tylko dokładna (bez wielkości liter) — „auto” nie może
    po cichu złapać czterech salonów.
    """
    trafione: list[dict] = []
    brak: list[str] = []
    widziane: set[str] = set()
    for w in wskazane:
        surowe = (w or "").strip()
        if not surowe:
            continue
        dom = czysta_domena(surowe)
        mala = surowe.lower()
        pasujace = [s for s in strony
                    if str(s.get("id", "")).lower() == mala
                    or (dom and czysta_domena(s.get("domena")) == dom)
                    # SF-760 (dariusz, Przykład): `domena` bywa pusta — adres serwisu jest w `publikacja_base`,
                    # a slug to domena bez końcówki (`przykladsalonik.pl` → `przykladsalonik`).
                    or (dom and czysta_domena(s.get("publikacja_base")) == dom)
                    or (dom and "." in dom and s.get("slug") and str(s["slug"]).lower() == dom.split(".")[0])
                    or (s.get("slug") and str(s["slug"]).lower() == mala)
                    or (s.get("nazwa") and str(s["nazwa"]).strip().lower() == mala)]
        if not pasujace:
            brak.append(surowe)
        for s in pasujace:
            sid = str(s.get("id"))
            if sid not in widziane:
                widziane.add(sid)
                trafione.append(s)
    return trafione, brak


def to_uuid(tekst: str) -> bool:
    return bool(_UUID.match((tekst or "").strip()))


def sciezki(site_id: str, od: date, do: date, dni: int) -> dict[str, str]:
    """Ścieżki czterech tras (bez `/api/v1/`) — jedno miejsce, z którego korzysta i klient, i test."""
    sid = urllib.parse.quote(str(site_id), safe="")
    q = urllib.parse.urlencode({"od": od.isoformat(), "do": do.isoformat()})
    return {
        "szereg": f"pomiar-stron/{sid}/szereg?{q}",
        "kampanie": f"pomiar-stron/{sid}/kampanie?{q}",
        "dziennik": f"pomiar-stron/{sid}/dziennik?{q}",
        "statystyki_zgod": f"sites/{sid}/zgody/statystyki?{urllib.parse.urlencode({'dni': dni})}",
        "zachowanie": f"pomiar-stron/{sid}/zachowanie?{q}",
    }


def bez_adresow(wartosc):
    """Kopia wartości bez adresów e-mail i bez identyfikatorów kont osób (rekurencyjnie: dict / list / str)."""
    if isinstance(wartosc, str):
        t = _NAZWA_Z_ADRESEM.sub("", wartosc)
        return _ADRES.sub(lambda m: m.group(1), t)
    if isinstance(wartosc, dict):
        return {k: bez_adresow(v) for k, v in wartosc.items() if k not in _POLA_KONTA}
    if isinstance(wartosc, list):
        return [bez_adresow(v) for v in wartosc]
    return wartosc


def uwaga_bledu(czesc: str, kod) -> str:
    """Zdanie do `uwagi` przy części, której SF nie oddał — co znaczy i co zrobić."""
    if czesc in CZESCI_NOWE and kod == 404:
        return (f"{czesc}: ta wersja SalesForge jeszcze nie ma trasy (SF-670) — ekrany, czas i elementy pojawią się "
                "po wgraniu; reszta pomiaru bez zmian")
    if czesc == "dziennik" and kod == 403:
        return ("dziennik zmian: brak uprawnienia (403) — dziennik czyta tylko redaktor stron (`pages:write` albo "
                "właściciel/admin Organizacji); poproś administratora Organizacji o `pages:write` na członkostwie klucza")
    if kod == 403:
        return f"{czesc}: brak uprawnienia (403) — klucz nie ma dostępu do tej strony albo modułu Strony"
    if kod == 404:
        return f"{czesc}: 404 — strony nie ma w tej Organizacji albo jest poza zakresem klucza"
    if kod == 422:
        return f"{czesc}: SF odrzucił okno dni (422)"
    return f"{czesc}: błąd {kod}"


def serwis(strona: dict, czesci: dict) -> dict:
    """Pozycja `serwisy[]` w kształcie zbieracza: id, slug, nazwa, domena + cztery części (dane albo `{"_blad": kod}`)."""
    return {
        "id": str(strona.get("id")),
        "slug": strona.get("slug") or None,
        "nazwa": strona.get("nazwa") or strona.get("name") or czysta_domena(strona.get("domena")),
        "domena": czysta_domena(strona.get("domena")) or None,
        **{c: bez_adresow(czesci.get(c, {"_blad": "brak"})) for c in CZESCI},
    }


def wynik(*, zebrano: str, od: date, do: date, serwisy: list[dict], uwagi: list[str],
          organizacja: str = "", wersja_kita: str = "") -> dict:
    """Cały plik `pomiar-DATA.json`. `meta`/`leady` puste z uwagą — to nie ten zakres (patrz WERSJA_KSZTALTU)."""
    return {
        "wersja": WERSJA_KSZTALTU,
        "zrodlo": f"sf-kit {wersja_kita}".strip(),
        "organizacja": organizacja or None,
        "zebrano": zebrano,
        "od": od.isoformat(),
        "do": do.isoformat(),
        "serwisy": serwisy,
        "meta": [],
        "leady": [],
        "uwagi": list(uwagi) + ["meta i leady: poza zakresem polecenia (leady: `sf-kit leady`)"],
    }


def _odmiana(ile: int, jedna: str, kilka: str, wiele: str) -> str:
    if ile == 1:
        return f"1 {jedna}"
    if ile % 10 in (2, 3, 4) and ile % 100 not in (12, 13, 14):
        return f"{ile} {kilka}"
    return f"{ile} {wiele}"


def odmiana_stron(ile: int) -> str:
    """„1 strona”, „3 strony”, „5 stron”, „22 strony”."""
    return _odmiana(ile, "strona", "strony", "stron")


def _suma(lista, pole: str) -> int:
    return sum(int(r.get(pole) or 0) for r in lista if isinstance(r, dict))


def linie_podsumowania(s: dict) -> list[str]:
    """Kilka linii o jednej stronie do terminala. Szczegóły zawsze w `--json`."""
    linie = [f"{s.get('domena') or s.get('nazwa')}  ({s.get('nazwa')}, id {s.get('id')})"]
    sz = s.get("szereg") or {}
    if "_blad" in sz:
        linie.append(f"  szereg: niedostępny ({sz['_blad']})")
    else:
        r = sz.get("razem") or {}
        pw = "włączony" if sz.get("pomiar_wlasny") else "wyłączony"
        linie.append(f"  szereg: wejścia {r.get('wejscia', 0)} · kliknięcia {r.get('klikniecia', 0)} · formularze "
                     f"{r.get('formularze', 0)} · leady {r.get('leady', 0)} (ze zgodą {r.get('leady_ze_zgoda', 0)}) · "
                     f"decyzje zgód {r.get('decyzje', 0)} · pomiar własny {pw}"
                     + (f" od {sz['pomiar_od']}" if sz.get("pomiar_od") else ""))
    ka = s.get("kampanie") or {}
    if "_blad" in ka:
        linie.append(f"  kampanie: niedostępne ({ka['_blad']})")
    else:
        # Wiersz SF = komplet UTM (źródło, medium, kampania, treść, termin) — jedna kampania bywa w wielu wierszach.
        wejscia: dict[str, int] = {}
        for k in ka.get("kampanie") or []:
            nazwa = str(k.get("kampania") or "(bez kampanii)")
            wejscia[nazwa] = wejscia.get(nazwa, 0) + int(k.get("wejscia") or 0)
        top = sorted(wejscia.items(), key=lambda p: -p[1])[:5]
        linie.append(f"  kampanie: {len(wejscia)}" + (" — " + ", ".join(f"{n} ({_odmiana(w, 'wejście', 'wejścia', 'wejść')})" for n, w in top)
                                                     + (" …" if len(wejscia) > 5 else "") if top else ""))
    dz = s.get("dziennik") or {}
    if "_blad" in dz:
        linie.append(f"  dziennik zmian: niedostępny ({dz['_blad']})")
    else:
        poz = dz.get("pozycje") or []
        linie.append(f"  dziennik zmian: {len(poz)} pozycji"
                     + (f" — ostatnia {str(poz[0].get('kiedy') or '')[:10]}: {poz[0].get('tytul') or ''}" if poz else ""))
    zg = s.get("statystyki_zgod") or {}
    if "_blad" in zg:
        linie.append(f"  zgody: niedostępne ({zg['_blad']})")
    else:
        razem = zg.get("razem") or []
        linie.append(f"  zgody ({zg.get('dni', '?')} dni): decyzje {_suma(razem, 'decyzje')} · marketing "
                     f"{_suma(razem, 'marketing')} · analityka {_suma(razem, 'analityka')} · odmowy {_suma(razem, 'odmowa')}")
    linie.extend(_linie_zachowania_skrot(s.get("zachowanie") or {}))
    return linie


def _sekundy(v) -> str:
    """42.0 → „42 s”, 125 → „2 min 5 s”, None → „—”."""
    if v is None:
        return "—"
    v = int(round(float(v)))
    return f"{v} s" if v < 60 else f"{v // 60} min {v % 60} s"


def linia_czatu(c: dict | None) -> str:
    """Rozmowy czatu Radziborza serwisu (sprawy `czat` z mostu SF-452). `None` = serwis bez domeny albo SF bez kontraktu."""
    if not c:
        return "  czat: brak danych (serwis bez domeny albo czat nie idzie mostem do SF)"
    return (f"  czat ({c.get('domena')}): rozmowy {c.get('rozmowy', 0)} · wiadomości {c.get('wiadomosci', 0)} · "
            f"leady z czatu {c.get('leady', 0)} · zgłoszenia {c.get('zgloszenia', 0)} · do człowieka {c.get('eskalacje', 0)}")


def _linie_zachowania_skrot(z: dict) -> list[str]:
    if "_blad" in z:
        return [f"  zachowanie: niedostępne ({z['_blad']})"]
    if not z:
        return []
    r = z.get("razem") or {}
    if not r.get("odslony") and not z.get("elementy"):
        return ["  zachowanie (po zgodzie analitycznej): brak danych — ekrany liczy widget zgód ≥ 1.14.0 "
                "(szczegóły: --zachowanie)", linia_czatu(z.get("czat"))]
    ekrany = ", ".join(f"{e['ekran']} ({e['odslony']}, {_sekundy(e.get('czas_sredni_s'))})"
                       for e in (z.get("ekrany") or [])[:5])
    elementy = ", ".join(f"{e['cel']} ({e['klikniecia']})" for e in (z.get("elementy") or [])[:5])
    linie = [f"  zachowanie (po zgodzie analitycznej, od {z.get('zbieranie_od') or '—'}): odsłony {r.get('odslony', 0)} · "
             f"średni czas na ekranie {_sekundy(r.get('czas_sredni_s'))} · wejścia ze zgodą {r.get('wejscia_ze_zgoda', 0)}"
             + (f" ({r['udzial_ze_zgoda']} % wejść)" if r.get("udzial_ze_zgoda") is not None else "")]
    if ekrany:
        linie.append(f"    top ekrany: {ekrany}")
    if elementy:
        linie.append(f"    top elementy: {elementy}")
    if z.get("sciezki"):
        sc = z["sciezki"][0]
        linie.append(f"    najczęstsza ścieżka do formularza: {' → '.join(sc['sciezka'])} → {sc['cel']} ({sc['ile']})")
    linie.append(linia_czatu(z.get("czat")))
    return linie


def linie_zachowania(s: dict) -> list[str]:
    """`--zachowanie`: pełne tabele jednej strony — ekrany, elementy, ścieżki, odsyłacze, urządzenia, co mierzy."""
    z = s.get("zachowanie") or {}
    linie = [f"{s.get('domena') or s.get('nazwa')} — zachowanie na stronie"]
    if "_blad" in z:
        return linie + [f"  niedostępne ({z['_blad']})"]
    r = z.get("razem") or {}
    linie.append(f"  od {z.get('od')} do {z.get('do')} · zbieranie od {z.get('zbieranie_od') or '— (brak danych)'} · "
                 f"wejścia (wszystkie) {r.get('wejscia', 0)} · wejścia ze zgodą {r.get('wejscia_ze_zgoda', 0)} · "
                 f"odsłony {r.get('odslony', 0)} · odsłon na wejście {r.get('odslony_na_wejscie_ze_zgoda') or '—'} · "
                 f"średni czas {_sekundy(r.get('czas_sredni_s'))}")
    linie.append("  EKRANY (odsłony · wejścia na ekran · średni czas · kliknięcia · formularze)")
    for e in z.get("ekrany") or []:
        linie.append(f"    {e['ekran']}\t{e['odslony']}\t{e['wejscia_na_ekran']}\t{_sekundy(e.get('czas_sredni_s'))}\t"
                     f"{e['klikniecia']}\t{e['formularze']}")
    linie.append("  ELEMENTY (kliknięcia · na ekranach)")
    for e in z.get("elementy") or []:
        gdzie = ", ".join(f"{x['ekran']} {x['klikniecia']}" for x in e.get("na_ekranach") or [])
        linie.append(f"    {e['cel']}\t{e['klikniecia']}" + (f"\t{gdzie}" if gdzie else ""))
    linie.append("  ŚCIEŻKI DO FORMULARZA (≤ 5 ostatnich ekranów)")
    for sc in z.get("sciezki") or []:
        linie.append(f"    {' → '.join(sc['sciezka'])} → {sc['cel']}\t{sc['ile']}")
    linie.append("  ODSYŁACZE WEJŚĆ")
    for o in z.get("odsylacze") or []:
        linie.append(f"    {o['odsylacz']}\t{o['wejscia']}")
    linie.append("  URZĄDZENIA (odsłony)")
    for u in z.get("urzadzenia") or []:
        linie.append(f"    {u['urzadzenie']}\t{u['odslony']}")
    linie.append("  CZAT")
    linie.append("  " + linia_czatu(z.get("czat")))
    return linie

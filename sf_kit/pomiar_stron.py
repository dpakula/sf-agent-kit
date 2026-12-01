"""Pomiar stron (moduł Strony SF) — logika bez sieci dla `sf-kit pomiar-stron` (SF-608).

v1.0.0 (01.12.2026) - APro Agents / borys-sf

Polecenie czyta CZTERY istniejące trasy SF na każdą stronę i składa wynik w kształcie `pomiar-DATA.json`
(zbieracz SF-527 arka, `zbieracz-1.0.0`), żeby raport dla klienta dało się zrobić bez przeglądarki i bez ręcznego API:

- `GET /pomiar-stron/{id}/szereg`    — dzienny szereg (wejścia, kliknięcia, formularze, decyzje zgód, leady),
- `GET /pomiar-stron/{id}/kampanie`  — sumy per kampania (UTM) z rozbiciem na widgety,
- `GET /pomiar-stron/{id}/dziennik`  — zmiany ustawień pomiaru, zgód i publikacje (tylko redaktor stron),
- `GET /sites/{id}/zgody/statystyki` — decyzje z rejestru zgód (dzień × urządzenie, tryby banera).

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

CZESCI = ("szereg", "kampanie", "dziennik", "statystyki_zgod")

_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
# „Imię Nazwisko <adres@domena>” → „Imię Nazwisko”; sam adres → część przed @.
_NAZWA_Z_ADRESEM = re.compile(r"\s*<\s*[^<>@\s]+@[^<>\s]+\s*>")
_ADRES = re.compile(r"\b([A-Za-z0-9._%+-]+)@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
#: Pola z identyfikatorem konta osoby — nie wychodzą (zbieracz: „bez identyfikatorów kont”).
_POLA_KONTA = frozenset({"zlecil_id", "autor_user_id", "user_id"})


class ZleWejscie(ValueError):
    """Błąd argumentów — zdanie dla człowieka, bez zapytania do SF."""


def czysta_domena(tekst: str | None) -> str:
    """`https://www.Baic-Kielce.pl/oferta?x=1` → `baic-kielce.pl` (jak `czysta()` w zbieraczu)."""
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
    więc `www.`, protokół i ścieżka nie przeszkadzają. Nazwa tylko dokładna (bez wielkości liter) — „baic” nie może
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
    return linie

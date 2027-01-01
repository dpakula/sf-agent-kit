"""Kontekst sprawy dla wykonawcy — pliki do `inbox/<external_id>/` i blok w prompcie (SF-38).

v1.3.0 (01.01.2027) - APro Agents / ireneusz-localhost · ADVERTPR-1831: okno dziennika (`obcieto`) — karta + okno bez
  dubli, luka w `dziennik_okno` i `zdanie_o_luce` (do 0.25.88: „resztę dociągnął”, a środek sprawy znikał bez słowa)
v1.2.0 (30.12.2026) - APro Agents / ireneusz-localhost · ogon dziennika od `w_oknie` z licznika SF (bez zgadywania od 1800)
v1.1.0 (25.12.2026) - APro Agents / ireneusz-localhost
  1.1.0 — SF-755: karta z OKNEM ostatnich wpisów (kontrakt A, `karta(…, ostatnie=)`), pliki przez
          `GET …/zalaczniki`, gdy okno nie obejmuje całej sprawy; dziennik dociągany tylko przy pełnej karcie.
v1.0.0 (25.09.2026) - APro Agents / borys-sf

PO CO — INCYDENT 24.09 (ADVERTPR-927)
═════════════════════════════════════
Zadanie z 13 załącznikami na sprawie (wzór IPET, przykład, 11 zdjęć orzeczenia). Worker przekazał
Codexowi SAMĄ treść zadania. Codex nie miał plików i nie ma klucza SF — skończył „blokadą".
Agata skopiowała pliki ręcznie i wystawiła zadanie drugi raz.

CO ROBI
═══════
Przed startem zadania przy sprawie:
1. czyta kartę sprawy kluczem Kita — co wolno temu kluczowi, rozstrzyga SERWER (clearance),
2. pobiera załączniki wpisów do `inbox/<external_id>/` z nazwami `NN-<nazwa>` w kolejności
   wpisów (zdjęcia orzeczenia zostają w kolejności stron), pomija już pobrane,
3. składa blok „KONTEKST SPRAWY" (opis + ostatnie wpisy + lista plików) doklejany do ramki.

CZEGO NIE ROBI
══════════════
* nie wkłada klucza do promptu — wykonawca doczytuje przez `sf-kit sprawa` / `sf-kit zalacznik`,
* nie przerywa zadania, gdy kontekstu nie da się pobrać: zadanie idzie jak przed SF-38, a braki
  są wymienione w bloku z nazwy („nie pobrano: …"), żeby wykonawca nie wziął luki za całość.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .api import BladAPI

#: Ile ostatnich wpisów idzie do promptu. Starsze są w sprawie (`sf-kit sprawa`).
ILE_WPISOW = 15
#: Ile znaków z jednego wpisu. Opis sprawy dostaje więcej — to on zwykle niesie polecenie.
LIMIT_WPISU = 1500
LIMIT_OPISU = 6000
#: Sufity pobierania — pojedynczy plik i całość. Nad nimi pomijamy Z NAZWĄ, nie po cichu.
LIMIT_PLIKU = 50 << 20
LIMIT_RAZEM = 300 << 20

KATALOG = "inbox"


@dataclass
class Pakiet:
    katalog: Path | None = None
    pliki: list[Path] = field(default_factory=list)
    pominiete: list[str] = field(default_factory=list)
    tekst: str = ""


def _bezpieczna_nazwa(nazwa: str) -> str:
    """Nazwa pliku bez ścieżek i znaków, które psują powłokę — ale czytelna dla człowieka."""
    nazwa = Path(nazwa or "plik").name
    nazwa = re.sub(r"[^\w.\-]+", "_", nazwa, flags=re.UNICODE).strip("._") or "plik"
    return nazwa[:120]


def _zalaczniki(sprawa: dict) -> list[dict]:
    """Załączniki wszystkich widocznych wpisów, w kolejności wpisów (od najstarszego)."""
    wpisy = sorted(sprawa.get("entries") or [], key=lambda e: e.get("created_at") or "")
    wynik = []
    for wpis in wpisy:
        for zal in wpis.get("attachments") or []:
            if zal.get("url") and not zal.get("storage_path") and not zal.get("filename"):
                continue                      # link, nie plik — zostaje w bloku tekstowym
            wynik.append(zal)
    return wynik


#: SF-755: ile ostatnich wpisów niesie karta do kontekstu zadania i do `sf-kit sprawa` (jak panel: 50).
#: Wpisy systemowe (zmiany statusu) też się liczą, więc okno jest kilka razy większe niż `ILE_WPISOW`.
OKNO_KARTY = 50


#: Sufit wpisów pełnej karty po stronie SF (200 NAJSTARSZYCH, `WPISOW_W_KARCIE` niżej). SF-755, sonda PROD 25.12
#: 23:3x: `?wpisy=ostatnie` tnie ostatnie N Z TYCH 200 — na 1601 (1082 wpisy) „okno ostatnich 50” kończyło się 13.12.
#: Powyżej sufitu ogon bierzemy z dziennika (`GET …/entries`, od najstarszego, z `razem`). Zgłoszone na SF-755.
SUFIT_KARTY = 200


#: Okno dziennika po stronie SF (`timeline_adapter.SUFIT_ODCZYTU`): `GET …/entries` stronicuje NAJWYŻEJ tyle najnowszych
#: pozycji, a `razem` liczy całą sprawę (bramka 0.25.33, watcher f0f7a476: na 1420 `razem` 6413, offset 6363 = 0 pozycji).
SUFIT_DZIENNIKA = 2000
#: Ile razy cofamy się o stronę, gdy strona ogona wyszła pusta (okno krótsze przez ukryte wpisy).
KROKOW_OGONA = 5
OSTRZEZENIE_OGONA = ("UWAGA: ostatnich wpisów tej sprawy NIE udało się odczytać z dziennika SF — okno karty może "
                     "pokazywać starsze wpisy jako „ostatnie” (błąd SF, SF-755). Całość: `sf-kit sprawa <numer> --wszystkie`.")


def _ogon_dziennika(klient, ticket_id: str, ile: int) -> list[dict] | None:
    """`ile` OSTATNICH pozycji dziennika (kolejność SF, od najstarszej). `None` = nie wyszło — wołający OSTRZEGA.

    0.25.35 (bramka f0f7a476, korekta Agaty 26.12: „wg pkt 2 watchera, NIE z karty”): SF stronicuje okno
    `SUFIT_DZIENNIKA` najnowszych pozycji, a `razem` liczy całą sprawę — od `razem - ile` na 1420 wychodziła PUSTA strona,
    a 0.25.31–33 wracały po cichu do okna karty (200 najstarszych). Karta `?wpisy=ostatnie` ma ten sam błąd na każdej
    sprawie > 200 wpisów (watcher baf41a02), więc jej nie używamy. Ogon = `offset = max(0, min(razem, 2000) − 200)`,
    `limit = 200`, z tego ostatnie `ile`. Pusta strona (okno krótsze przez ukryte wpisy) → cofamy się po 200, najwyżej
    `KROKOW_OGONA` razy. Dwa żądania (licznik + strona) na typowej sprawie. Pełna strona przed `razem` (okno dłuższe niż
    2000 przez doklejone bloki) = kolejne strony do przodu, aż do niepełnej (po 0.25.78, ADVERTPR-1601).

    Po 0.25.78 (propozycja watchera z bramki 5719c953): SF podaje w liczniku `w_oknie` — DOKŁADNĄ liczbę pozycji, które
    da się stronicować (sonda PROD 30.12: 1601 `razem` 3062 → `w_oknie` 2015, 1420 8848 → 2031; sprawa nieobcięta:
    `w_oknie` = `razem`). Wtedy strona od `w_oknie − 200` jest od razu ogonem: jedno żądanie strony zamiast zgadywania
    od 1800 i doczytywania. Zgadywanie zostaje zapasem dla SF bez pola; cofanie (pusta strona) i doczytywanie (pełna
    strona przed `razem`) zostają jako siatka na zmianę okna między licznikiem a stroną."""
    krok = WPISOW_W_KARCIE
    ile = max(1, min(int(ile), krok))
    try:
        licznik = klient.wpisy_sprawy(ticket_id, limit=1, offset=0) or {}
        razem = licznik.get("razem")
        if not isinstance(razem, int):
            return None
        if razem <= 0:
            return []
        w_oknie = licznik.get("w_oknie")
        if isinstance(w_oknie, int) and not isinstance(w_oknie, bool) and 0 < w_oknie <= razem:
            offset = max(0, w_oknie - krok)
        else:
            offset = max(0, min(razem, SUFIT_DZIENNIKA) - krok)

        def _strona(od: int) -> tuple[list[dict], int, int]:
            """(pozycje bez grup, ile surowych, koniec okna): koniec = świeże `w_oknie` z TEJ odpowiedzi, inaczej `razem`."""
            odp = klient.wpisy_sprawy(ticket_id, limit=krok, offset=od) or {}
            surowe = odp.get("pozycje") or []
            koniec = odp.get("w_oknie")
            if not (isinstance(koniec, int) and not isinstance(koniec, bool) and 0 < koniec <= razem):
                koniec = razem
            return [p for p in surowe if isinstance(p, dict) and p.get("typ") != "grupa"], len(surowe), koniec

        for _ in range(KROKOW_OGONA):
            pozycje, ile_surowych, koniec = _strona(offset)
            if pozycje:
                # Po 0.25.78 (ADVERTPR-1601, 30.12: --ostatnie kończyło się na 16:05, werdykt z 16:23 tylko w --wszystkie):
                # okno SF bywa DŁUŻSZE niż 2000 (pozycje = wpisy + doklejone bloki: sonda 1601 = 2009), więc strona
                # 1800–2000 nie jest końcem. Pełna strona przed końcem okna = czytamy dalej, aż strona wyjdzie niepełna.
                # Koniec okna z odpowiedzi strony (`w_oknie`), nie z licznika: pozycja dopisana między nimi też wejdzie.
                for _ in range(KROKOW_OGONA):
                    if ile_surowych < krok or offset + krok >= koniec:
                        break
                    offset += krok
                    dalej, ile_surowych, koniec = _strona(offset)
                    pozycje += dalej
                return pozycje[-ile:]
            if offset == 0:
                return None
            offset = max(0, offset - krok)
    except Exception:                              # noqa: BLE001 — wołający zostaje przy karcie i OSTRZEGA
        return None
    return None


def karta(klient, ticket_id: str, *, ostatnie: int | None) -> dict:
    """Karta sprawy: `ostatnie=N` = okno N ostatnich wpisów (SF-755 kontrakt A), `None` = komplet.

    Atrapa klienta bez parametru `ostatnie` (starsze testy, cudze integracje) dostaje zwykłe wywołanie.
    Sprawa dłuższa niż `SUFIT_KARTY` (okno serwera jest wtedy z 200 najstarszych) → wpisy okna z ogona dziennika."""
    if ostatnie is None:
        return klient.sprawa(ticket_id)
    try:
        wynik = klient.sprawa(ticket_id, ostatnie=ostatnie)
    except TypeError as blad:
        if "ostatnie" not in str(blad):
            raise
        return klient.sprawa(ticket_id)
    strona = wynik.get("wpisy_strona") if isinstance(wynik, dict) else None
    if (ostatnie > 1 and isinstance(strona, dict) and strona.get("kursor_wczesniej")
            and int(strona.get("razem") or 0) > SUFIT_KARTY):
        ogon = _ogon_dziennika(klient, ticket_id, ostatnie)
        if ogon:
            wynik["entries"] = ogon
            wynik["wpisy_strona"] = {**strona, "zwrocono": len(ogon), "zrodlo": "dziennik"}
        else:
            # 0.25.35 (bramka f0f7a476): NIE udajemy, że okno karty to ostatnie wpisy — mówimy to wprost.
            wynik["wpisy_strona"] = {**strona, "ostrzezenie": OSTRZEZENIE_OGONA}
    return wynik


def okno_niepelne(sprawa: dict) -> bool:
    """Karta z oknem, przed którym są jeszcze wpisy (`wpisy_strona.kursor_wczesniej`)."""
    strona = sprawa.get("wpisy_strona")
    return isinstance(strona, dict) and bool(strona.get("kursor_wczesniej"))


def zalaczniki_sprawy(klient, sprawa: dict) -> list[dict]:
    """Załączniki CAŁEJ sprawy. Karta z oknem niesie pliki tylko swoich wpisów — wtedy `GET …/zalaczniki`
    (bez treści wpisów); serwer bez tej trasy albo błąd → pliki z karty, jak dotąd."""
    if okno_niepelne(sprawa):
        trasa = getattr(klient, "zalaczniki_sprawy", None)
        if callable(trasa):
            try:
                pozycje = trasa(str(sprawa.get("id")))
            except Exception:                      # noqa: BLE001 — pliki z okna są lepsze niż żadne
                pozycje = None
            if isinstance(pozycje, list):
                pozycje = sorted(pozycje, key=lambda z: z.get("entry_created_at") or "")
                return [z for z in pozycje
                        if not (z.get("url") and not z.get("storage_path") and not z.get("filename"))]
    return _zalaczniki(sprawa)


def _pobierz(klient, sprawa: dict, cel: Path, pakiet: Pakiet) -> None:
    razem = 0
    for numer, zal in enumerate(zalaczniki_sprawy(klient, sprawa), start=1):
        nazwa = _bezpieczna_nazwa(zal.get("original_filename") or zal.get("filename") or "")
        sciezka = cel / f"{numer:02d}-{nazwa}"
        rozmiar = int(zal.get("file_size") or 0)
        if sciezka.exists() and (not rozmiar or sciezka.stat().st_size == rozmiar):
            pakiet.pliki.append(sciezka)            # druga próba tego samego zadania
            razem += sciezka.stat().st_size
            continue
        if razem + rozmiar > LIMIT_RAZEM:
            pakiet.pominiete.append(f"{nazwa} (przekroczony sufit {LIMIT_RAZEM >> 20} MB na zadanie)")
            continue
        try:
            razem += klient.pobierz_zalacznik(str(zal["id"]), sciezka, limit_bajtow=LIMIT_PLIKU)
            pakiet.pliki.append(sciezka)
        except BladAPI as blad:
            pakiet.pominiete.append(f"{nazwa} ({blad})")
        except Exception as blad:                  # noqa: BLE001 — patrz `przygotuj`
            pakiet.pominiete.append(f"{nazwa} ({type(blad).__name__}: {blad})")


#: Ile wpisów oddaje karta sprawy (`GET /tickets/{id}`, `TicketOut.entries`) — 200 NAJSTARSZYCH.
#: Tyle samo mieści jedna strona dziennika (`GET …/entries`, `MAX_NA_STRONE`).
WPISOW_W_KARCIE = 200
#: Sufit stron dziennika przy dociąganiu (po 200) — 10 000 wpisów; dalej mówimy, że ucięliśmy.
MAX_STRON_DZIENNIKA = 50


def uzupelnij_dziennik(klient, sprawa: dict) -> int | None:
    """Podmień `sprawa["entries"]` na PEŁNY dziennik, gdy karta oddała tylko 200 najstarszych.

    ADVERTPR-1395 (20.11): na sprawie z 243 wpisami karta kończyła się na 19.11, więc „Ostatnie
    wpisy” w kontekście zadania i w `sf-kit sprawa` były ostatnimi z PIERWSZYCH 200 — a świeży
    wpis z 20.11 nie istniał dla agenta w żadnym poleceniu. Dziennik (`GET …/entries`) ma
    `razem` i stronicowanie, i ten sam kształt wpisu co karta (nadzbiór pól).

    Oddaje `razem` z dziennika, gdy dociągał, albo `None`, gdy nie było potrzeby lub odczyt
    padł — wtedy karta zostaje, jaka była (kontekst jest dodatkiem, nie warunkiem).
    """
    if sprawa.get("wpisy_strona") or len(sprawa.get("entries") or []) < WPISOW_W_KARCIE:
        return None                                # SF-755: karta z oknem ma już OSTATNIE wpisy
    pelne: list[dict] = []
    razem = None
    okno: dict = {}
    try:
        for strona in range(MAX_STRON_DZIENNIKA):
            odp = klient.wpisy_sprawy(str(sprawa.get("id")), limit=WPISOW_W_KARCIE,
                                      offset=strona * WPISOW_W_KARCIE) or {}
            pozycje = [p for p in odp.get("pozycje") or [] if isinstance(p, dict) and p.get("typ") != "grupa"]
            razem = odp.get("razem", razem)
            if odp.get("obcieto"):
                okno = {"w_oknie": odp.get("w_oknie"), "okno_od": odp.get("okno_od")}
            pelne += pozycje
            if len(odp.get("pozycje") or []) < WPISOW_W_KARCIE:
                break
    except Exception:                              # noqa: BLE001 — patrz docstring
        return None
    karta = [w for w in sprawa.get("entries") or [] if isinstance(w, dict)]
    if okno:
        # ADVERTPR-1831: powyżej sufitu odczytu SF oddaje w dzienniku tylko OKNO (`obcieto`, `okno_od`: nieliczne
        # starsze + najnowsze). Do 0.25.88 Kit pisał „resztę dociągnął”, a środek sprawy znikał bez słowa. Teraz luka
        # jest policzona i nazwana. Karta dochodzi bez dubli — na PROD (01.01) ma to samo okno, ale gdyby niosła wpisy
        # spoza niego, nie przepadną.
        znane = {str(w.get("id")) for w in pelne if w.get("id")}
        pelne = sorted(pelne + [w for w in karta if str(w.get("id")) not in znane],
                       key=lambda w: str(w.get("created_at") or ""))
        calosc = razem if isinstance(razem, int) else len(pelne)
        sprawa["dziennik_okno"] = {"razem": calosc, "oddane": len(pelne), "brakuje": max(0, calosc - len(pelne)),
                                   "okno_od": okno.get("okno_od"), "w_oknie": okno.get("w_oknie"), "obcieto": True}
    elif len(pelne) <= len(karta):
        return None
    sprawa["entries"] = pelne
    return razem if isinstance(razem, int) else len(pelne)


def zdanie_o_luce(sprawa: dict, wskazanie: str) -> str | None:
    """ADVERTPR-1831: jedno zdanie, gdy `uzupelnij_dziennik` nie objął całej sprawy (okno SF), inaczej `None`."""
    okno = sprawa.get("dziennik_okno") or {}
    if not okno.get("brakuje"):
        return None
    od = str(okno.get("okno_od") or "")[:16].replace("T", " ")
    return (f"UWAGA: sprawa ma {okno['razem']} wpisów, a SF oddaje ich odczytem {okno['oddane']} (okno: najnowsze "
            f"od {od or '?'} i nieliczne starsze) — brakuje {okno['brakuje']} wpisów ze środka sprawy. Pełna lista (treść "
            f"do 400 znaków): sf-kit os {wskazanie} --wszystkie; jeden wpis: sf-kit sprawa {wskazanie} --wpis <id>.")


def tresci_z_dziennika(klient, sprawa_id: str) -> dict[str, str]:
    """`{id wpisu: pełna treść}` z dziennika sprawy (`GET …/entries`, strony po 200).

    0.21.2 (ADVERTPR-1440): oś (`GET /timeline/…`) i rdzeń bloków (`GET /blocks/{id}`) ucinają
    treść do 400 znaków po stronie SF; dziennik oddaje ją w całości. Jeden przebieg po
    dzienniku zamiast zapytania na każdy długi wpis (na ADVERTPR-1420: 3 strony zamiast 53).
    """
    tresci: dict[str, str] = {}
    for strona in range(MAX_STRON_DZIENNIKA):
        odp = klient.wpisy_sprawy(sprawa_id, limit=WPISOW_W_KARCIE,
                                  offset=strona * WPISOW_W_KARCIE) or {}
        pozycje = odp.get("pozycje") or []
        for p in pozycje:
            if isinstance(p, dict) and p.get("id") and p.get("content") is not None:
                tresci[str(p["id"])] = str(p["content"])
        if len(pozycje) < WPISOW_W_KARCIE:
            break
    return tresci


def _wpis_tekstem(wpis: dict) -> str:
    autor = wpis.get("author_name") or wpis.get("author_email") or "?"
    kiedy = (wpis.get("created_at") or "")[:16].replace("T", " ")
    poziom = wpis.get("visibility") or ("internal" if wpis.get("is_internal") else "public")
    tresc = (wpis.get("content") or "").strip()
    if len(tresc) > LIMIT_WPISU:
        tresc = tresc[:LIMIT_WPISU] + f" […obcięte — {len(wpis['content'])} znaków; całość: `sf-kit sprawa <numer> --wszystkie`]"
    # SF-787: przy pliku jego uuid — bez niego `sf-kit zalacznik` nie miał czego pobrać (wykonawca bez `--json`)
    zal = [f"{z.get('original_filename') or z.get('filename') or 'plik'} [{z['id']}]" if z.get("id")
           else (z.get("original_filename") or z.get("filename")) for z in (wpis.get("attachments") or []) if isinstance(z, dict)]
    zal = [n for n in zal if n]
    ogon = (f"\n  (załączniki: {', '.join(zal)} — pobranie: `sf-kit zalacznik <id> --do <plik>`)"
            if any("[" in n for n in zal) else f"\n  (załączniki: {', '.join(zal)})") if zal else ""
    # 0.20.3 (ADVERTPR-1395): skrót id wpisu w nagłówku — po nim `wpis-wersje <sprawa> <id> --pelne`.
    ident = f" · [{str(wpis.get('id'))[:8]}]" if wpis.get("id") else ""
    return (f"- {kiedy} UTC · {autor} · {wpis.get('entry_type')} · {poziom}{ident}\n"
            f"  {tresc or '(bez treści)'}{ogon}")


def _tekst(sprawa: dict, pakiet: Pakiet, katalog_roboczy: Path) -> str:
    numer = (f"{sprawa.get('ticket_prefix')}-{sprawa.get('ticket_number')}"
             if sprawa.get("ticket_number") else sprawa.get("id"))
    opis = (sprawa.get("description") or "").strip()
    if len(opis) > LIMIT_OPISU:
        opis = opis[:LIMIT_OPISU] + " […obcięte — całość: `sf-kit sprawa <numer>`]"
    wpisy = [e for e in sorted(sprawa.get("entries") or [], key=lambda e: e.get("created_at") or "")
             if e.get("entry_type") in ("message", "note", "attachment", "created")]
    starsze = max(0, len(wpisy) - ILE_WPISOW)
    strona = sprawa.get("wpisy_strona") if okno_niepelne(sprawa) else None
    linie = [
        "--- KONTEKST SPRAWY (pobrany przez Kit przed startem; masz go, nie zgaduj) ---",
        f"Sprawa {numer}: {sprawa.get('title') or ''}".rstrip(),
        f"Status: {sprawa.get('status')} · priorytet: {sprawa.get('priority')}",
        "", "Opis sprawy:", opis or "(brak opisu)", "",
        *([strona["ostrzezenie"]] if strona and strona.get("ostrzezenie") else []),
        f"Ostatnie wpisy ({len(wpisy) - starsze} z {len(wpisy)}"
        + (f" w oknie {strona.get('zwrocono')} ostatnich z {strona.get('razem')} wpisów sprawy" if strona else "")
        + (f"; starsze: `sf-kit sprawa {sprawa.get('id')} --wszystkie`" if starsze or strona else "") + "):",
        *[_wpis_tekstem(e) for e in wpisy[starsze:]],
    ]
    if pakiet.pliki:
        linie += ["", f"Pliki ze sprawy (pobrane do katalogu roboczego, {len(pakiet.pliki)}):",
                  *[f"- {p.relative_to(katalog_roboczy)}" for p in pakiet.pliki]]
    if pakiet.pominiete:
        linie += ["", "NIE pobrano (brak = nie masz tego pliku, nie zakładaj jego treści):",
                  *[f"- {p}" for p in pakiet.pominiete]]
    linie += ["", "Doczytanie w trakcie pracy (odczyt w zakresie tego zadania, bez klucza w prompcie):",
              f"- `sf-kit sprawa {sprawa.get('id')}` — pełna karta sprawy",
              f"- `sf-kit sprawa {sprawa.get('id')} --wpis <id z nawiasu>` — jeden wpis w całości",
              "- `sf-kit zalacznik <id> --do <plik>` — pojedynczy załącznik",
              "--- KONIEC KONTEKSTU SPRAWY ---"]
    return "\n".join(linie)


def przygotuj(klient, zadanie: dict, *, katalog_roboczy: str | Path) -> Pakiet:
    """Pakiet kontekstu dla zadania przy sprawie. Zadanie bez sprawy → pusty pakiet."""
    ticket_id = zadanie.get("ticket_id")
    if not ticket_id:
        return Pakiet()
    katalog_roboczy = Path(katalog_roboczy)
    nazwa = _bezpieczna_nazwa(str(zadanie.get("external_id") or zadanie.get("id") or "zadanie"))
    cel = katalog_roboczy / KATALOG / nazwa
    pakiet = Pakiet(katalog=cel)
    try:
        sprawa = karta(klient, str(ticket_id), ostatnie=OKNO_KARTY)
    except Exception as blad:                      # noqa: BLE001
        # Każdy wyjątek, nie tylko `BladAPI`: kontekst jest DODATKIEM i jego brak nie ma prawa
        # wywrócić zadania, które przed SF-38 wykonałoby się bez niego. Typ wyjątku idzie
        # z nazwy do logu i do promptu — literówka (`AttributeError`) nie znika jako „brak sieci".
        blad = f"{type(blad).__name__}: {blad}" if not isinstance(blad, BladAPI) else str(blad)
        pakiet.pominiete.append(f"karta sprawy ({blad})")
        pakiet.tekst = ("--- KONTEKST SPRAWY ---\nNie udało się pobrać sprawy "
                        f"({blad}). Masz tylko treść zadania.\n--- KONIEC KONTEKSTU SPRAWY ---")
        return pakiet
    uzupelnij_dziennik(klient, sprawa)
    cel.mkdir(parents=True, exist_ok=True)
    _pobierz(klient, sprawa, cel, pakiet)
    pakiet.tekst = _tekst(sprawa, pakiet, katalog_roboczy)
    return pakiet

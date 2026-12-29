"""Kalendarz SF w Kicie (SF-628, tor SF-629): siatka, nadchodzące, terminy, wydarzenie, subskrypcje, moje kalendarze,
rezerwacje zasobów (SF-652).

v1.1.0 (13.12.2026) - APro Agents / borys-sf · SF-652: rezerwacje zasobów — lista, odwołanie, potwierdzenie
v1.0.0 (09.12.2026) - APro Agents / borys-sf

Czyste funkcje (okno dat, czas wydarzenia, linie wydruku) — polecenie w `cli.polecenie_kalendarz*`, HTTP w `api.Klient`.
Trasy SF: `/api/v1/calendar…` (kod `app/modules/calendar`, kontrakty `API-KALENDARZ-V2-589.md`,
`API-KALENDARZE-ZEWNETRZNE-589.md`).

DWIE RZECZY, KTÓRE KIT ROBI INACZEJ NIŻ ZWYKLE
1. **Nie bierze adresu kalendarza zewnętrznego z argumentu.** Adres `.ics` (Google „tajny adres”, link Outlooka,
   publiczny iCloud) daje pełny odczyt czyjegoś kalendarza każdemu, kto go zna. W argumencie zostałby w historii powłoki
   i w kontekście agenta. `moje-kalendarze --dodaj NAZWA --z-pliku PLIK` czyta go z pliku i nigdzie nie drukuje.
   (SF nie ma ekranu „Moje kalendarze” — kontrakt 589 dla frontu nie został zrobiony — więc Kit jest dziś jedyną drogą.)
2. **Nie drukuje adresu subskrypcji.** Adres feedu ICS niesie token, który działa jak hasło do kalendarza. `--nowa`
   zapisuje go do pliku 600 i drukuje tylko ścieżkę.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

#: Warstwy siatki. `external` (kalendarze ICS oglądającego) serwer pomija, dopóki nie poprosi się jawnie.
TYPY = ("ticket", "task", "milestone", "event", "external")
TYPY_DOMYSLNE = ("ticket", "task", "milestone", "event")
#: Najszersze okno, jakie przyjmie serwer (`router.MAKS_DNI_OKNA`).
MAKS_DNI = 400
DNI_TYGODNIA = ("pn", "wt", "śr", "cz", "pt", "so", "nd")
ETYKIETY_TYPU = {"ticket": "sprawa", "task": "zadanie", "milestone": "kamień", "event": "wydarzenie",
                 "external": "zewn."}


class ZleWejscie(ValueError):
    """Błąd danych od człowieka — komunikat gotowy do wydruku."""


def _data(tekst: str, nazwa: str) -> date:
    try:
        return date.fromisoformat(tekst)
    except ValueError:
        raise ZleWejscie(f"{nazwa}: podaj datę jako RRRR-MM-DD, nie „{tekst}”") from None


def okno(od: str | None, do: str | None, *, dni: int = 14, dzis: date | None = None) -> tuple[date, date]:
    """Okno siatki: bez dat = dziś + `dni`; samo `od` = od + `dni`; samo `do` = `dni` wstecz od `do`."""
    dzis = dzis or date.today()
    d_od = _data(od, "--od") if od else None
    d_do = _data(do, "--do") if do else None
    if d_od is None and d_do is None:
        d_od, d_do = dzis, dzis + timedelta(days=dni)
    elif d_do is None:
        d_do = d_od + timedelta(days=dni)
    elif d_od is None:
        d_od = d_do - timedelta(days=dni)
    if d_do < d_od:
        raise ZleWejscie("--do jest przed --od")
    if (d_do - d_od).days > MAKS_DNI:
        raise ZleWejscie(f"okno najwyżej {MAKS_DNI} dni (serwer odrzuci szersze)")
    return d_od, d_do


def typy(tekst: str | None, *, zewnetrzne: bool = False) -> list[str] | None:
    """`--typy sprawa,zadanie` albo nazwy API; `None` = domyślka serwera. `--zewnetrzne` dokłada warstwę ICS."""
    if not tekst and not zewnetrzne:
        return None
    po_polsku = {v: k for k, v in ETYKIETY_TYPU.items()} | {"zewnetrzne": "external", "kamien": "milestone",
                                                            "wydarzenia": "event", "sprawy": "ticket",
                                                            "zadania": "task"}
    wynik = []
    for kawalek in (tekst.split(",") if tekst else list(TYPY_DOMYSLNE)):
        k = kawalek.strip().lower()
        k = po_polsku.get(k, k)
        if k not in TYPY:
            raise ZleWejscie(f"--typy: nieznany typ „{kawalek.strip()}” (dozwolone: {', '.join(TYPY)})")
        if k not in wynik:
            wynik.append(k)
    if zewnetrzne and "external" not in wynik:
        wynik.append("external")
    return wynik


def strefa(nazwa: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(nazwa or "Europe/Warsaw")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("Europe/Warsaw")


def czas_wydarzenia(tekst: str, nazwa: str, tz: ZoneInfo) -> datetime:
    """„RRRR-MM-DD HH:MM” w strefie Organizacji albo ISO ze strefą → datetime ze strefą (serwer liczy w UTC)."""
    try:
        w = datetime.fromisoformat(tekst.strip().replace("Z", "+00:00"))
    except ValueError:
        raise ZleWejscie(f"{nazwa}: podaj „RRRR-MM-DD HH:MM” (strefa Organizacji), nie „{tekst}”") from None
    return w if w.tzinfo else w.replace(tzinfo=tz)


def cialo_wydarzenia(*, tytul: str, start: str, koniec: str | None, caly_dzien: bool, opis: str | None,
                     miejsce: str | None, tz: ZoneInfo) -> dict:
    tytul = (tytul or "").strip()
    if not tytul:
        raise ZleWejscie("--tytul jest wymagany")
    if caly_dzien:
        dzien = _data(start[:10], "--start")
        p = datetime.combine(dzien, time(12, 0), tzinfo=timezone.utc)   # południe UTC = ta sama data w każdej strefie
        k = None
    else:
        p = czas_wydarzenia(start, "--start", tz)
        k = czas_wydarzenia(koniec, "--koniec", tz) if koniec else p + timedelta(hours=1)
        if k < p:
            raise ZleWejscie("--koniec jest przed --start")
    cialo = {"title": tytul[:255], "starts_at": p.isoformat(), "all_day": bool(caly_dzien)}
    if k is not None:
        cialo["ends_at"] = k.isoformat()
    if opis:
        cialo["description"] = opis
    if miejsce:
        cialo["location"] = miejsce[:255]
    return cialo


def _czas(iso: str | None, tz: ZoneInfo) -> datetime | None:
    if not iso:
        return None
    try:
        w = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (w if w.tzinfo else w.replace(tzinfo=timezone.utc)).astimezone(tz)


def linia_pozycji(p: dict, tz: ZoneInfo) -> str:
    """„śr 10.12 09:00–10:00  wydarzenie  Tytuł  · SF-12” — całodniówka bez godzin, data z południa UTC."""
    start, koniec = _czas(p.get("starts_at"), tz), _czas(p.get("ends_at"), tz)
    if start is None:
        kiedy = "(bez daty)"
    elif p.get("all_day"):
        dzien = datetime.fromisoformat(str(p["starts_at"]).replace("Z", "+00:00")).date()
        kiedy = f"{DNI_TYGODNIA[dzien.weekday()]} {dzien:%d.%m}  cały dzień"
    else:
        kiedy = f"{DNI_TYGODNIA[start.weekday()]} {start:%d.%m %H:%M}"
        if koniec and koniec != start:
            kiedy += f"–{koniec:%H:%M}" if koniec.date() == start.date() else f" – {koniec:%d.%m %H:%M}"
    rodzaj = ETYKIETY_TYPU.get(p.get("type"), p.get("type") or "?")
    if p.get("powod") == "created":
        rodzaj += " (utworzona)"
    elif p.get("inherited"):
        rodzaj += " (termin sprawy)"
    dopisek = f"  · {p['ref']}" if p.get("ref") else ""
    return f"{kiedy:<26} {rodzaj:<22} {p.get('title') or ''}{dopisek}"


def linie_siatki(odp: dict) -> list[str]:
    tz = strefa(odp.get("timezone"))
    pozycje = sorted(odp.get("events") or [], key=lambda p: str(p.get("starts_at") or ""))
    linie = [linia_pozycji(p, tz) for p in pozycje]
    obciete = odp.get("truncated_days") or []
    if obciete:
        linie.append(f"UWAGA: w dniach {', '.join(obciete)} serwer obciął listę — zawęź --typy albo okno.")
    return linie


def linia_kalendarza_zewn(k: dict) -> str:
    stan = {"ok": "ok", "blad": "BŁĄD", "nigdy": "jeszcze nie pobrany"}.get(k.get("last_status"), k.get("last_status"))
    kiedy = k.get("last_fetch_at") or "—"
    wyl = "" if k.get("enabled", True) else "  [wyłączony]"
    linia = (f"{k.get('nazwa')}  ({k.get('url_maska')})  stan: {stan}, pobrano: {kiedy}, "
             f"wydarzeń: {k.get('last_event_count', 0)}{wyl}  id: {k.get('id')}")
    if k.get("last_error"):
        linia += f"\n    {k['last_error']}"
    return linia


def linia_subskrypcji(s: dict) -> str:
    stan = "unieważniona" if s.get("revoked_at") else "aktywna"
    uzyta = s.get("last_used_at") or "nigdy"
    return f"{s.get('label') or '(bez etykiety)'}  zakres: {s.get('scope')}  {stan}, ostatnio pobrana: {uzyta}  id: {s.get('id')}"


# ── rezerwacje zasobów (SF-652) — trasy `/calendar/rezerwacje…` (SF-629, `router_zasoby.py`) ──

#: Statusy rezerwacji w API i ich etykiety na wydruku.
STATUSY_REZERWACJI = {"potwierdzone": "potwierdzona", "do_potwierdzenia": "do potwierdzenia", "odwolane": "ODWOŁANA"}
#: Akcja Kita (= ostatni segment trasy API) → (status, którego oczekujemy w odpowiedzi, słowo do śladu na osi).
AKCJE_REZERWACJI = {"odwolaj": ("odwolane", "odwołana"), "potwierdz": ("potwierdzone", "potwierdzona")}
MAKS_NOTKA = 500


def czy_uuid(tekst: str | None) -> bool:
    """Rezerwację zmieniamy TYLKO po pełnym id — prefiks mógłby trafić w cudzą rezerwację, a to operacja na kliencie."""
    import uuid
    try:
        return str(uuid.UUID(str(tekst or ""))) == str(tekst or "").strip().lower()
    except ValueError:
        return False


def granica_dnia(tekst: str, nazwa: str, tz: ZoneInfo) -> str:
    """„RRRR-MM-DD” → początek tego dnia w strefie Organizacji, ISO ze strefą (API filtruje po `starts_at`)."""
    return datetime.combine(_data(tekst, nazwa), time(0, 0), tzinfo=tz).isoformat()


def okno_rezerwacji(od: str | None, do: str | None, tz: ZoneInfo) -> tuple[str | None, str | None]:
    """`--do` jest WŁĄCZNIE (cały dzień), więc do API idzie początek dnia następnego. Bez `--od` serwer bierze
    „od wczoraj” — przeszłe rezerwacje trzeba poprosić jawnie."""
    od_iso = granica_dnia(od, "--od", tz) if od else None
    do_iso = None
    if do:
        koniec = _data(do, "--do") + timedelta(days=1)
        do_iso = datetime.combine(koniec, time(0, 0), tzinfo=tz).isoformat()
        if od and _data(do, "--do") < _data(od, "--od"):
            raise ZleWejscie("--do jest przed --od.")
    return od_iso, do_iso


def zasob_po_nazwie(zasoby: list[dict], wskazanie: str) -> dict:
    """`--zasob` = id, slug albo dokładna nazwa (bez wielkości liter). Brak/niejednoznaczne = ZleWejscie z listą."""
    w = wskazanie.strip().lower()
    trafione = [z for z in zasoby if w in (str(z.get("id", "")).lower(), str(z.get("slug", "")).lower(),
                                           str(z.get("nazwa", "")).strip().lower())]
    if len(trafione) == 1:
        return trafione[0]
    znane = ", ".join(f"{z.get('slug')} ({z.get('nazwa')})" for z in zasoby) or "(Organizacja nie ma zasobów)"
    raise ZleWejscie(f"Nie znam zasobu „{wskazanie}”. Zasoby Organizacji: {znane}.")


def linia_rezerwacji(r: dict, tz: ZoneInfo) -> str:
    """„pt 19.12 10:00–11:00  do potwierdzenia  Studio Przykład  Tytuł  · sprawa <id>  id: <id>” (+ [KOLIZJA])."""
    start, koniec = _czas(r.get("starts_at"), tz), _czas(r.get("ends_at"), tz)
    kiedy = f"{DNI_TYGODNIA[start.weekday()]} {start:%d.%m %H:%M}" if start else "(bez daty)"
    if start and koniec and koniec.date() == start.date():
        kiedy += f"–{koniec:%H:%M}"
    stan = STATUSY_REZERWACJI.get(r.get("status"), r.get("status") or "?")
    if r.get("kolizja") and r.get("status") != "odwolane":
        stan = "KOLIZJA, " + stan
    sprawa = f"  · sprawa {r['ticket_id']}" if r.get("ticket_id") else ""
    return f"{kiedy:<20}  {stan:<26} {r.get('zasob_nazwa') or r.get('zasob_slug') or ''}  {r.get('title') or ''}{sprawa}  id: {r.get('id')}"


def tresc_sladu(r: dict, akcja: str, tz: ZoneInfo, notka: str | None) -> str:
    """Wewnętrzny wpis na sprawie rezerwacji — API kalendarza nie zostawia śladu na osi przy zmianie statusu."""
    start = _czas(r.get("starts_at"), tz)
    kiedy = f"{start:%d.%m.%Y %H:%M}" if start else "(bez daty)"
    linie = [f"Rezerwacja {r.get('zasob_nazwa') or r.get('zasob_slug') or 'zasobu'} na {kiedy} "
             f"{AKCJE_REZERWACJI[akcja][1]} {znacznik_sladu(r.get('id'))}."]
    if notka:
        linie.append(f"Notka: {notka}")
    return "\n\n".join(linie)


def znacznik_sladu(rezerwacja_id) -> str:
    """Stały fragment śladu — po nim Kit rozpoznaje własne ślady tej rezerwacji w dzienniku sprawy."""
    return f"(sf-kit rezerwacja, id {rezerwacja_id})"


def slad_juz_jest(pozycje: list[dict], rezerwacja_id: str, akcja: str, notka: str | None) -> str | None:
    """Id wpisu, gdy NAJNOWSZY ślad tej rezerwacji opisuje tę samą akcję (i notka nic nie dokłada) — wtedy powtórne
    `--odwolaj` nie dopisuje drugiego identycznego śladu (uwaga 3 bramki 2b3cfc4d). Inna akcja w międzyczasie
    (odwołana → potwierdzona → odwołana) albo nowa notka = nowy ślad."""
    znacznik = znacznik_sladu(rezerwacja_id)
    moje = [p for p in pozycje if isinstance(p, dict) and znacznik in str(p.get("content") or "")]
    if not moje:
        return None
    ostatni = max(moje, key=lambda p: str(p.get("created_at") or ""))
    tresc = str(ostatni.get("content") or "")
    if f"{AKCJE_REZERWACJI[akcja][1]} {znacznik}" not in tresc:
        return None
    if notka and f"Notka: {notka}" not in tresc:
        return None
    return str(ostatni.get("id") or "") or None


def sprawdz_notke(notka: str | None) -> str | None:
    if notka is None:
        return None
    n = notka.strip()
    if not n:
        raise ZleWejscie("--notka jest pusta.")
    if len(n) > MAKS_NOTKA:
        raise ZleWejscie(f"--notka ma {len(n)} znaków (najwyżej {MAKS_NOTKA}). Dłuższe ustalenia dopisz wpisem na sprawie.")
    return n

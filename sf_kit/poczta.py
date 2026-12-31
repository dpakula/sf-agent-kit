"""Poczta sprawy — logika bez sieci dla `sf-kit poczta wiadomosci|odpowiedz` (SF-491 1b).

v1.3.0 (30.12.2026) - APro Agents / ireneusz · SF-778: załączniki maila — `zalaczniki_do_pokazania`, `rozmiar_ludzki`,
  `wiersz` z listą plików, `nazwa_pliku`, `komunikat_odmowy_pliku` (pobranie: `sf-kit poczta zalacznik`).
v1.2.0 (30.12.2026) - APro Agents / ireneusz · SF-777: `serwer_bez_watku` + `BRAK_WATKU` — 422 na `w_odpowiedzi_na`
  (serwer bez SF-748) = czytelna odmowa, bez ponawiania zapisu bez pola wątku.
v1.1.0 (10.12.2026) - APro Agents / borys-sf · SF-633: `cialo_konta` + `haslo_z_pliku` — `sf-kit poczta konto ADRES --dla`
  (owner/admin Organizacji albo superadmin podpina skrzynkę dla członka). Hasło NIGDY z argumentu wiersza poleceń
  (widać je w `ps` i historii powłoki): plik, standardowe wejście albo pytanie bez echa.
v1.0.0 (01.12.2026) - APro Agents / borys-sf

Odpowiedź e-mailem na wiadomość sprawy idzie tą samą drogą co edytor w panelu: szkic (`POST /poczta/sprawy/{id}/
szkic/wersje` z `w_odpowiedzi_na`), potem — tylko na jawne życzenie — prośba o akcept (`szkic/akcept`) albo wysyłka
(`szkic/wyslij`). Kit składa szkic tak, jak „Odpowiedz wszystkim” w kliencie poczty:

- skrzynka „Z” = skrzynka, na którą przyszła wiadomość (`konto_id`),
- przychodząca: Do = nadawca, DW = pozostali adresaci i DW bez własnego adresu skrzynki,
- wychodząca (odpowiedź na własną wiadomość, np. przypomnienie): Do i DW jak w niej,
- temat „Re: …” bez podwajania przedrostka (Re/RE/Odp/AW/Fwd zostają, jak przyszły — dokładamy tylko gdy brak „Re/Odp”).

Bez `--na` Kit wybiera OSTATNIĄ PRZYCHODZĄCĄ wiadomość sprawy. Wiadomość spoza sprawy albo bez Message-ID = odmowa
przed zapisem (serwer i tak by odmówił, ale Kit mówi to po ludzku i nie zostawia pustego szkicu).
"""
from __future__ import annotations

import hashlib
import html
import re
from email.utils import getaddresses

#: Przedrostki odpowiedzi, po których NIE dokładamy kolejnego „Re:” (polski Outlook pisze „Odp:”, niemiecki „AW:”).
_PRZEDROSTEK_ODPOWIEDZI = re.compile(r"^\s*(re|odp|aw|sv|antw)\s*(\[\d+\])?\s*:", re.IGNORECASE)


class ZlaWiadomosc(ValueError):
    """Nie da się odpowiedzieć na tę wiadomość (obca sprawa, brak Message-ID, brak przychodzących)."""


def adres(wartosc: str | None) -> str:
    """Goły adres małymi literami; „Jan <jan@x.pl>” → „jan@x.pl”. Pusty/niepoprawny → ""."""
    pary = getaddresses([wartosc or ""])
    return pary[0][1].strip().lower() if pary and "@" in pary[0][1] else ""


def _unikalne(adresy, *, bez: set[str]) -> list[str]:
    wynik: list[str] = []
    for a in (adres(x) for x in adresy or []):
        if a and a not in bez and a not in wynik:
            wynik.append(a)
    return wynik


def temat_odpowiedzi(temat: str | None) -> str:
    t = (temat or "").strip()
    if not t:
        return "Re:"
    return t if _PRZEDROSTEK_ODPOWIEDZI.match(t) else f"Re: {t}"


def adresaci_odpowiedzi(wiadomosc: dict, *, wlasne: set[str]) -> tuple[list[str], list[str]]:
    """(Do, DW) dla „odpowiedz wszystkim”. `wlasne` = adresy skrzynek pytającego (nie piszemy sami do siebie)."""
    wlasne = {adres(a) for a in wlasne if adres(a)}
    if wiadomosc.get("kierunek") == "out":
        do = _unikalne(wiadomosc.get("adresaci"), bez=wlasne)
        return do, _unikalne(wiadomosc.get("dw"), bez=wlasne | set(do))
    do = _unikalne([wiadomosc.get("od")], bez=wlasne)
    dw = _unikalne(list(wiadomosc.get("adresaci") or []) + list(wiadomosc.get("dw") or []), bez=wlasne | set(do))
    if not do:            # nadawcą jest własna skrzynka (np. kopia do siebie) — odpowiadamy reszcie
        do, dw = dw[:1], dw[1:]
    return do, dw


def wybierz(pozycje: list[dict], sprawa_id: str) -> dict:
    """Ostatnia PRZYCHODZĄCA wiadomość sprawy z listy `GET /poczta/wiadomosci` (najnowsze pierwsze).

    Filtruje po `ticket_id` także po stronie Kita: serwer sprzed SF-491 1b nie zna `?sprawa=` i oddałby całą skrzynkę.
    """
    for p in pozycje:
        if str(p.get("ticket_id")) == sprawa_id and p.get("kierunek") == "in":
            return p
    raise ZlaWiadomosc("W tej sprawie nie ma przychodzącej wiadomości e-mail widocznej dla Twojego klucza. "
                       "Lista: sf-kit poczta wiadomosci <sprawa>; konkretną wskażesz przez --na <id>.")


def sprawdz(wiadomosc: dict, sprawa_id: str) -> None:
    if str(wiadomosc.get("ticket_id")) != sprawa_id:
        raise ZlaWiadomosc("Ta wiadomość nie należy do wskazanej sprawy — odpowiedź poszłaby w cudzym wątku.")
    if not wiadomosc.get("message_id"):
        raise ZlaWiadomosc("Ta wiadomość nie ma identyfikatora Message-ID (np. szkic albo import), więc nie da się "
                           "na nią odpowiedzieć w wątku. Wskaż inną przez --na <id>.")


def html_z_tekstu(tekst: str) -> str:
    """Treść z pliku jako bezpieczny HTML: akapity po pustej linii, `<br>` w akapicie, wszystko escapowane."""
    akapity = [a for a in re.split(r"\n\s*\n", tekst.replace("\r\n", "\n").strip()) if a.strip()]
    return "".join(f"<p>{html.escape(a.strip()).replace(chr(10), '<br>')}</p>" for a in akapity)


def szkic(wiadomosc: dict, tekst: str, *, wlasne: set[str], oczekiwany_nr: int | None) -> dict:
    """Ciało `POST /poczta/sprawy/{id}/szkic/wersje` (SzkicIn) — punkt kontrolny z wątkiem na wskazaną wiadomość."""
    do, dw = adresaci_odpowiedzi(wiadomosc, wlasne=wlasne)
    if not do:
        raise ZlaWiadomosc("Nie ma do kogo odpowiedzieć: wszyscy adresaci tej wiadomości to Twoje skrzynki.")
    cialo = {"konto_id": str(wiadomosc["konto_id"]), "do": do, "dw": dw,
             "temat": temat_odpowiedzi(wiadomosc.get("temat")), "tresc_html": html_z_tekstu(tekst),
             "tresc_text": tekst.strip(), "checkpoint": True, "w_odpowiedzi_na": str(wiadomosc["id"])}
    if oczekiwany_nr is not None:
        cialo["oczekiwany_nr"] = oczekiwany_nr
    return cialo


def serwer_bez_watku(blad) -> bool:
    """SF-777: 422 `extra_forbidden` na `w_odpowiedzi_na` = serwer SF bez SF-748 (`SzkicIn` nie zna pola wątku).

    Kit NIE ponawia zapisu bez pola: serwer podpiąłby wtedy szkic pod OSTATNIĄ wiadomość sprawy z Message-ID (także
    wychodzącą), a Do/DW/temat Kit wyliczył z wiadomości wybranej — odpowiedź poszłaby w innym wątku niż adresaci.
    """
    tresc = getattr(blad, "szczegoly", "") or str(blad)
    return getattr(blad, "kod", None) == 422 and "extra_forbidden" in tresc and "w_odpowiedzi_na" in tresc


#: Zdanie dla człowieka przy `serwer_bez_watku` — bez obejścia, z tym, co da się zrobić dziś.
BRAK_WATKU = ("serwer SF nie przyjmuje jeszcze wskazania wiadomości w szkicu (422 extra_forbidden "
              "w_odpowiedzi_na — poprawka SF-748 nie jest na tym serwerze). Szkicu NIE zapisałem i nie zapiszę go "
              "bez wątku, bo poszedłby pod ostatnią wiadomość sprawy, a nie pod wybraną. Odpowiedz z edytora sprawy "
              "w panelu SF albo ponów po wdrożeniu SF-748.")


def klucz_wysylki(sprawa_id: str, glowa_id: str, nr: int) -> str:
    """Idempotency-Key wysyłki: ta sama wersja tego samego szkicu = jedna wysyłka, także przy ponowieniu polecenia."""
    return "sf-kit-" + hashlib.sha256(f"{sprawa_id}|{glowa_id}|{nr}".encode()).hexdigest()[:40]


def jedna_linia(s) -> str:
    """Tekst z obcego maila (temat, nadawca, adresaci) do terminala: bez ESC i znaków sterujących, nowa linia = spacja —
    temat „x\\nSprawa: ABC-1” nie dopisze własnego wiersza nagłówków (jak nazwa pliku w `wiersz_pliku`)."""
    return "".join(c for c in " ".join(str(s or "").split()) if c.isprintable())


def wiersz(p: dict) -> str:
    kiedy = str(p.get("kiedy") or p.get("odebrana_at") or p.get("wyslana_at") or "")[:16].replace("T", " ")
    strzalka = "←" if p.get("kierunek") == "in" else "→"
    kto = jedna_linia(p.get("od") if p.get("kierunek") == "in" else ", ".join(p.get("adresaci") or []))
    linie = [f"{kiedy}  {strzalka} {kto or '?'}  [{p.get('stan')}]  {jedna_linia(p.get('temat')) or '(bez tematu)'}",
             f"    id: {p.get('id')}"]
    pliki, osadzone = zalaczniki_do_pokazania(p)
    linie += [f"    plik [{z.get('part')}] {wiersz_pliku(z)}" for z in pliki]
    if osadzone:
        linie.append(f"    (+{osadzone} osadzonych w treści — lista: sf-kit poczta zalacznik {p.get('id')} --osadzone)")
    return "\n".join(linie)


# ── SF-778: załączniki maila ──────────────────────────────────────────────────────────────────
#
# Karta i lista `GET /poczta/wiadomosci…` niosą `zalaczniki: [{part, nazwa, rozmiar, typ_naglowek, osadzony, cid,
# stan, typ_wykryty, rozmiar_pobrany, pobrano_at, odrzucenie}]`; plik: `GET /poczta/wiadomosci/{id}/zalaczniki/{part}`.
# Identyfikatorem pliku w obrębie wiadomości jest `part` (numer części MIME, np. „2” albo „1.2”), nie uuid.

#: Numer części MIME — sprawdzany przed żądaniem, żeby zła wartość dała zdanie, a nie 404 z adresu.
_PART = re.compile(r"^[0-9]+(\.[0-9]+)*$")


def to_part(wartosc: str | None) -> bool:
    return bool(_PART.match((wartosc or "").strip()))


def zalaczniki_do_pokazania(w: dict, *, osadzone: bool = False) -> tuple[list[dict], int]:
    """(pliki do pokazania, ile osadzonych pominięto). Osadzone (obrazki w treści, `cid`) domyślnie poza listą."""
    wszystkie = [z for z in (w.get("zalaczniki") or []) if isinstance(z, dict) and z.get("part")]
    if osadzone:
        return wszystkie, 0
    pliki = [z for z in wszystkie if not z.get("osadzony")]
    return pliki, len(wszystkie) - len(pliki)


def rozmiar_ludzki(bajty) -> str:
    try:
        n = int(bajty or 0)
    except (TypeError, ValueError):
        return "?"
    if n < 1024:
        return f"{n} B"
    if n < 1 << 20:
        return f"{n / 1024:.0f} KB"
    return f"{n / (1 << 20):.1f} MB"


def wiersz_pliku(z: dict) -> str:
    stan = z.get("stan")
    dopisek = f" · odrzucony: {z.get('odrzucenie') or 'typ pliku'}" if stan == "odrzucony" else ""
    typ = z.get("typ_wykryty") or z.get("typ_naglowek") or ""
    nazwa = "".join(c for c in str(z.get("nazwa") or "") if c.isprintable())     # nazwa z obcego maila: bez ESC i nowych linii
    return f"{nazwa or '(bez nazwy)'} · {rozmiar_ludzki(z.get('rozmiar'))}{f' · {typ}' if typ else ''}{dopisek}"


def nazwa_pliku(z: dict, zajete: set[str] | None = None) -> str:
    """Nazwa pliku na dysku: sama końcówka nazwy z maila (`../../x` nie wyjdzie z katalogu), bez znaków sterujących;
    pusta → `zalacznik-<part>`; zajęta w tym przebiegu → `<part>-<nazwa>` (dwa „scan.pdf” w jednym mailu). Zajętość bez
    wielkości liter i zapisu Unicode: na Macu i Windows `Scan.pdf` i `scan.pdf` to ten sam plik."""
    import unicodedata
    surowa = str(z.get("nazwa") or "").replace("\\", "/").split("/")[-1]
    czysta = "".join(c for c in surowa if c.isprintable()).strip().strip(".")
    nazwa = czysta or f"zalacznik-{z.get('part')}"
    if zajete is not None:
        def klucz(n: str) -> str:
            return unicodedata.normalize("NFC", n).casefold()
        while klucz(nazwa) in zajete:
            nazwa = f"{z.get('part')}-{nazwa}"
        zajete.add(klucz(nazwa))
    return nazwa


def komunikat_odmowy_pliku(szczegoly: str | None) -> str:
    """`detail` odmowy trasy pliku po ludzku: napis albo `{kod, komunikat}` (SF-300); inaczej ""."""
    import json
    try:
        d = json.loads(szczegoly or "")
    except (TypeError, ValueError):
        return ""
    w = d.get("detail") if isinstance(d, dict) else None
    if isinstance(w, dict):
        return str(w.get("komunikat") or w.get("kod") or "")[:300]
    return w.strip()[:300] if isinstance(w, str) else ""


#: SF-778 (zadanie a7822d8a): odmowy trasy pliku maila — zdanie po ludzku i co zrobić. Kody i powody z SF-300
#: (`poczta/router_odbior.py`, trasa `…/zalaczniki/{part}`); komunikat serwera Kit dokleja jako szczegół.
ODMOWY_PLIKU = {
    404: "nie ma takiego pliku albo wiadomości, albo Twój klucz jej nie widzi (klucz osobisty widzi tylko Twoje "
         "skrzynki) — sprawdź id i numer: sf-kit poczta wiadomosc <id>",
    409: "skrzynka tej wiadomości jest odpięta albo bez hasła (albo wiadomość nie przyszła z odbioru IMAP) — pliku nie "
         "ma skąd pobrać; skrzynkę podpina jej właściciel w Poczcie SF",
    410: "pliku nie ma już na serwerze poczty (wiadomość usunięta albo przeniesiona w skrzynce) — SF go nie pobierze",
    413: "plik przekracza limit Organizacji (rozmiar pojedynczego pliku albo miejsce na pliki z poczty) — limity "
         "zmienia administrator Organizacji",
    422: "SF odrzucił plik przy kontroli typu (np. plik wykonywalny albo typ niezgodny z nazwą) — nie da się go pobrać",
    502: "serwer poczty nie oddał pliku (sieć albo logowanie do skrzynki) — spróbuj ponownie za chwilę",
}


def opis_odmowy_pliku(kod: int | None, szczegoly: str | None = None, *, rezerwa: str = "") -> str:
    """Odmowa pliku maila po ludzku: zdanie dla kodu (z nim w nawiasie) + komunikat serwera, gdy coś dodaje.
    Kod spoza słownika = komunikat serwera albo `rezerwa` (tekst błędu Kita)."""
    serwer = komunikat_odmowy_pliku(szczegoly)
    zdanie = ODMOWY_PLIKU.get(kod or 0)
    if not zdanie:
        return serwer or rezerwa or f"SF odmówił ({kod})"
    return f"{zdanie} ({kod})" + (f". SF: {serwer}" if serwer else "")


def naglowki_wiadomosci(w: dict) -> list[str]:
    """SF-778: nagłówki wiadomości do `poczta wiadomosc` — bez treści (maile klientów niosą dane osobowe)."""
    kiedy = str(w.get("odebrana_at") or w.get("wyslana_at") or "")[:16].replace("T", " ") or "—"
    kierunek = {"in": "przychodząca", "out": "wychodząca"}.get(str(w.get("kierunek") or ""), w.get("kierunek") or "—")
    linie = [f"Temat:  {jedna_linia(w.get('temat')) or '(bez tematu)'}",
             f"Od:     {jedna_linia(w.get('od')) or '—'}",
             f"Do:     {jedna_linia(', '.join(w.get('adresaci') or [])) or '—'}"]
    if w.get("dw"):
        linie.append(f"DW:     {jedna_linia(', '.join(w.get('dw') or []))}")
    linie += [f"Data:   {kiedy} · {kierunek} · stan {w.get('stan') or '—'}",
              f"Sprawa: {w.get('ticket_id') or '— (poza sprawą)'}",
              f"id:     {w.get('id') or '—'}"]
    return linie


# ── SF-633: skrzynka dla wskazanego członka ───────────────────────────────────────────────────

_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def to_uuid(wartosc: str) -> bool:
    return bool(_UUID.match((wartosc or "").strip()))


def haslo_z_pliku(tekst: str) -> str:
    """Hasło z pliku albo standardowego wejścia: pierwsza linia bez końcowego `\\n`/`\\r` (spacje w środku i na brzegach
    zostają — to część hasła). Pusta = ValueError (bez treści w komunikacie)."""
    haslo = (tekst or "").split("\n", 1)[0].rstrip("\r")
    if not haslo:
        raise ValueError("Pusty plik hasła — pierwsza linia ma zawierać hasło skrzynki.")
    return haslo


def cialo_konta(adres_skrzynki: str, haslo: str, owner_user_id: str, *, wlasciciel: str = "osoba",
                nazwa: str | None = None, login: str | None = None, imap_host: str | None = None,
                smtp_host: str | None = None, organizacja_id: str | None = None) -> dict:
    """Ciało `POST /poczta/konta` (albo `/super-admin/poczta/konta` z `organizacja_id`). Puste pola pomijamy:
    serwery z domeny adresu wylicza SF (`konta.serwery`), tak samo jak w panelu."""
    a = adres(adres_skrzynki)
    if not a:
        raise ValueError(f"To nie jest adres e-mail: {adres_skrzynki}")
    if wlasciciel not in ("osoba", "oba"):
        raise ValueError("--wlasciciel: osoba albo oba (skrzynka Organizacji nie ma osoby-właściciela)")
    cialo = {"adres": a, "haslo": haslo, "owner_user_id": owner_user_id, "wlasciciel": wlasciciel,
             "nazwa_wyswietlana": nazwa, "login": login, "imap_host": imap_host, "smtp_host": smtp_host,
             "organizacja_id": organizacja_id}
    return {k: v for k, v in cialo.items() if v is not None}

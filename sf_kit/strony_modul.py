"""Moduł Stron w Kicie — `sf-kit strony …`, etap A: odczyt (ADVERTPR-1435, projekt borysa 36af4dc1).

v1.6.0 (31.12.2026) - APro Agents / ireneusz-localhost · SF-795 `podglad`: pełny dokument wersji roboczej, ramka 390 px
v1.5.0 (31.12.2026) - APro Agents / ireneusz-localhost · SF-792 `pola` (PATCH /sites/{id}: domena, publikacja_base…) i
  SF-793 `obrazy` / `obraz-wgraj` (zasoby serwisu: sygnatura, ≤ 10 MB, id = sha256[:32] jak w SF)

v1.4.0 (30.12.2026) - APro Agents / ireneusz-localhost · `podbicie_wersji` + `OSTRZEZENIE_WERSJI`: zgody-teksty/kategorie, które
  podbiją `wersja_tekstu` (ponow_pytanie albo nowa kategoria) — stare zgody przestają działać od razu (SF-781 wariant A)
v1.3.0 (30.12.2026) - APro Agents / ireneusz-localhost · reguła „jeden H1”: stan w manifeście, ślad `wynik.naglowki` w publikacjach
v1.2.0 (30.12.2026) - APro Agents / ireneusz-localhost · `meta --z`: nieznany klucz/kolumna = odmowa całego pliku, alias `meta.opis`
v1.1.0 (30.12.2026) - APro Agents / ireneusz-localhost · `meta --z plik`: tytuł i opis wielu podstron z pliku (CSV/JSON)
v1.0.0 (24.12.2026) - APro Agents / ireneusz-localhost

Trasy (PROD c5860555, `modules/strony/router.py`, każda przyjmuje klucz osobisty i sprawdza widoczność serwisu):
`GET /sites`, `/sites/{id}`, `/sites/{id}/pages?limit=500`, `/pages/{pid}/tresc`, `/pages/{pid}/wersje`,
`/publications`, `/stan-sieci`, `/wydanie/podglad`, `/manifest`, `/zgody`, `/zgody/statystyki`, `/analityka`,
`/nawigacja`. Kit tylko czyta: etap A nie zapisuje niczego (B — treść i publikacja, C — ustawienia — po decyzjach Q1–Q3).

Serwis wskazujesz slugiem, domeną, adresem, dokładną nazwą albo id (to samo dopasowanie co `pomiar-stron`); podstronę
ścieżką (`/blog/`), slugiem albo id.
"""
from __future__ import annotations

import json

from . import pomiar_stron

#: Akcja → (podścieżka trasy pod /sites/{id}, czy potrzebuje podstrony)
AKCJE = {
    "podstrony": ("pages?limit=500", False),
    "tresc": ("pages/{pid}/tresc", True),
    "wersje": ("pages/{pid}/wersje", True),
    "publikacje": ("publications", False),
    "stan": ("stan-sieci", False),
    "wydanie": ("wydanie/podglad", False),
    "manifest": ("manifest", False),
    "zgody": ("zgody", False),
    "analityka": ("analityka", False),
    "nawigacja": ("nawigacja", False),
    "pola": ("", False),            # SF-792: karta serwisu; z `--ustaw` = zapis (PATCH /sites/{id})
    "obrazy": ("assets", False),    # SF-793: zasoby serwisu (obrazy)
}

#: Etap B (zapis). `True` = wymaga `--sprawa` (Q1 b, decyzja Agaty 24.12 14:00: publikacja, cofnięcie, wycofanie).
ZAPISY = {"zatwierdz": False, "przywroc": False, "meta": False, "wydaj": True, "przywroc-wydanie": True,
          "wycofaj": True, "obraz-wgraj": False}
#: SF-760 cz. 2: klucz opisu strony w `meta` (SF `OPIS_META_STRONY`: „`opis`, `noindex`, `og_title`…”; builder bierze
#: `strona.opis` do `description` i JSON-LD).
KLUCZ_OPISU = "opis"
#: Zapis z pliku przez `tresc --z` też jest zapisem (bez `--sprawa`: strona w sieci się nie zmienia).
STATUSY_KONCOWE = ("gotowa", "blad", "wycofana", "zaplanowana", "zastapiona")

_STAN_W_WYDANIU = {"nowa": "NOWA", "zmieniona": "ZMIENIONA", "bez_zmian": "bez zmian", "usunieta": "USUNIĘTA"}


def wczytaj_bloki(tekst: str) -> list[dict]:
    """Plik treści: lista bloków albo obiekt z `bloki` (tak jak oddaje `tresc --do`). Każdy blok musi mieć `id` i `typ`."""
    try:
        dane = json.loads(tekst)
    except json.JSONDecodeError as blad:
        raise ZleWejscie(f"Plik treści to nie JSON: {blad}") from None
    bloki = dane.get("bloki") if isinstance(dane, dict) else dane
    if not isinstance(bloki, list) or not bloki:
        raise ZleWejscie("Plik treści: oczekuję listy bloków albo obiektu {\"bloki\": [...]} (niepustej).")
    zle = [i for i, b in enumerate(bloki, 1) if not isinstance(b, dict) or not b.get("id") or not b.get("typ")]
    if zle:
        raise ZleWejscie(f"Bloki bez `id` albo `typ`: pozycje {', '.join(map(str, zle))}.")
    ids = [b["id"] for b in bloki]
    if len(ids) != len(set(ids)):
        raise ZleWejscie("Powtórzone `id` bloków — każdy blok musi mieć własne.")
    return bloki


def _rdzen(b: dict) -> str:
    return json.dumps({k: b.get(k) for k in ("typ", "wariant", "nazwa", "pola")}, ensure_ascii=False, sort_keys=True)


def roznica(stare: list[dict], nowe: list[dict]) -> dict:
    """Różnica bloków po `id`: dodane, zmienione, usunięte, bez zmian, czy zmieniła się kolejność."""
    s = {b.get("id"): b for b in stare}
    n = {b.get("id"): b for b in nowe}
    wspolne = [i for i in n if i in s]
    return {"dodane": [i for i in n if i not in s], "usuniete": [i for i in s if i not in n],
            "zmienione": [i for i in wspolne if _rdzen(s[i]) != _rdzen(n[i])],
            "bez_zmian": [i for i in wspolne if _rdzen(s[i]) == _rdzen(n[i])],
            "kolejnosc": [i for i in [b.get("id") for b in stare] if i in n] != [i for i in n if i in s]}


def linie_roznicy(r: dict) -> list[str]:
    out = [f"Różnica bloków: dodane {len(r['dodane'])}, zmienione {len(r['zmienione'])}, usunięte {len(r['usuniete'])}, "
           f"bez zmian {len(r['bez_zmian'])}" + (", ZMIENIONA KOLEJNOŚĆ" if r["kolejnosc"] else "")]
    for etykieta, klucz in (("+", "dodane"), ("~", "zmienione"), ("-", "usuniete")):
        out.extend(f"  {etykieta} {i}" for i in r[klucz])
    return out


def bez_zmian(r: dict) -> bool:
    return not (r["dodane"] or r["usuniete"] or r["zmienione"] or r["kolejnosc"])


def wybierz_wersje(wersje: list[dict], numer: int) -> dict:
    trafione = [w for w in wersje if (w.get("numer") or w.get("wersja")) == numer]
    if not trafione:
        raise ZleWejscie(f"Nie ma wersji {numer}. Lista: sf-kit strony <serwis> wersje <podstrona>")
    return trafione[0]


def aktualne_wydanie(publikacje: list[dict]) -> dict | None:
    aktualne = [p for p in publikacje if p.get("aktualne")]
    if aktualne:
        return aktualne[0]
    gotowe = [p for p in publikacje if p.get("status") == "gotowa"]
    return gotowe[0] if gotowe else None


def nowe_wydanie(przed: list[dict], po: list[dict]) -> dict | None:
    """Wydanie, którego nie było przed zleceniem (polling po 504 / braku odpowiedzi)."""
    znane = {str(p.get("id")) for p in przed}
    nowe = [p for p in po if str(p.get("id")) not in znane]
    return nowe[0] if nowe else None


def tresc_sladu(*, akcja: str, serwis: dict, org: str, wynik: dict | None, podglad: dict | None,
                przed: dict | None, plik_przed: str | None, ponowienie: str | None) -> str:
    """Wpis na sprawie (Q1 b): co zmieniono, id publikacji, plik „przed”, jak cofnąć. Bez treści stron i danych osób."""
    opis = {"wydaj": "wydanie serwisu (publikacja na żywą domenę)",
            "przywroc-wydanie": "cofnięcie serwisu do składu wcześniejszego wydania",
            "wycofaj": "WYCOFANIE serwisu: publiczny adres zgaszony (treść w bazie została)"}[akcja]
    w = wynik or {}
    linie = [f"## Strony: {opis} · {serwis.get('slug')} · {pomiar_stron.czysta_domena(serwis.get('domena')) or '—'}",
             "", "**Sedno**",
             f"- Kit (`sf-kit strony {serwis.get('slug')} {akcja}`), Organizacja `{org}`. "
             f"Wynik: status **{w.get('status') or 'nieznany'}**, publikacja `{w.get('id') or '—'}`."]
    if w.get("blad"):
        linie.append(f"- Błąd budowy z SF: {str(w['blad'])[:300]} — odwiedzający widzą poprzednie wydanie.")
    if podglad:
        p = podglad.get("podsumowanie") or {}
        zmiany = [s for s in podglad.get("strony") or [] if s.get("wejdzie")]
        linie.append(f"- Co weszło: {p.get('wejdzie', 0)} stron (nowe {p.get('nowe', 0)}, usunięte {p.get('usuniete', 0)}):")
        linie.extend(f"  - {_STAN_W_WYDANIU.get(s.get('stan'), s.get('stan'))} `{s.get('sciezka')}` "
                     f"(zmienionych bloków {s.get('blokow_zmienionych', 0)})" for s in zmiany[:40])
    linie += ["", "**Jak cofnąć**"]
    if przed and przed.get("id"):
        linie.append(f"- Poprzednie wydanie: `{przed.get('id')}` z {_kiedy(przed.get('zlecona_at'))}. Cofnięcie "
                     f"(pages:admin): `sf-kit --org {org} strony {serwis.get('slug')} przywroc-wydanie {przed.get('id')} "
                     f"--sprawa <ta sprawa>`")
    else:
        linie.append("- Nie było wcześniejszego wydania — cofnięcie = `wycofaj` (gasi adres).")
    if ponowienie:
        linie.append(f"- Ponowne włączenie: {ponowienie}")
    if plik_przed:
        linie.append(f"- Stan „przed” (podgląd wydania i lista wydań) zapisany lokalnie u wykonawcy: `{plik_przed}`")
    return "\n".join(linie)


class ZleWejscie(ValueError):
    """Złe argumenty / brak trafienia — kod 2 albo 1, bez zgadywania."""


def znajdz_serwis(serwisy: list[dict], wskazanie: str) -> dict:
    trafione, _ = pomiar_stron.wybierz_strony(serwisy, [wskazanie])
    if not trafione:
        # SF-760: podpowiedź najbliższego dopasowania (slug, domena) zamiast samego „nie znalazłem”.
        import difflib
        klucz = pomiar_stron.czysta_domena(wskazanie) or (wskazanie or "").strip().lower()
        kandydaci = {}
        for s in serwisy:
            for w in (s.get("slug"), pomiar_stron.czysta_domena(s.get("domena")),
                      pomiar_stron.czysta_domena(s.get("publikacja_base"))):
                if w:
                    kandydaci[str(w).lower()] = s.get("slug")
        blisko = difflib.get_close_matches(klucz, list(kandydaci), n=1, cutoff=0.6)
        podp = f" Czy chodzi o „{kandydaci[blisko[0]]}”?" if blisko else ""
        raise ZleWejscie(f"Nie znalazłem serwisu „{wskazanie}” w tej Organizacji.{podp} Lista: sf-kit strony")
    if len(trafione) > 1:
        raise ZleWejscie(f"„{wskazanie}” pasuje do {len(trafione)} serwisów — podaj slug albo id.")
    return trafione[0]


def wskazuje(p: dict, wskazanie: str) -> bool:
    """Czy `wskazanie` (id, slug albo ścieżka) pasuje do podstrony `p`."""
    w = (wskazanie or "").strip()
    return (str(p.get("id", "")).lower() == w.lower() or str(p.get("slug", "")).lower() == w.lower()
            or _norm(p.get("sciezka")) == _norm(w))


def znajdz_podstrone(podstrony: list[dict], wskazanie: str) -> dict:
    w = (wskazanie or "").strip()
    pasujace = [p for p in podstrony if wskazuje(p, w)]
    if not pasujace:
        raise ZleWejscie(f"Nie znalazłem podstrony „{wskazanie}”. Lista: sf-kit strony <serwis> podstrony")
    if len(pasujace) > 1:
        raise ZleWejscie(f"„{wskazanie}” pasuje do {len(pasujace)} podstron (różne języki?) — podaj id.")
    return pasujace[0]


def _norm(s) -> str:
    s = str(s or "").strip().lower()
    return "/" + s.strip("/") if s.strip("/") else "/"


def _kiedy(w) -> str:
    return str(w).replace("T", " ")[:16] if w else "—"


def _tak(b) -> str:
    return "tak" if b else "nie"


def linie_serwisow(serwisy: list[dict]) -> list[str]:
    if not serwisy:
        return ["Ta Organizacja nie ma serwisów w module Stron (albo klucz ich nie widzi)."]
    out = []
    for s in serwisy:
        pod = s.get("podsumowanie") or {}
        up = s.get("moje_uprawnienia") or {}
        prawa = "".join(z for z, k in (("c", "czytanie"), ("r", "redagowanie"), ("a", "administrowanie")) if up.get(k))
        out.append(f"{s.get('slug'):<24} {pomiar_stron.czysta_domena(s.get('domena')) or '(bez domeny)':<26} "
                   f"{s.get('status') or '?':<10} stron {pod.get('liczba_stron', '?'):<4} "
                   f"wydanie {_kiedy(pod.get('ostatnia_publikacja_at'))}  "
                   f"{'w sieci' if pod.get('w_sieci') else 'POZA SIECIĄ'}  prawa: {prawa or '—'}")
    out.append(f"\n{len(serwisy)} serw. Prawa: c = czytanie, r = redagowanie (pages:write), a = administrowanie (pages:admin).")
    return out


def linie_karty(s: dict) -> list[str]:
    pod = s.get("podsumowanie") or {}
    up = s.get("moje_uprawnienia") or {}
    return [f"Serwis {s.get('nazwa')} ({s.get('slug')}) · {s.get('status')} · tryb {s.get('tryb')}",
            f"  domena: {s.get('domena') or '—'} · stron: {pod.get('liczba_stron', '?')} · ostatnie wydanie: "
            f"{_kiedy(pod.get('ostatnia_publikacja_at'))} · {'w sieci' if pod.get('w_sieci') else 'POZA SIECIĄ'}",
            f"  szablon: {pod.get('szablon') or '—'} · zgody: {pod.get('ui_tryb') or '—'} / consent mode "
            f"{pod.get('consent_mode') or '—'}",
            f"  Twoje prawa: czytanie {_tak(up.get('czytanie', True))}, redagowanie {_tak(up.get('redagowanie'))}, "
            f"administrowanie {_tak(up.get('administrowanie'))}",
            f"  id: {s.get('id')}",
            "",
            "Dalej: sf-kit strony " + str(s.get("slug")) + " " + " | ".join(AKCJE) + "  [--json]"]


def linie_podstron(podstrony: list[dict]) -> list[str]:
    out = []
    for p in sorted(podstrony, key=lambda p: (str(p.get("sciezka")), p.get("jezyk") or "")):
        rob, opub = p.get("wersja_robocza_id"), p.get("wersja_opublikowana_id")
        stan = ("opublikowana" if opub and rob == opub else
                "SZKIC nowszy niż opublikowana" if opub and rob else
                "tylko szkic" if rob else "bez treści")
        out.append(f"{p.get('sciezka'):<36} {str(p.get('tytul') or '')[:40]:<40} {p.get('jezyk') or '':<3} "
                   f"{p.get('status') or '':<11} {stan}")
    out.append(f"\n{len(podstrony)} podstron.")
    return out


def linie_tresci(t: dict, podstrona: dict) -> list[str]:
    bloki = t.get("bloki") or []
    zrodlo = "opublikowana (brak szkicu)" if t.get("opublikowana") else "wersja robocza"
    out = [f"Treść {podstrona.get('sciezka')} — {zrodlo}, {len(bloki)} bloków, wersja {t.get('wersja_id') or '—'}"]
    for i, b in enumerate(bloki, 1):
        typ = b.get("typ") or b.get("type") or "?"
        tekst = " ".join(str(v) for k, v in (b.get("dane") or b.get("pola") or b).items()
                         if isinstance(v, str) and k not in ("typ", "type", "id"))
        out.append(f"  {i:>2}. {typ:<22} {' '.join(tekst.split())[:90]}")
    out.append("\nPełne bloki: --json albo --do plik.json")
    return out


def linie_wersji(wersje: list[dict]) -> list[str]:
    out = []
    for w in wersje:
        nr = w.get("numer") or w.get("wersja")
        out.append(f"  v{nr:<4} {_kiedy(w.get('utworzona_at') or w.get('created_at'))}  {w.get('autor') or '—':<24} "
                   f"{'OPUBLIKOWANA ' + _kiedy(w.get('opublikowana_at')) if w.get('opublikowana') or w.get('opublikowana_at') else '':<29} "
                   f"{(w.get('notatka') or '')[:60]}")
    return out or ["Brak wersji."]


def _skrot_wyniku(wynik) -> str:
    """` · H1: 3 stron (bez stylu 1) · ostrzeżeń 2` z `wynik` publikacji; pusty napis, gdy nie ma czego pokazać."""
    w = wynik if isinstance(wynik, dict) else {}
    nag = [x for x in (w.get("naglowki") or []) if isinstance(x, dict)]
    ostrz = w.get("ostrzezenia") or []
    out = ""
    zmienione = [x for x in nag if x.get("akcja") != "brak_kandydata"]
    if zmienione:
        bez = sum(1 for x in zmienione if x.get("wyglad") == "bez_stylu")
        out += f" · H1: {len(zmienione)} stron" + (f" (bez stylu {bez})" if bez else "")
    brak = len(nag) - len(zmienione)
    if brak:
        # SF af3d63eb: strona bez H1 i bez nagłówka do awansu też trafia do śladu — reguła na niej niespełniona.
        out += f" · BEZ H1 {brak}"
    if ostrz:
        out += f" · ostrzeżeń {len(ostrz)}"
    return out


def linie_publikacji(publikacje: list[dict]) -> list[str]:
    out = []
    for p in publikacje:
        out.append(f"  {str(p.get('id'))[:8]}  {_kiedy(p.get('zlecona_at'))}  {p.get('status') or '?':<10} "
                   f"{p.get('zakres') or '':<8} stron {p.get('stron') if p.get('stron') is not None else '?':<4} "
                   f"{p.get('zlecil') or '—':<24}{'  AKTUALNE' if p.get('aktualne') else ''}"
                   f"{'  wycofane ' + _kiedy(p.get('wycofana_at')) if p.get('wycofana_at') else ''}"
                   f"{'  BŁĄD: ' + str(p.get('blad'))[:80] if p.get('blad') else ''}"
                   f"{_skrot_wyniku(p.get('wynik'))}")
    if any(_skrot_wyniku(p.get("wynik")) for p in publikacje):
        out.append("Szczegóły (strony z regułą „jeden H1”, ostrzeżenia): sf-kit strony <serwis> publikacje <id>")
    return out or ["Serwis nie ma jeszcze wydań."]


def znajdz_publikacje(publikacje: list[dict], wskazanie: str) -> dict:
    """Wydanie po id albo jego początku (≥ 6 znaków, jak w liście). Kilka trafień albo brak = `ZleWejscie`."""
    w = (wskazanie or "").strip().lower()
    if len(w) < 6:
        raise ZleWejscie("podaj id wydania albo co najmniej 6 jego pierwszych znaków (z `strony <serwis> publikacje`).")
    trafione = [p for p in publikacje if str(p.get("id") or "").lower().startswith(w)]
    if not trafione:
        raise ZleWejscie(f"nie ma wydania „{wskazanie}” na liście publikacji tego serwisu.")
    if len(trafione) > 1:
        raise ZleWejscie(f"„{wskazanie}” pasuje do {len(trafione)} wydań — podaj dłuższy początek id.")
    return trafione[0]


_AKCJE_H1 = {"znacznik": "oznaczony data-sf-h1", "awans": "awans", "zdegradowano": "nadmiarowe H1 → H2",
             "bez_zmian": "bez zmian", "brak_kandydata": "BRAK KANDYDATA na H1"}


def linie_publikacji_szczegoly(p: dict) -> list[str]:
    """Jedno wydanie: ślad reguły „jeden H1” (`wynik.naglowki`) i ostrzeżenia wydania (`wynik.ostrzezenia`)."""
    w = p.get("wynik") if isinstance(p.get("wynik"), dict) else {}
    out = linie_publikacji([p])[:1]
    nag = [x for x in (w.get("naglowki") or []) if isinstance(x, dict)]
    if nag:
        brak = sum(1 for x in nag if x.get("akcja") == "brak_kandydata")
        out.append(f"Reguła „jeden H1” zmieniła {len(nag) - brak} stron"
                   + (f", na {brak} bez H1 (brak nagłówka do awansu — oznacz tytuł w treści data-sf-h1)" if brak else "")
                   + ":")
        for x in nag:
            akcja = _AKCJE_H1.get(x.get("akcja"), x.get("akcja") or "?")
            if x.get("akcja") == "awans" and x.get("awans_z"):
                akcja += f" z {x['awans_z']}"
            if x.get("zdegradowane"):
                akcja += f", {x['zdegradowane']}× H1 → H2"
            wyglad = {"zachowany": "wygląd zachowany", "bez_stylu": "BEZ STYLU",
                      "nie_dotyczy": "wygląd bez zmian"}.get(x.get("wyglad"), str(x.get("wyglad") or "?"))
            h1 = str(x.get("h1") or "").strip()
            po = 0 if x.get("akcja") == "brak_kandydata" else 1
            out.append(f"  {str(x.get('sciezka') or '?'):<36} H1 {x.get('h1_przed', '?')} → {po} · {akcja} · {wyglad}"
                       + (f" · „{h1[:60]}”" if h1 else ""))
            for b in x.get("braki") or []:
                out.append(f"      brak: {b}")
    elif "naglowki" not in w:
        out.append("Reguła „jeden H1”: brak śladu (wyłączona w manifeście tego wydania albo niczego nie zmieniła).")
    ostrz = w.get("ostrzezenia") or []
    if ostrz:
        out.append(f"Ostrzeżenia wydania ({len(ostrz)}):")
        out.extend(f"  - {o}" for o in ostrz)
    else:
        out.append("Ostrzeżenia wydania: brak.")
    return out


def linie_stanu(s: dict | None) -> list[str]:
    if not s:
        return ["Stan sieci nieznany (serwis bez domeny albo jeszcze nie sprawdzony)."]
    return [f"{s.get('adres')}: {'W SIECI' if s.get('w_sieci') else 'NIE ODPOWIADA'} · HTTP {s.get('kod_http') or '—'} · "
            f"stron w sieci {s.get('stron_w_sieci') if s.get('stron_w_sieci') is not None else '?'} · "
            f"ostatnia zmiana {s.get('ostatnia_zmiana') or '—'} · sprawdzono {_kiedy(s.get('sprawdzono_at'))}"
            + (f"\n  błąd: {s['blad']}" if s.get("blad") else "")]


def linie_wydania(w: dict) -> list[str]:
    p = w.get("podsumowanie") or {}
    out = [f"Co wejdzie do następnego wydania: {p.get('wejdzie', 0)} stron (nowe {p.get('nowe', 0)}, usunięte "
           f"{p.get('usuniete', 0)}), bez zmian {p.get('bez_zmian', 0)}"
           + (f", BLOKUJĄCE {p['blokujace']}" if p.get("blokujace") else "")]
    if p.get("sklad_znany") is False:
        out.append("  UWAGA: skład ostatniego wydania nieznany — porównanie przybliżone.")
    for s in w.get("strony") or []:
        if not s.get("wejdzie") and not s.get("blokuje_publikacje"):
            continue
        zmiana = f"bloki {s.get('blokow_przed', 0)} → {s.get('blokow_po', 0)}, zmienione {s.get('blokow_zmienionych', 0)}"
        out.append(f"  {_STAN_W_WYDANIU.get(s.get('stan'), s.get('stan')):<10} {s.get('sciezka'):<36} {zmiana}"
                   + (f"  BLOKUJE: {s.get('powod')}" if s.get("blokuje_publikacje") else ""))
    out.append("Wejdą tylko wersje ZATWIERDZONE (publikuj podstronę); szkic do wydania nie wchodzi.")
    return out


#: Klucze `strona.naglowki`, które czyta generator SF (`naglowki.ustawienia`, reguła „jeden H1”).
KLUCZE_NAGLOWKOW = ("jeden_h1", "awans_z", "podmiana_tekstu", "css")


_POZIOMY_AWANSU = ("h2", "h3", "h4", "h5", "h6")


def stan_jeden_h1(strona: dict | None) -> tuple[str, str]:
    """`(stan, zdanie)` reguły „jeden H1” z `strona` manifestu. Stan: `wlaczona` | `wylaczona` | `zla_wartosc`.

    SF włącza regułę WYŁĄCZNIE przy `strona.naglowki.jeden_h1 is True` (bool) — napis "true", 1 albo literówka
    w kluczu przechodzą import i po cichu nic nie robią; tu to widać, zanim ktoś uzna, że reguła działa."""
    cfg = (strona or {}).get("naglowki") if isinstance(strona, dict) else None
    if cfg is None:
        return "wylaczona", "wyłączona (brak `strona.naglowki` w manifeście)"
    if not isinstance(cfg, dict):
        return "zla_wartosc", (f"ZŁA WARTOŚĆ: `strona.naglowki` to {type(cfg).__name__}, a ma być obiekt — "
                               f"SF zignoruje regułę")
    obce = sorted(k for k in cfg if k not in KLUCZE_NAGLOWKOW)
    uwaga = (f"; nieznane klucze {', '.join(obce)} (SF je pomija — literówka?)" if obce else "")
    wartosc = cfg.get("jeden_h1")
    if wartosc is True:
        # Pokazujemy to, czego SF UŻYJE (`naglowki.ustawienia`): poziomy spoza h2–h6 odpadają, pusta lista = h2.
        podane = cfg.get("awans_z")
        awans = [p for p in podane if p in _POZIOMY_AWANSU] if isinstance(podane, list) else []
        zle = [k for k, dobre in (("awans_z", podane is None or (isinstance(podane, list) and len(awans) == len(podane))),
                                  ("podmiana_tekstu", isinstance(cfg.get("podmiana_tekstu", False), bool)),
                                  ("css", isinstance(cfg.get("css", ""), str))) if not dobre]
        if zle:
            uwaga += f"; zła wartość {', '.join(zle)} (SF ją pomija, a następny import odrzuci)"
        return "wlaczona", (f"WŁĄCZONA · awans z {', '.join(awans) or 'h2'}"
                            f" · podmiana tekstu {_tak(cfg.get('podmiana_tekstu') is True)}"
                            f" · CSS ręczny {_tak(isinstance(cfg.get('css'), str))}{uwaga}")
    if wartosc is None or wartosc is False:
        return ("zla_wartosc" if obce else "wylaczona"), f"wyłączona (`jeden_h1` {json.dumps(wartosc)}){uwaga}"
    return "zla_wartosc", (f"ZŁA WARTOŚĆ: `jeden_h1` = {json.dumps(wartosc, ensure_ascii=False)} "
                           f"({type(wartosc).__name__}) — SF włącza regułę tylko przy true (bool), zignoruje{uwaga}")


def linie_manifestu(m: dict) -> list[str]:
    return [f"Manifest v{m.get('wersja')} · git {str(m.get('git_sha') or '—')[:10]} · zaimportowany "
            f"{_kiedy(m.get('zaimportowany_at'))}",
            "  typy stron: " + ", ".join(str(t.get("kod") or t.get("nazwa") or t) for t in m.get("typy_stron") or []),
            "  typy bloków: " + ", ".join(str(t.get("kod") or t.get("nazwa") or t) for t in m.get("typy_blokow") or []),
            "  jeden H1 (strona.naglowki.jeden_h1): " + stan_jeden_h1(m.get("strona"))[1]]


def linie_zgod(z: dict) -> list[str]:
    cm = z.get("consent_mode") or {}
    ui = z.get("ui") or {}
    return [f"Zgody: skonfigurowane {_tak(z.get('skonfigurowany'))} · aktywne {_tak(z.get('aktywna'))} · kompletne "
            f"{_tak(z.get('kompletna'))} · okno {ui.get('tryb', '—')} · consent mode "
            f"{cm.get('tryb') or cm.get('wersja') or json.dumps(cm, ensure_ascii=False)[:60]}",
            f"  zmieniono {_kiedy(z.get('zmieniono_at'))} · możesz zmieniać: {_tak(z.get('moze_zmieniac'))} · wersja tekstu "
            f"{((z.get('konfiguracja') or {}) if isinstance(z.get('konfiguracja'), dict) else {}).get('wersja_tekstu') or '—'}"]


def linie_analityki(a: dict) -> list[str]:
    return [f"Analityka: skonfigurowana {_tak(a.get('skonfigurowany'))} · pomiar własny {_tak(a.get('pomiar_wlasny'))} · "
            f"piksel Meta {a.get('meta_pixel_id') or '—'} · Ads {a.get('ads') or '—'} · tryb {a.get('tryb_zgody')}",
            f"  CAPI {_tak(a.get('capi_wlaczony'))} (token: {a.get('capi_token')}) · tryb testowy Meta "
            f"{_tak(a.get('meta_tryb_testowy'))} · zmieniono {_kiedy(a.get('zmieniono_at'))} przez "
            f"{a.get('zmieniono_przez') or '—'} · możesz zmieniać: {_tak(a.get('moze_zmieniac'))}"]


# ── etap C: ustawienia serwisu (ADVERTPR-1435; GO Agaty 24.12 na f83efe39; Q1 b) ───────────────────────────────────
#: akcja → (metoda, trasa pod /sites/{id}, trasa odczytu „przed”, kiedy działa). Każda wymaga `--sprawa` i pages:admin.
USTAWIENIA = {
    "zgody-ui": ("PUT", "zgody/ui", "zgody", "od razu na żywej stronie (widget zgód, bez wydania)"),
    "zgody-teksty": ("PUT", "zgody/teksty", "zgody", "od razu na żywej stronie (widget zgód, bez wydania)"),
    "zgody-kategorie": ("PUT", "zgody/kategorie", "zgody", "od razu na żywej stronie (widget zgód, bez wydania)"),
    "zgody-narzedzia": ("PUT", "zgody/narzedzia", "zgody", "od razu na żywej stronie (GTM, piksele — bez wydania)"),
    "zgody-consent-mode": ("PUT", "zgody/consent-mode", "zgody", "od razu na żywej stronie (bez wydania)"),
    "analityka": ("PUT", "analityka", "analityka", "od razu (konfiguracja pomiaru serwisu)"),
    "nawigacja": ("PUT", "nawigacja", "nawigacja", "nowa wersja manifestu, aktywna od razu; na stronie po wydaniu"),
    "manifest-import": ("POST", "manifest/import", "manifest", "nowa wersja manifestu z repo; na stronie po wydaniu"),
    "manifest-aktywuj": ("POST", "manifest/aktywuj", "manifest", "przełącza wersję manifestu; na stronie po wydaniu"),
}
#: Akcje, które biorą plik `--z` (pozostałe: argument albo nic).
Z_PLIKU = ("zgody-ui", "zgody-teksty", "zgody-kategorie", "zgody-narzedzia", "analityka", "nawigacja")
#: Pola, które SF przyjmuje tylko z SESJI OSOBY (klucz API → 403 `potwierdza_osoba`) — Kit mówi to przed żądaniem.
_TYLKO_OSOBA = {("zgody-consent-mode", "zaawansowany"): "consent mode „zaawansowany” (tag Google przed zgodą)",
                ("analityka", "zawsze"): "tryb_zgody „zawsze” (zdarzenia serwera bez zgody)"}
_POLA_ANALITYKI = ("meta_pixel_id", "ads", "tryb_zgody", "capi_wlaczony", "meta_tryb_testowy", "meta_test_event_code",
                   "pomiar_wlasny")
_POLA_NARZEDZI = ("gtm", "google_ads", "meta_piksele", "openai_piksel", "rejestr", "polityka")
_POLA_UI = ("tryb", "odmowa", "akcent", "baner", "znacznik_pozycja", "telefon_przyciski", "dokumenty", "kolor_akcentu",
            "kolor_na_akcencie", "kolor_napisu")


def cialo_ustawien(akcja: str, *, dane: dict | None, cel: str | None, przed: dict | None,
                   notatka: str | None = None) -> tuple[dict | None, dict | None]:
    """(ciało, parametry zapytania) dla akcji etapu C. `ZleWejscie` = kod 2 bez żądania."""
    if akcja in Z_PLIKU and not isinstance(dane, dict):
        raise ZleWejscie(f"{akcja}: plik --z musi zawierać obiekt JSON.")
    if akcja == "zgody-consent-mode":
        tryb = (cel or "").strip().lower()
        if tryb not in ("podstawowy", "zaawansowany"):
            raise ZleWejscie("zgody-consent-mode: podaj tryb `podstawowy` albo `zaawansowany`.")
        if (akcja, tryb) in _TYLKO_OSOBA:
            raise ZleWejscie(f"{_TYLKO_OSOBA[(akcja, tryb)]} potwierdza tylko OSOBA w panelu SF (sesja człowieka) — "
                             f"klucz API tego nie zrobi (SF odpowie 403 potwierdza_osoba). Poproś administratora serwisu.")
        return {"tryb": tryb}, None
    if akcja == "analityka":
        if dane.get("tryb_zgody") == "zawsze" or dane.get("potwierdzam"):
            raise ZleWejscie(f"{_TYLKO_OSOBA[('analityka', 'zawsze')]} potwierdza tylko OSOBA w panelu SF — klucz API "
                             f"tego nie zrobi. Usuń `tryb_zgody: zawsze` / `potwierdzam` z pliku.")
        obce = sorted(set(dane) - set(_POLA_ANALITYKI))
        if obce or not dane:
            raise ZleWejscie(f"analityka: pola spoza kontraktu {obce or '(pusto)'}; dozwolone: {', '.join(_POLA_ANALITYKI)}.")
        return dict(dane), None
    if akcja == "nawigacja":
        nav = dane.get("nawigacja", dane)
        manifest_id = (przed or {}).get("manifest_id")
        if not manifest_id:
            raise ZleWejscie("nawigacja: SF nie podał bieżącej wersji manifestu (manifest_id) — nie zapisuję na ślepo.")
        return {"nawigacja": nav, "manifest_id": str(manifest_id)}, None
    if akcja == "manifest-import":
        return ({"notatka": notatka[:300]} if notatka else {}), None
    if akcja == "manifest-aktywuj":
        if not cel:
            raise ZleWejscie("manifest-aktywuj: podaj id wersji manifestu (z `strony <serwis> manifest --json`).")
        return None, {"manifest_id": cel}
    if not dane:
        raise ZleWejscie(f"{akcja}: plik --z jest pusty.")
    if akcja in ("zgody-teksty", "zgody-kategorie") and not isinstance(dane.get("ponow_pytanie", False), bool):
        # SF (pydantic) czyta "true", "yes", "1" i 1 jako prawdę i podbija wersję — `podbicie_wersji` widzi tylko prawdziwe
        # true, więc taki plik omijał `--podbij-wersje`. Bramka 30.12: wartość inna niż true/false = odmowa bez żądania.
        raise ZleWejscie(f"{akcja}: `ponow_pytanie` ma być true albo false bez cudzysłowu (jest {dane['ponow_pytanie']!r}).")
    return dict(dane), None


# ── wersja tekstu zgód (SF-781 wariant A, arek-sf c77b1dac) ───────────────────────────────────────────────────
#
# Obowiązująca wersja = `wersja_tekstu` z `GET /api/v1/public/zgody/{serwis}`. SF podnosi ją (`modules/strony/zgody.py`
# `ustaw_kategorie` / teksty) przy `ponow_pytanie` (teksty i kategorie) albo gdy `zgody-kategorie` DOKŁADA kategorię, której
# stara zgoda nie obejmowała; zmiana opisu, usunięcie kategorii, wygląd i tryb — nie. Pierwsza wersja (serwis bez wersji)
# też jest „podbiciem”, ale nie unieważnia niczyich zgód — Kit wtedy nie ostrzega. Stara zgoda przestaje działać OD RAZU
# (bez okna przejściowego); serwis ze starą integracją (wersja wpisana na stałe w kodzie) odrzuca wtedy nowe zgody.
OSTRZEZENIE_WERSJI = (
    "Ta zmiana PODBIJE wersję tekstu zgód{stara}: {powod}. Od zapisu każdy odwiedzający zobaczy okno zgód ponownie, a "
    "dotychczasowe zgody przestają działać OD RAZU (bez okna przejściowego). Serwis, który ma wersję wpisaną na stałe w "
    "swoim kodzie (stara integracja zamiast odczytu `wersja_tekstu` z `GET /api/v1/public/zgody/{{serwis}}`), musi ją "
    "zmienić w tej samej chwili — inaczej odrzuca nowe zgody (np. zdarzenia CAPI, gclid). Panel SF pokazuje wersję "
    "tylko do odczytu; podbicie robi wyłącznie API/Kit, i to tylko z jawnym `--podbij-wersje`.")


def podbicie_wersji(akcja: str, cialo: dict | None, przed: dict | None) -> tuple[str, str] | None:
    """(powód, stara wersja), gdy zapis `akcja` z `cialo` podbije `wersja_tekstu` serwisu z istniejącą wersją; inaczej None."""
    if akcja not in ("zgody-teksty", "zgody-kategorie") or not isinstance(cialo, dict):
        return None
    konf = (przed or {}).get("konfiguracja") if isinstance((przed or {}).get("konfiguracja"), dict) else {}
    stara = str(konf.get("wersja_tekstu") or "").strip()
    if not stara:
        return None
    if cialo.get("ponow_pytanie") is True:
        return "`ponow_pytanie: true` („Zapytaj ponownie”)", stara
    if akcja == "zgody-kategorie" and isinstance(cialo.get("kategorie"), list):
        byly = {str(k) for k in (konf.get("kategorie") or [])}
        nowe = sorted({str(k.get("id")) for k in cialo["kategorie"] if isinstance(k, dict) and k.get("id")} - byly)
        if nowe:
            return f"nowa kategoria {', '.join(nowe)} (stara zgoda jej nie obejmowała)", stara
    return None


def zdanie_podbicia(podbicie: tuple[str, str]) -> str:
    powod, stara = podbicie
    return OSTRZEZENIE_WERSJI.format(stara=f" (teraz {stara})", powod=powod)


def plik_przywrocenia(akcja: str, przed: dict | None) -> dict | None:
    """Gotowy plik `--z`, który przywraca stan sprzed zmiany (tam, gdzie odczyt ma te same pola co zapis)."""
    p = przed or {}
    if akcja == "analityka":
        return {k: p.get(k) for k in _POLA_ANALITYKI if k in p} or None
    if akcja == "nawigacja":
        return {"nawigacja": p.get("nawigacja")} if p.get("nawigacja") is not None else None
    konf = p.get("konfiguracja") if isinstance(p.get("konfiguracja"), dict) else {}
    if akcja == "zgody-ui" and isinstance(p.get("ui"), dict):
        return {k: v for k, v in p["ui"].items() if k in _POLA_UI} or None
    if akcja == "zgody-teksty" and konf.get("teksty"):
        return {"teksty": konf["teksty"]}
    if akcja == "zgody-narzedzia" and isinstance(konf.get("narzedzia"), dict):
        wynik = {k: v for k, v in konf["narzedzia"].items() if k in _POLA_NARZEDZI}
        for k in ("rejestr", "polityka"):
            if k in konf:
                wynik[k] = konf[k]
        return wynik or None
    return None


def jak_cofnac(akcja: str, *, org: str, slug: str, przed: dict | None, plik_cofniecia: str | None) -> str:
    p = przed or {}
    k = f"sf-kit --org {org} strony {slug}"
    if akcja in ("nawigacja", "manifest-import", "manifest-aktywuj") and p.get("manifest_id"):
        return f"`{k} manifest-aktywuj {p['manifest_id']} --sprawa <ta sprawa>` (poprzednia wersja manifestu)"
    if akcja == "zgody-consent-mode":
        cm = p.get("consent_mode") or {}
        poprzedni = cm.get("tryb") or cm.get("wersja")
        return (f"`{k} zgody-consent-mode {poprzedni} --sprawa <ta sprawa>`" if poprzedni
                else "tryb sprzed zmiany jest w pliku „przed”")
    if plik_cofniecia:
        return f"`{k} {akcja} --z {plik_cofniecia} --sprawa <ta sprawa>` (plik z wartościami sprzed zmiany)"
    return "wartości sprzed zmiany są w pliku „przed” — to samo polecenie z nimi w pliku --z"


def tresc_sladu_ustawien(*, akcja: str, serwis: dict, org: str, cialo: dict | None, zapytanie: dict | None,
                         plik_przed: str | None, cofniecie: str, kiedy_dziala: str) -> str:
    """Wpis na sprawie (Q1 b) po zmianie ustawień: co zmieniono (klucze, bez treści tekstów), kiedy działa, jak cofnąć."""
    zmiana = sorted((cialo or {}).keys()) or sorted((zapytanie or {}).keys())
    return "\n".join([
        f"## Strony: zmiana ustawień `{akcja}` · {serwis.get('slug')} · "
        f"{pomiar_stron.czysta_domena(serwis.get('domena')) or '—'}",
        "", "**Sedno**",
        f"- Kit (`sf-kit strony {serwis.get('slug')} {akcja}`), Organizacja `{org}`. Zmienione pola: "
        f"{', '.join(f'`{z}`' for z in zmiana) or '—'}.",
        f"- Kiedy działa: {kiedy_dziala}.",
        "", "**Jak cofnąć**", f"- {cofniecie}",
        f"- Stan „przed” zapisany lokalnie u wykonawcy: `{plik_przed}`" if plik_przed else "- Plik „przed”: nie zapisany.",
    ])


def cialo_meta(strona: dict, *, tytul: str | None, opis: str | None) -> tuple[dict, list[str]]:
    """SF-760 cz. 2: ciało `PATCH …/pages/{p}` i linie „przed → po”. SF zastępuje `meta` w całości, więc wysyłamy
    PEŁNY słownik z odczytu z podmienionym `opis` (pozostałe klucze nietknięte). `opis=""` = usuń opis; `None` = bez
    zmian. Puste ciało = nic do zmiany."""
    cialo: dict = {}
    linie: list[str] = []
    if tytul is not None:
        nowy = tytul.strip()
        if not nowy:
            raise ZleWejscie("Tytuł strony nie może być pusty.")
        if len(nowy) > 300:
            raise ZleWejscie(f"Tytuł ma {len(nowy)} znaków — SF przyjmuje najwyżej 300.")
        if nowy != (strona.get("tytul") or ""):
            cialo["tytul"] = nowy
            linie.append(f"  tytuł: „{strona.get('tytul') or ''}” → „{nowy}”")
    if opis is not None:
        # 0.25.43 (watcher c7b958c3): bez pola `meta` w odczycie zapis skasowałby `noindex` i resztę — odmowa.
        if not isinstance(strona.get("meta"), dict):
            raise ZleWejscie("SF nie oddał pola `meta` tej strony — nie zapiszę opisu, bo skasowałbym pozostałe "
                             "ustawienia (np. `noindex`). Nic nie zmieniłem.")
        meta = dict(strona["meta"])
        stary = str(meta.get(KLUCZ_OPISU) or "")
        nowy = opis.strip()
        if nowy != stary:
            if nowy:
                meta[KLUCZ_OPISU] = nowy
            else:
                meta.pop(KLUCZ_OPISU, None)
            cialo["meta"] = meta
            linie.append(f"  opis (meta.{KLUCZ_OPISU}): „{stary}” → „{nowy}”" + ("" if nowy else " (usunięty)"))
            if len(nowy) > 160:
                linie.append(f"  uwaga: opis ma {len(nowy)} znaków — wyszukiwarki zwykle pokazują ~155–160.")
    return cialo, linie


#: `meta --z`: najwięcej wierszy w jednym pliku — dłuższa lista to kilka plików (każdy zapis = odczyt + PATCH + odczyt).
MAX_WIERSZY_META = 500
#: Nazwy kolumn/kluczy wskazujących podstronę (jak argument `<podstrona>`: ścieżka, slug albo id).
KLUCZE_STRONY = ("strona", "page_id", "id", "sciezka", "slug")


#: Nagłówki po polsku, tak jak wpisuje je człowiek w Excelu.
NAGLOWKI_META = {"tytuł": "tytul", "ścieżka": "sciezka", "title": "tytul", "description": "opis",
                 "meta.opis": "opis"}   # `meta.opis` — tak pole nazywa odczyt strony (i paczki z niego robione)
#: Jedyne klucze/kolumny `meta --z`. Każdy inny = odmowa CAŁEGO pliku: `tagi-lodz.json` z `meta.opis` (przed aliasem)
#: przeszedłby po cichu z samymi tytułami, a kolumna „Tytuł dziś” obok „Tytuł nowy” to zaproszenie do pomyłki.
KLUCZE_META = (*KLUCZE_STRONY, "tytul", "opis")


def _klucz_meta(k) -> str:
    n = str(k if k is not None else "").strip().lower()
    return NAGLOWKI_META.get(n, n)


def _opis_kluczy() -> str:
    return " | ".join(KLUCZE_META) + " (także: " + ", ".join(NAGLOWKI_META) + ")"


def tekst_pliku_meta(bajty: bytes, nazwa: str = "") -> tuple[str, str | None]:
    """(treść, uwaga). Polski Excel zapisuje „CSV” w Windows-1250, a „Tekst Unicode” w UTF-16 — czytamy oba; JSON tylko UTF-8."""
    if bajty[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return bajty.decode("utf-16"), None
    try:
        return bajty.decode("utf-8-sig"), None
    except UnicodeDecodeError:
        if nazwa.lower().endswith(".json"):
            raise ZleWejscie("Plik JSON nie jest w UTF-8 — zapisz go w tym kodowaniu.") from None
    try:
        return bajty.decode("cp1250"), "plik jest w kodowaniu Windows-1250 (Excel) — sprawdź polskie litery w planie"
    except UnicodeDecodeError:
        raise ZleWejscie("Nie umiem odczytać kodowania pliku — zapisz go jako „CSV UTF-8”.") from None


def wczytaj_meta_hurtem(tekst: str, nazwa: str = "") -> list[dict]:
    """`meta --z`: wiersze `{"strona", "tytul", "opis", "wiersz"}` z JSON (lista obiektów) albo CSV (nagłówek; `,` `;`
    albo tabulator). `tytul`/`opis` = None → bez zmian. JSON: `"opis": ""` usuwa opis; w CSV pusta komórka = bez zmian
    (CSV nie odróżni pustego od braku). Błędy całego pliku zbiera i podnosi RAZEM (`ZleWejscie`) — nic nie jest
    zapisywane, dopóki plik nie jest w całości poprawny."""
    import csv
    import io as _io
    tekst = tekst.lstrip("\ufeff")
    bledy_csv: list[str] = []
    surowe: list[tuple[int, dict, bool]] = []          # (nr wiersza, wartości, czy z JSON)
    if nazwa.lower().endswith(".json") or tekst.lstrip()[:1] in ("[", "{"):
        try:
            dane = json.loads(tekst)
        except ValueError as blad:
            raise ZleWejscie(f"Plik nie jest poprawnym JSON-em: {blad}") from None
        if isinstance(dane, dict):
            dane = dane.get("strony") if isinstance(dane.get("strony"), list) else [dane]
        if not isinstance(dane, list) or not all(isinstance(x, dict) for x in dane):
            raise ZleWejscie("JSON: oczekuję listy obiektów {\"strona\", \"tytul\", \"opis\"} (albo {\"strony\": [...]}).")
        for i, x in enumerate(dane, 1):
            zmapowane: dict = {}
            nieznane = [str(k) for k in x if _klucz_meta(k) not in KLUCZE_META]
            if nieznane:
                bledy_csv.append(f"wiersz {i}: nieznany klucz " + ", ".join(f"„{k}”" for k in nieznane)
                                 + f" — dozwolone: {_opis_kluczy()}")
                continue
            for k, v in x.items():
                n = _klucz_meta(k)
                if n in zmapowane:
                    bledy_csv.append(f"wiersz {i}: pole „{n}” podane dwa razy (np. `opis` i `meta.opis`)")
                    break
                zmapowane[n] = v
            else:
                surowe.append((i, zmapowane, True))
    else:
        # Separator z NAGŁÓWKA, nie z `csv.Sniffer`: ten zgaduje po treści, a w opisach są przecinki i średniki.
        naglowek = tekst.lstrip("\r\n").split("\n", 1)[0]
        separator = max(";\t,", key=naglowek.count)
        czytnik = csv.DictReader(_io.StringIO(tekst.lstrip("\r\n"), newline=""), delimiter=separator)
        oryginalne = list(czytnik.fieldnames or [])
        # puste nagłówki osobno (`#1`, `#2`): pod jedną nazwą DictReader zostawiłby tylko ostatnią wartość
        czytnik.fieldnames = [_klucz_meta(n) or f"#{i}" for i, n in enumerate(oryginalne, 1)]
        naglowki = czytnik.fieldnames
        nieznane = [str(o).strip() for o, n in zip(oryginalne, naglowki) if n[:1] != "#" and n not in KLUCZE_META]
        powtorzone = sorted({n for n in naglowki if n and naglowki.count(n) > 1})
        if nieznane or powtorzone:
            raise ZleWejscie("CSV, nagłówek (wiersz 1): "
                             + (("nieznana kolumna " + ", ".join(f"„{k}”" for k in nieznane)) if nieznane else "")
                             + ("; " if nieznane and powtorzone else "")
                             + (("ta sama kolumna dwa razy: " + ", ".join(powtorzone)) if powtorzone else "")
                             + f" — dozwolone: {_opis_kluczy()}. Nic nie zapisałem.")
        if not any(k in naglowki for k in KLUCZE_STRONY) or not ({"tytul", "opis"} & set(naglowki)):
            raise ZleWejscie("CSV: pierwsza linia to nagłówek z kolumną strony (strona | page_id | sciezka | slug) "
                             "i co najmniej jedną z: tytul, opis.")
        for nr, w in enumerate(czytnik, 2):
            if any((x or "").strip() for x in (w.pop(None, None) or [])):
                # `Opony, felgi` bez cudzysłowu: ucięty tytuł, a reszta w opisie — zapisalibyśmy to na stronie klienta
                bledy_csv.append(f"wiersz {nr}: więcej kolumn niż w nagłówku — pole z „{separator}” w treści weź w cudzysłów")
                continue
            if any((w.pop(k) or "").strip() for k in [k for k in w if k[:1] == "#"]):
                bledy_csv.append(f"wiersz {nr}: wartość w kolumnie bez nagłówka")
                continue
            wiersz = {(k or "").strip().lower(): (v.strip() if isinstance(v, str) else v) for k, v in w.items()}
            if not any(wiersz.values()):
                continue                                    # pusta linia
            surowe.append((nr, {k: (v if v not in ("", None) else None) for k, v in wiersz.items()}, False))
    if len(surowe) > MAX_WIERSZY_META:
        raise ZleWejscie(f"Plik ma {len(surowe)} wierszy — najwyżej {MAX_WIERSZY_META} na raz; podziel na kilka plików.")
    wynik, bledy, widziane = [], bledy_csv, {}
    for nr, w, z_json in surowe:
        wskazania = [str(w[k]).strip() for k in KLUCZE_STRONY if w.get(k) not in (None, "")]
        strona = wskazania[0] if wskazania else ""
        tytul, opis = w.get("tytul"), w.get("opis")
        if not strona:
            bledy.append(f"wiersz {nr}: brak strony (kolumna strona | page_id | sciezka | slug)")
            continue
        if tytul is None and opis is None:
            bledy.append(f"wiersz {nr} ({strona}): ani tytułu, ani opisu")
            continue
        if not all(v is None or isinstance(v, str) for v in (tytul, opis)):
            bledy.append(f"wiersz {nr} ({strona}): tytul i opis muszą być tekstem")
            continue
        if strona.lower() in widziane:
            bledy.append(f"wiersz {nr}: strona „{strona}” już była w wierszu {widziane[strona.lower()]}")
            continue
        widziane[strona.lower()] = nr
        wynik.append({"wiersz": nr, "strona": strona, "inne": wskazania[1:], "tytul": tytul, "opis": opis})
    if bledy:
        raise ZleWejscie("Plik ma błędy — nic nie zapisałem:\n  " + "\n  ".join(bledy[:30])
                         + (f"\n  … i {len(bledy) - 30} więcej" if len(bledy) > 30 else ""))
    if not wynik:
        raise ZleWejscie("Plik nie ma żadnego wiersza do zapisu.")
    return wynik


# ── SF-792: pola serwisu — `PATCH /sites/{id}` (pages:admin) ──────────────────────────────────────────────────────
#
# SF (`modules/strony/schemas.py` `SiteZmiana`, `service.zmien_site`, `POLA_EDYTOWALNE_SITE`): pole pominięte = bez zmian;
# `publikacja_base` "" = adres wydania SF (`{STRONY_PUBLIC_BASE}/{slug}/`), ukośnik na końcu dopisuje SF. Z
# `publikacja_base` (a NIE z `domena`) liczą się w następnym wydaniu `robots.txt` (`Disallow: /`, dopóki adres nie równa
# się `strona.base_url` manifestu). `canonical`, `og:url` i mapa strony idą z manifestu (`strona.base_url`), NIE z tego pola
# (`service.znormalizuj_publikacja_base`). `domena` służy tylko `stan-sieci`.
#: pole → kiedy zmiana działa (do wydruku i do wpisu na sprawie)
POLA_SERWISU = {
    "nazwa": "od razu (nazwa serwisu w panelu i na liście)",
    "publikacja_base": ("w NASTĘPNYM wydaniu: robots.txt (`Disallow: /`, dopóki adres nie równa się `strona.base_url` "
                        "manifestu); canonical, og:url i mapa strony idą z manifestu, nie stąd; ruchu na domenę NIE przełącza "
                        "(to serwer WWW domeny)"),
    "domena": ("od razu w `strony <serwis> stan` (co odpowiada pod https://<domena>/); wydania, robots.txt ani ruchu "
               "nie zmienia"),
    "repo_url": "przy następnym imporcie manifestu i wydaniu (repozytorium szablonu)",
    "repo_ref": "przy następnym imporcie manifestu i wydaniu (gałąź repozytorium szablonu)",
    "tryb": "od razu (serwis „generowana” musi mieć repo_url)",
    "status": "od razu",
    "deck_id": "od razu (powiązanie z deckiem)",
    "project_id": "od razu (powiązanie z projektem)",
    "style_version_id": "od razu (wersja stylu serwisu)",
}
_POLA_UUID = ("deck_id", "project_id", "style_version_id")
#: Wartości z więzów bazy SF (`sites_tryb_check`, `sites_status_check`): inną SF odrzuca dziś błędem 500, nie 422 — Kit odmawia sam.
WARTOSCI_POL = {"tryb": ("generowana", "aplikacja", "obca"), "status": ("aktywna", "wstrzymana", "archiwalna")}


def _sam_host(wartosc: str) -> str:
    w = wartosc.strip()
    for przedrostek in ("https://", "http://"):
        if w.lower().startswith(przedrostek):
            w = w[len(przedrostek):]
    return w.rstrip("/")


def wczytaj_ustawienia_pol(lista: list[str] | None) -> dict:
    """`--ustaw pole=wartość` (powtarzalne) → {pole: wartość}. `ZleWejscie` = kod 2, zero żądań do SF.

    Pusta wartość (`publikacja_base=`) jest dozwolona: dla `publikacja_base` to „adres wydania SF”, dla pól id — usunięcie
    powiązania (null). Nieznane pole, powtórzone pole, id niebędące UUID, `publikacja_base` bez http(s):// i `domena` ze
    ścieżką — odmowa przed żądaniem."""
    import uuid
    wynik: dict = {}
    for wpis in lista or []:
        if "=" not in wpis:
            raise ZleWejscie(f"--ustaw „{wpis}”: zapis to pole=wartość (np. --ustaw domena=przyklad.pl).")
        pole, wartosc = wpis.split("=", 1)
        pole, wartosc = pole.strip(), wartosc.strip()
        if pole not in POLA_SERWISU:
            raise ZleWejscie(f"--ustaw: nie znam pola „{pole}”. Pola serwisu: {', '.join(POLA_SERWISU)}.")
        if pole in wynik:
            raise ZleWejscie(f"--ustaw: pole {pole} podane dwa razy — zostaw jedno.")
        if pole in _POLA_UUID:
            if wartosc:
                try:
                    wartosc = str(uuid.UUID(wartosc))
                except ValueError:
                    raise ZleWejscie(f"--ustaw {pole}: „{wartosc}” to nie identyfikator (UUID); pusto = usuń "
                                     f"powiązanie.") from None
            else:
                wartosc = None
        elif pole == "publikacja_base" and wartosc and not wartosc.lower().startswith(("https://", "http://")):
            raise ZleWejscie("--ustaw publikacja_base: pełny adres z https:// (np. https://przyklad.pl/); pusto = adres "
                             "wydania SF.")
        elif pole == "domena" and wartosc and "/" in _sam_host(wartosc):
            raise ZleWejscie(f"--ustaw domena: sam host, bez ścieżki (np. przyklad.pl), a nie „{wartosc}” — z adresem "
                             f"ze ścieżką SF nie sprawdzi stanu w sieci.")
        elif pole == "nazwa" and not wartosc:
            raise ZleWejscie("--ustaw nazwa: nazwa serwisu nie może być pusta (SF by ją skasował w panelu i na liście).")
        elif pole in WARTOSCI_POL and wartosc not in WARTOSCI_POL[pole]:
            raise ZleWejscie(f"--ustaw {pole}: „{wartosc}” — dozwolone: {', '.join(WARTOSCI_POL[pole])}.")
        wynik[pole] = wartosc
    if not wynik:
        raise ZleWejscie("pola: podaj co najmniej jedno --ustaw pole=wartość.")
    return wynik


def _rowne(pole: str, stara, nowa) -> bool:
    if pole == "publikacja_base" and stara and nowa:
        return str(stara).rstrip("/") == str(nowa).rstrip("/")
    if pole == "domena" and stara and nowa:
        return _sam_host(str(stara)).lower() == _sam_host(str(nowa)).lower()
    return (stara if stara not in ("",) else None) == (nowa if nowa not in ("",) else None)


def zmiany_pol(przed: dict, ustaw: dict) -> dict:
    """Tylko pola, których wartość naprawdę się zmienia (puste == brak; ukośnik na końcu adresu bez znaczenia)."""
    return {k: v for k, v in ustaw.items() if not _rowne(k, (przed or {}).get(k), v)}


def linie_pol(karta: dict) -> list[str]:
    up = karta.get("moje_uprawnienia") or {}
    out = [f"Pola serwisu {karta.get('slug')} (zmiana: pages:admin — Twoje: "
           f"{'tak' if up.get('administrowanie') else 'nie' if up else '?'}):"]
    for pole in POLA_SERWISU:
        if pole in karta:
            out.append(f"  {pole:<17} {karta.get(pole) if karta.get(pole) not in (None, '') else '—'}")
    out.append(f"\nZmiana: sf-kit strony {karta.get('slug')} pola --ustaw pole=wartość [--ustaw …] --sprawa <numer> "
               f"[--sucho]  (sf-kit pomoc \"Pola serwisu\")")
    return out


def polecenie_cofniecia_pol(*, org: str, slug: str, przed: dict, zmiany: dict) -> str:
    import shlex
    czesci = " ".join(f"--ustaw {shlex.quote(f'{k}=' + ('' if (przed or {}).get(k) is None else str(przed[k])))}"
                      for k in zmiany)
    return f"`sf-kit --org {org} strony {slug} pola {czesci} --sprawa <ta sprawa>`"


def tresc_sladu_pol(*, serwis: dict, org: str, przed: dict, zmiany: dict, po: dict, plik_przed: str | None,
                    cofniecie: str) -> str:
    def _w(v) -> str:
        return f"`{v}`" if v not in (None, "") else "(puste)"
    linie = [f"## Strony: pola serwisu · {serwis.get('slug')} · "
             f"{pomiar_stron.czysta_domena(serwis.get('domena')) or '—'}", "", "**Sedno**",
             f"- Kit (`sf-kit strony {serwis.get('slug')} pola`), Organizacja `{org}`, `PATCH /sites/{{id}}`."]
    for k, v in zmiany.items():
        linie.append(f"- `{k}`: {_w((przed or {}).get(k))} → {_w((po or {}).get(k, v))} — działa {POLA_SERWISU[k]}.")
    linie += ["", "**Jak cofnąć**", f"- {cofniecie}",
              f"- Stan „przed” zapisany lokalnie u wykonawcy: `{plik_przed}`" if plik_przed else "- Plik „przed”: nie zapisany."]
    return "\n".join(linie)


# ── SF-793: obrazy w zasobach serwisu — `GET/POST /sites/{id}/assets` (wgranie: pages:write) ─────────────────────────
#
# SF (`modules/strony/assets.py`): id obrazu = pierwsze 32 znaki sha256 z BAJTÓW (ten sam plik drugi raz = ten sam obraz,
# 200 zamiast 201); format i wymiary z bajtów (JPEG, PNG, WEBP, GIF; SVG odrzucany), ≤ 10 MB, opis (alt) ≤ 300 znaków.
# W treści odwołanie `asset:<id>` — SF zamienia je przy wydaniu na `sciezka_publikacji`. Wydanie zabiera całą bibliotekę.
MAX_BAJTOW_OBRAZU = 10 * 1024 * 1024
MAX_ALT_OBRAZU = 300


def rozpoznaj_obraz(bajty: bytes) -> str:
    """Format z sygnatury bajtów (jak SF — nie z rozszerzenia). `ZleWejscie`, gdy to nie JPEG/PNG/WEBP/GIF."""
    if bajty[:3] == b"\xff\xd8\xff":
        return "JPEG"
    if bajty[:8] == b"\x89PNG\r\n\x1a\n":
        return "PNG"
    if bajty[:4] == b"RIFF" and bajty[8:12] == b"WEBP":
        return "WEBP"
    if bajty[:6] in (b"GIF87a", b"GIF89a"):
        return "GIF"
    poczatek = bajty[:512].lstrip().lower()
    if poczatek.startswith((b"<?xml", b"<svg")) or b"<svg" in poczatek:
        raise ZleWejscie("SVG SF dziś nie przyjmuje (dokument XML może wykonać skrypt). Zapisz obraz jako WEBP albo PNG.")
    raise ZleWejscie("To nie jest obraz, który SF przyjmie — tylko JPEG, PNG, WEBP albo GIF (rozpoznawane po zawartości "
                     "pliku, nie po rozszerzeniu).")


def id_obrazu(bajty: bytes) -> str:
    import hashlib
    return hashlib.sha256(bajty).hexdigest()[:32]


def sprawdz_obraz(bajty: bytes, alt: str | None) -> str:
    """Kontrole przed wysyłką (kod 2, zero żądań): rozmiar, format, długość opisu. Zwraca format."""
    if not bajty:
        raise ZleWejscie("Plik jest pusty.")
    if len(bajty) > MAX_BAJTOW_OBRAZU:
        raise ZleWejscie(f"Plik ma {len(bajty) / 1048576:.1f} MB, SF przyjmuje do 10 MB — zmniejsz go (np. WEBP).")
    if alt and len(alt) > MAX_ALT_OBRAZU:
        raise ZleWejscie(f"--alt ma {len(alt)} znaków, SF przyjmuje do {MAX_ALT_OBRAZU}.")
    return rozpoznaj_obraz(bajty)


def lista_obrazow(dane) -> list[dict]:
    if isinstance(dane, dict):
        return [a for a in dane.get("assets") or [] if isinstance(a, dict)]
    return [a for a in dane or [] if isinstance(a, dict)]


def linie_obrazu(a: dict) -> list[str]:
    # Id zawsze jako `asset:<id>` (postać do treści strony) — gołe 32 hex wyglądałyby na sekret w śladzie (bramka SF-792).
    out = [f"asset:{a.get('id')}  {a.get('nazwa_pliku') or '—'} · {a.get('width', '?')}×{a.get('height', '?')} · "
           f"{round((a.get('bytes') or 0) / 1024)} KB · {a.get('mime') or '?'}",
           f"  opis (alt): {a.get('alt') or '(brak — dodaj --alt przy wgraniu)'}",
           f"  na stronie: {a.get('sciezka_publikacji') or '—'}"]
    warianty = [w.get("sciezka_publikacji") for w in a.get("warianty") or [] if isinstance(w, dict)]
    if warianty:
        out.append(f"  srcset: {', '.join(str(w) for w in warianty)}")
    return out


def linie_obrazow(dane) -> list[str]:
    obrazy = lista_obrazow(dane)
    if not obrazy:
        return ["Serwis nie ma wgranych obrazów (albo SF chwilowo nie ma składowiska — lista wtedy jest pusta)."]
    out = []
    for a in obrazy:
        out += linie_obrazu(a)
    razem = dane.get("razem") if isinstance(dane, dict) else None
    out.append(f"\nObrazów: {razem if razem is not None else len(obrazy)}. Odwołanie w treści strony: asset:<id> (SF zamienia "
               f"je przy wydaniu na adres pliku).")
    return out


def tresc_sladu_obrazu(*, serwis: dict, org: str, obraz: dict, nowy: bool) -> str:
    return "\n".join([
        f"## Strony: obraz w zasobach serwisu · {serwis.get('slug')} · "
        f"{pomiar_stron.czysta_domena(serwis.get('domena')) or '—'}", "", "**Sedno**",
        f"- Kit (`sf-kit strony {serwis.get('slug')} obraz-wgraj`), Organizacja `{org}`: "
        f"{'wgrany nowy obraz' if nowy else 'ten sam plik już był w zasobach — bez zmian'}.",
        *[f"- {linia.strip()}" for linia in linie_obrazu(obraz)],
        "- Widać go w podglądzie od razu; na stronie po najbliższym wydaniu, tam gdzie treść ma `asset:<id>`.",
        "", "**Jak cofnąć**",
        "- Usunięcie obrazu z biblioteki robi redaktor w panelu SF — dopiero gdy żadna treść (także wersje i ostatnie "
        "wydania) go nie używa.",
    ])


# ── SF-795: podgląd wersji roboczej — `POST /sites/{id}/podglad?pelny=1` (`page_id`) ─────────────────────────────────
#
# SF składa pełny dokument tym samym `render_strona` co wydanie (bez okna zgód i pomiaru); adresy `/assets/…` idą na
# trasę podglądu z tokenem ważnym 2 h (`zasoby_recenzji.WAZNOSC_PODGLADU`). SF nie ma trybu „telefon” — szerokość
# 390 px daje Kit lokalnie: ramka do przeglądarki i polecenie Playwright.
SZEROKOSC_TELEFONU = 390
WYSOKOSC_TELEFONU = 844


def nazwa_pliku_podgladu(slug, podstrona: dict) -> str:
    import re
    sciezka = str(podstrona.get("sciezka") or podstrona.get("slug") or podstrona.get("id") or "strona").strip("/")
    czesc = re.sub(r"[^A-Za-z0-9_-]+", "-", sciezka).strip("-") or "glowna"
    return f"podglad-{re.sub(r'[^A-Za-z0-9_-]+', '-', str(slug or 'serwis'))}-{czesc}.html"


def ramka_telefonu(nazwa_dokumentu: str, *, tytul: str = "") -> str:
    """Strona z dokumentem podglądu w ramce 390 × 844 (obok pliku dokumentu — adres względny)."""
    import html
    import urllib.parse
    t = html.escape(f"Podgląd {SZEROKOSC_TELEFONU} px · {tytul}".strip(" ·"))
    return (
        "<!DOCTYPE html>\n<html lang=\"pl\"><head><meta charset=\"utf-8\">"
        f"<title>{t}</title>"
        "<style>body{margin:0;padding:24px;background:#f2f2f2;font:14px system-ui,sans-serif;color:#333}"
        "p{margin:0 0 12px}iframe{display:block;background:#fff;border:1px solid #c8c8c8;border-radius:12px}</style>"
        f"</head><body><p>{t}</p>"
        f"<iframe src=\"{html.escape(urllib.parse.quote(nazwa_dokumentu))}\" width=\"{SZEROKOSC_TELEFONU}\" "
        f"height=\"{WYSOKOSC_TELEFONU}\" title=\"{t}\"></iframe></body></html>\n")


def polecenie_playwright(plik) -> str:
    """Zrzut całej strony przy szerokości telefonu — `npx playwright screenshot` (Playwright poza Kitem)."""
    import shlex
    from pathlib import Path
    p = Path(plik).resolve()
    return (f"npx playwright screenshot --full-page --viewport-size={SZEROKOSC_TELEFONU},{WYSOKOSC_TELEFONU} "
            f"{shlex.quote(p.as_uri())} {shlex.quote(str(p.with_name(p.stem + f'-{SZEROKOSC_TELEFONU}.png')))}")

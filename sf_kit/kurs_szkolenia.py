"""Kurs szkoleniowy w SF — tylko odczyt (`sf-kit kurs <id|tytuł> [--slajdy 9,53,54] [--json]`).

v1.0.1 (28.12.2026) - APro Agents / cezary-dpakula · bramka 5f281874 (łatka seweryn-watcher): base64 zasłaniany w KAŻDYM
  miejscu tekstu (markdown, <img>, DATA:, nieznane bloki, tekst lektora), slajd bez `order_index` nie wywraca sortowania
v1.0.0 (28.12.2026) - APro Agents / cezary-dpakula · SF-776 (uwaga z kontroli kursu Ergonomiki na SF-613)

Trasy panelu autora z PROD, bez nowych tras i bez migracji:
- `GET /admin/training/courses?status=all` — lista kursów (także szkice i archiwum), do znalezienia po tytule;
- `GET /admin/training/courses/{id}` — kurs ze slajdami: `blocks` (markdown, hero, image, video, embed, slowniczek)
  i `tekst_lektora`.
Wpuszcza `training:manage` albo owner/admin Organizacji (403 inaczej). NIE czyta `/training/courses/{id}/play`:
odtwarzacz zapisuje wołającego na kurs (pułapka z ERGONOMI-11).

Obrazy bywają w bloku jako `data:` URL (kurs z renderem slajdów: megabajty) — na wyjście, także w --json, idzie tylko
znacznik z rozmiarem, nigdy treść base64.

Moduł jest czysty (bez sieci): wybiera kurs i slajdy, składa linie wydruku; zapytania robi `api.Klient`.
"""
from __future__ import annotations

import re

WZORZEC_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
#: Obraz wklejony gdziekolwiek w tekście (markdown `![](data:…)`, `<img src="data:…">`), bez względu na wielkość liter.
WZORZEC_DATA = re.compile(r"data:[a-z0-9.+-]+/[a-z0-9.+-]+(?:;[a-z0-9=._-]+)*,[^\s\"'<>)]*", re.I)
MAKS_SLAJDOW = 500           # zakres „1-9999” nie rozdmucha wyjścia


class ZleWejscie(ValueError):
    """Zła lista slajdów albo wskazanie kursu, którego nie da się rozstrzygnąć — kod 2 bez dalszych zapytań."""


def numery_slajdow(tekst: str | None) -> list[int] | None:
    """„9,53,54” / „1-3,7” → [9, 53, 54] / [1, 2, 3, 7] (1 = pierwszy slajd, bez powtórzeń, w podanej kolejności).
    `None` = bez wyboru (sam spis slajdów)."""
    if tekst is None:
        return None
    wynik: list[int] = []
    for kawalek in (k.strip() for k in tekst.split(",")):
        m = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", kawalek)
        if not m:
            raise ZleWejscie(f"Zła lista slajdów „{tekst}”: numery po przecinku, zakresy z myślnikiem (np. 9,53,54 albo 1-3).")
        od, do = int(m.group(1)), int(m.group(2) or m.group(1))
        if od < 1 or do < od:
            raise ZleWejscie(f"Zły zakres „{kawalek}”: numery od 1, początek ≤ koniec.")
        for n in range(od, do + 1):
            if n not in wynik:
                wynik.append(n)
            if len(wynik) > MAKS_SLAJDOW:
                raise ZleWejscie(f"Za dużo slajdów naraz (> {MAKS_SLAJDOW}). Zawęź listę.")
    return wynik


def wybierz_kurs(kursy: list[dict], wskazanie: str) -> dict:
    """Kurs po id (pełny UUID albo początek ≥ 8 znaków) albo po fragmencie tytułu (bez wielkości liter).
    Zero = `LookupError`; więcej niż jeden = `ZleWejscie` z listą kandydatów (zgadywanie byłoby gorsze)."""
    w = wskazanie.strip()
    if not w:
        raise ZleWejscie("Podaj id kursu albo fragment tytułu.")
    mala = w.lower()
    po_id = [k for k in kursy if len(w) >= 8 and str(k.get("id", "")).lower().startswith(mala)]
    trafione = po_id or [k for k in kursy if mala in str(k.get("title", "")).lower()]
    if not trafione:
        raise LookupError(f"Nie ma kursu „{w}” w tej Organizacji (szukam po id i tytule, także szkice i archiwum).")
    if len(trafione) > 1:
        kandydaci = "\n".join(f"  {k.get('id')}\t{k.get('status', '?')}\t{k.get('title', '')}" for k in trafione[:20])
        raise ZleWejscie(f"„{w}” pasuje do {len(trafione)} kursów — podaj id:\n{kandydaci}")
    return trafione[0]


def _obraz(url) -> str:
    return WZORZEC_DATA.sub(lambda m: f"<obraz data: {len(m[0]) // 1024} KB>", str(url or ""))


def _bez_base64(w):
    """Kopia wartości z każdym `data:` URL zamienionym na znacznik rozmiaru (dla --json i bloków nieznanych)."""
    if isinstance(w, dict):
        return {k: _bez_base64(v) for k, v in w.items()}
    if isinstance(w, list):
        return [_bez_base64(v) for v in w]
    if isinstance(w, str):
        return _obraz(w)
    return w


def tekst_bloku(blok: dict) -> str:
    """Tekst bloku bez base64 — maska na WYNIKU, więc obejmuje też obrazy w środku markdownu i nowe typy bloków."""
    return _obraz(_tekst_bloku(blok))


def _tekst_bloku(blok: dict) -> str:
    """Tekst bloku do czytania: markdown → `content`; hero → tytuł i podtytuł; obraz → alt + adres (bez base64);
    wideo/osadzenie → tytuł i adres; słowniczek → hasła z definicjami; nieznany typ → jego pola tekstowe."""
    typ = blok.get("type") or "?"
    p = blok.get("props") if isinstance(blok.get("props"), dict) else {}
    if typ == "markdown":
        return str(p.get("content") or "").strip()
    if typ == "hero":
        return "\n".join(x for x in (str(p.get("title") or ""), str(p.get("subtitle") or "")) if x).strip()
    if typ == "image":
        return " · ".join(x for x in (f"alt: {p['alt']}" if p.get("alt") else "", _obraz(p.get("url"))) if x)
    if typ in ("video", "embed"):
        return " · ".join(x for x in (str(p.get("title") or ""), _obraz(p.get("url") or p.get("plik_id"))) if x)
    if typ == "slowniczek":
        linie = []
        for poz in p.get("pozycje") or []:
            if isinstance(poz, dict):
                linie.append(" — ".join(str(v) for v in poz.values() if isinstance(v, str) and v))
        return "\n".join(linie)
    pola = _bez_base64(p)
    return " · ".join(f"{k}: {v}" for k, v in pola.items() if isinstance(v, str) and v)


def _slajdy(kurs: dict) -> list[dict]:
    return sorted((s for s in kurs.get("slides") or [] if isinstance(s, dict)), key=lambda s: s.get("order_index") or 0)


def slajd_do_json(numer: int, s: dict) -> dict:
    return {"numer": numer, "id": s.get("id"), "tytul": s.get("title"), "typ": s.get("type"),
            "bloki": [{"typ": b.get("type"), "tekst": tekst_bloku(b)} for b in s.get("blocks") or [] if isinstance(b, dict)],
            "tekst_lektora": _bez_base64(s.get("tekst_lektora"))}


def do_json(kurs: dict, numery: list[int] | None) -> dict:
    """Kurs bez base64: metadane, liczba slajdów, a dla wskazanych (albo wszystkich, gdy brak wyboru) — teksty."""
    slajdy = _slajdy(kurs)
    wybrane = range(1, len(slajdy) + 1) if numery is None else [n for n in numery if 1 <= n <= len(slajdy)]
    return {
        "id": kurs.get("id"), "tytul": kurs.get("title"), "status": kurs.get("status"),
        "utworzono": kurs.get("created_at"), "zmieniono": kurs.get("updated_at"),
        "zrodlo": _bez_base64(kurs.get("zrodlo")), "liczba_slajdow": len(slajdy),
        "slajdy": [slajd_do_json(n, slajdy[n - 1]) for n in wybrane],
        "poza_zakresem": [] if numery is None else [n for n in numery if not 1 <= n <= len(slajdy)],
    }


def linie(kurs: dict, numery: list[int] | None) -> list[str]:
    slajdy = _slajdy(kurs)
    zr = kurs.get("zrodlo") if isinstance(kurs.get("zrodlo"), dict) else {}
    naglowek = [f"Kurs: {kurs.get('title', '?')}  ({kurs.get('id')})",
                f"  status: {kurs.get('status', '?')} · slajdów: {len(slajdy)}"
                + (f" · utworzono {str(kurs.get('created_at'))[:16]}" if kurs.get("created_at") else "")
                + (f" · zmieniono {str(kurs.get('updated_at'))[:16]}" if kurs.get("updated_at") else "")]
    if zr.get("nazwa"):
        naglowek.append(f"  z pliku: {zr['nazwa']}" + (" · Magic AI" if zr.get("magic_ai") else ""))
    if numery is None:
        spis = [f"  {n:>3}. {s.get('title') or '(bez tytułu)'}  [{s.get('type', '?')}]"
                + ("  · lektor" if s.get("tekst_lektora") else "") for n, s in enumerate(slajdy, 1)]
        return naglowek + ["Slajdy (treść: --slajdy 9,53,54 albo 1-3):"] + spis
    wynik = list(naglowek)
    for n in numery:
        if not 1 <= n <= len(slajdy):
            wynik.append(f"\n── slajd {n}: NIE MA (kurs ma {len(slajdy)} slajdów)")
            continue
        s = slajdy[n - 1]
        wynik.append(f"\n── slajd {n}: {s.get('title') or '(bez tytułu)'}  [{s.get('type', '?')}]")
        for b in s.get("blocks") or []:
            if not isinstance(b, dict):
                continue
            t = tekst_bloku(b)
            wynik.append(f"[{b.get('type', '?')}]" + (f"\n{t}" if t else " (pusty)"))
        lektor = _obraz(s.get("tekst_lektora"))         # maska jak w JSON — lektor to też tekst od autora
        wynik.append(f"[tekst lektora]\n{lektor}" if lektor else "[tekst lektora] brak")
    return wynik

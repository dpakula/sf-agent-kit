"""Organizator ruchu Organizacji — logika bez sieci dla `sf-kit organizator` (SF-674 etap 1).

v1.0.0 (16.12.2026) - APro Agents / borys-sf

Reguła przyjęcia spraw w SalesForge: kto jest opiekunem nowej sprawy klienta, kto obserwuje, w jakim czasie ma
paść pierwsza odpowiedź. Trasy: `GET/PUT /organizacja/organizator`, `GET /organizacja/organizator/bez-opiekuna`.
Organizacja bez własnej reguły ma domyślną (koordynator, 2 h robocze) — Kit to mówi, zamiast pokazywać pustkę.
"""
from __future__ import annotations

#: Flaga Kita → pole reguły w SF.
POLA = {"opiekun": "opiekun_email", "obserwujacy": "obserwujacy", "czas_h": "czas_odpowiedzi_h", "tor": "tor",
        "opis": "opis_organizacji"}


class ZleWejscie(ValueError):
    """Błąd argumentów — zdanie dla człowieka, bez zapytania do SF."""


def cialo(*, opiekun: str | None = None, obserwujacy: str | None = None, czas_h: float | None = None,
          tor: str | None = None, opis: str | None = None, wlacz: bool = False, wylacz: bool = False) -> dict:
    """Ciało `PUT` tylko z podanych flag. `-` przy opiekunie, torze i opisie = wyczyść (opiekun → reguła domyślna)."""
    if wlacz and wylacz:
        raise ZleWejscie("--wlacz i --wylacz naraz — wybierz jedno")
    wynik: dict = {}
    for nazwa, wartosc in (("opiekun", opiekun), ("tor", tor), ("opis", opis)):
        if wartosc is not None:
            wynik[POLA[nazwa]] = None if wartosc.strip() == "-" else wartosc.strip()
    if obserwujacy is not None:
        wynik["obserwujacy"] = [a.strip() for a in obserwujacy.split(",") if a.strip() and a.strip() != "-"]
    if czas_h is not None:
        if czas_h <= 0:
            raise ZleWejscie("--czas-h: liczba godzin roboczych większa od zera (np. 2 albo 0.5)")
        wynik["czas_odpowiedzi_h"] = czas_h
    if wlacz or wylacz:
        wynik["wlaczona"] = bool(wlacz)
    return wynik


def linie_reguly(r: dict, *, organizacja: str) -> list[str]:
    stan = "WŁĄCZONA" if r.get("wlaczona", True) else "WYŁĄCZONA — nowe sprawy NIE dostają opiekuna z reguły"
    skad = "domyślna (Organizacja nie ustawiła własnej)" if r.get("domyslna") else "ustawiona przez Organizację"
    obs = ", ".join(r.get("obserwujacy") or []) or "—"
    return [
        f"Organizator ruchu · Organizacja {organizacja} · reguła {skad} · {stan}",
        f"  opiekun nowej sprawy: {r.get('opiekun_email') or 'koordynator Organizacji (bez niego: owner/admin)'}",
        f"  obserwujący domyślni: {obs}",
        f"  pierwsza odpowiedź: do {r.get('czas_odpowiedzi_h', 2):g} h roboczych ({r.get('godziny_pracy') or 'pn–pt 8–17'})",
        f"  tor docelowy: {r.get('tor') or '—'}",
        f"  czego dotyczy Organizacja: {r.get('opis_organizacji') or '—'}",
        "  Skutek przy nowej sprawie spoza floty: opiekun, obserwujący, licznik, zadanie „Przyjmij i rozpisz”; po terminie "
        "bez odpowiedzi — powiadomienie opiekuna i koordynatora.",
    ]


def linie_bez_opiekuna(d: dict, *, organizacja: str) -> list[str]:
    sprawy = d.get("sprawy") or []
    if not sprawy:
        return [f"Organizacja {organizacja}: 0 otwartych spraw bez opiekuna starszych niż doba. ✓"]
    linie = [f"Organizacja {organizacja}: {len(sprawy)} otwartych spraw bez opiekuna starszych niż doba:"]
    for s in sprawy:
        linie.append(f"  {s.get('numer') or s.get('id')}\t{str(s.get('zalozona_at') or '')[:10]}\t{s.get('zrodlo') or ''}\t"
                     f"{s.get('tytul') or ''}")
    return linie

"""Zadania agenta `in_progress` bez ruchu dłużej niż próg — `sf-kit zalegle` (ADVERTPR-1601, zadanie kit-sf-kit-zalegle).

v1.0.0 (26.12.2026) - APro Agents / ireneusz-localhost

PO CO
═════
25.12 04:18 czujka szarży wskazała erykowi „zadanie w toku” FIX-195, które wisiało jako `in_progress` od 16.12, choć praca
skończyła się tego samego dnia (wpis na sprawie był). Wiszące zadania psują czujkę postoju, presję i metryki domknięć.
Agent ma je widzieć sam, zanim zgłosi je czujka.

RUCH ZADANIA
════════════
Najpóźniejsza z dwóch dat: `updated_at` zadania i ostatni wpis na jego sprawie, którego autorem jest TEN agent (konto
klucza albo `api:<slug>…`). Wpisy innych osób (czujki, koordynator) nie są ruchem agenta, ale je pokazujemy.

Moduł bez sieci (wzór: `kolejka.py`): wołający podaje zadania i wpisy, testy idą na module. Kit niczego nie zamyka.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

#: Domyślny próg „bez ruchu”.
PROG_DOMYSLNY_S = 24 * 3600
#: Kody wyjścia `sf-kit zalegle` (do czytania przez hak i czujkę bez parsowania).
KOD_BRAK, KOD_BLAD, KOD_SA = 0, 1, 5


def czas(wartosc) -> datetime | None:
    if not wartosc:
        return None
    try:
        d = datetime.fromisoformat(str(wartosc).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def prog_z_tekstu(tekst: str | None) -> int:
    """`24h`, `36h`, `2d`, `90m` → sekundy. Pusty = 24 h. Zły zapis = ValueError z przykładem."""
    t = (tekst or "").strip().lower()
    if not t:
        return PROG_DOMYSLNY_S
    jednostki = {"m": 60, "h": 3600, "d": 86400}
    if t[-1] in jednostki and t[:-1].isdigit() and int(t[:-1]) > 0:
        return int(t[:-1]) * jednostki[t[-1]]
    raise ValueError(f"próg „{tekst}” — podaj np. 24h, 36h albo 2d")


def wpis_agenta(wpis: dict, *, slug: str | None, konto_email: str | None) -> bool:
    """Czy autorem wpisu jest ten agent: e-mail konta klucza albo podpis `api:<slug>…` (klucz osobisty agenta)."""
    email = str(wpis.get("author_email") or "").strip().lower()
    nazwa = str(wpis.get("author_name") or "").strip().lower()
    if konto_email and email == konto_email.strip().lower():
        return True
    if slug:
        s = slug.strip().lower()
        for pole in (email, nazwa):
            if pole.startswith(f"api:{s}") or pole.startswith(f"{s}@"):
                return True
    return False


def _wiek(od: datetime, teraz: datetime) -> str:
    s = max(0, int((teraz - od).total_seconds()))
    d, r = divmod(s, 86400)
    h, r = divmod(r, 3600)
    return f"{d} d {h} h" if d else (f"{h} h {r // 60} min" if h else f"{r // 60} min")


@dataclass
class Zalegle:
    zadanie: dict
    org: str
    ruch: datetime
    od_kiedy: datetime | None
    ostatni_wpis: dict | None = None
    uwagi: list[str] = field(default_factory=list)

    def komenda_domknij(self) -> str:
        ident = self.zadanie.get("external_id") or self.zadanie.get("id")
        return f'sf-kit --org {self.org} zadanie {ident} --status completed --godziny <H> --notka "…"'

    def jako_slownik(self, teraz: datetime) -> dict:
        w = self.ostatni_wpis or {}
        return {
            "org": self.org, "external_id": self.zadanie.get("external_id"), "id": self.zadanie.get("id"),
            "title": self.zadanie.get("title"), "sprawa": self.zadanie.get("ticket_ref"),
            "w_toku_od": self.od_kiedy.isoformat() if self.od_kiedy else None,
            "ostatni_ruch": self.ruch.isoformat(), "bez_ruchu_s": int((teraz - self.ruch).total_seconds()),
            "ostatni_wpis": ({"kiedy": w.get("created_at"), "autor": w.get("author_name") or w.get("author_email"),
                              "widocznosc": w.get("visibility"), "poczatek": _poczatek(w)} if w else None),
            "domknij": self.komenda_domknij(),
            "odloz": "wpis na sprawie + prośba do koordynatora (on_hold wymaga uprawnień prowadzącego)",
        }


def _poczatek(wpis: dict, ile: int = 120) -> str:
    t = " ".join(str(wpis.get("content") or "").split())
    return t if len(t) <= ile else t[:ile] + "…"


def klasyfikuj(zadanie: dict, wpisy: list[dict] | None, *, org: str, slug: str | None, konto_email: str | None,
               teraz: datetime, prog_s: int = PROG_DOMYSLNY_S) -> Zalegle | None:
    """`Zalegle`, gdy ruch agenta jest starszy niż próg; inaczej `None`. `wpisy=None` = sprawy nie ma albo jej nie
    odczytaliśmy — ocena tylko po `updated_at` (i uwaga, gdy zadanie ma sprawę)."""
    ruch = czas(zadanie.get("updated_at")) or czas(zadanie.get("board_started_at")) or czas(zadanie.get("created_at"))
    if ruch is None:
        return None
    lista = [w for w in wpisy or [] if isinstance(w, dict) and czas(w.get("created_at"))]
    moje = [czas(w.get("created_at")) for w in lista if wpis_agenta(w, slug=slug, konto_email=konto_email)]
    if moje:
        ruch = max(ruch, max(moje))
    if (teraz - ruch).total_seconds() <= prog_s:
        return None
    ostatni = max(lista, key=lambda w: czas(w.get("created_at"))) if lista else None
    wynik = Zalegle(zadanie=zadanie, org=org, ruch=ruch, od_kiedy=czas(zadanie.get("board_started_at")),
                    ostatni_wpis=ostatni)
    if wpisy is None and zadanie.get("ticket_id"):
        wynik.uwagi.append("wpisów sprawy nie odczytałem — ocena tylko po zmianie zadania")
    return wynik


def tekst(zalegle: list[Zalegle], *, kto: str, organizacji: int, teraz: datetime, prog_s: int) -> str:
    prog = f"{prog_s // 3600} h" if prog_s % 3600 == 0 else f"{prog_s // 60} min"
    linie = [f"Zadania w toku bez ruchu > {prog} — {kto} ({organizacji} Organizacji)", ""]
    for z in zalegle:
        zad = z.zadanie
        linie.append(f"{z.org} · {zad.get('ticket_ref') or 'bez sprawy'} · {zad.get('external_id') or zad.get('id')}")
        linie.append(f"  {zad.get('title') or ''}".rstrip())
        od = z.od_kiedy.astimezone().strftime("%d.%m %H:%M") if z.od_kiedy else "—"
        linie.append(f"  w toku od {od} · ostatni ruch {z.ruch.astimezone().strftime('%d.%m %H:%M')} "
                     f"({_wiek(z.ruch, teraz)} temu)")
        if z.ostatni_wpis:
            w = z.ostatni_wpis
            kiedy = czas(w.get("created_at")).astimezone().strftime("%d.%m %H:%M")
            linie.append(f"  ostatni wpis sprawy: {kiedy} · {w.get('author_name') or w.get('author_email') or '?'} · "
                         f"{w.get('visibility') or '—'}")
            linie.append(f"    „{_poczatek(w)}”")
        for u in z.uwagi:
            linie.append(f"  uwaga: {u}")
        linie.append(f"  domknij: {z.komenda_domknij()}")
        linie.append("  odłóż:   wpis na sprawie + prośba do koordynatora (on_hold wymaga uprawnień prowadzącego)")
        linie.append("")
    linie.append(f"Razem: {len(zalegle)} zaległe (próg {prog})." if zalegle else f"Brak zaległych (próg {prog}).")
    return "\n".join(linie)

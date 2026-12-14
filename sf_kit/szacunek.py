"""Szacunek i czas pracy zadania: `zlec --szacunek-h`, zamknięcie z `--godziny` (ADVERTPR-1436, kandydat 0.24.2).

v1.0 (14.12.2026) - APro Agents / ireneusz

PO CO
═════
Agata 24.11 (ADVERTPR-1436): `zlec` przyjmował tylko `--termin`, więc 277 zadań toru Nowy sklep (ADVERTPR-1420) miało
puste szacunki, choć plan je zawierał. Zasada Damiana 24.11: system ma być szczelny, wyjątek tylko jako świadoma decyzja.

    zlec        → --szacunek-h H            (SF: `estimated_hours`)
                  albo --bez-szacunku "powód" (komentarz zadania „BEZ SZACUNKU: …”)
    zamknięcie  → --godziny H               (wpis czasu → SF sam liczy `actual_hours`)
                  albo --bez-godzin "powód"  (komentarz „BEZ GODZIN: …”)

DLACZEGO WPIS CZASU, A NIE POLE
═══════════════════════════════
`actual_hours` w SF nie jest polem do zapisu: liczy go `recompute_actual_hours` jako sumę zamkniętych wpisów czasu
(`POST /tasks/{id}/time-entries`, źródło managerskie SF, Q8). Kit dodaje więc jeden wpis „teraz − H … teraz”
z `source="sf-kit"` — a SF przelicza pole sam. `tasks:own` workera dotyczy statusu; wpis czasu wymaga tylko
widoczności zadania (`_get_task`).

Zadanie z czasem już zapisanym (`actual_hours > 0`, np. timer w panelu) zamyka się bez flagi — szczelność jest
wtedy spełniona, a dopisanie drugiego wpisu zawyżyłoby czas.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

#: Sufit godzin na jedno zadanie (literówka „80” zamiast „8.0” nie ma trafić do SF bez słowa).
MAKS_GODZIN = 200
#: Najkrótszy powód wyjątku — „-” albo „x” to nie decyzja, tylko obejście.
MIN_POWOD = 10
ZRODLO_WPISU = "sf-kit"


class BrakDecyzji(ValueError):
    """Ani wartość, ani jawny wyjątek z powodem (albo oba naraz). Komunikat jest gotowy do pokazania."""


@dataclass
class Decyzja:
    godziny: float | None          # wartość do zapisu albo None (wyjątek)
    komentarz: str | None          # „BEZ …: powód” do komentarza zadania albo None


def _liczba(wartosc, flaga: str) -> float:
    try:
        h = float(str(wartosc).replace(",", "."))
    except (TypeError, ValueError):
        raise BrakDecyzji(f"{flaga}: „{wartosc}” nie jest liczbą godzin (np. 2.5)") from None
    if not 0 < h <= MAKS_GODZIN:
        raise BrakDecyzji(f"{flaga}: {h:g} h poza zakresem 0–{MAKS_GODZIN} h")
    return round(h, 2)


def _decyzja(wartosc, powod: str | None, *, flaga: str, flaga_bez: str, etykieta: str, po_co: str) -> Decyzja:
    if wartosc is not None and powod:
        raise BrakDecyzji(f"Podaj {flaga} ALBO {flaga_bez}, nie oba.")
    if wartosc is not None:
        return Decyzja(_liczba(wartosc, flaga), None)
    if powod is not None:
        p = " ".join(str(powod).split())
        if len(p) < MIN_POWOD:
            raise BrakDecyzji(f"{flaga_bez}: powód ma mieć co najmniej {MIN_POWOD} znaków — to świadoma decyzja, "
                              f"nie obejście.")
        return Decyzja(None, f"{etykieta}: {p}")
    raise BrakDecyzji(f"Brak {po_co}: podaj {flaga} H (np. 2.5) albo {flaga_bez} \"powód\" "
                      f"(zasada Damiana 24.11: system szczelny, wyjątek tylko jako świadoma decyzja, ADVERTPR-1436).")


def przy_zleceniu(szacunek_h, bez_szacunku: str | None) -> Decyzja:
    return _decyzja(szacunek_h, bez_szacunku, flaga="--szacunek-h", flaga_bez="--bez-szacunku",
                    etykieta="BEZ SZACUNKU", po_co="szacunku pracy")


def przy_zamknieciu(godziny, bez_godzin: str | None, *, juz_zapisane: float | None) -> Decyzja | None:
    """`None` = nic nie robić (czas już jest w SF, a nikt nie podał flagi)."""
    if godziny is None and not bez_godzin and (juz_zapisane or 0) > 0:
        return None
    return _decyzja(godziny, bez_godzin, flaga="--godziny", flaga_bez="--bez-godzin",
                    etykieta="BEZ GODZIN", po_co="czasu pracy")


def wpis_czasu(godziny: float, *, teraz: datetime | None = None, kto: str = "") -> dict:
    """Ciało `POST /tasks/{id}/time-entries`: przedział kończący się teraz, długości `godziny`."""
    koniec = (teraz or datetime.now(timezone.utc)).replace(microsecond=0)
    poczatek = koniec - timedelta(seconds=round(godziny * 3600))
    return {"started_at": poczatek.isoformat(), "ended_at": koniec.isoformat(), "source": ZRODLO_WPISU,
            "note": f"czas pracy zgłoszony przy zamknięciu (sf-kit{', ' + kto if kto else ''})"}


def zapisane_godziny(zadanie: dict) -> float:
    try:
        return float(zadanie.get("actual_hours") or 0)
    except (TypeError, ValueError):
        return 0.0

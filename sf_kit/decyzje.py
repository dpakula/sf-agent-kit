"""Decyzje jako zadania `kind=decide` (tor SF-7, ADVERTPR-1775, dosyłka 2 Damiana 25.12) — czyste funkcje.

v1.0.0 (25.12.2026) - APro Agents / ireneusz-localhost

ZASADA (Damian 25.12 01:3x): decyzja = zadanie typu `decide`, NIE osobna encja. W SF (SF-363 „blok = zadanie”):
- zadanie `decide` powstaje WYŁĄCZNIE z bloku ACTION konsoli (`POST /console/boxes`, `kind: action`) — wykonawca =
  adresat bloku, sprawa = kotwica; bezpośredni `POST /tasks` z `kind=decide` daje 422;
- stan bloku → stan zadania: `answered`/`closed` = `completed` (decyzja zapadła), `expired` = `on_hold`;
- `GET /tasks?kind=decide&assignee_kind=human|agent` — lista; zadanie niesie `decyzja` = {box_id, numer, status,
  pytanie, odpowiedz, odpowiedziano_at, odpowiedzial} (bez opcji/wyboru/skutku/terminu — schemat uzupełnia borys).

Stąd w Kicie:
- `sf-kit zadania [SPRAWA] --kind decide [--kto human|agent]` — lista decyzji (sprawy albo Organizacji);
- `sf-kit zlec --decyzja --sprawa NR --do EMAIL --opcja A=… --opcja B=… [--rekomendowana A] [--termin DATA]` — blok
  ACTION (SF sam zakłada zadanie decide) + termin na zadaniu (`PATCH /tasks/{id}` `deadline`);
- hak w `sf-kit wpis`: wpis, którego pierwsza linia to nagłówek „Decyzja …” (np. „## Decyzja koordynatora: …”), po
  zapisie zostawia zadanie decide przypisane do PISZĄCEGO (agent-decydent): blok ACTION do siebie + zamknięcie bloku
  (zadanie = completed, decyzja zapadła). Porażka = ostrzeżenie; wpis już jest.
"""
from __future__ import annotations

import re

#: Pierwsza niepusta linia: `## Decyzja …`, `**Decyzja …**`, `Decyzja koordynatora: …` (bez „Decyzja?” — to pytanie).
_NAGLOWEK = re.compile(r"^\s*(?:#{1,4}\s*|\*\*)?\s*(Decyzj[aei]\b[^\n?]*?)(?:\*\*)?\s*$", re.I)
TYTUL_MAX = 80                      # `BoxCreate.tytul` (Kit tnie do 80 jak `konsola blok`)


def naglowek_decyzji(tresc: str | None) -> str | None:
    """Tytuł decyzji z pierwszej niepustej linii wpisu albo None. Linie cytatu (`>`) i kod nie liczą się."""
    for linia in (tresc or "").splitlines():
        if not linia.strip():
            continue
        m = _NAGLOWEK.match(linia)          # cytat (`>`) i kod (```) nie pasują do wzorca — nie są naszą decyzją
        if not m:
            return None
        tytul = re.sub(r"[*_`]+", "", m.group(1)).strip(" ·:—-")
        return tytul[:TYTUL_MAX] if len(tytul) > len("Decyzja") else None
    return None


def tresc_bloku_z_wpisu(*, tytul: str, wpis_id: str | None, sprawa: str, tresc: str, autor: str) -> str:
    """Treść bloku ACTION, który jest nośnikiem decyzji już podjętej przez agenta (pytanie = decyzja ze źródłem)."""
    skrot = " ".join(tresc.split())
    if len(skrot) > 600:
        skrot = skrot[:599] + "…"
    return (f"**{tytul}** (decyzja podjęta: {autor}; zapis jako zadanie decide, tor SF-7)\n\n{skrot}\n\n"
            f"Źródło: wpis {wpis_id or '?'} na {sprawa}.")


def linie_zadan_decyzji(zadania: list[dict]) -> list[str]:
    linie = []
    for z in zadania:
        d = z.get("decyzja") or {}
        kto = z.get("assigned_agent_slug") or z.get("assignee_name") or "(nikt)"
        rodzaj = {"human": "człowiek", "agent": "agent"}.get(z.get("assignee_kind") or "", z.get("assignee_kind") or "?")
        linie.append(f"\n  [{z.get('status')}] {z.get('title')}")
        meta = [f"{kto} ({rodzaj})", f"sprawa {z.get('ticket_ref') or '—'}"]
        if d.get("numer"):
            meta.append(f"blok {d['numer']} ({d.get('status')})")
        if z.get("deadline"):
            meta.append(f"termin {str(z['deadline'])[:16].replace('T', ' ')}")
        meta.append(f"id: {z.get('id')}")
        linie.append("    " + " · ".join(meta))
        if d.get("odpowiedz"):
            kiedy = str(d.get("odpowiedziano_at") or "")[:16].replace("T", " ")
            linie.append(f"    decyzja: {' '.join(str(d['odpowiedz']).split())[:200]}"
                         + (f" ({d.get('odpowiedzial') or '?'}, {kiedy})" if kiedy else ""))
    return linie

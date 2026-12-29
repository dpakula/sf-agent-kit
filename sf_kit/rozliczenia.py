"""`sf-kit rozliczenia` — rozliczenia i płatności P6 (`/billing/*`), wariant A (SF-765/766, decyzja Agaty 26.12).

v1.0.0 (26.12.2026) - APro Agents / ireneusz-localhost

ZAKRES (wariant A)
══════════════════
Teraz: `klient`, `pozycje`, `zestawienie`, `wystaw`, `status`, `tpay` — trasy, których gałąź arka
`adv1366-p6-poprawki` nie zmienia. `wycena` i `link` (pay-intent Tpay) wejdą po scaleniu tej gałęzi: zmienia ona
e-mail płacącego, powrót po płatności i VAT w wycenie, więc polecenie pisane dziś trzeba by przerabiać.

UPRAWNIENIA — TAK, JAK JE DAJE SF
═════════════════════════════════
Zapisy (klient, generowanie i wystawienie zestawienia, obligacje FV, cała konfiguracja Tpay) SF wpuszcza tylko
superadminowi (`superadmin only`): klucz osobisty superadmina albo klucz `super_admin`. Klucz agenta i admin
Organizacji dostają 403 — Kit mówi to wprost i NIE obchodzi (uwaga do API: `billing:admin`, osobne zadanie dla
zespołu SF). Odczyty pozycji i zestawień idą po RLS Organizacji z `--org`.

SEKRETY TPAY
════════════
`tpay klucze` czyta dane dostępowe z PLIKU JSON (argument procesu widzi każdy przez `ps`), nie wypisuje ich
i przy błędzie nie pokazuje treści odpowiedzi (422 potrafi powtórzyć wartość pola). Plik czytelny dla innych niż
właściciel = odmowa. Przełączenie na `prod` (prawdziwe płatności) wymaga `--tak`.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import stat
import sys
from pathlib import Path

from .api import BladAPI

WZOR_OKRESU = re.compile(r"^\d{4}-\d{2}$")
POLA_TPAY = ("merchant_id", "client_id", "client_secret", "security_code")
TYLKO_SUPERADMIN = ("Ta operacja rozliczeń wymaga superadmina SalesForge (SF: „superadmin only”). Klucz agenta ani "
                    "admina Organizacji jej nie wykona — to ustawienie SF, nie błąd Kita (uwaga do API: `billing:admin`). "
                    "Poproś superadmina albo użyj jego klucza osobistego.")


def _blad(blad: BladAPI, *, sekret: bool = False) -> str:
    kod = getattr(blad, "kod", None)
    if kod == 403 and "superadmin" in str(getattr(blad, "szczegoly", "") or blad).lower():
        return TYLKO_SUPERADMIN
    if kod == 403:
        return f"{TYLKO_SUPERADMIN}\n(odpowiedź 403 bez „superadmin only” — sprawdź też członkostwo w tej Organizacji)"
    if sekret:
        # 422 Pydantic powtarza `input` — przy danych Tpay to byłby sekret na ekranie i w logu sesji.
        return f"SF odrzucił dane dostępowe Tpay (HTTP {kod}). Treści odpowiedzi nie pokazuję, bo może zawierać sekret."
    return str(blad)


def _kwota(w) -> str:
    try:
        return f"{float(w):,.2f}".replace(",", " ").replace(".", ",") + " zł"
    except (TypeError, ValueError):
        return str(w)


def _drukuj_json(dane) -> None:
    print(json.dumps(dane, ensure_ascii=False, indent=2, default=str))


def _okres(wartosc: str | None) -> str | None:
    if wartosc and not WZOR_OKRESU.match(wartosc):
        raise ValueError(f"okres „{wartosc}” — podaj RRRR-MM, np. 2026-12")
    return wartosc


# ── polecenia ─────────────────────────────────────────────────────────────────────────────────────

def klient(klient_sf, args) -> int:
    """Lista rozliczanych podmiotów albo `--dodaj` (superadmin)."""
    try:
        if args.dodaj:
            if not (args.rodzaj and args.ref and args.nazwa):
                print("--dodaj wymaga --rodzaj tenant_portal|project, --ref <uuid> i --nazwa \"…\"", file=sys.stderr)
                return 2
            cialo = {"kind": args.rodzaj, "ref_id": args.ref, "name": args.nazwa,
                     "payment_mode": "prepaid" if args.prepaid else "postpaid"}
            if args.platnik_email:
                cialo["payer_ref"] = {"email": args.platnik_email}
            wynik = klient_sf.rozl_dodaj_klienta(cialo)
            if args.json:
                _drukuj_json(wynik)
            else:
                print(f"✓ klient rozliczany: {wynik.get('name')} · {wynik.get('kind')} · {wynik.get('payment_mode')} · "
                      f"id {wynik.get('id')}")
            return 0
        lista = klient_sf.rozl_klienci()
    except BladAPI as blad:
        print(_blad(blad), file=sys.stderr)
        return 1
    if args.json:
        _drukuj_json(lista)
        return 0
    if not lista:
        print("Brak rozliczanych podmiotów w tej Organizacji (`rozliczenia klient --dodaj …`).")
        return 0
    print(f"Rozliczani ({len(lista)}):")
    for k in lista:
        print(f"  {str(k.get('id'))[:8]}  {k.get('name')} · {k.get('kind')} · {k.get('payment_mode')} · "
              f"cykl {k.get('billing_cycle') or '—'} · ref {k.get('ref_id')}")
    return 0


def pozycje(klient_sf, args) -> int:
    try:
        lista = klient_sf.rozl_pozycje(okres=_okres(args.okres))
    except ValueError as blad:
        print(str(blad), file=sys.stderr)
        return 2
    except BladAPI as blad:
        print(_blad(blad), file=sys.stderr)
        return 1
    if args.json:
        _drukuj_json(lista)
        return 0
    if not lista:
        print(f"Brak pozycji{' w ' + args.okres if args.okres else ''}.")
        return 0
    razem = sum(float(p.get("amount") or 0) for p in lista)
    print(f"Pozycje{' ' + args.okres if args.okres else ''} ({len(lista)}, razem {_kwota(razem)}):")
    for p in lista:
        print(f"  {str(p.get('id'))[:8]}  {p.get('period')} · {_kwota(p.get('amount'))} · {p.get('status')} · "
              f"{p.get('source_type')} · {(p.get('description') or '').strip()[:70]}")
    return 0


def zestawienie(klient_sf, args) -> int:
    try:
        if args.generuj:
            if not args.okres:
                print("--generuj wymaga --okres RRRR-MM", file=sys.stderr)
                return 2
            wynik = klient_sf.rozl_generuj(okres=_okres(args.okres), projekt=args.projekt)
            if args.json:
                _drukuj_json(wynik)
            else:
                print(f"✓ zestawienie {wynik.get('period')} ({wynik.get('status')}): {_kwota(wynik.get('total'))} · "
                      f"id {wynik.get('id')}\n  Wystawienie: sf-kit rozliczenia wystaw {wynik.get('id')}")
            return 0
        lista = klient_sf.rozl_zestawienia(status=args.status, okres=_okres(args.okres))
    except ValueError as blad:
        print(str(blad), file=sys.stderr)
        return 2
    except BladAPI as blad:
        print(_blad(blad), file=sys.stderr)
        return 1
    if args.json:
        _drukuj_json(lista)
        return 0
    if not lista:
        print("Brak zestawień dla tych filtrów.")
        return 0
    print(f"Zestawienia ({len(lista)}):")
    for z in lista:
        print(f"  {z.get('id')}  {z.get('period')} · {_kwota(z.get('total'))} · {z.get('status')}"
              f"{' · wystawione ' + str(z.get('issued_at'))[:10] if z.get('issued_at') else ''}"
              f"{' · opłacone ' + str(z.get('paid_at'))[:10] if z.get('paid_at') else ''}")
    return 0


def wystaw(klient_sf, args) -> int:
    try:
        wynik = klient_sf.rozl_wystaw(args.zestawienie)
    except BladAPI as blad:
        print(_blad(blad), file=sys.stderr)
        return 1
    if args.json:
        _drukuj_json(wynik)
        return 0
    print(f"✓ wystawione: {wynik.get('period')} · {_kwota(wynik.get('total'))} · status {wynik.get('status')}\n"
          "  Link do płatności Tpay: polecenie `link` wejdzie po scaleniu poprawek P6 (ADVERTPR-1366) — do tego czasu "
          "panel SF.")
    return 0


def status(klient_sf, args) -> int:
    """Przegląd okresu: zestawienia wg statusu + obligacje FV do wystawienia (te tylko superadmin)."""
    try:
        okres = _okres(args.okres)
        zest = klient_sf.rozl_zestawienia(okres=okres)
    except ValueError as blad:
        print(str(blad), file=sys.stderr)
        return 2
    except BladAPI as blad:
        print(_blad(blad), file=sys.stderr)
        return 1
    oblig, uwaga = None, None
    try:
        oblig = klient_sf.rozl_zobowiazania(status="pending", po_terminie=False)
    except BladAPI as blad:
        uwaga = "obligacji FV nie widzę: " + (_blad(blad).split(" (")[0] if getattr(blad, "kod", None) == 403 else str(blad))
    po_statusie: dict[str, list[dict]] = {}
    for z in zest:
        po_statusie.setdefault(str(z.get("status") or "?"), []).append(z)
    if args.json:
        _drukuj_json({"okres": okres, "zestawienia": {k: {"ile": len(v), "razem": sum(float(z.get("total") or 0) for z in v)}
                                                     for k, v in po_statusie.items()},
                      "obligacje_do_fv": None if oblig is None else len(oblig), "uwaga": uwaga})
        return 0
    print(f"Rozliczenia{' ' + okres if okres else ''}:")
    if not po_statusie:
        print("  zestawień brak")
    for st, lista in sorted(po_statusie.items()):
        print(f"  {st:<10} {len(lista):>3} · {_kwota(sum(float(z.get('total') or 0) for z in lista))}")
    if oblig is not None:
        po_terminie = [o for o in oblig if str(o.get("due_date") or "") < datetime.date.today().isoformat()]
        print(f"  FV do wystawienia: {len(oblig)}" + (f" (po terminie: {len(po_terminie)})" if po_terminie else ""))
    if uwaga:
        print(f"  UWAGA: {uwaga}", file=sys.stderr)
    return 0


def _wczytaj_klucze_tpay(sciezka: str) -> dict:
    p = Path(sciezka).expanduser()
    try:
        tryb = p.stat().st_mode
    except OSError as blad:
        raise ValueError(f"nie mogę odczytać {p}: {blad.strerror}") from None
    if os.name == "posix" and tryb & (stat.S_IRWXG | stat.S_IRWXO):
        raise ValueError(f"{p} jest czytelny dla innych niż właściciel — `chmod 600 {p}` i spróbuj jeszcze raz")
    try:
        dane = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError(f"{p} to nie jest plik JSON z polami {', '.join(POLA_TPAY)}") from None
    brak = [k for k in POLA_TPAY if not str((dane or {}).get(k) or "").strip()] if isinstance(dane, dict) else list(POLA_TPAY)
    if brak:
        raise ValueError(f"w {p} brakuje pól: {', '.join(brak)} (wartości nie pokazuję)")
    return {k: str(dane[k]).strip() for k in POLA_TPAY}


def _stan_tpay(stan: dict) -> str:
    return (f"tryb {stan.get('mode') or '?'} · skonfigurowane: {', '.join(stan.get('configured_envs') or []) or 'nic'}"
            f"{'' if stan.get('is_configured') else ' · NIE gotowe do płatności w bieżącym trybie'}")


def tpay(klient_sf, args) -> int:
    """Konfiguracja Tpay tej Organizacji (superadmin): stan, tryb, test połączenia, dane dostępowe z pliku."""
    akcja = args.akcja or "stan"
    try:
        if akcja == "stan":
            wynik = klient_sf.tpay_konfig()
            print(json.dumps(wynik, ensure_ascii=False, indent=2) if args.json else f"Tpay: {_stan_tpay(wynik)}")
            return 0
        if akcja == "tryb":
            if args.wartosc not in ("sandbox", "prod"):
                print("tpay tryb sandbox|prod", file=sys.stderr)
                return 2
            if args.wartosc == "prod" and not args.tak:
                print("Przełączenie na `prod` = PRAWDZIWE płatności klientów tej Organizacji. Świadomie: dodaj --tak.",
                      file=sys.stderr)
                return 2
            wynik = klient_sf.tpay_tryb(args.wartosc)
            print(json.dumps(wynik, ensure_ascii=False, indent=2) if args.json else f"✓ Tpay: {_stan_tpay(wynik)}")
            return 0
        if akcja == "test":
            wynik = klient_sf.tpay_test(args.env)
            if args.json:
                _drukuj_json(wynik)
            else:
                print(f"{'✓' if wynik.get('ok') else '✗'} test Tpay ({wynik.get('mode') or args.env or 'bieżący tryb'})"
                      + ("" if wynik.get("ok") else f": {wynik.get('error') or 'brak opisu błędu'}"))
            return 0 if wynik.get("ok") else 1
        if akcja == "klucze":
            if args.env not in ("sandbox", "prod") or not args.z_pliku:
                print("tpay klucze --env sandbox|prod --z-pliku dane.json (chmod 600; pola: "
                      f"{', '.join(POLA_TPAY)})", file=sys.stderr)
                return 2
            if args.env == "prod" and not args.tak:
                print("Dane dostępowe PRODUKCYJNE Tpay — świadomie: dodaj --tak.", file=sys.stderr)
                return 2
            try:
                cialo = {"env": args.env, **_wczytaj_klucze_tpay(args.z_pliku)}
            except ValueError as blad:
                print(str(blad), file=sys.stderr)
                return 2
            try:
                wynik = klient_sf.tpay_klucze(cialo)
            except BladAPI as blad:
                print(_blad(blad, sekret=True), file=sys.stderr)
                return 1
            finally:
                cialo.clear()
            print(f"✓ dane dostępowe Tpay ({args.env}) zapisane w SF · {_stan_tpay(wynik)}\n"
                  f"  Sprawdzenie: sf-kit rozliczenia tpay test --env {args.env}")
            return 0
    except BladAPI as blad:
        print(_blad(blad), file=sys.stderr)
        return 1
    print(f"nieznana akcja tpay „{akcja}” (stan | tryb | test | klucze)", file=sys.stderr)
    return 2


POLECENIA = {"klient": klient, "pozycje": pozycje, "zestawienie": zestawienie, "wystaw": wystaw,
             "status": status, "tpay": tpay}

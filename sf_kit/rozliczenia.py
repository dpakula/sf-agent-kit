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

from .api import BladAPI, BrakOdpowiedzi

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


KOD_STAN_NIEZNANY = 3


def _brak_odpowiedzi(blad: BladAPI, *, co: str, sprawdz: str) -> str | None:
    """Zapis bez odpowiedzi SF (timeout, zerwanie, 504): mógł się wykonać. `None` = zwykła odmowa. Przy wycenie drugie
    wywołanie to druga wycena u klienta, więc najpierw sprawdzenie, potem ponowienie (bramka ee88480e)."""
    if not (isinstance(blad, BrakOdpowiedzi) or getattr(blad, "kod", None) == 504):
        return None
    return f"{co}: brak odpowiedzi SF ({blad}) — stan NIEZNANY, mogło się zapisać. Nie ponawiaj od razu; sprawdź: {sprawdz}"


# ── ADVERTPR-1789: wycena za sprawę (trasy SF na PROD: /billing/quotes, …/nalicz, /billing/tickets/{id}/settlement) ──

TYTUL_WYCENY_MAX = 120          # `QuoteCreate.title` (max_length=120) — nazwa dla płacącego, trafia do Tpay
_KWOTA = re.compile(r"^\d{1,10}(?:[.,]\d{1,2})?$")


def _kwota_sf(wartosc: str, nazwa: str) -> str:
    """„1 230,50” / „1230.5” → „1230.50” (Decimal jako napis — bez zaokrągleń float). Zła = ValueError (kod 2)."""
    w = (wartosc or "").replace(" ", "").replace("\u00a0", "")
    if not _KWOTA.match(w):
        raise ValueError(f"{nazwa} „{wartosc}” — podaj kwotę, np. 1230 albo 1230,50 (najwyżej 2 miejsca po przecinku)")
    calk, _, ulamek = w.replace(",", ".").partition(".")
    return f"{int(calk)}.{(ulamek + '00')[:2]}"


def cialo_wyceny(*, klient_id: str, sprawa_id: str, netto: str | None, vat: str | None, kwota: str | None,
                 tytul: str | None, typ: str = "billable", akceptacja: bool = False, notatka: str | None = None) -> dict:
    """Ciało `QuoteCreate`. Kwota: `--netto` + `--vat` (SF liczy brutto) albo sama `--kwota` (do zapłaty). Przed siecią."""
    if (netto is None) != (vat is None):
        raise ValueError("--netto i --vat podaje się razem (netto + stawka VAT w %), albo samą --kwota")
    if netto is None and kwota is None:
        raise ValueError("podaj kwotę: --netto 1000 --vat 23 albo --kwota 1230")
    if netto is not None and kwota is not None:
        raise ValueError("--kwota albo --netto/--vat — nie wszystko naraz (SF sprawdza zgodność co do grosza, Kit "
                         "nie zgaduje, która wartość jest właściwa)")
    tytul = " ".join((tytul or "").split())
    if len(tytul) > TYTUL_WYCENY_MAX:
        raise ValueError(f"--tytul ma {len(tytul)} znaków, SF przyjmie najwyżej {TYTUL_WYCENY_MAX}")
    cialo: dict = {"customer_id": klient_id, "ticket_id": sprawa_id, "billing_type": typ,
                   "requires_acceptance": bool(akceptacja), "currency": "PLN"}
    if netto is not None:
        stawka = _kwota_sf(vat, "--vat")
        if float(stawka) > 100:
            raise ValueError(f"--vat {vat}: stawka w procentach, 0–100")
        cialo.update(amount_net=_kwota_sf(netto, "--netto"), vat_rate=stawka)
    else:
        cialo["amount"] = _kwota_sf(kwota, "--kwota")
    if typ == "billable" and float(cialo.get("amount_net") or cialo.get("amount") or 0) == 0:
        raise ValueError("kwota 0 zł przy wycenie do zapłaty — podaj kwotę albo --typ in_retainer (w ramach ryczałtu)")
    if tytul:
        cialo["title"] = tytul
    if notatka and notatka.strip():
        cialo["notes"] = notatka.strip()
    return cialo


def znajdz_klienta(klienci: list[dict], wskazanie: str | None) -> dict:
    """Rozliczany podmiot po id (pełne albo początek ≥ 6 znaków) albo nazwie (bez wielkości liter). Bez wskazania —
    jedyny podmiot Organizacji. Zero albo kilka trafień = ValueError z listą (kod 2)."""
    w = (wskazanie or "").strip().lower()
    if not w:
        if len(klienci) == 1:
            return klienci[0]
        trafione = []
    else:
        trafione = [k for k in klienci if str(k.get("id") or "").lower() == w
                    or (len(w) >= 6 and str(k.get("id") or "").lower().startswith(w))
                    or str(k.get("name") or k.get("nazwa") or "").strip().lower() == w]
    if len(trafione) == 1:
        return trafione[0]
    lista = "; ".join(f"{str(k.get('id'))[:8]} {k.get('name') or k.get('nazwa') or '?'}" for k in klienci) or "brak"
    if not klienci:
        raise ValueError("w tej Organizacji nie ma rozliczanego podmiotu — najpierw `sf-kit rozliczenia klient --dodaj` "
                         "(superadmin)")
    if not w:
        raise ValueError(f"podaj --klient (id albo nazwa) — w Organizacji jest {len(klienci)} podmiotów: {lista}")
    raise ValueError(f"--klient {wskazanie}: {'kilka trafień' if trafione else 'nie ma takiego podmiotu'} — "
                     f"dostępne: {lista}")


def _linia_wyceny(q: dict) -> str:
    netto = f" (netto {_kwota(q.get('amount_net'))} + VAT {q.get('vat_rate')}%)" if q.get("amount_net") is not None else ""
    return (f"  {q.get('id')}  {_kwota(q.get('amount'))}{netto} · {q.get('status')} · {q.get('billing_type')}"
            f"{' · „' + str(q.get('title')) + '”' if q.get('title') else ''}")


def wycena(klient_sf, args) -> int:
    """`rozliczenia wycena SPRAWA --netto N --vat S | --kwota K [--tytul] [--klient] [--akceptacja] [--sucho]`."""
    sprawa = args._sprawa
    try:
        kl = znajdz_klienta(klient_sf.rozl_klienci(), getattr(args, "klient", None))
        cialo = cialo_wyceny(klient_id=str(kl.get("id")), sprawa_id=str(sprawa["id"]), netto=args.netto, vat=args.vat,
                             kwota=args.kwota, tytul=args.tytul, typ=args.typ, akceptacja=args.akceptacja,
                             notatka=args.notatka)
    except ValueError as blad:
        print(str(blad), file=sys.stderr)
        return 2
    except BladAPI as blad:
        print(_blad(blad), file=sys.stderr)
        return 1
    if getattr(args, "sucho", False):
        print(f"Na sucho — wycena NIE założona. {args._numer} · podmiot {kl.get('name') or kl.get('id')}:")
        _drukuj_json(cialo)
        return 0
    try:
        q = klient_sf.rozl_wycena(cialo)
    except BladAPI as blad:
        nieznany = _brak_odpowiedzi(blad, co="wycena", sprawdz=f"sf-kit rozliczenia sprawa {args._numer}")
        if nieznany:
            print(nieznany, file=sys.stderr)
            return KOD_STAN_NIEZNANY
        print(_blad(blad), file=sys.stderr)
        return 1
    if args.json:
        _drukuj_json(q)
        return 0
    print(f"✓ wycena na {args._numer}:\n{_linia_wyceny(q)}")
    if q.get("status") == "pending_acceptance":
        print("  Czeka na akceptację klienta (SF wysłał powiadomienie). Po akceptacji: przedpłata albo rozliczenie z "
              "zestawieniem okresu.")
    else:
        print(f"  Przedpłata teraz (pozycja do rozliczenia): sf-kit rozliczenia nalicz {q.get('id')}\n"
              f"  Stan i link płatności: sf-kit rozliczenia sprawa {args._numer}")
    return 0


def nalicz(klient_sf, args) -> int:
    """`rozliczenia nalicz ID_WYCENY` — przedpłata: pozycja z wyceny teraz (SF: idempotentne, ślad na osi)."""
    try:
        w = klient_sf.rozl_nalicz(args.wycena)
    except BladAPI as blad:
        nieznany = _brak_odpowiedzi(blad, co="naliczenie", sprawdz="powtórzenie jest tu bezpieczne (SF odda tę samą pozycję)")
        if nieznany:
            print(nieznany.replace("Nie ponawiaj od razu; sprawdź: ", ""), file=sys.stderr)
            return KOD_STAN_NIEZNANY
        print(_blad(blad), file=sys.stderr)
        return 1
    if args.json:
        _drukuj_json(w)
        return 0
    print(f"{'✓ naliczone' if w.get('nowa', True) else '= już naliczone wcześniej (ta sama pozycja)'}: pozycja "
          f"{w.get('item_id')} · {_kwota(w.get('amount'))} · okres {w.get('period')} · {w.get('status')}\n"
          f"  Dalej: zestawienie okresu (sf-kit rozliczenia zestawienie --generuj --okres {w.get('period')}) i wystaw.")
    return 0


def sprawa(klient_sf, args) -> int:
    """`rozliczenia sprawa SPRAWA` — wyceny sprawy i link płatności zestawienia (odczyt, RLS Organizacji)."""
    try:
        r = klient_sf.rozl_rozliczenie_sprawy(str(args._sprawa["id"]))
    except BladAPI as blad:
        print(_blad(blad), file=sys.stderr)
        return 1
    if args.json:
        _drukuj_json(r)
        return 0
    wyceny = r.get("quotes") or []
    print(f"Rozliczenie {args._numer}: wycen {len(wyceny)}")
    for q in wyceny:
        print(_linia_wyceny(q))
    if r.get("statement_status"):
        print(f"  Zestawienie {r.get('statement_period')}: {r.get('statement_status')}")
    print(f"  Link płatności: {r['pay_by_link']}" if r.get("pay_by_link") else
          "  Linku płatności jeszcze nie ma (powstaje przy wystawieniu zestawienia z tą wyceną).")
    return 0


POLECENIA = {"klient": klient, "pozycje": pozycje, "zestawienie": zestawienie, "wystaw": wystaw,
             "wycena": wycena, "nalicz": nalicz, "sprawa": sprawa,
             "status": status, "tpay": tpay}

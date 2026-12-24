"""Katalog lustra sklepu w SF — tylko odczyt (`sf-kit sklep-lustro --katalog|--liczby|--produkt|--wariant`).

v1.0.0 (24.12.2026) - APro Agents / ireneusz-localhost · ADVERTPR-1772 (uwaga k-radziborza, GO Agaty)

Trasy modułu `shop` z PROD (c5860555), bez nowych tras i bez migracji:
- `GET /shop/products/grouped` — PRODUKTY (kontenery) z agregatem wariantów, `warstwa_grupujaca`,
  `wariantow_bez_kontenera`, `zsynchronizowano`;
- `GET /shop/products` — płaska lista WARIANTÓW (jednostka sprzedaży: SKU, EAN, osie opcji, cena, stan);
- `GET /shop/products/{id}`, `GET /shop/products/variants/{id}` — karta produktu / wariantu.
Wpuszcza członka Organizacji z włączonym modułem `shop` (nie trzeba owner/admin, w przeciwieństwie do integracji).

Czego SF NIE udostępnia (luka zapisana na ADVERTPR-1772): opcji i konfiguracji konfiguratora jako osobnych bytów
ani dat/liczb poszczególnych importów — Kit tego nie pokazuje i nie zgaduje.

Moduł jest czysty (bez sieci): składa linie wydruku z odpowiedzi SF; zapytania robi `api.Klient`.
"""
from __future__ import annotations

LIMIT_SF = 200          # serwer: `limit` 1–200


def _tekst(w) -> str:
    return "" if w is None else str(w)


def _cena(w: dict) -> str:
    cena, waluta = w.get("price"), w.get("currency") or ""
    return "cena ?" if cena is None else f"{cena} {waluta}".strip()


def _liczba(w) -> str:
    """Decimal z SF jako tekst bez zbędnych zer: „8.000” → „8”, „2.500” → „2.5” (odczyt seweryna, Szarlotka 24.12)."""
    s = str(w)
    if "." in s and s.replace(".", "", 1).lstrip("-").isdigit():
        s = s.rstrip("0").rstrip(".")
    return s


def _stan(w) -> str:
    # SF-45: null ≠ 0 — brak stanu to „nieznany”, nie zero sztuk.
    return "stan nieznany" if w is None else f"stan {_liczba(w)}"


def _osie(w: dict) -> str:
    osie = sorted(w.get("option_axes") or [], key=lambda o: o.get("position", 0))
    return ", ".join(f"{o.get('name')}: {o.get('value')}" for o in osie)


def _konczy_sie_slowem(nazwa: str, etykieta: str) -> bool:
    """Czy `nazwa` kończy się `etykieta` jako osobnym słowem (przed nią początek, spacja, myślnik, ukośnik, nawias)."""
    if not nazwa.endswith(etykieta):
        return False
    przed = nazwa[:-len(etykieta)]
    return przed == "" or przed[-1] in " \t-–—_/(,:"


def linia_wariantu(w: dict) -> str:
    nazwa = w.get("name") or "?"
    etykieta = (w.get("variant_label") or "").strip()
    # Sklep często wkleja etykietę do nazwy („Akant - L”) — bez dubla „Akant - L — L”. Dubel tylko wtedy, gdy etykieta
    # stoi na końcu jako osobne słowo („Koszulka 2XL” z etykietą „XL” to nie dubel — uwaga seweryna, 69b01a04).
    if etykieta and not _konczy_sie_slowem(nazwa.rstrip(), etykieta):
        nazwa += f" — {etykieta}"
    pola = [str(w.get("id") or "?"), nazwa]
    if w.get("sku"):
        pola.append(f"SKU {w['sku']}")
    if w.get("ean"):
        pola.append(f"EAN {w['ean']}")
    osie = _osie(w)
    if osie:
        pola.append(osie)
    pola += [_cena(w), _stan(w.get("stock")), "aktywny" if w.get("is_active") else "NIEAKTYWNY"]
    return "\t".join(pola)


def linia_produktu(p: dict) -> str:
    nazwa = p.get("name") or "?"
    if p.get("brand"):
        nazwa += f" ({p['brand']})"
    cmin, cmax, waluta = p.get("cena_min"), p.get("cena_max"), p.get("currency") or ""
    if cmin is None and cmax is None:
        ceny = "cena ?"
    elif cmin == cmax or cmax is None:
        ceny = f"{cmin} {waluta}".strip()
    else:
        ceny = f"{cmin}–{cmax} {waluta}".strip()
    stan = _stan(p.get("stan_znany"))
    if p.get("stan_nieznanych_wariantow"):
        stan += f" (+{p['stan_nieznanych_wariantow']} wariantów bez stanu)"
    pola = [str(p.get("id") or "?"), nazwa, f"wariantów {p.get('liczba_wariantow', 0)}", ceny, stan,
            "aktywny" if p.get("is_active") else "NIEAKTYWNY"]
    if p.get("is_synthetic_container"):
        pola.append("kontener syntetyczny")
    return "\t".join(pola)


def linie_strony(strona: dict, *, warianty: bool, offset: int) -> list[str]:
    """Lista produktów albo wariantów z nagłówkiem: ile razem, które pokazane, kiedy zsynchronizowano."""
    pozycje = strona.get("pozycje") or []
    razem = strona.get("razem", len(pozycje))
    co = "wariantów" if warianty else "produktów"
    od, do = (offset + 1, offset + len(pozycje)) if pozycje else (0, 0)
    linie = [f"Katalog lustra sklepu: {razem} {co}; pokazane {od}–{do}. "
             f"Zsynchronizowano: {_tekst(strona.get('zsynchronizowano'))[:19] or 'nigdy'}."]
    if not warianty and strona.get("warstwa_grupujaca") is False:
        linie.append("UWAGA: sklep nie przysyła produktów (kontenerów), tylko warianty — "
                     "lista produktów jest pusta z tego powodu. Warianty: --katalog --warianty.")
    if not warianty and strona.get("wariantow_bez_kontenera"):
        linie.append(f"Wariantów bez produktu: {strona['wariantow_bez_kontenera']} (widać je w --warianty).")
    linie += [(linia_wariantu if warianty else linia_produktu)(p) for p in pozycje]
    if do < razem:
        linie.append(f"… dalej: --offset {do}")
    return linie


def liczby(*, produkty: dict, aktywne_produkty: dict, warianty: dict, aktywne_warianty: dict) -> dict:
    """Liczby katalogu z czterech stron po `limit=1` (serwer liczy `razem` przed stronicowaniem)."""
    return {
        "produkty": produkty.get("razem", 0),
        "produkty_aktywne": aktywne_produkty.get("razem", 0),
        "warianty": warianty.get("razem", 0),
        "warianty_aktywne": aktywne_warianty.get("razem", 0),
        "warianty_bez_produktu": produkty.get("wariantow_bez_kontenera", 0),
        "warstwa_grupujaca": produkty.get("warstwa_grupujaca", True),
        "zsynchronizowano": produkty.get("zsynchronizowano") or warianty.get("zsynchronizowano"),
    }


def linie_liczb(l: dict, *, integracja: str | None = None) -> list[str]:
    linie = [f"Katalog lustra sklepu{f' (integracja {integracja})' if integracja else ''}:",
             f"  produkty: {l['produkty']} (aktywne {l['produkty_aktywne']})",
             f"  warianty: {l['warianty']} (aktywne {l['warianty_aktywne']}; bez produktu {l['warianty_bez_produktu']})",
             f"  zsynchronizowano: {_tekst(l['zsynchronizowano'])[:19] or 'nigdy'}"]
    if not l["warstwa_grupujaca"]:
        linie.append("  sklep nie przysyła produktów (kontenerów) — liczy się tylko warstwa wariantów")
    linie.append("  opcji konfiguratora i dat importów SF nie udostępnia (ADVERTPR-1772)")
    return linie


def _linie_zamowien(zam: list) -> list[str]:
    if not zam:
        return ["Zamówienia: brak"]
    linie = [f"Ostatnie zamówienia ({len(zam)}):"]
    for z in zam:
        kwota = "" if z.get("total") is None else f"{z['total']} {z.get('currency') or ''}".strip()
        linie.append(f"  {_tekst(z.get('placed_at'))[:19]}\t{z.get('external_id') or z.get('id') or '?'}\t"
                     f"{z.get('status_label') or ''}\t{kwota}\tpozycji {z.get('items_count', '?')}")
    return linie


#: Dane klienta sklepu nie wychodzą z Kita także w --json (karta produktu/wariantu niesie zamówienia). Lista
#: DOZWOLONYCH pól (0.25.19, uwaga seweryna z bramki 0.25.18): nowe pole SF w zamówieniu (np. `customer_email`)
#: nie przejdzie samo — trzeba je tu świadomie dopisać.
POLA_ZAMOWIENIA = ("id", "external_id", "shop_slug", "status_label", "status_flags", "total", "currency", "placed_at",
                   "channel", "items_count")


def bez_danych_klienta(karta: dict) -> dict:
    karta = dict(karta)
    if isinstance(karta.get("zamowienia"), list):
        karta["zamowienia"] = [{k: v for k, v in z.items() if k in POLA_ZAMOWIENIA} for z in karta["zamowienia"]
                               if isinstance(z, dict)]
    return karta


def karta_produktu(p: dict) -> list[str]:
    linie = [f"Produkt: {linia_produktu(p)}"]
    for k, etykieta in (("external_id", "id w sklepie"), ("category_ref", "kategoria"), ("first_seen_at", "pierwszy raz"),
                        ("updated_at", "zmieniony")):
        if p.get(k):
            linie.append(f"  {etykieta}: {_tekst(p[k])[:19] if k.endswith('_at') else p[k]}")
    warianty = p.get("warianty") or []
    linie.append(f"Warianty ({len(warianty)}):")
    linie += [f"  {linia_wariantu(w)}" for w in warianty]
    return linie + _linie_zamowien(p.get("zamowienia") or [])


def karta_wariantu(w: dict) -> list[str]:
    linie = [f"Wariant: {linia_wariantu(w)}"]
    for k, etykieta in (("external_id", "id w sklepie"), ("external_product_id", "produkt w sklepie"),
                        ("weight_kg", "waga kg"), ("first_seen_at", "pierwszy raz"), ("updated_at", "zmieniony")):
        if w.get(k) is not None and w.get(k) != "":
            linie.append(f"  {etykieta}: {_tekst(w[k])[:19] if k.endswith('_at') else w[k]}")
    p = w.get("produkt")
    linie.append(f"Produkt: {linia_produktu(p)}" if p else "Produkt: sklep nie przysłał kontenera dla tego wariantu")
    return linie + _linie_zamowien(w.get("zamowienia") or [])

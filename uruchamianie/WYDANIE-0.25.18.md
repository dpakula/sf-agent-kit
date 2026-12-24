# SF Agent Kit 0.25.18 — katalog lustra sklepu w `sklep-lustro` (ADVERTPR-1772)

STAN: **COMMIT WYDANIA 24.12.2026, CZEKA NA BRAMKĘ.** Gałąź `ireneusz/kit-02518` nad 0.25.17 (`b2c34d3`, bramka
ZIELONA de207a09; tag `v0.25.17` czeka na GO Damiana). Tag, push i ogłoszenie robi seweryn po bramce i GO.

## Skład

| składnik | commit |
|---|---|
| 0.25.17 (zielone, de207a09) | `b2c34d3` |
| `sklep-lustro --katalog/--liczby/--produkt/--wariant`, `katalog_sklepu.py`, AGENT.md § 10j, testy.sh v1.0.1 (podkładka `$1 $2`) | `6701734` |
| commit wydania: `WERSJA` 0.25.18, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni |

## Trasy (PROD c5860555, moduł `shop`, tylko GET)

`GET /api/v1/shop/products/grouped`, `GET /api/v1/shop/products`, `GET /api/v1/shop/products/{id}`,
`GET /api/v1/shop/products/variants/{id}`. Członek Organizacji z modułem `shop`; `limit` 1–200.

## Decyzje

GO Agaty 24.12 (inbox `2026-12-24-kir.md`, propozycja 1 z a0390285): tylko odczyt, w `sklep-lustro` (nazwa `katalog`
zostaje dla natywnego katalogu SF z toru 1420). Poza zakresem (brak trasy): opcje/konfiguracje konfiguratora i daty
importów — luka na ADVERTPR-1772. Karty bez `customer_id`/`customer_label` (także `--json`) — decyzja własna: Kit nie
wynosi danych klientów sklepu, a do odbioru katalogu nie są potrzebne.

## Bramka

`bash uruchamianie/testy.sh` w drzewie Kita.

## Zmiany zachowania

Nowe opcje `sklep-lustro`; stare wywołanie (integracje, zdarzenia) bez zmian. `min` 0.20.2, `breaking` false.

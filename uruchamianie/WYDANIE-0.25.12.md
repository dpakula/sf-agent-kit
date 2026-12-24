# SF Agent Kit 0.25.12 — `sf-kit strony`, etap A: odczyt modułu Stron (ADVERTPR-1435)

STAN: **COMMIT WYDANIA 24.12.2026, CZEKA NA BRAMKĘ (seweryn-watcher).** Gałąź `ireneusz/kit-strony-1435` nad 0.25.11
(`8899f4d`, bramka zgłoszona na 1601). Tag/push/ogłoszenie — seweryn po bramce i GO.

## Skład

| składnik | commit | bramka |
|---|---|---|
| 0.25.11 (baza: 0.25.9 + 0.25.10 + pojazdy + logowanie + testy bez pęku) | `8899f4d` | zgłoszona na 1601 |
| `sf-kit strony` etap A (odczyt), AGENT.md § 10i | commit funkcji nad `8899f4d` | **wymaga bramki** |
| commit wydania: `WERSJA` 0.25.12, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni | **wymaga bramki** |

## Trasy (PROD c5860555, `modules/strony/router.py`) — tylko GET

`/sites`, `/sites/{id}`, `pages?limit=500`, `pages/{p}/tresc`, `pages/{p}/wersje`, `publications`, `stan-sieci`,
`wydanie/podglad`, `manifest`, `zgody`, `zgody/statystyki`, `analityka`, `nawigacja`. Bramka SF: widoczność serwisu.

## Poza tym wydaniem (etapy B i C projektu borysa)

Zapis treści (z `--sucho` i walidacją bloków), zatwierdzenie, wydanie z pollingiem (504 ≠ błąd), wycofanie/przywrócenie,
zgody/analityka/manifest/nawigacja — po decyzjach Q1 (ślad w sprawie), Q2 (zakres C), Q3 (serwis testowy z pages:admin).

## Zmiany zachowania

Nowe polecenie tylko do odczytu (MCP read-only). `min` 0.20.2, `breaking` false.

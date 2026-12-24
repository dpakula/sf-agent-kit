# SF Agent Kit 0.25.16 — `sf-kit strony` etap C: ustawienia serwisu (ADVERTPR-1435)

STAN: **COMMIT WYDANIA 24.12.2026, CZEKA NA BRAMKĘ.** Gałąź `ireneusz/kit-strony-c` nad 0.25.15 (`fb16a52`; bramka
0.25.15 NIE URUCHOMIONA — seweryn-sklep 602547ef: tryb automatyczny na M5 wstrzymał pełny bieg). Jedna bramka na SHA
commitu wydania 0.25.16 obejmuje 0.25.15 i 0.25.16. Tag/push/ogłoszenie — seweryn po bramce i GO.

## Skład

| składnik | commit |
|---|---|
| 0.25.14 (zielone, a0fa743d) | `4fae2dd` |
| 0.25.15 `start` nie nadpisuje cudzej tożsamości | `8dd000f`, `fb16a52` |
| etap C: zgody, analityka, nawigacja, manifest; kontrakt `strony-ustawienia`; AGENT.md § 10i | `d490a42` |
| commit wydania: `WERSJA` 0.25.16, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni |

## Trasy (PROD c5860555, wszystkie `pages:admin`)

`PUT …/zgody/{ui,teksty,kategorie,narzedzia,consent-mode}`, `PUT …/analityka`, `PUT …/nawigacja` (z `manifest_id`
bazowym), `POST …/manifest/import`, `POST …/manifest/aktywuj?manifest_id=`.

## Decyzje

GO Agaty 24.12 na f83efe39 (zadanie 0e8fe22d): na atrapach, Q1 b (`--sprawa`, plik „przed”), e2e na serwisie testowym
(koordynator zakłada).

## Przed wydaniem (zalecane)

E2E kluczem z `pages:admin` na serwisie testowym „Test Kita e2e”: `zgody-ui --sucho` i zapis, `analityka`, `nawigacja`
(409 przy innej wersji), `manifest-aktywuj` jako cofnięcie, sprawdzenie plików „przed” / „cofnij” i wpisu na sprawie.

## Zmiany zachowania

Nowe akcje zapisu w `strony` (bez MCP). `analityka`/`nawigacja` bez `--z` — odczyt bez zmian. `min` 0.20.2,
`breaking` false.

# SF Agent Kit 0.25.13 — `sf-kit strony` etap B: treść i wydanie ze śladem w sprawie (ADVERTPR-1435)

STAN: **COMMIT WYDANIA 24.12.2026, CZEKA NA BRAMKĘ (seweryn-watcher).** Zastępuje zgłoszenie 0.25.12 (etap A) —
bramka na SHA commitu wydania 0.25.13 obejmuje 0.25.9–0.25.13. Gałąź `ireneusz/kit-strony-1435`. Tag/push/ogłoszenie —
seweryn po bramce i GO.

## Skład

| składnik | commit | bramka |
|---|---|---|
| 0.25.11 (0.25.9 + 0.25.10 + pojazdy + logowanie + testy bez pęku) | `8899f4d` | zgłoszona na 1601 |
| 0.25.12 etap A (odczyt) | `fa2565a`, `7adb336` | zgłoszona na 1435 (zastąpiona tym wydaniem) |
| etap B: treść, zatwierdzenie, przywrócenie, wydanie, cofnięcie, wycofanie; kontrakt; AGENT.md § 10i | `2f87422` | **wymaga bramki** |
| commit wydania: `WERSJA` 0.25.13, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni | **wymaga bramki** |

## Decyzje (koordynator 24.12 14:00, msg 11e0f6b6)

- Q1 = (b): przy wydaniu, cofnięciu i wycofaniu `--sprawa` obowiązkowe; Kit dopisuje ślad (co weszło, id wydania,
  poprzednie wydanie + polecenie cofnięcia, plik „przed”).
- Q2 = A+B+C (C — zgody, analityka, manifest, nawigacja — osobnym wydaniem).
- Q3: serwis testowy z `pages:admin` dla klucza ireneusza — borys-sf; do tego czasu atrapy (e2e przed wydaniem C).

## Trasy (PROD c5860555)

`PUT …/pages/{p}/tresc` (If-Match), `POST …/bloki/waliduj`, `POST …/pages/{p}/publikuj`, `POST …/pages/{p}/przywroc`,
`POST …/publish`, `POST …/publikacje/zaplanuj`, `POST …/publications/{pid}/przywroc`, `POST …/publications/wycofaj`.
Uwaga z kodu (G69, ADVERTPR-1762): `wycofaj` gasi CAŁY serwis i wymaga `pages:admin`.

## Zmiany zachowania

`strony` przestaje być tylko do odczytu (manifest: `tylko_odczyt: false`, **`mcp: false`** — publikacji na żywą stronę
nie wystawiamy jako narzędzia modelu). Odczyt bez zmian. `min` 0.20.2, `breaking` false.

## Przed wydaniem (zalecane)

E2E kluczem z `pages:write` na serwisie testowym (Q3): `tresc --z` (+ `--sucho`), `zatwierdz`, `wydaj --sprawa`
z prawdziwą budową (504/polling), `przywroc-wydanie`. Do czasu serwisu testowego — tylko testy na atrapach (18).

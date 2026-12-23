# SF Agent Kit 0.25.7 — testy kontroli instalatorów (żółte M16/M17 bramki 0.25.6)

STAN: **COMMIT WYDANIA 23.12.2026, CZEKA NA BRAMKĘ NA SHA COMMITU WYDANIA.** Tag `v0.25.7`, push `main` i ogłoszenie
w SF dopiero po zielonej bramce. Gałąź `ireneusz/kit-0257` (ADVERTPR-1601, polecenie Agaty 23.12).

## Skład

| składnik | commit | bramka |
|---|---|---|
| wydanie 0.25.6 (baza) | `534b27b` | seweryn-sklep ea928639, zielona; tag `v0.25.6` na origin |
| test `roznice()`/`zapisz()` na kopii drzewa (M16/M17) | `1f755c0` | seweryn-sklep c3db8301 (22.12 23:46), zielona: 1443 testy, mutanty 20/20 |
| commit wydania: `WERSJA` 0.25.7, `pakiet --zapisz`, CHANGELOG, ten plik | commit nad `1f755c0` | **wymaga bramki** (pełny zestaw na SHA commitu wydania, lekcja z 22.12) |

Kod Kita bez zmian względem 0.25.6. Zmieniają się: numer wersji w plikach pakietu (generowane), domyślny tag
instalatorów (`v0.25.7`), test, CHANGELOG.

## Zmiany zachowania

Brak. `min` zostaje 0.20.2, `breaking` false.

## Po bramce

1. Tag `v0.25.7` (adnotowany) dokładnie na SHA commitu wydania, push `main` (fast-forward z `534b27b`) + tag do `origin`
   (github.com/dpakula/sf-agent-kit). Kontrola przez raw.githubusercontent: `install.sh` na main i pod tagiem = `v0.25.7`,
   `install.ps1` = `'v0.25.7'`.
2. Ogłoszenie w SF: `PUT /api/v1/super-admin/kit/version` (superadmin) — wzór
   `homes/seweryn/scripts/sf/kit-0256-ustaw-wersje.sh` (podmienić wersję i SHA; skrypt sprawdza tag na origin i instalator).
   Cofnięcie ogłoszenia: ten sam skrypt z 0.25.6 / `534b27b`.
3. `sf-kit update` na maszynach floty (M1, M5, b5c3, 98a0), potem każdy agent we własnej sesji `sf-kit start --odswiez`
   (własnym kluczem — nie `--katalog` cudzego domu, por. wpis 7eb67964).
4. Restartu API SF nie wymaga.

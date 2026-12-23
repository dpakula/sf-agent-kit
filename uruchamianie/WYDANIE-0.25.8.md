# SF Agent Kit 0.25.8 — `sf-kit rozmowy`: rozmowy z czatu na stronie i stan konta czatu (ADVERTPR-1754)

STAN: **COMMIT WYDANIA 23.12.2026, CZEKA NA BRAMKĘ (seweryn-watcher).** Tag `v0.25.8`, push `main` i ogłoszenie
w SF dopiero po zielonej bramce **i osobnym GO** (polecenie Agaty, zadanie e9bb00f0). Gałąź `ireneusz/kit-0258`.

## Skład

| składnik | commit | bramka |
|---|---|---|
| wydanie 0.25.7 (baza) | `96a569d` | seweryn-watcher 65464901, zielona |
| `sf-kit rozmowy` + pomoc § 10d + przegląd + manifest | `f2791d0` | **wymaga bramki** |
| commit wydania: `WERSJA` 0.25.8, `pakiet --zapisz`, CHANGELOG, ten plik | commit nad `f2791d0` | **wymaga bramki** |

## Trasy SF (PROD c5860555, bez zmian w SF)

- `GET /api/v1/rozmowy-czatu?stan&limit&offset` (`modules/tickets/router_czat.py`, SF-452 E2), klucz API: `tickets:read`.
- `GET /api/v1/kanaly/konta?kanal=czat` (`modules/channels/kanaly/router.py`, SF-393): konto czatu Organizacji widzi
  każdy członek (rola `odczyt`); 503 przed migracją rejestru.
- Celowo BEZ `POST …/przejmij` i `/oddaj` (konsultant w panelu).

## Zmiany zachowania

Nowe polecenie tylko do odczytu, nowe narzędzie MCP (`readOnlyHint`). Istniejące polecenia bez zmian. `min` 0.20.2,
`breaking` false.

## Po bramce (i po GO)

1. Tag `v0.25.8` (adnotowany) dokładnie na SHA commitu wydania, push `main` (fast-forward z `96a569d`) + tag do origin.
   Push robi seweryn z M5 (M1 nie ma poświadczeń GitHuba). Kontrola raw: `install.sh` / `install.ps1` = `v0.25.8`.
2. Ogłoszenie w SF: skrypt seweryna `kit-0256-ustaw-wersje.sh` z 0.25.8 / SHA wydania (superadmin).
3. `sf-kit update` na maszynach; agenci `sf-kit start --odswiez` własnym kluczem.

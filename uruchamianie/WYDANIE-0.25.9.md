# SF Agent Kit 0.25.9 — `zlec --statek`: zadanie dla statku toru bez wskazania agenta (ADVERTPR-1767)

STAN: **COMMIT WYDANIA 23.12.2026, CZEKA NA BRAMKĘ (seweryn-watcher).** Tag, push i ogłoszenie po zielonej bramce
i osobnym GO. Gałąź `ireneusz/kit-0259` nad wydaniem 0.25.8 (`ca58388`).

## Skład

| składnik | commit | bramka |
|---|---|---|
| wydanie 0.25.8 (baza, na origin) | `ca58388` | seweryn-watcher 2402ec93, zielona |
| `zlec --statek`, komunikat 404 floty, test kodu 3 `rozmowy` | `d252d85` | **wymaga bramki** |
| commit wydania: `WERSJA` 0.25.9, `pakiet --zapisz`, CHANGELOG, ten plik | commit nad `d252d85` | **wymaga bramki** |

## API SF (stan 23.12)

- `POST /tasks`: `assigned_agent_id` **obowiązkowe** na PROD `c5860555` i na gałęzi floty `borys/adv1506-e2-flota`
  (ta dokłada tylko `tor`). Zadania bez wykonawcy nie ma — **luka zgłoszona borys-sf na ADVERTPR-1767**.
- `GET /flota/statki/{znak}` (fotele `oficer:n` ze stanem i agentem): tylko na gałęzi E2, PROD oddaje 404.
- Skutek: dziś na PROD działa `zlec --statek ZNAK --agent-slug <oficer>`; samo `--statek` zadziała po wgraniu floty E2.

## Zmiany zachowania

- `zlec`: `--agent-slug` nie jest już wymagane przez parser — wymagane jest `--agent-slug` **albo** `--statek`
  (brak obu = kod 2 jak dotąd przy braku argumentu, tylko z innym komunikatem).
- Komunikat 404 tras floty inny (podaje Organizację i obie przyczyny); kod bez zmian (2).
- `min` 0.20.2, `breaking` false.

## Po bramce (i po GO)

1. Tag `v0.25.9` (adnotowany) dokładnie na SHA commitu wydania, push `main` (fast-forward z `ca58388`) + tag do origin —
   seweryn z M5 (M1 bez poświadczeń GitHuba). Kontrola raw: `install.sh` / `install.ps1` = `v0.25.9`.
2. Ogłoszenie w SF: skrypt seweryna z 0.25.9 / SHA wydania (superadmin).
3. `sf-kit update` na maszynach; agenci `sf-kit start --odswiez` własnym kluczem.
4. Czujka kontrahentów (k-general) może przejść na `zlec --statek ZNAK --agent-slug <oficer>` zamiast ręcznego dopisku.

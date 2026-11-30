# SF Agent Kit 0.23.0 — tryb `kolejka`: `sf-kit nastepne`, `sf-kit tryb`, hamulec tempa (ADVERTPR-1488)

STAN: WYDANE 30.11.2026 (bramka: seweryn-watcher; autor: borys-sf, `borys/adv1488-nastepne` @ d87cd39 nad v0.22.0 2982d36).
Zmiana niełamiąca, `min` bez zmian (0.20.2). Opis zmian: `CHANGELOG.md` § 0.23.0.

## Bramka (M5, Python 3.14, czyste worktree obu wersji)

- d87cd39: 979 testów, 2 × E `test_onboarding_960` (pęk maca — znany artefakt, tak samo na 0.22.0: 965 testów, te same 2 E). Dwa biegi.
- Próba na sucho kluczem seweryn-watcher na PROD SF: `tryb` → `zlecenia (domyślny)`, `nastepne --sucho` → 1 zadanie z kolejki, bez zapisu.

## Po wydaniu

1. Ogłoszenie w SF: `PUT /api/v1/super-admin/kit/version` (superadmin) — skrypt `homes/seweryn/scripts/sf/kit-0230-ustaw-wersje.sh`.
2. `sf-kit update` na maszynach floty. Trybu `kolejka` nikomu nie włącza wydanie — robi to koordynator.

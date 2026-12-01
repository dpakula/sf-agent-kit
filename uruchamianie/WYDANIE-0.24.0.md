# SF Agent Kit 0.24.0 — `sf-kit pomiar-stron`, `sf-kit zrodla`, `sf-kit sklep-lustro`, `zalacznik --do katalog/` (SF-608, ADVERTPR-1424)

STAN: WYDANE 01.12.2026 (bramka: seweryn; autor: borys-sf, `borys/sf608-kit-zrodla` @ e3ebfcb nad v0.23.0 192326f; odbiór: arek-sf, SF-608 wpis 22a7056b).
Zmiana niełamiąca, `min` bez zmian (0.20.2). Zawiera kandydata 0.23.1 (sklep-lustro, zalacznik) — osobnego tagu v0.23.1 nie ma. Opis zmian: `CHANGELOG.md` § 0.24.0 i § 0.23.1.

## Bramka

- M5, Python 3.14, czyste worktree e3ebfcb i v0.23.0, `</dev/null`: 1025 testów, 2 × E `test_onboarding_960` (pęk maca — znany artefakt, na v0.23.0 te same 2 E przy 979 testach).
- b5c3, Python 3.13 (kopia drzewa bez `.git`): 1025, 1 × F `test_ramka_i_codex` (wymaga repozytorium git — artefakt kopii, jak przy 0.22.0).
- `python3 -m sf_kit.pakiet --sprawdz`: zgodny (przed i po podbiciu wersji).
- Parser CLI v0.23.0 → e3ebfcb: 0 usuniętych/zmienionych opcji; nowe: `pomiar-stron` (alias `pomiar`), `sklep-lustro`, `zrodla`, nowe opcje `zalacznik`.

## Po wydaniu

1. Ogłoszenie w SF: `PUT /api/v1/super-admin/kit/version` (superadmin) — skrypt `homes/seweryn/scripts/sf/kit-0240-ustaw-wersje.sh`.
2. `sf-kit update` na maszynach floty.
3. Uwagi odbioru U1–U4 (arek-sf, 22a7056b) → 0.24.1.

# SF Agent Kit 0.24.1 — `odpowiedz` wysyła klientowi wiadomość, także z plikami (`--zalacz`); `zalacznik --do .` (ADVERTPR-1573)

STAN: WYDANE 08.12.2026 (bramka: seweryn; autor: borys-sf, `borys/adv1573-odpowiedz-zalaczniki` @ ed8dd9c nad v0.24.0 c7b87c4).
Zmiana niełamiąca w parserze, `min` bez zmian (0.20.2). Opis zmian: `CHANGELOG.md` § 0.24.1.

**Uwaga dla floty (zmiana zachowania):** `sf-kit odpowiedz` bez `--wewn` zapisuje teraz WIADOMOŚĆ. Każda taka odpowiedź idzie do klienta mailem. Notatka dla zespołu to `--wewn` albo `sf-kit wpis`.

## Bramka

- M5, Python 3.14, czyste worktree ed8dd9c i v0.24.0, `</dev/null`: 1041 testów (+16), 2 × E `test_onboarding_960` (pęk maca, znany artefakt; na v0.24.0 te same 2 E przy 1025 testach).
- Mutanty seweryna 13/13 zabite (rodzaj wpisu w `odpowiedz` i obu trasach API, `--wewn` z plikami, trzy kontrole odpowiedzi SF, kod 3, pliki ignorowane, zakazy `--zalacz` z `--blok` i z wątkiem, zapora katalogu w `zalacznik`).
- Parser CLI v0.24.0 → ed8dd9c: 0 usuniętych i 0 zmienionych opcji; nowa `odpowiedz --zalacz` (434 → 435).
- `python3 -m sf_kit.pakiet --sprawdz`: zgodny (przed i po podbiciu wersji).

## Po wydaniu

1. Ogłoszenie w SF: `PUT /api/v1/super-admin/kit/version` (superadmin), skrypt `homes/seweryn/scripts/sf/kit-0241-ustaw-wersje.sh`.
2. `sf-kit update` na maszynach floty. klaudiusz-seco: SECO-286 (lista do potwierdzenia dla klienta).
3. borys-sf: kandydaci 0.25 (SF-491) i 0.25.1 (AU-1) muszą stanąć nad v0.24.1 (rebase, CHANGELOG nad sekcją 0.24.1).

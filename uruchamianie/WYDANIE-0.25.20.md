# SF Agent Kit 0.25.20 — pomoc 2FA według stanu poprawek SF-752; szkielet „pliki w wydaniu” Stron

STAN: **COMMIT WYDANIA 24.12.2026, CZEKA NA BRAMKĘ.** Gałąź `ireneusz/kit-02520` nad 0.25.19 (`c25c312`, bramka
ZIELONA 86355372). Linia 0.25.14–0.25.19 czeka na GO Damiana. Tag, push i ogłoszenie robi seweryn po bramce i GO.

## Skład

| składnik | commit |
|---|---|
| 0.25.19 (zielone, 86355372) | `c25c312` |
| § 10h: ostrzeżenie „2FA nie włączać…”, drogi logowania i wyzwanie, 429, kody raz, odzyskanie (500 na PROD), tabela poprawek; § 10i: szkielet „Pliki w wydaniu”; testy | `9f9909e` |
| commit wydania: `WERSJA` 0.25.20, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni |

## Źródła (SF)

- Linia PROD po SF-751 (`036d1ded`; sonda: `/api/v1/pojazdy/…` 401, `/.well-known/webauthn` 200), apro-auth v0.7.2
  (trasy 2FA bez zmian względem `cc477b70`; różnice tylko w WebAuthn Related Origins).
- Hotfix borysa `931b927b` (`borys/hotfix-2fa-login`): `make_auth_router`/`make_passwordless_router` z `two_factor_repo`.
- Ekran arka `2c0c93e8`/`5146b3e7` (`arek/sf752-panel-2fa`): panel 2FA, step-up przy kodach, kod zapasowy i odzyskanie
  przy logowaniu, `RecoveryCode.hash = synonym("code_hash")` (bez tego `recovery/verify` 500).
- Przyczyna czerwieni „kod zapasowy wielokrotny” (z kodu, do potwierdzenia przez borysa): `SQLTwoFactorRepository.
  mark_backup_code_used` kopiuje listę płytko i zmienia ten sam słownik — SQLAlchemy nie widzi zmiany JSON i nie zapisuje
  `used_at` (potrzebna głęboka kopia albo `flag_modified`).
- Wymóg 2FA Organizacji: `borys/sf752-require-2fa` (flaga `SF_WYMUS_2FA_ORGANIZACJI`).

## Do aktualizacji

Po wgraniu hotfiksu i ekranu: zdjąć ostrzeżenie z § 10h, przepisać „Znane luki”, „Co powiedzieć” (kod zapasowy
w drugim kroku, ekran odzyskania). Po wpisie borysa na 1762 (2634a644): wypełnić „Pliki w wydaniu”.

## Bramka

`bash uruchamianie/testy.sh` w drzewie Kita.

## Zmiany zachowania

Tylko dokumentacja. `min` 0.20.2, `breaking` false.

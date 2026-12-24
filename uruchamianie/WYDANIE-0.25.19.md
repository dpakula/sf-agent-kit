# SF Agent Kit 0.25.19 — pomoc „logowanie i bezpieczeństwo konta” (SF-752)

STAN: **COMMIT WYDANIA 24.12.2026, CZEKA NA BRAMKĘ.** Gałąź `ireneusz/kit-02519` nad 0.25.18 (`a8a8bf9`, bramka
ZIELONA b3c21e18). Linia 0.25.14–0.25.18 czeka na GO Damiana. Tag, push i ogłoszenie robi seweryn po bramce i GO.

## Skład

| składnik | commit |
|---|---|
| 0.25.18 (zielone, b3c21e18) | `a8a8bf9` |
| AGENT.md § 10h przepisany ze źródeł SF; test tematu; katalog: N4, N17, lista dozwolonych pól zamówienia | `c0b1137` |
| commit wydania: `WERSJA` 0.25.19, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni |

## Źródła

- SF PROD `c5860555`: `auth/apro_setup.py`, `main.py` (montaż i zdjęte trasy), `kody_router.py`,
  `metody_logowania_router.py`, `reset_hasla_router.py`, `admin_settings_router.py`, `router_logowanie_sms_org.py`,
  front `SecuritySettings.tsx`, `MetodyLogowania.tsx`, `LoginPage.tsx`.
- apro-auth `cc477b70` (wersja przypięta w `requirements.txt` SF): routery `two_factor`, `step_up`, `device`,
  `recovery`, `session`, `webauthn`, `auth`, `_login.py`, `config.py`.
- Sonda tras na PROD bez logowania (404 = trasy nie ma; 401/405/422 = jest): `POST /auth/2fa/setup` 404,
  `DELETE /auth/2fa/disable` 405, `POST /auth/2fa/step-up-challenge` 404; `GET /auth/2fa/setup/totp`,
  `POST /auth/2fa/step-up`, `GET /auth/devices`, `POST /me/kody-zapasowe` 401; `POST /auth/recovery/verify` 422.

## Luki SF znalezione przy okazji (do zespołu SF, nie do Kita)

1. Panel, Bezpieczeństwo → 2FA: włączenie woła nieistniejące `POST /auth/2fa/setup` (404); wyłączenie woła
   `DELETE /auth/2fa/disable` (405).
2. „Kody odzyskiwania” → „Generuj kody”: `/admin/recovery-codes/*` wymaga `X-Step-Up-Token`, panel go nie wysyła (401).
3. Ekran logowania: brak kodu zapasowego 2FA w drugim kroku (`/auth/2fa/verify-backup-code`) i brak ekranu odzyskania
   (`/auth/recovery/verify|reset`).
4. `require_2fa` Organizacji (`/admin/auth-settings`) zapisywane, ale `issue_login_response` go nie czyta.

## Bramka

`bash uruchamianie/testy.sh` w drzewie Kita.

## Zmiany zachowania

Dokumentacja; w `sklep-lustro` drobne poprawki wydruku (N4, N17, lista pól). `min` 0.20.2, `breaking` false.

# SF Agent Kit 0.25.14 — uwagi bramki 0.25.13: testy bez pęku, test S6, SF-716 (publikacja w toku, Idempotency-Key)

STAN: **COMMIT WYDANIA 24.12.2026, CZEKA NA BRAMKĘ (seweryn-sklep).** Gałąź `ireneusz/kit-02514` nad wydanym 0.25.13
(`fb8fafa`, origin main). Tag/push/ogłoszenie — seweryn po bramce i GO.

## Skład (nad `fb8fafa`)

| składnik | commit |
|---|---|
| testy: `SF_KIT_BEZ_PEKU` w podprocesach z czystym env (3 pliki) + strażnik `test_000`; test S6 (polling) | `ea0ff16` |
| pomoc § 10g / § 10h wg przeglądu radosława (5b18d862) + test uwag A | `6f08d49` |
| `wydaj`: 409 `publikacja_w_toku` (z `publication_id`) osobno, `Idempotency-Key`; kontrakt, § 10i | `6cebd11` |
| commit wydania: `WERSJA` 0.25.14, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni |

## SF-716 (arek, `origin/arek/sf716-jedna-publikacja` @ e78da951, w bramce)

- `POST …/publish` i `…/publications/{pid}/przywroc`: gdy serwis już się publikuje → 409
  `{"detail": {"kod": "publikacja_w_toku", "publication_id": …, "komunikat": …}}`.
- Nagłówek `Idempotency-Key` (1–255 znaków, 24 h) przy `publish`: ten sam klucz = ta sama publikacja.
- **Zgodność wstecz:** na SF bez SF-716 nagłówek jest ignorowany, a 409 zostaje zwykłym `Konflikt` — Kit działa
  na obu.

## Zmiany zachowania

- `strony wydaj` wypisuje „Klucz idempotencji: sf-kit-<uuid>”; przy 409 `publikacja_w_toku` kończy kodem 1 bez wpisu
  na sprawie (nic się nie zmieniło).
- Testy: na macOS pełny zestaw nie dotyka pęku także w podprocesach (SF-696).
- `min` 0.20.2, `breaking` false.

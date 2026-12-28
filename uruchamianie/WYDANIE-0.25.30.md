# SF Agent Kit 0.25.30 — `sf-kit kurs`: odczyt kursu i slajdów (SF-776)

STAN: **WYDANE 28.12.2026** (bramka e60ddfc7 ZIELONA, GO koordynatora; tag `v0.25.30`). Gałąź `cezary/kit-02530` nad 0.25.29 (`b293220`). Tag, push
i ogłoszenie robi seweryn po bramce i GO koordynatora. Zadanie SF b525dbba (kickoff), SF-776.

## Skład

| składnik | commit (cherry-pick `-x`, treść bez zmian) | bramka |
|---|---|---|
| 0.25.29 | `b293220` | wydane |
| `sf-kit kurs <id\|tytuł> [--slajdy] [--json]`: odczyt kursu i slajdów, bez `/play`, bez base64 | `76520dd` → `f552dc9` | r1 czerwona 5f281874 → r2 |
| base64 zasłaniany w każdym miejscu tekstu (łatka seweryn-watcher) + tekst lektora w wydruku | `096dff8` → `ff281de` | r2 ZIELONA 3dc5229d |
| testy instalacji i postaci sprzątają `/tmp` (ADVERTPR-1601, klaudiusz) | `9865906` → `88bff7a` | zielony (werdykt 9865906) |
| commit wydania: `WERSJA` 0.25.30, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni | wymaga bramki |

## Bramka

`bash uruchamianie/testy.sh < /dev/null` w drzewie Kita (otwarte wejście terminala = 21 fałszywie czerwonych testów
`init`). Odbiór: `sf-kit pomoc kurs`, `sf-kit kontrakt kursy`, AGENT.md § 10n; `python3 -m sf_kit.pakiet --sprawdz`.

## Zmiany zachowania

Nowe polecenie tylko do odczytu; `kontrakt kursy` zmienia tekst podpowiedzi. `min` 0.20.2, `breaking` false.

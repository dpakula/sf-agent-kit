# SF Agent Kit 0.25.31 — kody „SF-4 E6: …” (SF-779), profil komunikacji i sprawdzenie formy (SF-622 E6/E7), `kb dodaj | edytuj` (SF-780)

STAN: **wydane 29.12.2026** — tag `v0.25.31` nad 0.25.30 `2cdf1f8` (fast-forward). Zakres: CHANGELOG.md § 0.25.31.

## Skład

| składnik | commit (cherry-pick `-x`, treść bez zmian) | bramka |
|---|---|---|
| 0.25.30 | `2cdf1f8` (`origin/main`) | wydane |
| kody „SF-4 E6: …” w zależnościach `nastepne`; `zadanie --tytul [--wersja]` z OCC; komunikat `--godziny 0` | `2603a65` → `3efd7ff` | ZIELONA e46fd990 + 6adb00ca |
| `--tytul` z `--notka`: notka pod zadaniem zamiast cichego pominięcia (uwaga z bramki e46fd990) | `47b0542` | ZIELONA (kandydat r3 `9202a3f`) |
| commit wydania: `WERSJA` 0.25.31, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni | ZIELONA (kandydat r3 `9202a3f`) |
| `sf-kit profil` (SF-622 E6), sprawdzenie formy + `--sucho` (SF-622 E7) | `1ae3759`, `903862b` → scalenie `528a4a5` | ZIELONA (kandydat r3 `9202a3f`) |
| `sf-kit kb dodaj` / `edytuj` (SF-780), słownik Strona · Serwis · Deck (SF-623 E0) | `4c41f3f`, `4d675e5` | ZIELONA (kandydat r3 `9202a3f`) |

## Bramka

`bash uruchamianie/testy.sh < /dev/null` w drzewie Kita (otwarte wejście terminala = 21 fałszywie czerwonych testów
`init`). Odbiór: `sf-kit zadanie --help` (`--tytul`, `--wersja`, `--notka`), `sf-kit nastepne --help`, AGENT.md (formaty
kodów, wiersz ściągi); `python3 -m sf_kit.pakiet --sprawdz`.

## Zmiany zachowania

- `nastepne` (i czujka szarży 1.5.0, ta sama biblioteka): zadania z tytułem „SF-4 E6: …” mają kod; na kolejkach 29.12
  (97 zadań, sprawdzenie watchera) zmienia to decyzję przy jednym zadaniu — SF-4 E4 staje się do wzięcia — a w 14
  innych tylko powód (prawdziwy zamiast „nie ma w sprawie”).
- Nowa opcja `--tytul` (zapis tylko `title` + `version`); `--notka` działa też z nią. Wyjście `zadanie <id>` ma
  dodatkowo „· wersja: N” w linii statusu.
- `--godziny 0`: inny tekst odmowy (kod wyjścia bez zmian, 2).

`min` 0.20.2 i `breaking` false **bez zmian**: nic nie wymaga od starszych Kitów innego zachowania (SF nie zmienił
kontraktu — `PATCH /tasks` z `title`/`version` działał już wcześniej), a stary Kit nadal poprawnie pracuje, tylko
z gorszym rozpoznaniem kodów.

## Cofnięcie

`sf-kit update` do 0.25.30 (tag `v0.25.30`, `2cdf1f8`) — zmiany są tylko po stronie Kita, bez danych i bez migracji.

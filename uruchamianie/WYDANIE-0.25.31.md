# SF Agent Kit 0.25.31 — kody „SF-4 E6: …” w zależnościach, `sf-kit zadanie --tytul` (SF-779)

STAN: **KANDYDAT** (commit wydania na gałęzi `cezary/kit-02531` nad 0.25.30 `2cdf1f8`; wymaga bramki commitu wydania).
Push robi Agata (M1); tag, instalator (M5/M1/b5c3/98a0) i ogłoszenie — seweryn po bramce i powrocie M5. Zadanie SF
d28d5c59 (kickoff), SF-779.

## Skład

| składnik | commit (cherry-pick `-x`, treść bez zmian) | bramka |
|---|---|---|
| 0.25.30 | `2cdf1f8` (`origin/main`) | wydane |
| kody „SF-4 E6: …” w zależnościach `nastepne`; `zadanie --tytul [--wersja]` z OCC; komunikat `--godziny 0` | `2603a65` → `3efd7ff` | ZIELONA e46fd990 + 6adb00ca |
| `--tytul` z `--notka`: notka pod zadaniem zamiast cichego pominięcia (uwaga z bramki e46fd990) | `47b0542` | wymaga bramki (z commitem wydania) |
| commit wydania: `WERSJA` 0.25.31, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni | wymaga bramki |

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

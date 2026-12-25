# SF Agent Kit 0.25.25 — komunikat „brak czasu pracy” przy zamknięciu (SF-757)

STAN: **COMMIT WYDANIA 25.12.2026, CZEKA NA BRAMKĘ.** Gałąź `ireneusz/kit-02525` nad 0.25.24 (`de6a444`, bramka
ZIELONA 2156a274). Linia 0.25.14–0.25.24 czeka na GO Damiana. Tag, push i ogłoszenie robi seweryn po bramce i GO.
Zadanie SF 1db35b68 (ADVERTPR-1601; uwaga dariusza SF-757 w Organizacji sf).

## Skład

| składnik | commit |
|---|---|
| 0.25.24 (zielone, 2156a274) | `de6a444` |
| komunikat bez flag: `--godziny H` / `--bez-godzin "czas nieznany: …"` + podpowiedź czasu od `board_started_at` (bez zapisu) | `6e215d7` |
| commit wydania: `WERSJA` 0.25.25, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni |

## Źródło

- SF `TaskOut.board_started_at` — ustawiane przy przejściu w `in_progress` (`tasks/decyzje.py`, `teraz` przy pierwszym
  wejściu). Kit liczy z niego czas na zegarze — podpowiedź, nie wartość: obejmuje przerwy (koordynator liczy tak samo).

## Bramka

`bash uruchamianie/testy.sh` w drzewie Kita.

## Zmiany zachowania

Tylko treść komunikatu odmowy (kod 2 bez zmian). `min` 0.20.2, `breaking` false.

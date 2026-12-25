# SF Agent Kit 0.25.29 — skąd najnowszy Kit (P12, ADVERTPR-1775)

STAN: **COMMIT WYDANIA 25.12.2026, CZEKA NA BRAMKĘ.** Gałąź `ireneusz/kit-02529` nad 0.25.28 (`b11a7ad`, bramka ZIELONA
feea4b0b). Linia 0.25.14–0.25.28 czeka na GO Damiana. Tag, push i ogłoszenie robi seweryn po bramce i GO.
Zadanie SF 77ac8d53.

## Skład

| składnik | commit |
|---|---|
| 0.25.28 (zielone, feea4b0b) | `b11a7ad` |
| linia „najnowszy Kit: `sf-kit update` (wydanie wskazane przez SF; `--check` pokazuje wersje)” w opisie parsera `update`, AGENT.md „Aktualizacje Kita”, README; test | `6876e83` |
| commit wydania: `WERSJA` 0.25.29, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni |

## Decyzja

Agata (P12, zgłoszenie ignacego po audycie P9): źródłem wydań jest SF; wypychanie wydań do git origin NIE jest kanałem
dystrybucji i nie jest częścią tego zadania.

## Bramka

`bash uruchamianie/testy.sh` w drzewie Kita. Odbiór: `sf-kit pomoc update` i AGENT.md pokazują linię.

## Zmiany zachowania

Tylko teksty. `min` 0.20.2, `breaking` false.

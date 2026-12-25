# SF Agent Kit 0.25.28 — nieaktualne „SF tego nie ma” poprawione (audyt ignacego P9)

STAN: **COMMIT WYDANIA 25.12.2026, CZEKA NA BRAMKĘ.** Gałąź `ireneusz/kit-02528` nad 0.25.27 (`bda9956`, w bramce).
Linia 0.25.14–0.25.26 zielona, czeka na GO Damiana. Tag, push i ogłoszenie robi seweryn po bramce i GO.

## Skład

| składnik | commit |
|---|---|
| 0.25.27 (w bramce) | `bda9956` |
| `kontrakt.CZEGO_NIE_MA` (opinie, rozliczenia, leady, kursy, wiedza), AGENT.md krok 1 i przykłady `kontrakt`, test | `87ad836` |
| `termin`: uuid bez zadania → GET sprawy przed zapisem; testy Q3/Q5 (bramka 0.25.27 fefd7ffd) | `eadd3a5` |
| commit wydania: `WERSJA` 0.25.28, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni |

## Źródło

Audyt ignacego (8901faa8, OpenAPI PROD + kod SF `036d1ded`) i moja sonda kluczem API w advertpro-co 25.12:
`/knowledge/documents` 200; `/billing/invoice-obligations` 403; `/admin/training/courses` 403; `/reviews` 404 aplikacji
(moduł Opinie niewłączony, nie „Not Found” trasy). Punkt 1 audytu (filtr `assigned_agent_slug`) — kod Kita używa go od
0.25.3; nieaktualne było samo zdanie w AGENT.md.

## Bramka

`bash uruchamianie/testy.sh` w drzewie Kita.

## Zmiany zachowania

Teksty (`kontrakt`, pomoc); `termin` z uuid spoza zadań i spraw = kod 1 bez zapisu. `min` 0.20.2, `breaking` false.

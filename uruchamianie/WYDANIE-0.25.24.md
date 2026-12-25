# SF Agent Kit 0.25.24 — decyzja = zadanie `kind=decide` (tor SF-7, ADVERTPR-1775)

STAN: **COMMIT WYDANIA 25.12.2026 (ponowiony po bramce CZERWONEJ dde64d28), CZEKA NA KRÓTKĄ BRAMKĘ.** Gałąź `ireneusz/kit-02524` nad 0.25.23 (`c68ee06`, bramka
ZIELONA eb95df7d). Linia 0.25.14–0.25.23 czeka na GO Damiana. Tag, push i ogłoszenie robi seweryn po bramce i GO.
Zadanie SF 8f2a33b1 (ADVERTPR-1775, dosyłka 2 Damiana).

## Skład

| składnik | commit |
|---|---|
| 0.25.23 (zielone, eb95df7d) | `c68ee06` |
| test S11 („dziś”) i S12 (ustalenia w `--wektorowo`) — mutanty bramki 0.25.23 | `d85a26b` |
| `zadania --kind/--kto` (także bez sprawy), `zlec --decyzja`, hak wpisu „Decyzja …”, `decyzje.py`, AGENT.md § 10l | `d108794` |
| pierwszy commit wydania (bramka CZERWONA: hak „z treści” łapał zwykłe wpisy) | `24277b0` |
| wariant B (Agata): hak tylko z `wpis --decyzja`, podpowiedź bez zapisu, prawda przy nieudanym zamknięciu bloku | `46cc3b2` |
| ponowiony commit wydania: CHANGELOG, ten plik (WERSJA bez zmian) | ostatni |

## Źródła (SF, linia PROD po SF-751)

- `tasks/schemas.TaskCreate.kind` (do|decide; „decide powstaje wyłącznie z bloku ACTION — 422”), `TaskOut.kind`,
  `TaskOut.decyzja` ({box_id, numer, status, pytanie, odpowiedz, odpowiedziano_at, odpowiedzial}), `assignee_kind`.
- `tasks/router.list_tasks`: filtry `kind`, `assignee_kind`, `status` (wiele).
- `console/service.przyjmij_box` → `zadania_blokow.zaloz_zadanie_bloku` (blok ACTION = zadanie decide 1:1);
  `tasks/decyzje.STAN_Z_BLOKU` (answered/closed → completed, expired → on_hold).
- Odczyt na żywo 25.12: `GET /tasks?kind=decide` w advertpro-co: 1143 (human 1000, agent 143).

## Bramka

`bash uruchamianie/testy.sh` w drzewie Kita.

## Zmiany zachowania

`wpis --decyzja` zakłada dodatkowo blok ACTION do piszącego i od razu go zamyka (zadanie decide completed); bez flagi
nic się nie zapisuje (wariant B, bramka dde64d28). `zadania` bez sprawy = lista Organizacji. `min` 0.20.2, `breaking` false.

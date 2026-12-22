# SF Agent Kit 0.25.0 — flota, Poczta z Kita, alert czujki, kalendarz z rezerwacjami, komponenty, zgody, bramka startu, `nastepne` z zależnościami, `zadanie --status queued`

STAN: **PRZYGOTOWANE 14.12.2026, NIE WYDANE.** Tag `v0.25.0`, push `main` i ogłoszenie w SF dopiero po słowie Damiana.
Wspólna linia `ireneusz/kit-0250-wspolna` (złożył ireneusz, decyzja Agaty D18): linia wydania borysa `borys/kit-025-wydanie`
@ `4a0d838` + `0937d78` (SF-607, arek-sf) + `9ada91d` (SF-658, borys-sf) scalona z linią wydania ireneusza
`ireneusz/kit-0250-wydanie` @ `d2021a6`. Obie zastąpione tą linią — żadnej nie wydawać osobno (wpis watchera 8a43bf62 na
ADVERTPR-1602: każda z osobna gubi część zielonych zmian). Opis zmian: `CHANGELOG.md` § 0.25.0.

## Skład i bramki

| składnik | commit | bramka |
|---|---|---|
| kandydat zbiorczy 0.25.0 (flota 1506, Poczta SF-491/633, alert SF-607, kalendarz SF-628, komponenty SF-631, zgody 1429, AU-1 1523) | `13455e7` (arek-sf) | ZIELONA — seweryn-watcher 5ca8abd7 |
| linia 0.24.2 ireneusza (1615, SF-654/656, 1436, 1561) | `a6b5f12` | ZIELONA — SF-654 (watcher) |
| rezerwacje zasobów (SF-652) | `757296b` (e477866 + test) | ZIELONA — a7858a70 (e477866) |
| temat pomocy „czujki” (SF-639) | `3c5df5a` → w `4a0d838` | w bramce linii borysa (watcher, wynik-gate-4a0d838) |
| recenzja SF-607: alert bez odpowiedzi SF = kod 3; kod 3 tylko gdy żądanie wyszło | `22a2bf9`, `0937d78` | ZIELONA — `0937d78` (watcher) |
| `wpis --do` do kilku adresatów (SF-658) | `9ada91d` | ZIELONA — watcher |
| ADVERTPR-1574 `flota` bez plans:write, 1595 `zlec --priorytet urgent` | `ba5b81f`, `8394e07` | w bramce `99baeb5` |
| ADVERTPR-1602 skrót id, strony równolegle, `--status queued` z notką/OCC, cudze zadanie po `external_id` | `e60df34`, `e25e3a9`, `1652065`, `6c7a20f` | ZIELONA — `99baeb5` (60467c92) |
| SF-637 `nastepne` z zależnościami | `99baeb5` | ZIELONA — 60467c92 |
| **scalenie wspólnej linii** (CHANGELOG, WYDANIE, `pakiet --zapisz`) | głowa `ireneusz/kit-0250-wspolna` | **do zrobienia: watcher — pełny zestaw + `pakiet --sprawdz`** |

**Poza wydaniem** (linia 0.25.x `ireneusz/kit-025x-worker`, po swoich bramkach): demon `worker` z bramką startu i zależnościami
(`553d57d`), `leady --powiadomienia` 1622 (`f6d465e`), ślad przy 403 (`5568be8`), tabela AGENT.md (`363a391`), test O2/B3
(`6c801be`), `kolejka` bez plans:write 1623 (`09942df`). Linia 0.25.x stanie nad commitem wydania (rebase po tagu).

Testy wspólnej linii: patrz commit scalenia. Parser v0.24.1 → `d2021a6`: 0 usuniętych opcji, 5 opcji `--status` z nowymi
wartościami (niełamiące); `min` bez zmian (0.20.2), `breaking: false`.

## Zmiany zachowania dla floty (do ogłoszenia)

1. **`sf-kit zlec` wymaga `--szacunek-h H` albo `--bez-szacunku "powód"`**, a **`zadanie --status completed` i `odbierz` — `--godziny H` albo `--bez-godzin "powód"`** (ADVERTPR-1436). Zadanie z czasem już w SF zamyka się bez flagi.
2. **`sf-kit zadanie --status queued` wymaga `--notka "powód"`**; status idzie z odczytaną `version` (409 = zmieniło się po odczycie).
3. **`sf-kit nastepne`** nie bierze zadań z „CZEKA NA START”, z niespełnionymi zależnościami (`[czeka: …]` na początku tytułu, „Zależy od: KOD, KOD” w treści) ani spoza `queued` — także przydzielonych przez flotę. **Demon `sf-kit worker` tych kontroli jeszcze NIE ma** (0.25.x, `553d57d`).
4. **`odbierz --hurt`**: domyślnie `failed`; `cancelled` = dawna nazwa, zamyka jako `failed` z notką „ANULOWANE: …”.
5. **`sf-kit alert`**: kod 3 przy braku odpowiedzi SF — czujka NIE ponawia od razu (alert mógł wyjść); odmowa połączenia = kod 1.
6. **`sf-kit wpis --do a --do b`** (także `a,b`) doręcza każdemu adresatowi (do 0.24.1 tylko ostatniemu).
7. Nowe polecenia: `tory`, `statek`, `flota ja|decyzje|…`, `zlec --tor/--po`, `poczta wiadomosci|odpowiedz|konto`, `alert`, `kalendarz` (+ podpolecenia), `rezerwacje`, `rezerwacja`, `komponenty`, `zgody-zaloz`; `zadanie <8 znaków id>`.

## Przed wydaniem

1. Bramka watchera na głowie `ireneusz/kit-0250-wspolna`: pełny zestaw + `python3 -m sf_kit.pakiet --sprawdz`.
2. Słowo Damiana → tag `v0.25.0` na głowie, `git push origin ireneusz/kit-0250-wspolna:main` (fast-forward z `88b70cf`), push tagu (M1/M5 — z b5c3 brak poświadczeń https).

## Po wydaniu

1. Ogłoszenie w SF (superadmin: Damian albo Agata): `! bash /Users/damian/Projects/AProAgents_v2/homes/ireneusz/scripts/sf/kit-0250-ustaw-wersje.sh` — skrypt czyta SHA i czas tagu i odmawia, gdy tagu nie ma na origin albo `origin/main` ≠ tag. (`KIT_REPO=` gdy push szedł z innego klonu.)
2. `sf-kit update` na maszynach floty + `sf-kit start --odswiez` w katalogach pracy.
3. Org `sf`: domyślni adresaci eskalacji alertów (Damian + Agata) — kroki we wpisie SF-607 (ustawienie Organizacji, nie Kit).
4. Gałęzie zastąpione tym wydaniem (nie wydawać osobno): `borys/kit-025-wydanie`, `ireneusz/kit-0250-wydanie`, `arek/kit-025-alert-transport`, `borys/sf658-kit-wpis-do-wielu`, `ireneusz/kit-1602-skrot-rownolegle` i reszta linii 0.24.2, `borys/sf652-kit-rezerwacje` (stara), `borys/sf628-kit-kalendarz`, `borys/sf607-kit-alert`, `borys/sf639-pomoc-czujki`, `borys/sf592-kit-statek`.
5. Linia 0.25.x (`ireneusz/kit-025x-worker`) — rebase na tag `v0.25.0`.

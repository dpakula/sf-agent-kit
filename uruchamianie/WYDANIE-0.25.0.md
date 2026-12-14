# SF Agent Kit 0.25.0 — flota, Poczta z Kita, alert czujki, kalendarz z rezerwacjami, komponenty, zgody, bramka startu

STAN: **PRZYGOTOWANE 14.12.2026, NIE WYDANE.** Tag `v0.25.0` i ogłoszenie w SF dopiero po słowie Damiana.
Gałąź `borys/kit-025-wydanie` (przygotował borys-sf, zadanie SF-607 5a388f12 przejęte od arka-sf). Opis zmian: `CHANGELOG.md` § 0.25.0.

## Skład i bramki

| składnik | commit | bramka |
|---|---|---|
| kandydat zbiorczy 0.25.0 (flota 1506, Poczta SF-491/633, alert SF-607, kalendarz SF-628, komponenty SF-631, zgody 1429, AU-1 1523) | `13455e7` (arek-sf) | ZIELONA — seweryn-watcher 5ca8abd7 (13/14 mutantów) |
| linia 0.24.2 ireneusza (1615, SF-654/656, 1436, 1561) | `a6b5f12` | akcept decyzji: borys 057abe75; **bramka watchera: do zrobienia** |
| rezerwacje zasobów (SF-652) | `757296b` (e477866 + test) | ZIELONA — a7858a70 (e477866), test 757296b do potwierdzenia jednym biegiem |
| temat pomocy „czujki” (SF-639) | cherry-pick `3c5df5a` | **bez bramki** (dokumentacja + test pomocy) |
| recenzja SF-607: alert bez odpowiedzi SF = kod 3 | `22a2bf9` | **bez bramki** (1 zmiana zachowania + test) |
| recenzja arek-sf: kod 3 tylko po wysłaniu (`BrakOdpowiedzi`, 504), odmowa połączenia = kod 1 | `arek/kit-025-alert-transport` | **bez bramki** (test na prawdziwym transporcie, mutanty 4/4) |

Testy (b5c3, Python 3.13, bez `.pyc`, `</dev/null`): **1218 OK, 1 pominięty**. `python3 -m sf_kit.pakiet --sprawdz`: zgodny
po podbiciu wersji. Przegląd 80/53/80/80 linii (pełny/worker/koordynator/wykonawca) = w limicie.

## Zmiany zachowania dla floty (do ogłoszenia)

1. **`sf-kit zlec` wymaga `--szacunek-h H` albo `--bez-szacunku "powód"`** (ADVERTPR-1436). Wywołanie bez nich = błąd parsera. Na b5c3 żaden skrypt ani skill nie woła `zlec` bez szacunku (sprawdzone 14.12); inne maszyny — do sprawdzenia przy `sf-kit update`.
2. **`sf-kit nastepne`** nie bierze zadań z „CZEKA NA START” (identyfikator, tytuł, początek linii treści) ani spoza `queued` — także przydzielonych przez flotę.
3. **`odbierz --hurt`**: domyślnie `failed`; `cancelled` = dawna nazwa, zamyka jako `failed` z notką „ANULOWANE: …”.
4. **`sf-kit alert`**: kod 3, gdy żądanie wyszło, a SF nie odpowiedział (timeout odczytu, zerwanie, 504) — czujka NIE ponawia od razu (alert mógł wyjść). SF nieosiągalny = kod 1 — czujka bierze zapasowy kanał.
5. Nowe polecenia: `tory`, `statek`, `flota ja|decyzje|…`, `zlec --tor/--po`, `poczta wiadomosci|odpowiedz|konto`, `alert`, `kalendarz` (+ podpolecenia), `rezerwacje`, `rezerwacja`, `komponenty`, `zgody-zaloz`.

## Przed wydaniem

1. Bramka watchera na `borys/kit-025-wydanie` (składniki bez bramki: `a6b5f12`, SF-639, `22a2bf9`; reszta — potwierdzenie, że scalenie nic nie zgubiło).
2. Słowo Damiana → tag `v0.25.0` na głowie gałęzi, merge do `main` (push z M1/M5 — z b5c3 brak poświadczeń https).

## Po wydaniu

1. Ogłoszenie w SF: `PUT /api/v1/super-admin/kit/version` (superadmin) — wzór `homes/seweryn/scripts/sf/kit-0241-ustaw-wersje.sh`.
2. `sf-kit update` na maszynach floty + `sf-kit start --odswiez` w katalogach pracy (przegląd w CLAUDE.md/AGENTS.md).
3. Org `sf`: domyślni adresaci eskalacji alertów (Damian + Agata) — kroki we wpisie SF-607 (ustawienie Organizacji, nie Kit).
4. Gałęzie zastąpione tym wydaniem (nie wydawać osobno): `ireneusz/kit-654-656-odbierz` i reszta linii 0.24.2, `borys/sf652-kit-rezerwacje`
   (stara, nad sf628), `borys/sf628-kit-kalendarz`, `borys/sf607-kit-alert`, `borys/sf639-pomoc-czujki`, `borys/sf592-kit-statek` (2d5419a — model sprzed 02.12).

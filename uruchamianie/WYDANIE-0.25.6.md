# SF Agent Kit 0.25.6 — wydanie zbiorcze linii 0.25 (0.25.0–0.25.5 + SF-678 plik startowy + samokontrola, whoami po ludzku, ślad statusów)

STAN: **PRZYGOTOWANE 22.12.2026, POPRAWKA PO BRAMCE CZERWONEJ (23:40), CZEKA NA POWTÓRKĘ BRAMKI.** Tag `v0.25.6`, push `main` i ogłoszenie w SF po zielonej bramce.
Linia integracyjna `ireneusz/kit-0256-scalenie` (złożył ireneusz, ADVERTPR-1601, polecenie Agaty 22.12). Opis zmian:
`CHANGELOG.md` § 0.25.6 i sekcje 0.25.0–0.25.5 pod nią.

## Dlaczego zbiorcze

Po 14.12 linia 0.25 rozeszła się na trzy gałęzie i **żadna nie była kompletna**:

| gałąź | co ma | czego NIE miała |
|---|---|---|
| borys `kit-sf694-paczki` @ `e8dbd9b` (0.25.1 SF-670 → 0.25.2 SF-674 → 0.25.3 AU-1 → 0.25.4 presja → 0.25.5 SF-694) | całą swoją linię | wspólnej 0.25.0 `fb255af`, SF-678, linii ireneusza |
| arek `sf678-plik-startowy` @ `29eb592` (nad 0.25.2) | plik startowy, odprawa SessionStart, linki `?org=` | 0.25.3–0.25.5 borysa, wspólnej 0.25.0, linii ireneusza |
| ireneusz `kit-0251` @ `dd35b8b` (nad wspólną 0.25.0) | scalenie 0.25.0 (ADVERTPR-1574/1595/1602, SF-637/607/658), samokontrola, B6, SF-669, ślad C5 | wszystkiego borysa po 0.25.0 i SF-678 |

Obie gałęzie, borysa i arka, wyszły od `4a0d838` **sprzed** wspólnego scalenia 0.25.0. Wydanie którejkolwiek z nich
cofnęłoby zielone poprawki 0.25.0 (np. `wpis --do` do wielu, `nastepne` z zależnościami, skrót id zadania).

## Skład i bramki

| składnik | commit | bramka |
|---|---|---|
| wspólna 0.25.0 | `fb255af` | watcher 853f0ef0 (ADVERTPR-1602), zielona |
| 0.25.1 SF-670 (borys) | `3b6ab24` | seweryn-sklep (sf-bramki), zielona |
| 0.25.2 SF-674 (borys) | `72e49c2` | seweryn-sklep, zielona |
| 0.25.3 AU-1 (borys) | `f67a2fa` | seweryn-sklep 4be09139 (17.12), zielona |
| 0.25.3a SF-678 (arek) | `29eb592` | seweryn-sklep 16.12 (SF-678), zielona + żółte poprawione |
| 0.25.4 presja + 0.25.5 SF-694 (borys) | `531f081`, `e8dbd9b` | zgłoszona 18.12 (04f090fa); werdykt niewidoczny z ADVERTPR (SF-694 w Organizacji `sf`) — **potwierdzić albo objąć tą bramką** |
| 0.25.1b ireneusza: samokontrola SF-671, B6 | `3497fd9`, `b8b3c1b` | zgłoszone 15.12 na 1220, **werdyktu brak — w tej bramce** |
| 0.25.1b: SF-669 whoami/init, C5 ślad | `01316dd`, `dd35b8b` | zgłoszone 15–16.12 na 1220, **werdyktu brak — w tej bramce** |
| scalenia | `716f960`, `5dee38a` | **nowe — wymagają bramki** |

Konflikty scalenia (tylko dopiski obu stron, bez zmiany logiki): CHANGELOG, AGENT.md (akapit Leady), `cli.py` (funkcje
leadów: CRM/zgody + odbiorcy powiadomień; opcje `leady --pelne` + `--powiadomienia`), `onboarding.py` (odprawa SF-678 +
`--org` SF-669 w jednym wejściu `polecenie`), `przeglad.py` (grupy `flota|czlonek|komponenty|organizator` i
`relacje|…|przypisz`).

## Sprawdzone przy składaniu (M1, 22.12)

- Pełny zestaw `PYTHONPATH=testy python3 -m unittest discover -s testy -p 'test_*.py' </dev/null`: **1438 testów**,
  2 × E `test_onboarding_960` (pliki kluczy w katalogu tymczasowym — ten sam znany artefakt na każdej bazie).
- `python3 -m sf_kit.pakiet --sprawdz`: zgodny po podbiciu wersji.
- Parser v0.24.1 → 0.25.6: **0 usuniętych** poleceń i opcji (552 → 746); nowe polecenia: alert, czlonek, kalendarz,
  komponenty, organizator, poczta, przypisz, rezerwacja, rezerwacje, samokontrola, statek, tory, zgody-zaloz.
- Dym na żywym SF (klucz ireneusz-localhost, advertpro-co): `--version` 0.25.6, `whoami` (plik startowy SF-678 +
  „możesz / nie możesz” SF-669), `samokontrola` (raport lokalny), `pomoc`.
- `min` bez zmian (wydanie niezrywające).

## Poprawka po bramce czerwonej (seweryn-sklep 22.12 23:40, wpis na 1601)

- **Bloker:** commit wydania podbił `WERSJA`, ale nie instalatory (`install.sh`, `install.ps1` dalej `v0.25.3`) →
  2 × FAIL `test_bez_terminala_0156`. Mój wynik 1438 / 2 × E pochodził sprzed commitu wydania — błąd procesu.
- **Naprawa u źródła:** domyślny tag instalatorów wylicza teraz `pakiet.instalatory()` z `WERSJA`; `pakiet --zapisz`
  go podbija, `pakiet --sprawdz` (i test) zgłasza rozjazd. Kolejne wydanie nie może już zostawić starego tagu.
- **Żółte:** testy na luki M1 (klucz 640 czytelny dla grupy) i M15 (`init` przez `polecenie` przygotowuje katalog),
  adresy prawdziwych osób w testach zamienione na `@example.pl`.
- **Pełny zestaw PO wszystkich zmianach** (`</dev/null`): 1442 testy, 2 × E `test_onboarding_960` (znany artefakt).

## Zmiany zachowania dla floty (z 0.25.0 — przypomnienie)

- `zadanie --status completed` i `odbierz` wymagają `--godziny H` albo `--bez-godzin "powód"` (ADVERTPR-1436).
- `zadanie --status queued` wymaga `--notka`; `odbierz --hurt` zamyka jako `failed`.
- `nastepne` i demon `worker` pomijają zadania z bramką startu i niespełnionymi zależnościami.
- `wpis --do a --do b` doręcza każdemu; `alert` bez odpowiedzi SF = kod 3.
- E-mail i telefon w kartach leadów zasłonięte (`--pelne` pokazuje).

## Po bramce

1. Tag `v0.25.6` na commicie wydania, push `main` + tag do `origin` (github.com/dpakula/sf-agent-kit).
2. Ogłoszenie w SF: `PUT /api/v1/super-admin/kit/version` (superadmin) — wzór `homes/seweryn/scripts/sf/kit-0241-ustaw-wersje.sh`.
3. `sf-kit update` na maszynach floty (M1, M5, b5c3, 98a0), potem `sf-kit start --odswiez` w katalogach pracy.
4. Restartu API SF nie wymaga (zmiana tylko narzędzia).

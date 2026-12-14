# SF Agent Kit 0.25.0 — wydanie zbiorcze: flota, Poczta z Kita, alert czujki, kalendarz, komponenty, zgody, audyt AU-1, `nastepne` z bramką startu i zależnościami, `zadanie --status queued`

STAN: PRZYGOTOWANE 14.12.2026 przez ireneusza (commit wydania nad `99baeb5`, gałąź `ireneusz/kit-0250-wydanie`).
Push `main` (ff v0.24.1 `88b70cf` → commit wydania), tag `v0.25.0`, ogłoszenie w SF i `sf-kit update` robi bramka
(seweryn-watcher) — decyzja Agaty 14.12 06:4x („przygotuję, wyda bramka”). Opis zmian: `CHANGELOG.md` § 0.25.0.

Zmiana niełamiąca w parserze, `min` bez zmian (0.20.2).

**Uwaga dla floty (zmiany zachowania):**
- `sf-kit zadanie --status completed` i `sf-kit odbierz` wymagają `--godziny H` albo `--bez-godzin "powód"` (ADVERTPR-1436). Zadanie, które ma już czas w SF, zamyka się bez flagi.
- `sf-kit zadanie --status queued` wymaga `--notka "powód"`.
- `sf-kit nastepne` pomija zadania z bramką startu i z niespełnionymi zależnościami (`[czeka: …]` w tytule, „Zależy od:” w treści). Demon `sf-kit worker` tych kontroli jeszcze NIE ma (uwaga watchera, poprawka w 0.25.x).
- `sf-kit odbierz --hurt` zamyka jako `failed` (SF nie ma `cancelled`; podane wprost `cancelled` dostaje w notce „ANULOWANE: …”).
- `sf-kit nastepne` najpierw zgłasza się do floty (`POST /flota/zgloszenia`); gdy flota niedostępna — kolejka jak w 0.23.

## Zakres

30 commitów nad v0.24.1 (`88b70cf..99baeb5`): kandydat zbiorczy 0.25.0 (arek-sf, 13.12: flota, Poczta, alert, kalendarz,
komponenty, zgody), kandydat 0.25.1 (borys-sf, audyt AU-1), linia 0.24.2 i ADVERTPR-1602 / SF-637 (ireneusz).
Poza wydaniem: `d8309bb` (ślad przy 403 w `uwaga`/`wpis`) — czeka na bramkę, wejdzie w 0.25.x.

## Bramka

- seweryn-watcher 14.12 05:26 (wpis 60467c92 na ADVERTPR-1602): ZIELONA z uwagami na `99baeb5` — 1240 testów,
  2 × E `test_onboarding_960` (pęk maca, znany artefakt), mutanty 19/22 (3 przeżyły, żadna nie blokuje), żywy SF odczyt.
- Wcześniejsze bramki tej linii: SF-654 (`a6b5f12`, linia 0.24.2 nad kandydatem 0.25.0), 1602 (`e25e3a9`).
- Parser CLI v0.24.1 → 0.25.0 (ireneusz, 14.12): 0 usuniętych, 0 zmienionych w sposób łamiący; 5 opcji `--status`
  dostało nowe wartości (`kolejka`, `odbierz`, `postac`, `status`: + `failed`; `zadanie`: + `queued`); nowych 113 (435 → 548).
- `python3 -m sf_kit.pakiet --sprawdz`: zgodny po podbiciu wersji (zmienione wyłącznie numery wersji, 187 plików).
- Testy po podbiciu: patrz commit wydania.

## Po wydaniu (bramka)

1. `git push origin ireneusz/kit-0250-wydanie:main` (ff z `88b70cf`) i tag `v0.25.0` na commicie wydania.
2. Ogłoszenie w SF: `PUT /api/v1/super-admin/kit/version` (superadmin) — skrypt
   `homes/ireneusz/scripts/sf/kit-0250-ustaw-wersje.sh` (sam czyta SHA i czas tagu z repo; uruchamia Damian albo Agata).
3. `sf-kit update` na maszynach floty; potem `sf-kit start` w katalogach pracy (odświeża przegląd).
4. Gałąź `ireneusz/kit-1602-skrot-rownolegle` (`d8309bb` i dalsze) staje nad commitem wydania (rebase; CHANGELOG nad § 0.25.0).

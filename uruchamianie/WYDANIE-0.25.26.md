# SF Agent Kit 0.25.26 — przegląd tras pomocy (ADVERTPR-1601)

STAN: **COMMIT WYDANIA 25.12.2026, CZEKA NA BRAMKĘ.** Gałąź `ireneusz/kit-02526` nad 0.25.25 (`32aba46`, bramka
ZIELONA 2db24a9b). Linia 0.25.14–0.25.25 czeka na GO Damiana. Tag, push i ogłoszenie robi seweryn po bramce i GO.
Zadanie SF 57ffcb4d.

## Skład

| składnik | commit |
|---|---|
| 0.25.25 (zielone, 2db24a9b) | `32aba46` |
| `BrakTrasy` (404 Not Found), `zgody-zaloz` na `POST /sites/{id}/zgody`, AGENT.md § 10m + znaczniki stanu, testy | `6e01d7a` |
| commit wydania: `WERSJA` 0.25.26, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni |

## Metoda przeglądu

1. Zrzut tras aplikacji SF z linii PROD (`036d1ded`, `app.routes` po imporcie `app.main` z losowymi wartościami
   konfiguracji, bez bazy): 1350 par (metoda, trasa), łącznie z trasami biblioteki logowania.
2. Odwołania Kita: `_wywolaj("METODA", "ścieżka")` w `api.py` i trasy w AGENT.md — 194 unikalne.
3. Dopasowanie szablonów (`{param}`), potem sonda PROD bez logowania dla braków (404 = trasy nie ma, 401 = jest).
4. Dla każdej brakującej trasy: `git log --all -S` w repo SF — czy kod jest na którejś gałęzi.

## Wynik

Trasy, których PROD nie ma (szczegóły i gałęzie: AGENT.md § 10m): `/organizacja/organizator*`, `/flota/statki*`,
`/flota/tory`, `/flota/ja`, `/flota/zgloszenia`, `/flota/decyzje*`, `/flota/loty/biezacy/koniec`, `/flota/dziennik`,
`/pomiar-stron/{id}/zachowanie`, `/czujki/*`, `POST /super-admin/poczta/konta`, `GET /presja`,
`POST /sites/{id}/zgody/konfiguracja` (jedyna bez kodu w SF — błąd Kita, poprawiony dla wariantu bez kopii).
Fałszywe trafienia narzędzia (ścieżki składane dynamicznie, doklejany ciąg zapytania) i celowo opisane luki panelu
(§ 10h) pominięte.

## Bramka

`bash uruchamianie/testy.sh` w drzewie Kita.

## Zmiany zachowania

404 `Not Found` = `BrakTrasy` (podklasa `BladAPI`, kod 404) z innym komunikatem; `zgody-zaloz` bez `--z` na innej trasie
(wynik: konfiguracja domyślna SF). `min` 0.20.2, `breaking` false.

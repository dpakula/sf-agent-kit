# SF Agent Kit — zmiany

Wcześniejsze wydania (do 0.22.0) opisują commity `release: SF Agent Kit vX.Y.Z` i sekcje z numerem wersji w `AGENT.md`.

## kandydat 0.25.1 — pilne poprawki z audytu AU-1 (ADVERTPR-1523)

Audyt AU-1 v1 (02.12, wpis e8a062ac): trzy błędy, z których pierwszy kasuje dane użytkownika przy rutynowej aktualizacji.

- **Znaczniki sekcji nie zjadają tekstu (U1).** Do 0.25.0 `sf-kit:start` bez `sf-kit:end` w `CLAUDE.md`/`AGENTS.md` (ręczna edycja, szablon floty) kończył się tak: 1. `start --odswiez` (odpala go sam `sf-kit update`) dopisywał nową sekcję na końcu, 2. kasował wszystko od starego znacznika do końca nowej sekcji, razem z notatkami człowieka. Ten sam błąd w globalnym `AGENTS.md` Codexa i Kimi. Teraz (nowy moduł `sf_kit/sekcja.py`, wspólny dla `start` i `instalator_pakietu`): podmiana tylko przy dokładnie jednej parze znaczników w dobrej kolejności; osierocony, zdublowany albo odwrócony znacznik = plik **bez zmian** i komunikat „NIE ZMIENIONY (…) — popraw ręcznie…” (także w `start --odswiez` po `update`); przed każdą zmianą kopia `<plik>.sf-kit-bak`; zapis atomowy. Testy: `testy/test_znaczniki_au1.py` (13; na 0.25.0 czerwone, w tym odtworzenie utraty notatek).
- **Pilność zadań z `tryb` (pkt 8).** Zadanie w SF ma `priority` low/medium/high, a pilność w `tryb` (SF-121: instant-urgent / instant / zwykly / niski) i fladze `urgent`. Kolejka `nastepne` układa teraz: tryb → priorytet → termin → priorytet sprawy → data; hamulec tempa puszcza zadania „dziś” (instant, instant-urgent), a nie `priority=urgent`, którego nie ma. `sf-kit zlec --tryb …` (nowe); `--priorytet urgent` dawało 422 — teraz high + `tryb_wykonania=instant` z uwagą. Karta `zadanie` pokazuje tryb; `zlec` mówi, gdy SF obniżył instant-urgent (`tryb_obnizony`).
- **Jeden słownik statusów zadań = SF (pkt 9):** `queued, in_progress, on_hold, completed, failed`. `zadanie EXT-ID` szukało w `review/blocked/done` i nie znajdowało wstrzymanych ani zakończonych; `zadania --status cancelled` zawsze dawało 0 (teraz błąd z listą); `odbierz --hurt` domyślnie `failed` (`cancelled` = dawna nazwa, SF dawał 422); `kolejka --status` przyjmuje `failed`.
- Testy: `testy/test_pilnosc_statusy_au1.py` (14; na 0.25.0 czerwone). Cały zestaw: `python3 -m unittest discover -s testy </dev/null`.

## kandydat 0.25 — flota: zgłoszenie do pracy, tory, statki (ADVERTPR-1506 E2 krok 3)

Decyzja Damiana 02.12 12:3x (GO etapu 0, projekt v2.1): statek jest procesorem toru, worker zgłasza się do pracy, dyspozytor przydziela. Kit tylko zgłasza, czyta i wypisuje. Do migracji floty w SF (E1, arek-sf) wszystko działa jak w 0.24 (trasy `/flota/*` oddają 503/404 → Kit wraca do kolejki 0.23).

- **`sf-kit nastepne`** najpierw `POST /flota/zgloszenia` w Organizacji floty: `przydzial` = podejmuje dokładnie przydzielone zadanie; `czekaj` = kod 3 (przy `--po-end-task` 0); `na_pokladzie` = zapięty nie bierze nic spoza toru; `brak_pracy` albo flota niedostępna = kolejka jak w 0.23. Inny błąd floty = UWAGA i kolejka (praca nie staje).
- **`sf-kit zlec --tor ZNAK|ID [--po ID]…`**: tor zadania (bramka SF `ostrzegaj` — ostrzeżenia jako UWAGA i w `--json` `ostrzezenia`), `--po` zakłada relację „blokuje” (bloker → nowe zadanie; nieudany bloker = uwaga, zadanie zostaje).
- **`sf-kit tory [--czeka-na-zaloge]`**, **`sf-kit statek <znak>`** (odczyt z licznikami; [koordynator] `--fotel rola:n --zarezerwuj|--zapnij SLUG|--zwolnij --powod`), **`sf-kit flota ja|decyzje|rozstrzygnij|wysiadam`**.
- Uwaga dla bramki Kita: kandydat `borys/sf592-kit-statek` (2d5419a, filtr „zamknięty/otwarty” z migawki plików statków) to model sprzed decyzji Damiana 02.12 — zastąpiony tym; rekomendacja: nie wydawać 2d5419a.

## 0.24.0 (01.12.2026) — pomiar stron i źródła reklam z Kita (SF-608)

Zgłoszenie dariusza 01.12 (FM-117, raport BAIC): agent pracujący wyłącznie na Kicie nie miał jak odczytać pomiaru stron, a ręcznego API nie wolno mu wołać. Dane pobrała ręcznie Agata. Kandydat stoi nad kandydatem 0.23.1 (ADVERTPR-1424), bo oba zmieniają tę samą linię przeglądu.

- **`sf-kit pomiar-stron [strona…]`** (alias `pomiar`): tylko odczyt, dla każdej Organizacji i strony.
  - Na stronę cztery istniejące trasy SF: `GET /pomiar-stron/{id}/szereg`, `/kampanie`, `/dziennik` (okno `--od`/`--do`, domyślnie 30 dni do dziś, najwyżej 400) i `GET /sites/{id}/zgody/statystyki` (trasa liczy ostatnie N dni, najwyżej 90; gdy okno sięga dalej, Kit dopisuje uwagę).
  - Stronę znajduje w `GET /sites` bieżącej Organizacji po domenie (także z `www.`, protokołem i ścieżką), id, slugu albo dokładnej nazwie. Fragment nazwy nie wystarcza, więc „baic” nie złapie czterech salonów naraz. Bez wskazania polecenie wypisuje listę stron, a `--wszystkie` bierze wszystkie.
  - `--json` / `--zapisz <plik|katalog/>` zwraca wynik w kształcie `pomiar-DATA.json` zbieracza SF-527 (`wersja: zbieracz-1.0.0`, `serwisy[]` z `szereg`, `kampanie`, `dziennik`, `statystyki_zgod`). `meta` i `leady` zostają puste, z uwagą, bo to inne trasy.
  - Adresy e-mail wypadają z całego wyniku: „Imię Nazwisko <adres>” zamienia się w „Imię Nazwisko”, a sam adres w część przed @. Wypada też identyfikator konta zlecającego publikację (`zlecil_id`).
  - Gdy części nie da się odczytać, trafia do wyniku jako `{"_blad": kod}`, a zdanie z powodem do `uwagi`. Kit kończy wtedy kodem 3. Typowy przypadek: dziennik zmian bez `pages:write`.
- **`sf-kit zrodla [źródło…]`** (FM-118, drugie zadanie SF-608): źródła danych (reklamy) bez ręcznego API, tylko odczyt.
  - Bez argumentu wypisuje rejestr źródeł Organizacji (`GET /zrodla`, wszystkie strony).
  - Źródło wskazujesz id albo dokładną nazwą. `--provider meta` bez wskazań bierze wszystkie źródła dostawcy, `--wszystkie` wszystkie źródła.
  - Na źródło cztery istniejące trasy: `/zrodla/{id}/kampanie`, `/dane`, `/podzial` (`?dni=`, 1–90, domyślnie 14 jak panel) i `/przebiegi`. `--czesci` wybiera, które z nich czytać.
  - W wyniku nie ma `created_by`, `konto` ani `konto_maska` (nazwa konta reklamowego bywa imieniem i nazwiskiem), a adresy e-mail są wycięte na każdym poziomie. Trasy nie oddają treści leadów. Identyfikatory kampanii zostają, bo łączą kampanię z UTM leadów i z pomiarem stron.
  - `--json` / `--zapisz` (kształt `zrodla-1.0.0`). Część niedostępna daje `{"_blad": kod}`, zdanie w `uwagi` i kod 3.
  - Nowe pliki: `sf_kit/zrodla_danych.py`, `testy/test_zrodla_sf608.py` (12 testów).
- Przegląd Kita: `pomiar-stron` i `zrodla` w linii z `leady` i `sklep-lustro` (limit 80 linii). Komenda pakietu `data-sources` / `zrodla`. Komenda pakietu `site-metrics` / `pomiar-stron` (plugin, Codex, Kimi, Gemini, narzędzie MCP). `AGENT.md`: akapit „Pomiar stron” i przykład.
- Nowe pliki: `sf_kit/pomiar_stron.py` (logika bez sieci), `testy/test_pomiar_stron_sf608.py` (19 testów).

## 0.23.1 (01.12.2026, wydane w 0.24.0) — lustro sklepu i `zalacznik` do katalogu (ADVERTPR-1424)

Dwie luki zgłoszone przez klaudiusza-general na torze Nowy sklep (E032, wpis 028fc915).

- **`sf-kit sklep-lustro`**: lustro sklepu po stronie SF bez ręcznego API. Polecenie korzysta z istniejących tras modułu `shop` (`GET /shop/integrations`, `/integrations/{id}/events`), więc nowa trasa ani migracja nie są potrzebne.
  - Integracje z licznikiem 24 h (przyjęte i odrzucone) i datą ostatniego zdarzenia.
  - `--integracja <slug|nazwa|id>`; `--zdarzenia` (najnowsze pierwsze, `--limit`, serwer tnie do 200); `--odrzuty` z `reject_reason`; `--json`.
  - `integration_key` nie trafia na wyjście, także w `--json`.
  - Trasy wpuszczają tylko ownera albo admina Organizacji (reszta dostaje 404). Kit mówi to wprost zamiast „nie znaleziono”.
  - Nazwa `sklep-lustro`, nie `sklep`: natywny katalog SF z toru 1420 to osobny moduł `sklep` (`/api/v1/sklep`).
- **`sf-kit zalacznik <id> [nazwa] [--do plik|katalog/]`**:
  - Druga wartość to nazwa pliku. Do tej pory był to błąd argumentów, a w 0.20.2 kończyło się `InvalidURL`.
  - `--do` może wskazywać katalog, istniejący albo zakończony `/`. Do tej pory dawało to traceback `IsADirectoryError`, a pobrane bajty przepadały.
  - Nazwa traci ścieżkę, więc `../../x` zapisze się jako `x` w katalogu.
  - Zły identyfikator jest odrzucany przed żądaniem, ze zdaniem i podpowiedzią. `http.client.InvalidURL` z warstwy HTTP zamienia się w `BladAPI`.
- Przegląd Kita: `sklep-lustro` w linii z `leady` (limit 80 linii). `AGENT.md`: przykłady przy „doczytuje w trakcie pracy”.
- Testy: `testy/test_zalacznik_lustro_1424.py` (15; na kodzie 0.23.0 15 czerwonych). Cały zestaw: 994 OK.

## 0.23.0 (30.11.2026) — tryb `kolejka`: agent sam bierze następne zadanie (ADVERTPR-1488)

Decyzja Damiana 30.11: „agent może sam podejmować kolejne zadanie, jeśli jest w takim trybie, a my tylko zmieniamy
tryby agentów; Ty dysponujesz kolejką, a oni rozładowują kolejkę”.

- **`sf-kit nastepne`** — bierze następne zadanie z kolejki agenta.
  - Zadania zbiera ze **wszystkich** Organizacji z nadaniami.
  - Kolejność: priorytet → termin → priorytet sprawy (remis na czele) → data zlecenia.
  - Ustawia `in_progress` z kontrolą wersji (konflikt = następne zadanie), zostawia ślad pod zadaniem i wypisuje kontekst jak `zlec --dostarcz`.
  - Opcje: `--sucho`, `--json`, `--po-end-task` (hak: tylko w trybie `kolejka`), `--mimo-to` (przy `stop`).
- **`sf-kit tryb [kolejka|zlecenia|stop]`** — tryb agenta.
  - Źródła: rejestr floty `agents.json` (pole `tryb`; `rejestr_floty` / `SF_KIT_AGENTS_JSON` / `~/config/agents.json`) > ustawienia Kita (`tryb`) > `zlecenia`.
  - Przy rozjeździe pokazuje uwagę.
- **Hamulec tempa:** czujka `tracking/tempo/<agent>.json` (`tempo_katalog` / `SF_KIT_TEMPO` / `~/tracking/tempo`). Przy `wolno: false` przechodzi tylko `urgent`; brak pliku albo plik zepsuty = wolno.
- **`sf-kit whoami`** pokazuje `tryb` (ze źródłem) i `tempo`.
- Przegląd Kita: `nastepne` i `tryb` w linii z `tasks`/`zadania` (limit 80 linii). `AGENT.md`: sekcja „Tryb kolejka”. Skill `oddawanie-pracy`: krok po skończeniu.
- Nowe pliki: `sf_kit/kolejka.py` (logika bez sieci), `testy/test_kolejka_1488.py` (14 testów).

**Do włączenia trybu po stronie floty (poza Kitem):** ostatni krok `/end-task` (repo AProAgents) woła
`sf-kit nastepne --po-end-task`. Przed pilotem trzeba posprzątać stare `queued`: Kit weźmie je w kolejności priorytetu.

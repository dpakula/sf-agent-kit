# SF Agent Kit — zmiany

Wcześniejsze wydania (do 0.22.0) opisują commity `release: SF Agent Kit vX.Y.Z` i sekcje z numerem wersji w `AGENT.md`.

## 0.23.1 (kandydat, 01.12.2026) — lustro sklepu i `zalacznik` do katalogu (ADVERTPR-1424)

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

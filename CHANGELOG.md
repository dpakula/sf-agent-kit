# SF Agent Kit — zmiany

Wcześniejsze wydania (do 0.22.0) opisują commity `release: SF Agent Kit vX.Y.Z` i sekcje z numerem wersji w `AGENT.md`.

## Kandydat (ADVERTPR-1429) — konfiguracja zgód nowego serwisu (zapis)

Kilka serwisów na jednym szablonie (MG Plaza / Warszawa / Łódź): pierwszą konfigurację zgód zakładał dotąd SQL, a każde `PUT /zgody/*` dawało 409. Wymaga zaplecza SF z trasą `POST /sites/{id}/zgody/konfiguracja` (gałąź `arek/adv1429-zgody-api-domena`, 6b94e571).

- **`sf-kit zgody-zaloz <serwis> [--z <serwis-wzór>] [--z-narzedziami] [--json]`** — administrator stron.
  - Bez `--z` = pusta konfiguracja (widget włącza się po zapisie kategorii w panelu). `--z` = kopia z serwisu tej Organizacji: wygląd, teksty, kategorie, polityka. Narzędzia wzoru (GTM, GA4, Ads, piksele) tylko z `--z-narzedziami`. Consent Mode zawsze podstawowy, wersja tekstu nowa — pilnuje tego serwer.
  - Serwis i wzór wskazuje się jak w `pomiar-stron` (domena, adres, slug, dokładna nazwa, id). Brak albo kilka trafień = kod 1 bez zapisu; wzór = ten sam serwis albo `--z-narzedziami` bez `--z` = kod 2; serwis z konfiguracją = kod 3.
  - **Zapis — poza `pakiet/komendy.json`** (narzędzia MCP mają `readOnlyHint`), test tego pilnuje.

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

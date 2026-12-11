# SF Agent Kit — zmiany

Wcześniejsze wydania (do 0.22.0) opisują commity `release: SF Agent Kit vX.Y.Z` i sekcje z numerem wersji w `AGENT.md`.

## Kandydat 0.25.0 (11.12.2026) — `sf-kit alert`: alert czujki z eskalacją jednym poleceniem (SF-607 etap 1)

Inwentaryzacja czujek floty (SF-607, wpis 0934b4c6) pokazała 15 czujek i cztery drogi alarmu: mail na jeden adres, Telegram, wpis w SF, sam dziennik. Do koordynatora dochodziły 4 czujki, a dwie z nich gubiły alarm, bo z crona `sf-kit` nie miał klucza. SF od SF-598 ma dla każdej Organizacji jedną drogę, `POST /api/v1/console/alerty`, ale Kit jej nie znał.

- **`sf-kit [--org X] alert [SPRAWA] --tytul "…" [--tresc -|--opis PLIK] [--priorytet urgent|high|medium|low] [--do EMAIL|ID]… [--autor imię@maszyna] [--zrodlo NAZWA] [--bez-wpisu] [--json]`**
  - SF zakłada blok `info` w Konsoli każdego adresata i prowadzi drabinę push → e-mail → SMS według priorytetu i ustawień eskalacji Organizacji.
  - Bez `--do` adresatami są osoby z ustawień eskalacji Organizacji.
  - Bez zmian w SF.
- **Adresat tylko członek Organizacji.** E-mail rozwiązuje `tenants/biezaca/czlonek`. Nie-członek daje kod 2 i niczego nie wysyła.
- **Treść ze stdin** (`--tresc -`), żeby szczegóły czujki nie trafiały do argumentów procesu. Klucz w cronie podajesz przez `SF_KIT_KEY` w środowisku, wczytany z pliku 600.
- **Podpis `imię@maszyna`** (Damian 11.12) to prefiks SMS-a i podpis bloku.
  - Imię: slug agenta, a przy kluczu osobistym część adresu konta przed `@`.
  - Maszyna: nowe ustawienie lokalne `maszyna`, potem `SF_KIT_MASZYNA`, potem nazwa hosta. Dla VPS OVH skrót wygląda tak: `vps-b5c3dac1-…` → `b5c3`.
- **Ze sprawą** blok kotwiczy na niej, a po alercie Kit dopisuje wpis wewnętrzny (dziennik na osi). Błąd wpisu daje kod 3, ale alert zostaje wysłany. `--bez-wpisu` pomija wpis.
- **Sukces z odpowiedzi SF.** Pusta lista `bloki` oznacza ✗ i kod 3. Odrzucenie przez SF (422: eskalacja wyłączona, brak adresatów) daje kod 1 z komunikatem SF.
- W przeglądzie `alert` stoi w jednej linii z `wpis`, bo przegląd ma limit 80 linii.
- Nowe pliki: `sf_kit/alerty.py`, `testy/test_alert_sf607.py` (13 testów).

## 0.24.1 (08.12.2026) — `odpowiedz` wysyła klientowi wiadomość, także z plikami (ADVERTPR-1573)

Zgłoszenie klaudiusza-seco 08.12 (SECO-286): 30.11 listy do potwierdzenia poszły do klienta jako publiczna notatka z załącznikami (wpis 5b56a16a). Klient ich nie dostał, bo mailem idzie tylko wiadomość. Notatka publiczna trafia pod klucz powiadomień `ticket.wpis_dodany`, a domyślnie człowiek dostaje przy nim sam dzwonek. `odpowiedz` nie miał opcji plików i od SF-51 zapisywał każdą odpowiedź „na zewnątrz” jako notatkę publiczną, więc żadna z nich nie szła mailem.

- **`odpowiedz` bez `--wewn` zapisuje WIADOMOŚĆ** (`entry_type=message`, poziom `public`), a nie notatkę. Klient dostaje ją mailem, tak jak wiadomość z panelu. `--wewn` zostaje notatką wewnętrzną.
- **`sf-kit odpowiedz <sprawa> --opis tresc.md --zalacz PLIK [PLIK…]`**: jedna wiadomość z plikami. Idzie istniejącą trasą `POST /tickets/{id}/entries/with-attachments` z `entry_type=message`, czyli jedno żądanie i jedno powiadomienie, bez zmian w SF. W mailu klient widzi nazwy plików, a pobiera je po zalogowaniu (reguła SF: mail nie zawiera linków do plików). Z `--wewn` pliki trafiają do notatki wewnętrznej.
  - `--zalacz` z `--w-odpowiedzi` albo z `--blok` daje kod 2 i niczego nie zapisuje, bo trasa z plikami nie zna wątków.
  - Brak pliku daje kod 2 przed wysyłką.
- **Sukces z odpowiedzi SF.** Kit sprawdza, czy SF zapisał wiadomość z poziomem `public` i z kompletem plików. Gdy SF zapisał coś innego (notatkę, `konsola`, mniej plików), Kit wypisuje ✗ z id wpisu i kończy kodem 3. Nie drukuje wtedy „wysłana”.
- **Pomoc mówi wprost, kto widzi pliki.** `sf-kit pomoc zalacz`: „Pliki z `zalacz` trafiają do NOTATKI wewnętrznej: klient ich nie widzi i nie dostaje mailem”. `sf-kit pomoc odpowiedz` opisuje wiadomość z plikami. Te same zdania są w `AGENT.md` (ściąga) i w skillach `oddawanie-pracy` i `praca-w-sf` wszystkich pakietów.
- **`zalacznik <id> --do .`** zapisuje do bieżącego katalogu. W Kicie 0.23.0 to polecenie kończyło się gołym `ValueError` (`Path('.').with_name`). Katalog jako cel naprawił już 0.24.0 (`cel_zalacznika`). Teraz dochodzi zapora w `Klient.pobierz_zalacznik`: katalog podany wprost daje `BladAPI` ze zdaniem i nie wysyła żądania.
- `Klient.wpis(…, rodzaj=)` i `Klient.wpis_z_plikami(…, rodzaj=)` przyjmują rodzaj wpisu. Domyślnie `note`, jak dotąd.
- Nowy plik: `testy/test_odpowiedz_zalaczniki_1573.py` (16 testów, mutanty 6/6).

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

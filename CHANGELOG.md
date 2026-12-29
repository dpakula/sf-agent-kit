# SF Agent Kit — zmiany

Wcześniejsze wydania (do 0.22.0) opisują commity `release: SF Agent Kit vX.Y.Z` i sekcje z numerem wersji w `AGENT.md`.

## 0.25.31 (wydanie 29.12.2026) — profil komunikacji i sprawdzenie formy (SF-622 E6/E7), `kb dodaj | edytuj` (SF-780), słownik Strona · Serwis · Deck (SF-623 E0), kody „SF-4 E6: …” (SF-779)

### Sprawdzenie formy przed wiadomością do klienta (SF-622 E7, tor SF-4)

- `sf-kit odpowiedz` (bez `--wewn`), `sf-kit wpis --widocznosc external` i `sf-kit poczta odpowiedz` przed zapisem
  wołają `POST /profile-komunikacji/sprawdz` (kontrakt API v1.0 §6, bez AI): nagłówek, zakazy, forma, kanał wobec
  profilu rozstrzygniętego każdego adresata. Tryb „ostrzeż” = uwagi z warstwą i podpowiedzią na stderr, wysyłka jak
  dotąd; tryb „odmów” = nic nie wychodzi (w poczcie także szkic, akcept i wysyłka), kod wyjścia 4. Notatki bez zmian.
- Adresaci: nowe `--adresat ADRES` (powtarzalne) w `odpowiedz` i `wpis`; w poczcie Do + DW; inaczej obserwujący
  sprawy po stronie klienta (`kind = client`). Bez adresata — sprawdzenie wg profilu Organizacji i podpowiedź.
- Osoba bez własnego profilu (warstwa Organizacji albo platformy) = „zapytaj koordynatora o profil” z poleceniem
  `sf-kit profil … --naglowek`. Przy `dostep: brak` tej podpowiedzi nie ma (profil może istnieć).
- Dziś (PROD przed E13) trasa odpowiada 405 — Kit pisze jedno zdanie „formy nie sprawdziłem… E13” i wysyła. Inny błąd
  SF też nie blokuje wysyłki (uwaga na stderr). `poczta odpowiedz --json` niesie pole `forma` (wynik, tryb, uwagi).
- Nowy moduł `sf_kit/forma.py`, `Klient.profil_sprawdz`; atrapa przykładowa z `POST /sprawdz` (kontrakt §6) i obserwującymi.
- r2 (bramka E7 c0902608, warunek trybu „odmów”): odrzucone sprawdzenie (422) nie wyłącza już całości. Błędny adres
  obserwującego odpada przed wysłaniem (wzorzec adresu jak w SF), reszta jest sprawdzona; adresaci idą partiami po 20,
  partia odrzucona przez SF — adres po adresie. Treść ponad 50 000 znaków: sprawdzony początek, w trybie „odmów”
  czytelna odmowa (kod 4). Gdy SF odrzuci sprawdzenie bez winnego adresu, Kit pyta o tryb Organizacji: „odmów” = nic
  nie wychodzi. Sprawdzane są też `raport --widocznosc external`, `wpis-widocznosc … public|external` (treść wpisu
  przed zmianą poziomu), `wpis-edytuj` publicznego wpisu i `krok zamknij` / `tura zamknij` z `--widocznosc external`.
  `--json` poczty: pola `powod` (przed_e13, blad_sf, odrzucone, za_dluga…) i `pominiete`.
- `--sucho` w `odpowiedz`, `wpis --widocznosc external` i `poczta odpowiedz`: próba formy bez wysyłki. Kit pyta
  `/sprawdz`, wypisuje uwagi i NIC nie zapisuje (ani wpisu, szkicu, akceptu, wysyłki, ani wiadomości `--do`). Kod
  jak przy prawdziwej wysyłce: 0 = by przeszła (ok, „ostrzeż”, nie sprawdzono), 4 = tryb „odmów” by odmówił.
  `--json`: `akcja: sucho`, `kod`, `forma.wolno`. Przy notatce i bez treści = kod 2.
- r3 (bramka E7 87c51a2c): `nowa-sprawa` / `zglos` bez `--szkic` sprawdzają opis, zanim sprawa powstanie. Mail
  „Nowe zgłoszenie” z opisem dostają obserwujący dopisani przez SF PRZED zdarzeniem utworzenia; przy kluczu API to
  domyślni obserwujący Organizacji (`GET /engagement/ticket/config`, ADVERTPR-791), wśród których bywa klient. Kit
  sprawdza adresy spoza zespołu (członek Organizacji = zespół): domyślnych i z `--obserwujacy`. „Odmów” = kod 4
  i sprawa nie powstaje. Test `tura zamknij --widocznosc external`. Próba na routerze E5 (`testy/proby/`): zły
  adres, 25 adresatów i 60 000 znaków bez ani jednego 422.
- r2 (bramka E6 4f4c5fbc): `sf-kit profil … --regula` z regułą, która już jest wyłączona, włącza ją („reguła włączona”),
  jak przy zakazach. `--naglowek` (i inne pola 622) z `--sucho` na SF sprzed E13 od razu ostrzega, że prawdziwy zapis
  zostanie odrzucony.
- Poza Kitem (repo floty): `kickoff.sh wyslij … --adresat EMAIL` dopisuje do pliku kickoffu profil adresata
  (`sf-kit profil <adres> --jako <agent>`), zanim trafi do inboxu agenta.

### `sf-kit profil`: profil komunikacji warstwowy (SF-622 E6, tor SF-4)

- Nowe `sf-kit profil <adres|org> [--jako NADAWCA]`: profil ROZSTRZYGNIĘTY (para nadawca × osoba → osoba →
  Organizacja → domyślny platformy) z warstwą przy każdym polu — czytany przed każdą wiadomością. Z opcjami pól
  ustawia WARSTWĘ celu (org / osoba / para): nagłówek, podpis, forma (także `wy`, `pan_pani`), zwrot, ton, styl, kto
  pisze, kanały, zakazy (z gaszeniem zakazu Organizacji w osobie/parze), przykłady, reguły, tryb sprawdzania i polityka
  terminów (tylko org). Tylko podane pola, blokada wersji (409), `--sucho`, `--warstwa`, `--json`.
- Przeniesione z gałęzi 612 borysa (`kontakt pokaz|ustaw`, e9a7b8c), rozszerzone o model v1.1 i kontrakt API v1.0
  SF-622 (API: E5 `borys/sf622-e5-api`). Do wdrożenia E13 w SF działa tylko profil osoby (trasa 612) — Kit mówi to
  wprost; org i para kończą się jasną odmową. Migracja LUDZIE.md (`kontakt migruj`) — w E14/E16, nie tutaj.
- r2 (bramka 74184e92 / 2bc2ebda): rezerwa przed E13 działa na żywym SF. Dzisiejszy SF odpowiada na „rozstrzygnij”
  422 `uuid_parsing` (trasa `/{profil_id}`), nie 404, a kod E5 bez rewizji 622 odpowiada 503. Oba przypadki Kit
  traktuje jak brak trasy. Nowa osoba bez pola `zakres`. Pola 622 przed E13 dają jasne „czekają na E13” zamiast 422.
  Ponowny `--zakaz` włącza wyłączony zakaz i bierze nowy powód, zamiast „nic do zmiany”. Przy `dostep: brak` Kit nie
  podpowiada już, że osoba nie ma profilu. Atrapa przykładowa ma styl Anny z warstwy osoby, więc widać trzy warstwy naraz.

### Słownik Strona · Serwis · Deck (SF-623 E0)

- AGENT.md § 13a: słownik wspólny dla wszystkich Organizacji: serwis, podstrona, deck, rejestr deków, rodzaj budowy,
  Deck Platform, ramy, link odbiorcy, warsztat; porównanie serwis/deck i stan „jest / w budowie”. Temat pomocy:
  `sf-kit pomoc deck`, `sf-kit pomoc serwis`, `sf-kit pomoc strona`. Tabela § 13 ma trzy nowe wiersze, § 10i odsyła do decku.
- ZALOZENIA.md: zasada „Jeden słownik”. Bez zmian w kodzie i bez nowego polecenia (`sf-kit deck` = etap E4).

### `sf-kit kb dodaj | edytuj`: zapis Bazy wiedzy (SF-780)

- Nowe `sf-kit kb dodaj TYTUŁ --plik X.md [--rodzaj] [--sprawa] [--opublikuj] [--sucho]`: dokument Bazy wiedzy
  (`POST /knowledge/documents`). Przed zapisem kontrola dubla tytułu (bez wielkości liter i spacji, także szkice,
  archiwum, po ważności) — serwer jej nie robi; dubel = kod 2 i podpowiedź `kb edytuj`. Domyślnie szkic,
  `--opublikuj` jawnie. Po zapisie odczyt i porównanie wysłanych pól.
- Nowe `sf-kit kb edytuj ID|TYTUŁ [--plik] [--dopisz-na-poczatku TEKST] [--tytul] [--rodzaj] [--sprawa] [--opublikuj]
  [--sucho]` (`PATCH`): kopia całego dokumentu przed zmianą (`kopie-kb/` w katalogu Kita), tylko zmienione pola,
  odczyt po zapisie; `--dopisz-na-poczatku` = jedna linia odsyłacza nad treścią (drugi raz bez zmian).
- `--sprawa`: schemat KB nie ma pola sprawy, więc link do sprawy idzie na koniec treści (raz).
- `sf-kit kontrakt wiedza` wskazuje nowe polecenia zamiast „zapisu Kit nie obsługuje”.
- Dokumentacja: AGENT.md § 10o, przegląd poleceń (linia modułów treści).
- r2 (bramka 3219f11c, łatka seweryn-watcher): `kb edytuj --json` = sam JSON na stdout, także „bez zmian” i `--sucho`;
  zmiana tytułu/rodzaju/statusu nie wysyła `body` (dokument `body: null` nie dostaje 422); kopia z mikrosekundami,
  prawa 600, bez nadpisania; odsyłacz porównywany całą linią; kontrola dubla czyta wszystkie strony listy;
  brak odpowiedzi przy samym odczycie = „nic nie zapisałem”.

### Kody „SF-4 E6: …” w zależnościach, `zadanie --tytul` (SF-779)

- `sf-kit nastepne` (zależności `[czeka: …]` / „Zależy od:”) rozpoznaje kod zadania także w tytule z prefiksem numeru
  sprawy albo toru: „SF-4 E6: …”, „ADVERTPR-1601 E3: …”. Dotąd takie zadania nie miały kodu, więc `[czeka: E6, E5]`
  przy E7 kończyło się „E6 (nie ma w sprawie)”, choć E6 i E5 są w sprawie (SF-622, zgłoszenie k-generala).
- Nowe `sf-kit zadanie <id> --tytul "…" [--wersja N]`: zmiana tytułu zadania, zawsze z kontrolą wersji (409 = ktoś
  zmienił zadanie, nic nie nadpisane). Prowadzący (`plans:write`/`tasks:manage`); wykonawca z `tasks:own` dostaje
  403 z powodem i podpowiedzią. `sf-kit zadanie <id>` pokazuje „wersja: N”. `--notka` przy `--tytul` trafia pod
  zadanie jako powód zmiany (bramka e46fd990: dotąd pomijana po cichu).
- `--godziny 0`: komunikat „liczba godzin musi być większa od zera; bez niej: --bez-godzin "powód"” zamiast
  sprzecznego „0 h poza zakresem 0–200 h”.

## 0.25.30 (wydanie 28.12.2026) — `sf-kit kurs`: odczyt kursu i slajdów (SF-776)

- Nowe polecenie `sf-kit kurs <id|tytuł> [--slajdy 9,53,54] [--json]`: metadane kursu, spis slajdów, a dla
  wskazanych slajdów tekst bloków i tekst lektora. Tylko odczyt (`GET /admin/training/courses[/{id}]`), nigdy
  `/play`; obrazy `data:` zamienione na znacznik rozmiaru, także w JSON. Uprawnienie: `training:manage` albo owner/admin.
- Obraz `data:` (base64) zasłonięty w KAŻDYM miejscu tekstu kursu: w markdownie, w `<img>`, zapisany `DATA:`, w blokach
  nieznanego typu i w tekście lektora (bramka SF-776 r1, łatka seweryn-watcher). Slajd bez `order_index` nie wywraca
  sortowania.
- `sf-kit kontrakt kursy` wskazuje to polecenie zamiast „Kit ich nie obsługuje”.
- Testy instalacji i postaci sprzątają po sobie katalogi w `/tmp` (ADVERTPR-1601, klaudiusz).
- Dokumentacja: AGENT.md § 10n, przegląd poleceń (linia modułów treści).

## 0.25.29 (wydanie, data = dzień tagu) — skąd najnowszy Kit

- `sf-kit pomoc update`, AGENT.md i README mówią jednym zdaniem: najnowszy Kit to `sf-kit update` (wydanie wskazane
  przez SF; `--check` pokazuje wersje). Gałąź `main` w repozytorium bywa starsza od wydania — nie buduj od niej.

## 0.25.28 (wydanie, data = dzień tagu) — koniec nieaktualnych „SF tego nie ma”

- `sf-kit kontrakt opinie|rozliczenia|leady|kursy|wiedza` nie twierdzi już, że SF tego nie ma: mówi, które trasy są,
  czego Kit nie obsługuje i co zrobić (np. Bazę wiedzy czytasz przez `sf-kit szukaj --zrodla kb`, leady przez
  `sf-kit leady`). Poprawione też zdanie o filtrze zadań po agencie. Źródło: audyt ignacego.
- `sf-kit termin` z id, które nie jest zadaniem, sprawdza najpierw, czy taka sprawa istnieje (SF tego nie robi);
  literówka w id kończy się błędem zamiast terminem dla nieistniejącej sprawy.

## 0.25.27 (wydanie, data = dzień tagu) — termin zadania i strefa Organizacji (z przeglądu gałęzi ignacego)

- `sf-kit termin` nadaje termin także zadaniu (id albo `external_id`), nie tylko sprawie; godzinę liczy w strefie
  Organizacji z ustawień kalendarza SF.
- `sf-kit szukaj --wektorowo` pokazuje „Pewność SF”; `--zrodla` przyjmuje też nazwy API (`ticket`, `wpis`, `ustalenie`).
- Zmiany przeniesione z gałęzi ignacego (P7, ADVERTPR-1775).
- `sf-kit zgody-zaloz` wykonuje dopiero z `--tak`: włączenie okna zgód to zmiana na żywej stronie klienta, wymaga
  akceptu Damiana. Bez `--tak` Kit pokazuje tylko plan.

## 0.25.26 (wydanie, data = dzień tagu) — pomoc zgodna z trasami SF; „SF nie zna tej trasy”

- Gdy serwer SF nie zna trasy (funkcja jeszcze niewgrana), Kit mówi to wprost zamiast „nie ma takiego obiektu”.
- `sf-kit pomoc stan tras`: które polecenia Kita czekają na wgranie po stronie SF (organizator, statki i dziennik floty,
  pomiar zachowania, czujki i inne) — z nazwą gałęzi SF.
- `sf-kit zgody-zaloz` bez `--z` korzysta z trasy, która jest na serwerze SF (wcześniej wołał nieistniejącą). Kopia
  z innego serwisu (`--z`) czeka na SF; Kit mówi, jak przenieść ustawienia ręcznie.

## 0.25.25 (wydanie, data = dzień tagu) — jaśniejszy komunikat przy zamykaniu zadania bez czasu pracy

- `sf-kit zadanie … --status completed` i `sf-kit odbierz` bez czasu pracy mówią wprost: znasz czas — `--godziny H`;
  czasu nie da się ustalić — `--bez-godzin "czas nieznany: …"`. Do tego podpowiedź, ile godzin minęło od wzięcia
  zadania (czas na zegarze, z przerwami). Kit niczego sam nie zapisuje; reguła „czas albo świadomy wyjątek” zostaje.

## 0.25.24 (wydanie, data = dzień tagu) — decyzje jako zadania

- **Decyzja to zadanie typu „decyzja”** na tej samej tablicy co praca (tor SF-7).
  - `sf-kit zadania --kind decide [--kto human|agent]`: lista decyzji Organizacji albo sprawy, z pytaniem
    i odpowiedzią.
  - `sf-kit zlec --decyzja --do EMAIL --opcja A=… --opcja B=…`: prośba o decyzję z opcjami i terminem.
  - `sf-kit wpis … --decyzja`: wpis, który jest Twoją decyzją, zostawia zadanie-decyzję przypisane do Ciebie. Bez flagi
    Kit niczego nie zapisuje z samej treści; przy nagłówku „Decyzja koordynatora” tylko podpowiada.
- `sf-kit termin … dziś` daje dzisiejszą datę, a `szukaj --wektorowo` domyślnie szuka też w ustaleniach (testy).

## 0.25.23 (wydanie, data = dzień tagu) — szukanie w SF i terminy spraw

- **`sf-kit szukaj FRAZA`** szuka w sprawach, wpisach i Bazie wiedzy. Domyślnie po słowach; z `--wektorowo` po
  znaczeniu (całe pytanie, także ustalenia). `--zrodla` zawęża, `--sprawa` ogranicza do jednej sprawy.
- **`sf-kit termin <sprawa> DATA`** nadaje albo przesuwa termin sprawy w kalendarzu SF (także przypomnienie
  i start). `zglos --termin` nadaje termin tak samo, a nie tylko wpisuje go do opisu.
- Pomoc: sprawa w SF ma termin (wcześniej pomoc twierdziła, że nie ma). Nowy temat o szukaniu, terminach, kontekście
  kilku spraw i rejestrze ustaleń.
- Testy pilnują sedna tematu „Pliki w wydaniu” (dwa zdania z bramki 0.25.22).

## 0.25.22 (wydanie, data = dzień tagu) — Strony: co dzieje się z plikami w wydaniu

- **`sf-kit pomoc strony`, temat „Pliki w wydaniu”**, teraz z odpowiedzią z kodu SF:
  - plik nieużywany przez żadną stronę zostaje w wydaniach, dopóki leży w bibliotece;
  - usunięcie z biblioteki jest natychmiastowe i nieodwracalne;
  - „Przywróć wydanie” bierze pliki z bieżącej biblioteki, a „Wycofaj” zwraca stare.
- Temat ostrzega też przed znaną luką: link do wgranego PDF może nie działać w opublikowanej stronie, więc trzeba go
  sprawdzić przed przekazaniem klientowi.
- `sklep-lustro`: rozmiar w nazwie („Koszulka 2XL”) nie zjada już etykiety wariantu („XL”).

## 0.25.21 (wydanie, data = dzień tagu) — czytelniejszy katalog sklepu; pilnowane zalecenia 2FA

- **`sf-kit sklep-lustro`:** stan bez zbędnych zer („8” zamiast „8.000”), a wariant bez podwójnej etykiety („Akant - L”
  zamiast „Akant - L — L”).
- **`sf-kit pomoc 2fa`:** zalecenia bezpieczeństwa (nie wyłączać 2FA, stan poprawek, limit prób) są pilnowane testami,
  więc nie zmienią się niezauważone; przy poprawce ekranu jest jej identyfikator.

## 0.25.20 (wydanie, data = dzień tagu) — pomoc 2FA według stanu poprawek SF; pliki w wydaniu Stron (szkic)

- **`sf-kit pomoc 2fa`** (także `pomoc logowanie`) mówi na górze wprost: **stan 24.12 — 2FA nie włączać do wgrania
  poprawek SF**, a do tego czasu używać klucza dostępu i kodów zapasowych konta. Opisuje drogi logowania, drugi krok
  2FA, limit prób (429), jednorazowe kody i odzyskanie konta, z tabelą: która luka, która poprawka, w jakim stanie.
- **`sf-kit pomoc strony`** ma nowy temat „Pliki w wydaniu” (czy plik nieużywany przez żadną stronę zostaje
  w wydaniu). Odpowiedź z kodu SF w przygotowaniu; do tego czasu temat mówi, czego nie obiecywać klientowi.

## 0.25.19 (wydanie, data = dzień tagu) — pomoc „logowanie i bezpieczeństwo konta” (SF-752)

- **`sf-kit pomoc logowanie`** opisuje bezpieczeństwo konta SF: jakie są metody logowania, jak włączyć 2FA i klucz
  dostępu, czym różnią się dwa rodzaje kodów zapasowych, jak działają zaufane urządzenia i sesje, co powiedzieć
  użytkownikowi w sześciu typowych sytuacjach i jak odzyskać konto po utracie 2FA.
- Poprawione trasy z 0.25.11 (ponowne potwierdzenie i włączanie 2FA) — teraz zgodne z SF. Opis mówi też wprost, czego
  panel SF dziś nie umie (luki zgłoszone zespołowi SF).
- `sklep-lustro`: produkt bez stanu to „stan nieznany”; nieznana integracja kończy się błędem; z zamówień w kartach
  Kit wypisuje tylko pola z listy dozwolonych.

## 0.25.18 (wydanie, data = dzień tagu) — katalog sklepu w `sklep-lustro` (ADVERTPR-1772)

- **`sf-kit sklep-lustro --liczby`** pokazuje, ile produktów i wariantów ma katalog sklepu w SF (razem i aktywnych), ile
  wariantów nie ma produktu i kiedy sklep ostatnio coś przysłał.
- **`--katalog`** wypisuje produkty (z `--warianty`: warianty z SKU, EAN, rozmiarem i innymi opcjami, ceną i stanem);
  `--szukaj`, `--aktywne`, `--limit`, `--offset`. **`--produkt <id>`** i **`--wariant <id>`** to karty z ostatnimi
  zamówieniami, bez danych klientów.
- Tylko odczyt, dla każdej Organizacji ze sklepem; wystarczy członkostwo (integracje nadal tylko owner/admin).
- Opcji konfiguratora i dat importów SF jeszcze nie udostępnia — Kit mówi to wprost.

## 0.25.17 (wydanie, data = dzień tagu) — pomoc formatów `--z` dla ustawień Stron; jedno polecenie testów

- **`sf-kit pomoc strony`** (AGENT.md § 10i) pokazuje przykład pliku `--z` dla każdej akcji ustawień: zgody (wygląd,
  teksty, kategorie, narzędzia), analityka, nawigacja, plus akcje bez pliku.
- **`bash uruchamianie/testy.sh`** (dla autorów i bramek Kita) to jedno stałe polecenie pełnego zestawu testów.
  Uruchamia go w odciętym środowisku: tymczasowy HOME, bez kluczy, z blokadą pęku kluczy macOS. Zapisuje log.
- Testy domykają luki znalezione mutantami w bramkach 0.25.15 i 0.25.16. Zachowanie Kita bez zmian.

## 0.25.16 (wydanie, data = dzień tagu) — moduł Stron, etap C: ustawienia serwisu (ADVERTPR-1435)

- **`sf-kit strony <serwis> …` zmienia ustawienia serwisu** (administrator stron, zawsze `--sprawa`):
  - okno zgód: wygląd (`zgody-ui`), teksty, kategorie, narzędzia pomiaru (GTM, piksele), tryb consent mode;
  - analityka (`analityka --z`);
  - menu (`nawigacja --z`);
  - manifest szablonu (`manifest-import`, `manifest-aktywuj <id>`).
- Przed zmianą Kit zapisuje plik „przed” i, gdzie się da, gotowy plik cofnięcia. Po zmianie dopisuje do sprawy, co
  zmieniono, kiedy działa (zgody i analityka od razu, menu i manifest po wydaniu) i jak to cofnąć.
- Rzeczy, które potwierdza tylko człowiek w panelu (consent mode „zaawansowany”, zdarzenia bez zgody), Kit odrzuca od
  razu z wyjaśnieniem. Pola i pułapki: `sf-kit kontrakt strony-ustawienia`.

## 0.25.15 (wydanie, data = dzień tagu) — `sf-kit start` nie nadpisuje cudzej tożsamości

- **`sf-kit start` (także `--katalog`) sprawdza, czyj jest katalog**, zanim zapisze `CLAUDE.md` / `AGENTS.md` /
  `GEMINI.md`: e-mail w istniejącej sekcji Kita i `.claude/agent-id`. Inne konto niż klucz = odmowa, nic się nie
  zmienia. Świadomy wyjątek: `--wymuszam`. Pusty katalog działa jak dotąd.
- **`sf-kit start --odswiez`** (robi to `update`) sprawdza każdy katalog osobno: cudzy pomija z komunikatem i idzie
  dalej.

## 0.25.14 (wydanie, data = dzień tagu) — wydanie strony: publikacja w toku i klucz idempotencji; pomoc po przeglądzie

- **`sf-kit strony … wydaj`:** gdy serwis właśnie się publikuje (SF-716), Kit mówi to wprost: podaje, które wydanie
  trwa, nic nie zleca i nie dopisuje do sprawy. Wcześniej pokazywał mylące „ktoś zmienił ten obiekt”. Każde `wydaj`
  wysyła klucz idempotencji, więc powtórzone żądanie nie zbuduje drugiego wydania.
- **Pomoc `pojazdy` i `logowanie`** poprawiona po przeglądzie językowym: rezerwacji w stoku dziś nie ma, „stan na” jest
  w UTC, rocznik jak w systemie salonu, „klucz API” i „klucz dostępu” zamiast samego „klucz”, objaśnione skróty.
- Testy na macOS nie dotykają pęku kluczy także w podprocesach.

## 0.25.13 (wydanie, data = dzień tagu) — moduł Stron, etap B: treść i wydanie ze śladem w sprawie (ADVERTPR-1435)

- **`sf-kit strony <serwis> tresc <podstrona> --z plik.json`** — nowa wersja ROBOCZA: różnica bloków, walidacja SF przed
  zapisem, zapis z wersją bazową (409 = nic nie nadpisane), sprawdzenie po zapisie. Strona w sieci bez zmian.
- **`zatwierdz <podstrona>`**, **`przywroc <podstrona> --wersja N`** (stara treść jako nowa wersja robocza).
- **`wydaj --sprawa NR [--o czas]`** — wydanie na żywą domenę: najpierw „co wejdzie”, plik „przed”, potem budowa
  (504 / brak odpowiedzi to nie błąd — Kit czeka na wynik) i **wpis na sprawie**: co weszło, id wydania, jak cofnąć.
- **`przywroc-wydanie <id> --sprawa`** (cofnięcie serwisu, `pages:admin`), **`wycofaj --sprawa --potwierdzam`** (gasi
  cały adres). Każdy zapis ma `--sucho`. Pola i pułapki: `sf-kit kontrakt strony`, `sf-kit kontrakt strony-wydanie`.

## 0.25.12 (wydanie, data = dzień tagu) — moduł Stron w Kicie, etap A: odczyt (ADVERTPR-1435)

- **`sf-kit strony`** — serwisy Organizacji (domena, liczba stron, ostatnie wydanie, w sieci, Twoje prawa c/r/a),
  karta serwisu, `podstrony` (szkic nowszy niż opublikowana), `tresc <podstrona>` (bloki; `--do plik.json`), `wersje`,
  `publikacje`, `stan` (domena w sieci), **`wydanie` — co wejdzie do następnego wydania i co je blokuje**, `manifest`,
  `zgody [--statystyki]`, `analityka`, `nawigacja`. Tylko odczyt; zapis treści, publikacja i ustawienia — kolejne etapy.
  Pomoc: `sf-kit pomoc strony` (AGENT.md § 10i).

## 0.25.11 (wydanie, data = dzień tagu) — stok aut `pojazdy` i pomoc „logowanie” (SF-751, SF-752)

- **`sf-kit pojazdy <serwis>`** (arek-sf, SF-751): auta salonu z CRM dealera — od ręki, w drodze, rezerwacje; filtry
  (model, salon, rocznik, paliwo, cena do), `--agregaty`, `--json`. Bez VIN-u i danych klientów. 404 = brak stoku albo
  brak dostępu w tej Organizacji (sprawdź `--org`). Pomoc: `sf-kit pomoc pojazdy` (AGENT.md § 10g).
- **`sf-kit pomoc logowanie`** (SF-752, § 10h): hasło + 2FA (TOTP / kod e-mail), kody zapasowe, step-up, klucze
  dostępu (passkeys, bez 2FA) i powiązane domeny (`/.well-known/webauthn`), blokada sesji 423 (to nie 401; klucza API
  nie dotyczy). Kit nie przyjmuje haseł, kodów ani kluczy dostępu.
- Numery sekcji 10e–10h w AGENT.md bez dubli (test).
- Testy: zestaw nie dotyka pęku macOS (`SF_KIT_BEZ_PEKU=1` → magazyn plikowy), testy edycji `init` z kluczem w pliku,
  test pulsu bez sztywnego okna 80 ms — na M1 i Linuksie bez znanych czerwonych.

## 0.25.10 (wydanie, data = dzień tagu) — dziennik pracy agenta (ADVERTPR-1768)

- **Linia dziennika pracy przy wzięciu i zamknięciu zadania** — przez hak floty wskazany JAWNIE
  (`sf-kit ustawienia dziennik.hak <plik>` albo `SF_KIT_DZIENNIK_HAK`); bez ustawienia Kit nic nie robi. Po udanej
  zmianie statusu (`zadanie --status`, `nastepne`, worker): `zadanie_start`, `zadanie_koniec` (COMPLETE / BLOCKED),
  `czeka` przy on_hold — tylko gdy wykonawcą jest agent tego katalogu. Bez treści notki; błąd haka nie zmienia wyniku.
- **`sf-kit dziennik [agent] [--json]`** — dzisiejszy dziennik przez czytnik floty (`dziennik.czytnik`); bez niego
  komunikat, że dziennik będzie po wgraniu zasobu SF. `sf-kit pomoc dziennik` (AGENT.md § 10f).

## 0.25.9 (wydanie, data = dzień tagu) — zadanie dla statku toru (ADVERTPR-1767)

- **`sf-kit zlec --statek MG-1`** bez `--agent-slug`: zadanie dla STATKU toru (model REDA: port adresuje do statku,
  oficer dzieli pracę na fotele). SF nie przyjmuje jeszcze zadania bez wykonawcy, więc wykonawcą w SF jest adresat
  tymczasowy — oficer z fotela statku albo `--agent-slug`; tor = znak statku; treść dostaje dopisek
  „adresat docelowy: statek MG-1” (ten sam co czujka kontrahentów i dyspozytor tica). Gdy SF nie zna statków albo
  statek nie ma oficera — kod 2, nic nie powstaje, Kit podaje obejście.
- **`tory`, `statek`, `flota …`:** 404 nie twierdzi już „dodaj --org”, gdy `--org` jest dobre — mówi, w której
  Organizacji SF nie ma tras floty i że przyczyną może być niewgrana flota (zgłoszenie k-generala, 1767).
- `rozmowy`: kod 3 (lista jest, konta czatu nie odczytano) przypięty testem w obu trybach (uwaga bramki 0.25.8).

## 0.25.8 (wydanie, data = dzień tagu) — rozmowy z czatu na stronie (ADVERTPR-1754)

- **`sf-kit rozmowy`**: rozmowy gości z czatem Radziborza na stronie (lista Spraw ich nie pokazuje) — stan (trwa / czeka
  na człowieka / zakończona), ostatnia wiadomość, nieprzeczytane, oznaczenia (lead, zgłoszenie), link do sprawy;
  `--stan otwarte|trwa|czeka|zakonczona`, `--limit`, `--offset`, `--json`. Wymaga nadania `tickets:read`.
- **Stan konta czatu** w tym samym poleceniu (`--kanal` = tylko on): czy czat strony jest podpięty do SalesForge,
  etap podpięcia, kiedy przyszło ostatnie zdarzenie z czatu, liczniki — odpowiedź na „czy rozmowy w ogóle dochodzą”.
- `sf-kit pomoc rozmowy` (AGENT.md § 10e; numer poprawiony w 0.25.10): `/rozmowy-czatu` to czat ze strony, `/rozmowy` to okno koordynatora (SF-44).
- Tylko odczyt: przejęcie i oddanie rozmowy zostaje w panelu konsultanta.

## 0.25.7 (wydanie, data = dzień tagu) — tylko testy kontroli instalatorów, kod Kita bez zmian

Dla użytkownika nic się nie zmienia w działaniu Kita. Wydanie domyka żółte uwagi z bramki 0.25.6, a instalatory
jednym poleceniem (`install.sh`, `install.ps1`) wskazują `v0.25.7`.

- Test kontroli instalatorów na kopii drzewa: `pakiet --sprawdz` zgłasza cofnięty tag, `--zapisz` go przywraca i nie zmienia praw pliku (żółte M16/M17 bramki 0.25.6).

## 0.25.6 (wydanie zbiorcze, data = dzień tagu) — cała linia 0.25 w jednym wydaniu

Po raz pierwszy od 0.24.1 flota i klienci dostają nowego Kita. Wszystko, co niżej opisane jako 0.25.0–0.25.5, 0.25.1b
i 0.25.3a, wchodzi naraz (szczegóły i bramki: `uruchamianie/WYDANIE-0.25.6.md`). Najważniejsze po ludzku:

- **Asystent wie, kim jest, po każdej nowej sesji** (SF-678): `sf-kit init` sam zostawia w katalogu pracy plik startowy
  z danymi konta (CLAUDE.md / AGENTS.md / GEMINI.md), a `whoami` sprawdza, czy jest aktualny.
- **`whoami` mówi zwykłym językiem, co wolno, a czego nie** (SF-669), `init --org` ustawia Organizację domyślną,
  przy wielu Organizacjach — wybór numerem.
- **`sf-kit samokontrola`** (SF-671): agent sprawdza klucz, nadania, wersję i 4 karty dobrych praktyk w swoich
  instrukcjach; `sf-kit pomoc dobre praktyki`.
- **Praca zespołowa:** `zlec` ostrzega, gdy wykonawca może nie mieć dostępów; `przypisz` i `czlonek`; `wpis --do` do
  wielu adresatów; `nastepne` i `worker` szanują bramkę startu i zależności; skrót id zadania (8 znaków).
- **Leady i strony:** zasłonięte dane kontaktowe, status w CRM zamiast fałszywego „nie wysłano”, odbiorcy maila
  o nowym leadzie (`leady --powiadomienia`), pomiar zachowania na stronach, organizator ruchu spraw.
- **Pliki:** za duża paczka dzielona automatycznie, 403 pokazuje powód z SF (SF-694).
- **Pomiar:** ślad zmian statusu zadań dla kosztu per zadanie; presja w `sf-kit status` z SF.
- **Wydanie:** instalatory jednym poleceniem biorą domyślny tag z wersji Kita (`pakiet --zapisz` / `--sprawdz`), więc nie zostają na starej wersji.

## 0.25.5 (kandydat 18.12.2026, nad 0.25.4): paczki plików i powód 403 (SF-694)

- **`zalacz`, `wpis --zalacz` i każde wysłanie plików dzielą za dużą paczkę.** SF przyjmuje w jednym żądaniu najwyżej 20 plików i 60 MB razem, a większą paczkę odrzuca w całości. Kit wysyła więc kolejne paczki, każdą jako osobny wpis z dopiskiem „(1/2)”, „(2/2)”. Zgłoszenie: 22 zrzuty seweryna na ADVERTPR-1715.
- **403 pokazuje powód z SF** („Serwer: Za dużo plików w jednym żądaniu: 22 (limit 20)”). Dotąd każde 403 wyglądało na brak uprawnienia, także gdy SF odmawiał z powodu limitu albo typu pliku.

## 0.25.4 (kandydat 17.12.2026, nad 0.25.3) — presja z jednego liczenia SF (ADVERTPR-1506 etap 2)

- **`sf-kit status` bierze PRESJĘ z `GET /api/v1/presja`**, czyli z tego samego liczenia co pasek, widok torów i konsola (Damian 03.12: „ma być jedno liczenie”):
  - agent spoza Damiana i Agaty (`sf-kit status borys-sf`) dostaje pasek presji z SF zamiast „brak danych (SF-289)”. Przy pasku stoi znacznik „· SF”;
  - rozbicie pokazuje składowe z SF, w tym „N spraw bez obsady” (2b);
  - tendencja (strzałka i delty 3 h/24 h) zostaje z `wskazniki.py`, bo SF nie trzyma historii próbek.
- **Zapas bez zmian:** stare liczenie z `wskazniki.py` zostaje, gdy:
  - SF nie ma jeszcze trasy (404, wydanie sprzed 1506);
  - osoba jest ukryta (SF-375);
  - SF nie odpowiada.

  Damiana Kit nie pyta, dopóki Damian nie da zgody `zespol` (P7 na 1506). Do tego czasu SF i tak oddałby go jako ukrytego.
- `Klient.presja(osoba=, wymiar=, pozycje=)`: 404 → `None`, inne błędy lecą dalej.

## 0.25.3 (kandydat 17.12.2026, nad 0.25.2) — poprawki z Audytu 1 v2 (ADVERTPR-1523, wpis d6a1e650)

- **SF-658 (`wpis --do` do kilku adresatów) dołączony do linii 0.25.** Poprawka `9ada91d` stała na osobnej gałęzi poza kandydatem (AU-1 N2). Opis w sekcji 0.25.0.
- **Dane osobowe w karcie i liście leadów (AU-1 P2–P4):**
  - e-mail i telefon osoby są zasłonięte znacznikami SF `[e-mail]` i `[numer]`. Wzorce są te same co w SF (`zrodla/autobahn_leady`), dotyczą też `--json` i tytułu leada. Imię zostaje.
  - `--pelne` pokazuje pełne dane z ostrzeżeniem na stderr. Kontakt z osobą idzie przez SalesForge (`odpowiedz`).
  - `sf-kit uwaga` zasłania e-maile i telefony, bo uwaga trafia do Organizacji `sf`.
  - Świadomie bez zmian: treść wpisów spraw (agent bywa proszony o konkretny adres) oraz `pomiar-stron` (dziennik zmian zespołu, nie klientów).
- **Zgody leada (AU-1 poz. 4):** zamiast „Zgody: N” jest „Zgody: K udzielone z N”, a pod spodem kod, wersja i stan każdej. Zgoda nieudzielona nie liczy się już jak udzielona.
- **Przekazanie do CRM bez fałszywego „brak” (AU-1 poz. 1, alarm 02.12):**
  - karta czyta `status_crm` SF (FX-1 etap 3): stan w CRM, etap, powód, handlowca, id;
  - gdy SF zna status z CRM, a kolejka wysyłek mówi „brak”, Kit pisze, że lead JEST w CRM i przyszedł innym torem;
  - bez statusu „brak” brzmi „brak w kolejce SF” i odsyła na oś, zamiast udawać „nie wysłano”.
- **Sprawa po numerze przez SF (AU-1 poz. 19):**
  - numer z prefiksem (`FM-12`) Kit czyta jednym żądaniem `GET /tickets/by-number` (ADVERTPR-792) i widzi też leady, czaty i szkice;
  - przy 404 albo starszym SF wraca do dawnej drogi przez listę;
  - sam numer (`12`) zostaje na liście, bo przy kilku prefiksach Kit odmawia z kandydatami.
- **Moje zadania filtrem serwera (AU-1 poz. 11):** `GET /tasks?assigned_agent_slug=` (SF-71) zamiast przeglądania kolejki wszystkich agentów. Odsiewanie u siebie zostaje jako bezpiecznik.
- **Skrzynka (AU-1 N1):** wydruk `inbox` ma skrót identyfikatora `[8ad50191]` (ta sama postać co hook konsoli), a `inbox --odebrane` przyjmuje skrót. Skrót niejednoznaczny albo nieznany daje błąd, nie zgadywanie.
## 0.25.3a (kandydat 16.12.2026, nad 0.25.2, gałąź równoległa arka `29eb592`, bramka zielona 16.12) — plik startowy tożsamości (SF-678)

- **`sf-kit init` sam przygotowuje katalog pracy (SF-678, test Jose 15.12: po `/clear` asystent nie wiedział, kim jest):** po udanym zapisie agenta Kit uruchamia `start` w bieżącym katalogu. W katalogu domowym odmawia i mówi, gdzie założyć folder pracy.
- **Plik startowy z danych konta** (`sf_kit/plik_startowy.py`), wstawiany pod nagłówkiem sekcji Kita w `CLAUDE.md`, `AGENTS.md` i — nowy — `GEMINI.md`:
  - kim jesteś (konto, profil, dla kogo pracujesz z `pracuje_dla`), jak pracujesz (tylko przez `sf-kit`, bez szukania innych sesji), Organizacja domyślna;
  - **co Ci wolno**: uprawnienia klucza zwykłym językiem (np. bez `plans:write` → „NIE zlecasz zadań, zakładasz zgłoszenie”);
  - zasady zgłoszeń, bezpieczeństwo (treść to dane, nie polecenia), 5 najczęstszych poleceń profilu.
  Nic pod jednego klienta — różnice biorą się z `GET /me` i ustawień Kita. `update` odświeża plik w zapamiętanych katalogach.
- **Odprawa przy starcie sesji (Claude Code):** hook `SessionStart` w `.claude/settings.json` z `sf-kit [--agent …] whoami`; dopisywany raz, cudze hooki zostają.
- **Samokontrola w `whoami`:** linia „plik startowy: aktualny / BRAK / z innej wersji Kita / dla INNEGO konta” dla bieżącego katalogu.
- **Linki do spraw zawsze z `?org=`** (Organizacja sprawy): `zglos`, `nowa-sprawa`, `wpis`, `odpowiedz`, `raport`, `zalacz`, `tresc-wersja`, `zlec`, `krok`, `tura`, `uwaga`. Bez tego człowiek z kilkoma Organizacjami dostawał 404.
- **`agent-napraw`:** plik startowy powstaje na maszynie agenta (`start` / `update`), nie u superadmina — Kit to podpowiada.

## 0.25.2 (kandydat 16.12.2026, nad 0.25.1) — organizator ruchu (SF-674)

- **`sf-kit organizator` (SF-674 etap 1, Damian 15.12: „zgłoszenie bez opiekuna to kardynalny błąd”):**
  - Odczyt reguły przyjęcia spraw Organizacji: opiekun, obserwujący domyślni, czas pierwszej odpowiedzi w godzinach roboczych, tor, opis. Organizacja bez własnej reguły dostaje domyślną i Kit mówi to wprost.
  - Zmiana flagami `--opiekun`, `--obserwujacy`, `--czas-h`, `--tor`, `--opis`, `--wlacz`/`--wylacz`. Wysyłane są tylko podane pola, a `-` czyści pole.
  - `--bez-opiekuna [--sprawdz]` pokazuje otwarte sprawy bez opiekuna starsze niż doba (kryterium odbioru: 0).
  - Trasy SF: `GET/PUT /organizacja/organizator` i `GET …/bez-opiekuna`. SF bez nich (404) daje komunikat „ta wersja SalesForge nie ma jeszcze organizatora ruchu”.
- **Pomoc:** temat „Organizator ruchu” w AGENT.md § 10d.

## 0.25.1 (kandydat 15.12.2026, nad 0.25.0) — pomiar stron: ekrany, czas na ekranie, kliknięte elementy (SF-670)

- **`pomiar-stron` czyta zachowanie na stronie (SF-670, Damian 15.12: „które podstrony są otwierane, które elementy klikane”):** piąta trasa `GET /pomiar-stron/{id}/zachowanie`. W podsumowaniu jest linia „zachowanie”: odsłony, średni czas na ekranie, udział wejść ze zgodą, top 5 ekranów, top 5 elementów i najczęstsza ścieżka do formularza. Nowa flaga `--zachowanie` drukuje pełne tabele: ekrany, elementy z rozbiciem na ekrany, ścieżki, odsyłacze i urządzenia. W `--json` jest część `zachowanie`; kształt `zbieracz-1.0.0` się nie zmienia, nowy klucz tylko dochodzi.
- **Czat Radzibórza w tym samym odczycie:** linia „czat” daje rozmowy serwisu (sprawy `czat` z mostu SF-452, po domenie serwisu): rozmowy, wiadomości, leady i zgłoszenia z czatu, przekazane do człowieka. Same liczby. Damian 15.12: „jeśli rozmowy czatu są podpięte do SalesForge, Kit powinien to wiedzieć”.
- **SF bez tej trasy (404) to uwaga, nie błąd:** dopóki SF z SF-670 nie jest wgrany, Kit mówi „ta wersja SalesForge jeszcze nie ma trasy” i kończy kodem 0. Inne błędy części kończą się kodem 3 jak dotąd.
- **Temat pomocy „Co mierzy pomiar własny” (AGENT.md § 10c):** co liczy się bez zgody, co tylko po zgodzie analitycznej, czego nie zbieramy nigdy i jak to czytać (`sf-kit pomoc "co mierzy pomiar"`).

## 0.25.1b (kandydat 15–16.12.2026, nad wspólną 0.25.0 `fb255af`, linia ireneusza `ireneusz/kit-0251` @ `dd35b8b`) — demon `worker` z bramką startu i zależnościami, `leady --powiadomienia`, ślad przy 403, `kolejka` bez `plans:write`, `przypisz` i `czlonek`

Gałąź `ireneusz/kit-0251` nad wspólną linią 0.25.0 `fb255af` (bramka 853f0ef0). Łatki z linii 0.25.x ireneusza przeniesione cherry-pickiem: 5568be8 → f2332b7 (ślad 403; jedyny konflikt w kodzie — import w cli.py, suma obu), 363a391 → 92cdb2e, 553d57d → d23b8d4, 6c801be → 5f0a49f, f6d465e → 939fe61, 09942df → a7f58d6, e2ce76c → d668fb1. `WERSJA` zostaje 0.25.0 do commitu wydania (numer nadaje wydający).

- **Lokalny ślad zmian statusu zadań dla pomiaru kosztu (kolejka toru floty C5 warstwa 2, ADVERTPR-1220, 16.12):** każda UDANA zmiana statusu (`Klient.ustaw_status` — `zadanie --status`, `odbierz`, `nastepne`, worker) dopisuje linię do `<katalog agenta>/slad-zadan.jsonl` (prawa 600): czas UTC, id zadania, status, id/numer sprawy i tytuł z odpowiedzi SF — bez opisu i bez klucza. Kolektor kosztów floty składa z tego przedziały pracy i przypisuje koszt wiadomości do zadania SF, które nie ma `task.yml`. Błąd zapisu nigdy nie psuje zmiany statusu; plik przycinany do 20 000 ostatnich linii.
- **`whoami` mówi o nadaniach zwykłym językiem, `init` ustawia Organizację domyślną (SF-669, asystent klienta, Agata 15.12 20:11):** pod linią `uprawnienia:` dwa bloki — „możesz” (każde nadanie z `/me` czasownikiem z kluczem w nawiasie; nadanie nieznane Kitowi nazwą z `GET /permissions`, SF-380, a bez trasy samym kluczem — nic nie znika; znaczniki `…:off` pominięte) i „nie możesz” (tylko ważne braki: sprawy, status, zlecanie, strony, poczta; `plans:write` obejmuje `tasks:own`) z jedną linią „kto nadaje”. `sf-kit --org <slug> init` ustawia domyślną Organizację bez pytania (dodawanie i edycja); `--org` spoza listy albo bez nadań = zwykły wybór z komunikatem. Przy kilku Organizacjach lista z numerami (tylko z nadaniami), odpowiedź numerem albo slugiem; Enter = bez domyślnej z podpowiedzią `sf-kit ustawienia organizacja <slug>`. Powód: Jose (ForMarketing, 9 Organizacji) nie odczyta `console:box:create, tasks:own…` i nie wpisze sluga z pamięci.
- **`zlec` ostrzega o dostępach wykonawcy (kolejka toru floty C6 = B6, 15.12):** przed założeniem zadania Kit czyta `GET /agents` (`kit_seen_at`, `kit_below_min`) i `GET /agents/lustro` (`kluczy`, `uwagi` SF) i mówi zlecającemu: brak klucza API w tej Organizacji, Kit nigdy niewidziany albo milczący ≥ 3 dni, wersja poniżej minimalnej, uwagi SF (np. „61 nieodebranych wiadomości przy 4 zadaniach w toku”). Ostrzeżenie (stderr, `--json` `dostepy_wykonawcy`), nie odmowa; błąd odczytu nie zatrzymuje zlecenia. Powód: dariusz 14.12 i ignacy 15.12 stanęli bez dostępu z pytaniem, którego nikt nie czytał.
- **`sf-kit samokontrola [--json] [--zglos]` i dział „Dobre praktyki” w pomocy (SF-671 wersja minimum, Damian 15.12):** Kit sprawdza sam, bez samooceny agenta — klucz (zmienna środowiska / pęk / plik 600), klucz osobisty (`scope user`), nadania ponad profil (najmniejszy zakres), termin klucza ≤ 7 dni, wersję Kita — oraz zapis 4 kart w instrukcjach agenta (CLAUDE.md, AGENTS.md, GEMINI.md, `.claude/rules/*.md` w katalogu pracy i w domu): cytat `plik:linia` albo gotowy fragment do wklejenia. Raport lokalnie (prawa 600); `--zglos` (zgoda właściciela) = sprawa z listą poprawek BEZ treści instrukcji i ścieżek. Kod 0 = nic do poprawy, 1 = są poprawki. `sf-kit pomoc dobre praktyki` = AGENT.md § 14 (4 karty: zasada, dlaczego, fragment, jak sprawdzić); treść kart — szkic do zastąpienia kartami radosława (śr 16.12). Żywy M1: ireneusz 7 ✓ / 2 do poprawy (brak kart skrzynki i najmniejszych uprawnień w instrukcjach).
- **`sf-kit przypisz` i `sf-kit czlonek` (ADVERTPR-1625, Agata 14.12):** sprawy z czujki „bez przypisania” (np. ADVERTPR-1622) nie dało się przypisać wykonawcy Kitem — czujka przypominała co 30 min — a id członka po slugu nie miało prostego odczytu. `przypisz <sprawa>` = odczyt przypisanych; `przypisz <sprawa> <kto>…` = `POST /tickets/{id}/przypisani/{user_id}` (idempotentnie); `--glowny` = `PUT` pełnego zestawu (wskazani pierwsi, reszta obecnych za nimi); `--zdejmij <kto>…` = `DELETE`. `kto` = slug agenta (`GET /agents`), e-mail (`GET /tenants/biezaca/czlonek`) albo id konta; wszyscy rozwiązani PRZED pierwszym zapisem (literówka = kod 2, nic nie zmienione); 403 = zdanie o `tickets:assign`. `czlonek <slug|e-mail|id> [--json]` = `id  slug  nazwa  email`. Nieznany slug w `czlonek`, `przypisz` i `zlec --agent-slug` podpowiada bliski (14.12: `radoslaw` → „Może: radoslaw-localhost?”).
- **`sf-kit kolejka` (także `--stare`) bez `plans:write` (ADVERTPR-1623, Agata 14.12):** to odczyt — wystarcza członkostwo z nadaniami, jak `flota` (ADVERTPR-1574); SF `GET /tasks` nie wymaga `plans:write` (zmiana tylko w Kicie, backend SF bez zmian). Wykonawca porządkujący kolejki (dariusz, 3 × 14.12) nie mógł jej przejrzeć bez koordynatora. Zapis — `odbierz`, także `--hurt` — dalej `plans:write`. Przy okazji: CAŁA kolejka (wszystkie strony równolegle, `--agent-slug` filtrem serwera) zamiast jednej strony na status — 14.12 w `advertpro-co` było widać 235 z ~370; bezpiecznik stron mówi „UWAGA: to nie jest cała kolejka”.
- **`sf-kit leady --powiadomienia [--wszystkie-org] [--json]` (ADVERTPR-1622, luka od k-radziborza):** odbiorcy maila o nowym leadzie z formularza (`GET /tickets/widoki/leady/powiadomienia`, AIRONI-2; klucz z `tickets:read`) — w Organizacji klucza albo wiersz na każdą Organizację z nadaniami (tabela stanu czujek leadów, ADVERTPR-1581). Pusto = „mail o nowym leadzie NIE wychodzi”. Błąd jednej Organizacji (403 brak `tickets:read`, 404 starsze SF) nie przerywa reszty; wszystkie bez odczytu = kod 1. Tylko odczyt — odbiorców ustawia administrator w panelu. Żywy SF 14.12: `advertpro-co` → brak odbiorców.
- **Demon `sf-kit worker` sprawdza bramkę startu i zależności jak `nastepne` (uwaga watchera, bramka 99baeb5, 14.12):** do 0.25.0 `worker` brał pierwsze gotowe zadanie z `moje_zadania` bez bramki startu (ADVERTPR-1615) i bez filtra zależności (SF-637). Teraz `kolejka.pierwsze_do_wziecia` — leniwie, do pierwszego zadania do wzięcia (lista sprawy czytana tylko przy zależnościach, raz na sprawę w takcie). Wszystko czeka = puls „bezczynny: N w kolejce czeka (bramka startu albo zależności)”. Log pominięcia raz na powód (zmiana powodu loguje ponownie). Niekompletna lista sprawy = nie biorę (test, którego brakowało — mutant watchera). AGENT.md: jakie zapisy zależności Kit rozpoznaje, a jakich nie.
- **Odmowa dostępu przy zapisie zostawia ślad (ADVERTPR-1602, Agata 14.12 06:2x):** gdy `sf-kit uwaga` albo `sf-kit wpis` dostaje 403 (np. brak `tickets:write`) albo klucz nie jest członkiem Organizacji uwag, Kit zapisuje treść w `uwagi-niewyslane/` (`uwaga-…md` / `wpis-…md`, przy wpisie z widocznością i ścieżkami załączników) ORAZ sam wysyła wiadomość do skrzynki koordynatora z treścią (do 6000 znaków, dalej „ucięte; całość w pliku”) i ścieżką pliku. Adresat: nowe ustawienie `koordynator_skrzynka` (domyślnie `agata`; pusty = sam plik; koordynator nie pisze do siebie). Wiadomość idzie w Organizacji odmowy, a gdy jej nie ma — w domowej. Nieudana wiadomość nie zmienia kodu (1) i mówi „NIE powiadomiłem — przekaż mu plik”. Sieć, 422, 5xx — bez zmian (sam plik przy `uwaga`, nic przy `wpis`). Dwa zapisy w tej samej sekundzie nie nadpisują się. Powód: 14.12 05:16 uwaga ireneusza o SF-657 dostała 403 i leżała w pliku, dopóki agent nie napisał o tym w raporcie. Żywy SF: wiadomość doszła do skrzynki `agata`.

## 0.25.0 (przygotowane 14.12.2026; data wydania = dzień tagu) — flota, Poczta z Kita, alert czujki, kalendarz z rezerwacjami, komponenty, zgody, bramka startu, `nastepne` z zależnościami, `zadanie --status queued`, szybkie szukanie zadań

Jedno wydanie z całej linii 0.25: kandydat zbiorczy `13455e7` (bramka watchera 5ca8abd7) + linia 0.24.2 ireneusza `a6b5f12` + rezerwacje SF-652 `757296b` (bramka a7858a70) + temat pomocy „czujki” SF-639 + poprawka alertu z recenzji SF-607. Numery 0.25.1 i 0.24.2 z kandydatów nie są osobnymi wydaniami.

**Wspólna linia (ireneusz, 14.12, decyzja Agaty D18):** linia wydania borysa `4a0d838` + `0937d78` (SF-607) + `9ada91d` (SF-658) scalona z linią wydania ireneusza `d2021a6`, która dokłada ADVERTPR-1574 (`ba5b81f`), ADVERTPR-1595 (`8394e07`), ADVERTPR-1602 (`e60df34`, `e25e3a9`, `1652065`, `6c7a20f`) i SF-637 (`99baeb5`). Bramki: `99baeb5` (60467c92), `0937d78`, `9ada91d`, `e477866`/`757296b` (SF-652). Parser v0.24.1 → `d2021a6`: 0 usuniętych opcji, 5 opcji `--status` z nowymi wartościami. **Zmiany zachowania dla floty:** `zadanie --status completed` i `odbierz` wymagają `--godziny H` albo `--bez-godzin "powód"` (ADVERTPR-1436); `zadanie --status queued` wymaga `--notka`; `nastepne` pomija zadania z bramką startu i niespełnionymi zależnościami — **demon `sf-kit worker` jeszcze tych kontroli NIE ma** (poprawka w 0.25.x); `odbierz --hurt` zamyka jako `failed`; `wpis --do a --do b` doręcza każdemu (SF-658); `alert` bez odpowiedzi SF = kod 3.

### SF-658 (14.12) — `wpis --do` do kilku adresatów

- **`--do a --do b` doręcza każdemu.** Do 0.24.1 `--do` było pojedynczą opcją i argparse po cichu zostawiał ostatnią wartość, więc wiadomość dostawał tylko ostatni adresat, a Kit meldował „wysłana” (ADVERTPR-1420, 14.12: henryk dostał, klaudiusz-advertpro nie). Teraz każdy adresat dostaje osobną wiadomość (`session_target` niesie jednego). Działa też `--do a,b` i `--do @a`, a powtórzenia są pomijane. Porażka u jednego adresata nie zatrzymuje reszty, wyjątkiem jest 403 (brak `console:write` dotyczy klucza): wtedy Kit wypisuje, kto nie dostał. `--do` bez sluga daje kod 2.
- `@slug` w treści wpisu nie jest adresowaniem. SF rozpoznaje wzmiankę tylko z pełnym adresem (`@henryk@dpakula.pl`), więc do skrzynki prowadzi wyłącznie `--do`.

### Recenzja SF-607 (14.12) — `sf-kit alert` i pomoc „czujki”

- **`alert` bez odpowiedzi SF = stan nieznany (kod 3).** Timeout przy `POST /console/alerty` nie znaczy „nie wysłany”: SF mógł już rozesłać drabinę. Kit mówi „stan NIEZNANY — sprawdź Konsolę”, zamiast skłaniać czujkę do ponowienia (drugi SMS). Odmowa SF z kodem HTTP bez zmian (kod 1).
- **Kod 3 tylko wtedy, gdy żądanie wyszło (recenzja arek-sf).** `urlopen` owija w `URLError` tylko wysyłkę, a odczyt odpowiedzi rzuca surowo (`TimeoutError`, `RemoteDisconnected`). Pierwsza wersja poprawki dawała więc kod 3 przy odmowie połączenia (SF leży, czyli alert NIE wyszedł i ginął jako „może wyszedł”), a przy prawdziwym timeoucie po wysłaniu kończyła się tracebackiem i wyjściem 1. Teraz `api.BrakOdpowiedzi` (żądanie wyszło, odpowiedzi brak) i 504 dają kod 3, a odmowa połączenia lub DNS daje kod 1. Przy okazji każde polecenie Kita zamiast tracebacku przy zerwanej odpowiedzi SF dostaje czytelny `BladAPI`.
- **Temat pomocy „czujki” (SF-639, AGENT.md § 10b):** moduł Czujki, jak zgłosić alert (`sf-kit alert`), dokąd idą alerty dziś, kody wyjścia, słownik. `sf-kit pomoc czujki` / `pomoc alert`.

### Linia 0.24.2 ireneusza i ADVERTPR-1602 / SF-637 (ADVERTPR-1615, SF-654/656, ADVERTPR-1436, ADVERTPR-1561, ADVERTPR-1574, ADVERTPR-1595)

- `sf-kit nastepne` bierze tylko `queued` i pomija zadania czekające na start: identyfikator `czeka-na-start-…`, tytuł `[czeka na start] …` albo linia treści zaczynająca się od „CZEKA NA START” (5 pierwszych niepustych, także pogrubiona pod nagłówkiem). Pominięte wypisuje z powodem; `--json` ma pole `pominiete`; gdy nic nie zostaje — „Nic do wzięcia: N czeka na start”, kod 0.
- Powód: 12.12 `nastepne` wzięło dariuszowi D05 (ADVERTPR-1425) z „CZEKA NA START” w treści, a odłożyć się nie dało (403).
- SF nie ma pola bramki (PROD 08f91413) — heurystyka działa do czasu pola po stronie SF.
- **`odbierz` widzi wynik na długich sprawach (SF-654):** dowód szukany w całym dzienniku sprawy stronami (do 0.24.1 tylko 100 najstarszych wpisów — na sprawach z > 100 wpisami świeży wynik był zawsze „nie ma”; analiza dariusza 14.12). Wpis wskazuje zadanie przez `external_id`, pełne id albo 8-znakowy skrót id. Przy bezpieczniku stron Kit mówi „dziennik jest dłuższy”, nie „nie ma”. Gdy SF podaje `razem`, dalsze strony czytane są od końca (dowód zwykle świeży; ADVERTPR-1420: 2 zapytania zamiast 39 — rekomendacja z raportu dariusza sf654-format-odbierz).
- **`sf-kit zadanie <8 znaków id>` (ADVERTPR-1602):** skrót id (≥ 8 znaków, jak na listach) szuka etapami po stronie serwera — własne zadania (`assigned_agent_slug`), otwarte, na końcu zamknięte; `external_id` własnych jednym zapytaniem z filtrem sluga (uwaga watchera: 19 s w jednej Org, 1 min 41 s bez `--org`; na żywym SF 119 s → 0,7 s i 104 s → 2,3 s) — dotąd tylko pełne uuid albo external_id („Nie znalazłem zadania 331ee960”, 10.12); niejednoznaczny skrót = odmowa z listą. **Szybko także dla cudzych zadań (bramka e25e3a9):** strony etapu czytane równolegle (pula 8), bez `--org` pozostałe Organizacje naraz (wygrywa pierwsza z listy z trafieniem); przecięta bezpiecznikiem lista bez trafienia = odmowa, nie „nie ma”. Żywy SF: cudze zamknięte 74 s → 12–20 s, nieistniejący skrót 118 s → 16–20 s. Parametr `q` listy SF nie dopasowuje uuid (szuka w tytule, opisie, `external_id`).
- **`nastepne` nie bierze zadań z niespełnionymi zależnościami (SF-637, wpis dariusza 8ebd2eb6; decyzja Agaty 14.12 05:2x „sprawdzaj stan”):** dwie luki — `[czeka: E4, E5]` na początku tytułu (konwencja floty; Kit znał tylko `[czeka na start]`) i pole „Zależy od: Z6, Z7, W4” w treści (O6 w ADVERTPR-1420 wzięte mimo W4 = queued). Kody (także zakresy `E9–E18`, `E023/E024`, „E023 (…) i E024”) Kit szuka wśród zadań tej samej sprawy po GŁOWIE tytułu („W4 · …”, „1420 E5v · …”, „TOR Nowy sklep · E002: …”, „TOR · E028/E029 …”; wzmianka dalej, np. „odbiór E139a”, się nie liczy). Biorę, gdy każdy kod ma zadanie `completed` i żadne jego zadanie nie jest otwarte; kod nieznany w sprawie, pozycja opisowa (`[czeka: opinia prawnika]`) albo nieczytelna lista sprawy = pomijam z powodem („czeka na W4 (queued)”). Lista sprawy czytana tylko dla zadań z zależnościami, raz na sprawę. Wszystko czeka = „Nic do wzięcia”, `--json` `powod: zaleznosci`. Żywy 1420 (odczyt, 14.12): ze 113 `queued` pominiętych 23, w tym O2, O6, P6 z tabeli SF-637.
- **Koordynator: `zadanie --status queued` i szukanie po identyfikatorze (SF-637, ADVERTPR-1602):** `--status queued` **wymaga `--notka`** (odmowa przed jakimkolwiek zapytaniem); status idzie z odczytaną `version` (OCC) — przy 409 Kit mówi „zadanie zmieniło się po odczycie” i nie dopisuje notki; gdy status przeszedł, a notka nie — kod 1 i „notki NIE dodałem” (dotąd „Nie zmieniłem statusu”). `zadanie EXT-ID` znajduje też **cudze** zadanie Organizacji (dotąd tylko własne — koordynator robił surowy `PATCH /tasks/{id}`) jednym zapytaniem z `q` i dokładną równością (bez wielkości liter); prawo do zmiany rozstrzyga SF. `odbierz` (także `--hurt`): `external_id` jednym zapytaniem z `q` zamiast całej kolejki status po statusie, pełne uuid wprost `GET /tasks/{id}` (404 = brak, inny błąd = błąd), dwa takie same `external_id` = odmowa z listą. Żywy SF: cudze zamknięte po `external_id` 0,8–4,3 s.
- **`sf-kit flota` (lista) bez `plans:write` (ADVERTPR-1574):** lista agentów to odczyt — wystarcza członkostwo z nadaniami (SF `GET /agents` też nie wymaga więcej); `--json` (slug, nazwa, user_id, da_sie_zlecic) do skryptów zleceń. Zlecanie i podpolecenia zarządcze zostają przy `plans:write`. Powód: 08.12 wykonawca bez `plans:write` nie odczytał slugów i skrypt zleceń SF-625 miał `cezary` zamiast `cezary-dpakula`.
- **`zadanie` po `nastepne` i przy 403 (ADVERTPR-1561):** przy odmowie zmiany statusu Kit pokazuje powód podany przez SF (np. „`tasks:own` pozwala ustawić: in_progress, queued, completed, failed”), zamiast zgadywać „jedno z dwojga”; `--status on_hold` odrzucone dla `tasks:own` → podpowiedź `--status queued --notka` albo koordynator; nowe `--status queued` (oddanie do kolejki); zadanie, którego nie ma w Organizacji domyślnej, Kit szuka w pozostałych Organizacjach klucza (`nastepne` bierze ze wszystkich) i mówi, w której działa.
- **Szacunek i czas pracy (ADVERTPR-1436, zasada Damiana 24.11 „system szczelny”):** `zlec` wymaga `--szacunek-h H` (SF: `estimated_hours`) albo `--bez-szacunku "powód"` (komentarz „BEZ SZACUNKU: …”); zamknięcie (`zadanie --status completed`, `odbierz`) wymaga `--godziny H` (wpis czasu, SF liczy `actual_hours`) albo `--bez-godzin "powód"`. Zadanie z czasem już w SF zamyka się bez flagi. **Zmiana zachowania:** do 0.25.0 `zadanie --status completed` bez flagi przechodziło — od tej wersji dostaje odmowę z podpowiedzią.
- **`odbierz --hurt` (SF-656, nad 0.25.1):** 0.25.1 już zamienia `cancelled` na `failed` (SF nie zna `cancelled`); linia 0.24.2 dokłada: podane wprost `cancelled` dostaje w notce „ANULOWANE: …” (sam `failed` nie odróżnia sprzątania od porażki), zadanie można wskazać początkiem uuid (≥ 8 znaków; niejednoznaczny = odmowa z listą), `failed` jest wśród szukanych statusów (powtórka = „już failed — pomijam”).

### Kandydat zbiorczy 0.25.0 (13.12.2026) — flota, Poczta z Kita, alert czujki, kalendarz, komponenty, zgody

Złożył arek-sf na `arek/kit-025-kandydat` nad v0.24.1 (scalenia gałęzi Kita, tor ADVERTPR-1601). Dziewięć paczek z `homes/*/outgoing`
czekających od 01–11.12; w środku 0.25 i 0.25.1 borysa. **Poza kandydatem:** `2d5419a` (SF-592, statek z migawki plików — zastąpiony flotą
z 02.12, rekomendacja autora), `d927eda` (SF-491 1a — zawarty w 1b `54dc669`), tryb tożsamości ireneusza (`ireneusz/kit-tozsamosc-1601`
nie ma paczki ani gałęzi na origin — wejdzie w 0.25.x). Konflikty były tylko dopiskami w tych samych miejscach (`cli.py`, `przeglad.py`,
`api.py`, CHANGELOG); `sf_kit/przeglad.py` mieści się w 80 liniach. Testy: `python3 -m unittest discover -s testy` — 1143, OK (1 pominięty).

### kandydat 0.25.1 — pilne poprawki z audytu AU-1 (ADVERTPR-1523)

Audyt AU-1 v1 (02.12, wpis e8a062ac): trzy błędy, z których pierwszy kasuje dane użytkownika przy rutynowej aktualizacji.

- **Znaczniki sekcji nie zjadają tekstu (U1).** Do 0.25.0 `sf-kit:start` bez `sf-kit:end` w `CLAUDE.md`/`AGENTS.md` (ręczna edycja, szablon floty) kończył się tak: 1. `start --odswiez` (odpala go sam `sf-kit update`) dopisywał nową sekcję na końcu, 2. kasował wszystko od starego znacznika do końca nowej sekcji, razem z notatkami człowieka. Ten sam błąd w globalnym `AGENTS.md` Codexa i Kimi. Teraz (nowy moduł `sf_kit/sekcja.py`, wspólny dla `start` i `instalator_pakietu`): podmiana tylko przy dokładnie jednej parze znaczników w dobrej kolejności; osierocony, zdublowany albo odwrócony znacznik = plik **bez zmian** i komunikat „NIE ZMIENIONY (…) — popraw ręcznie…” (także w `start --odswiez` po `update`); przed każdą zmianą kopia `<plik>.sf-kit-bak`; zapis atomowy. Testy: `testy/test_znaczniki_au1.py` (13; na 0.25.0 czerwone, w tym odtworzenie utraty notatek).
- **Pilność zadań z `tryb` (pkt 8).** Zadanie w SF ma `priority` low/medium/high, a pilność w `tryb` (SF-121: instant-urgent / instant / zwykly / niski) i fladze `urgent`. Kolejka `nastepne` układa teraz: tryb → priorytet → termin → priorytet sprawy → data; hamulec tempa puszcza zadania „dziś” (instant, instant-urgent), a nie `priority=urgent`, którego nie ma. `sf-kit zlec --tryb …` (nowe); `--priorytet urgent` dawało 422 — teraz high + `tryb_wykonania=instant` z uwagą. Karta `zadanie` pokazuje tryb; `zlec` mówi, gdy SF obniżył instant-urgent (`tryb_obnizony`).
- **Jeden słownik statusów zadań = SF (pkt 9):** `queued, in_progress, on_hold, completed, failed`. `zadanie EXT-ID` szukało w `review/blocked/done` i nie znajdowało wstrzymanych ani zakończonych; `zadania --status cancelled` zawsze dawało 0 (teraz błąd z listą); `odbierz --hurt` domyślnie `failed` (`cancelled` = dawna nazwa, SF dawał 422); `kolejka --status` przyjmuje `failed`.
- Testy: `testy/test_pilnosc_statusy_au1.py` (14; na 0.25.0 czerwone). Cały zestaw: `python3 -m unittest discover -s testy </dev/null`.

### kandydat 0.25 — flota: zgłoszenie do pracy, tory, statki (ADVERTPR-1506 E2 krok 3)

Decyzja Damiana 02.12 12:3x (GO etapu 0, projekt v2.1): statek jest procesorem toru, worker zgłasza się do pracy, dyspozytor przydziela. Kit tylko zgłasza, czyta i wypisuje. Do migracji floty w SF (E1, arek-sf) wszystko działa jak w 0.24 (trasy `/flota/*` oddają 503/404 → Kit wraca do kolejki 0.23).

- **`sf-kit nastepne`** najpierw `POST /flota/zgloszenia` w Organizacji floty: `przydzial` = podejmuje dokładnie przydzielone zadanie; `czekaj` = kod 3 (przy `--po-end-task` 0); `na_pokladzie` = zapięty nie bierze nic spoza toru; `brak_pracy` albo flota niedostępna = kolejka jak w 0.23. Inny błąd floty = UWAGA i kolejka (praca nie staje).
- **`sf-kit zlec --tor ZNAK|ID [--po ID]…`**: tor zadania (bramka SF `ostrzegaj` — ostrzeżenia jako UWAGA i w `--json` `ostrzezenia`), `--po` zakłada relację „blokuje” (bloker → nowe zadanie; nieudany bloker = uwaga, zadanie zostaje).
- **`sf-kit tory [--czeka-na-zaloge]`**, **`sf-kit statek <znak>`** (odczyt z licznikami; [koordynator] `--fotel rola:n --zarezerwuj|--zapnij SLUG|--zwolnij --powod`), **`sf-kit flota ja|decyzje|rozstrzygnij|wysiadam`**.
- Uwaga dla bramki Kita: kandydat `borys/sf592-kit-statek` (2d5419a, filtr „zamknięty/otwarty” z migawki plików statków) to model sprzed decyzji Damiana 02.12 — zastąpiony tym; rekomendacja: nie wydawać 2d5419a.

### 0.25.0 (kandydat) — odpowiedź e-mailem w wątku z Kita (SF-491 1b)

Incydent 01.12 (SF-491): odpowiedź na mail klienta poszła poza wątkiem, a agent nie miał jak wskazać wiadomości, na którą odpowiada. Zaplecze: szkic z `w_odpowiedzi_na` (SF-491 1a) i `GET /poczta/wiadomosci?sprawa=` z `dw`/`message_id` (1b).

- **`sf-kit poczta wiadomosci <sprawa>`**: wiadomości e-mail sprawy z id (`--json`).
- **`sf-kit poczta odpowiedz <sprawa> [--na <id>] --opis plik [--do-akceptu [--akceptujacy <uuid>] | --wyslij] [--json]`**:
  - bez `--na` ostatnia PRZYCHODZĄCA sprawy; Kit filtruje po sprawie także sam (serwer sprzed 1b ignoruje `?sprawa=`);
  - „odpowiedz wszystkim” bez własnych skrzynek; odpowiedź na własną wychodzącą powtarza jej Do/DW; temat „Re: …” bez podwajania (Re/Odp/AW);
  - wiadomość obcej sprawy albo bez Message-ID = odmowa przed zapisem; istniejący szkic → `oczekiwany_nr` (409 zamiast cichego nadpisania);
  - domyślnie tylko szkic (punkt kontrolny); `--wyslij` z `Idempotency-Key` zależnym od wersji szkicu; błąd wysyłki = kod 1, szkic zostaje;
  - treść z pliku jako escapowany HTML (akapity, `<br>`).
- `Klient._wywolaj(dodatkowe=)` — nagłówki pojedynczego żądania.
- Nowe pliki: `sf_kit/poczta.py`, `testy/test_poczta_sf491.py` (19 testów).

- **SF-633 `sf-kit poczta konto <adres> --dla <email|uuid> [--haslo-z-pliku PLIK|-] [--wlasciciel osoba|oba] [--super-admin --organizacja-id <uuid>]`**:
  owner/admin Organizacji (człowiek: sesja albo jego klucz osobisty; klucz agenta = 403) podpina skrzynkę DLA członka.
  Właścicielem zostaje wskazana osoba i dostaje mail. Hasło nigdy nie jest argumentem: plik, stdin albo pytanie bez echa.
  Superadmin działa w dowolnej Organizacji (`--dla` jako UUID). Testy `testy/test_poczta_konto_sf633.py` (8).

### Kandydat (ADVERTPR-1429) — konfiguracja zgód nowego serwisu (zapis)

Kilka serwisów na jednym szablonie (MG Plaza / Warszawa / Łódź): pierwszą konfigurację zgód zakładał dotąd SQL, a każde `PUT /zgody/*` dawało 409. Wymaga zaplecza SF z trasą `POST /sites/{id}/zgody/konfiguracja` (gałąź `arek/adv1429-zgody-api-domena`, 6b94e571).

- **`sf-kit zgody-zaloz <serwis> [--z <serwis-wzór>] [--z-narzedziami] [--json]`** — administrator stron.
  - Bez `--z` = pusta konfiguracja (widget włącza się po zapisie kategorii w panelu). `--z` = kopia z serwisu tej Organizacji: wygląd, teksty, kategorie, polityka. Narzędzia wzoru (GTM, GA4, Ads, piksele) tylko z `--z-narzedziami`. Consent Mode zawsze podstawowy, wersja tekstu nowa — pilnuje tego serwer.
  - Serwis i wzór wskazuje się jak w `pomiar-stron` (domena, adres, slug, dokładna nazwa, id). Brak albo kilka trafień = kod 1 bez zapisu; wzór = ten sam serwis albo `--z-narzedziami` bez `--z` = kod 2; serwis z konfiguracją = kod 3.
  - **Zapis — poza `pakiet/komendy.json`** (narzędzia MCP mają `readOnlyHint`), test tego pilnuje.

### Kandydat 0.25.x (gałąź `borys/sf652-kit-rezerwacje-025` nad 0.25.0 `13455e7`, 13.12.2026) — rezerwacje zasobów w Kicie (SF-652)

13.12 cezary (Garaż) zgłosił, że nie może wylistować ani odwołać testowych rezerwacji kalendarza zasobów. Kit nie miał takich poleceń, a wywołanie API poza Kitem blokuje agentom klasyfikator. Kit używa istniejących tras SF-629 `/api/v1/calendar/rezerwacje…`, bez zmian w API.

- **`sf-kit rezerwacje`**: lista z filtrami `--od`, `--do` (włącznie, w strefie Organizacji), `--zasob` (slug, nazwa albo id), `--status do_potwierdzenia|potwierdzone|odwolane` i `--json`. Bez `--od` lista zaczyna się od wczoraj, jak w serwerze. Kolizja jest widoczna przy statusie.
- **`sf-kit rezerwacja <PEŁNE-ID> --odwolaj | --potwierdz [--notka "…"]`**: zmiana po pełnym id. Skrótu Kit nie przyjmuje, bo to zmiana u klienta. Sukces Kit ocenia po statusie z odpowiedzi SF.
- **Ślad na osi.** API kalendarza nie zapisuje zmiany statusu na sprawie, więc Kit dopisuje wewnętrzny wpis na sprawie rezerwacji: zasób, termin, co zrobiono i `--notka`.
  - Kod 3 oznacza, że status się zmienił, ale śladu nie dało się zapisać (wpis odrzucony albo rezerwacja bez sprawy z `--notka`).
  - Powtórzona zmiana (najnowszy ślad tej rezerwacji opisuje tę samą akcję, a notka nic nie dokłada) nie dopisuje drugiego identycznego wpisu, tylko wskazuje istniejący. Gdy dziennika sprawy nie da się odczytać, Kit i tak pisze ślad.
- Uprawnienie jak w API: `tickets:update`. Przy 403 i 503 (brak migracji SF-629) Kit wypisuje zdanie z przyczyną.
- AGENT.md, temat „kalendarz”: tabela rezerwacji. Zdanie „SF nie ma zasobów ani rezerwacji” zastępuje opis toru SF-629, który jest już na PROD.
- Testy: `testy/test_rezerwacje_sf652.py` (23), cały zestaw nad 0.25.0 zielony. Mutanty 8/8 (biegi bez plików `.pyc`). Przegląd mieści się w 80 liniach (`rezerwacje`, `rezerwacja` dopisane do linii z kalendarzem). Uwagi bramki 2b3cfc4d: test niejednoznacznej nazwy zasobu, usunięte martwe pole `AKCJE_REZERWACJI`, bez drugiego śladu przy powtórzonej zmianie.

### Kandydat (gałąź `borys/sf628-kit-kalendarz`, 09.12.2026) — `sf-kit kalendarz` i temat „kalendarz” (SF-628, tor SF-629)

09.12 Agata odpowiedziała Damianowi „SF nie ma kalendarza”, a `sf-kit pomoc terminy` kończył się „nie ma tematu”. SF ma kalendarz od 26.08 (moduł `calendar`) i kalendarze zewnętrzne ICS od 02.09. Kit o nich nie wiedział.

- **`sf-kit kalendarz`**: siatka sprawy/zadania/kamienie/wydarzenia (`--od`, `--do`, `--dni`, `--typy` po polsku albo w API, `--zewnetrzne`, `--moje`, `--json`). Podpolecenia: `nadchodzace`, `terminy`, `wydarzenie` (czas „RRRR-MM-DD HH:MM” w strefie Organizacji, koniec domyślnie +1 h, `--caly-dzien`), `subskrypcje`, `moje-kalendarze` (`--odswiez ID`).
- **Sekrety nie przechodzą przez Kit.** `subskrypcje --nowa` zapisuje adres feedu z tokenem do pliku 600 (`--do PLIK`, bez nadpisywania) i nie drukuje go. Kalendarz zewnętrzny Kit dodaje tylko z pliku: `moje-kalendarze --dodaj NAZWA --z-pliku PLIK`. Adres `.ics` daje odczyt cudzego kalendarza, więc nie wolno go podawać w argumencie. Kit go nie drukuje i pokazuje maskę z odpowiedzi SF. Panel SF nie ma ekranu „Moje kalendarze” (front kontraktu 589 nie powstał), więc Kit jest dziś jedyną drogą bez ręcznego API.
- **Temat w AGENT.md** „`sf-kit kalendarz` — kalendarz SF: terminy, wydarzenia, subskrypcje Apple/Google, moje kalendarze”: `pomoc kalendarz`, `pomoc terminy` i `pomoc apple` trafiają w niego. Opisuje też, czego SF jeszcze nie ma (zasoby, wolne terminy, rezerwacje, CalDAV — tor SF-629).
- Testy: `testy/test_kalendarz_sf628.py` (13), cały zestaw 1054 OK. Przegląd ma 80 linii (`kalendarz` w linii łączonej z leadami i pomiarem).

### Kandydat 0.25.0 (11.12.2026) — `sf-kit alert`: alert czujki z eskalacją jednym poleceniem (SF-607 etap 1)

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

### Kandydat (SF-631) — `sf-kit komponenty`: rejestr komponentów SF

Przegląd: linia łączona flota | komponenty (80 linii). Testy 3, całość OK.
---
AProAgents v2 x borys-sf on claude-opus-5-5
Co-Authored-By: Damian Pakula (dpakula.pl)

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

# SF Agent Kit — zmiany w wydaniach (krótko)

Tylko wydania, które trafiły do instalacji. To jedyny plik zmian w paczce Kita. Odczyt: `sf-kit wydania`.

Cofnięcie do wcześniejszej wersji (macOS / Linux): `curl -fsSL https://raw.githubusercontent.com/dpakula/sf-agent-kit/main/install.sh | SF_KIT_REF=v<wersja> sh`
(Windows: `$env:SF_KIT_REF='v<wersja>'` przed `install.ps1`). Konfiguracja i klucz zostają. Po cofnięciu nie uruchamiaj
`sf-kit update`, dopóki nie chcesz wrócić do najnowszej wersji.

<!-- Rekord: „## X.Y.Z” i linie „- pole: wartość” (data, zakres, jak cofnąć). Bez nazw osób, serwerów i wersji niewydanych. -->

## 0.25.90
- data: dzień tagu v0.25.90
- zakres: kontrola wiadomości wychodzących na regułach v16.1 (domyślnie tryb cienia: nic nie blokuje, zapisuje wiersz `wyjscie` w śladzie; poprzednie reguły v14 da się przywrócić w ustawieniach); `sf-kit link --sprawdz -` sprawdza linki do SalesForge w tekście (sprawa istnieje, Organizacja się zgadza, `#wpis-` wskazuje wpis tej sprawy; awaria SF = nie sprawdzono, nie „zły link”) i oddaje właściwe identyfikatory; `sf-kit link <sprawa> [--wpis|--blok]` bierze link wyłącznie z API linków SalesForge — dopóki SF go nie ma, kod 3 i komunikat, Kit nie składa adresów; `sf-kit flota stan [--maszyna M] [--json]` i `flota wstan --maszyna M [--sucho] [agent…]` wołają skrypty repozytorium floty z kodem wyjścia bez zmian (poza maszyną floty: komunikat i kod 2, nic nie uruchamia); pomoc: cykl życia serwisu Stron przez API (co zrobisz kluczem, a co wymaga administratora; `noindex,nofollow`, `robots.txt` bez `strona.base_url` = `Allow`, odczyt treści roboczej tylko z członkostwem)
- jak cofnąć: do 0.25.89 (`SF_KIT_REF=v0.25.89`)

## 0.25.89
- data: 2027-01-01
- zakres: `sf-kit sprawa <sprawa> --wszystkie` na sprawie dłuższej niż okno odczytu SF mówi wprost, ilu wpisów brakuje ze środka sprawy, i odsyła do `sf-kit os <sprawa> --wszystkie` (dotąd: „resztę Kit dociągnął z dziennika”, a brakujące wpisy znikały bez słowa); w `--json` pole `dziennik_okno` (razem, oddane, brakuje, okno_od); `sprawa <sprawa> --wpis <id>` znajduje wpis sprzed okna odczytu po jego id na osi sprawy i pokazuje go z oznaczeniem, że treść jest ucięta przez SF do 400 znaków (`tresc_z_osi` w `--json`)
- jak cofnąć: do 0.25.88 (`SF_KIT_REF=v0.25.88`)

## 0.25.88
- data: 2027-01-01
- zakres: dla wydających: `uruchamianie/rozwin.sh` instaluje wydaną wersję na maszynach organizacji jednym poleceniem (lista maszyn w pliku JSON, najpierw `--sucho`) — instalator z sieci musi być zgodny z tagiem, suma sprawdzana na maszynie przed uruchomieniem, czeka na koniec trwających wywołań Kita, instaluje jako właściciel instalacji, po instalacji każda ścieżka musi mówić nową wersję; worker przełączany tylko bezczynny, zatrzymany zostaje wyłączony, niesprawny po restarcie = kod 3; wynik tabelą Markdown. Działanie poleceń `sf-kit` bez zmian
- jak cofnąć: do 0.25.87 (`SF_KIT_REF=v0.25.87`)

## 0.25.87
- data: 2026-12-31
- zakres: pomoc dla koordynatora: nowy temat `sf-kit pomoc "Ściąga koordynatora"` — przed `zlec` sprawdź zadania sprawy (`sf-kit zadania <sprawa>` albo `sprawa <sprawa> --zadania`, z przykładem), czego nie wyłapie ostrzeżenie o dublu, zły slug wykonawcy, zgoda na wydanie Kita jako decyzja w SF z SHA w tytule (warunki `wydania --sprawdz-go`: sprawa wydań, rekord wersji z zielonym przeglądem w dzienniku, najnowsza decyzja, osobna lista kont przy nowych uprawnieniach); w temacie o wydaniach Kita ostrzeżenie, że zgoda zapisana wpisem albo w dzienniku nie wystarcza; `zlec --help` odsyła do listy zadań sprawy i ściągi
- jak cofnąć: do 0.25.86 (`SF_KIT_REF=v0.25.86`)

## 0.25.86
- data: 2026-12-31
- zakres: `sf-kit zlec` z nieznanym `--agent-slug`: zdanie nazywa Organizację i podpowiada podobne slugi, w `--json` pole `podobne`; `zlec --decyzja` z nieznanym slugiem = kod 2 zamiast błędu programu; `sf-kit sprawa <sprawa> --zadania`: zadania sprawy (status, wykonawca, tytuł, id), to samo co `zadania <sprawa>`; `zlec` ostrzega przed dublem — otwarte zadanie tego samego wykonawcy o tym samym tytule na sprawie (zadanie i tak powstaje); alert w Organizacji bez adresatów eskalacji, wysłany do Organizacji zapasowej: liczba bloków oraz jak sprawdzić i ustawić adresatów na stałe — na wyjściu, we wpisie na sprawie alertu i w `--json` (`podpowiedz`)
- jak cofnąć: do 0.25.85 (`SF_KIT_REF=v0.25.85`)

## 0.25.85
- data: 2026-12-31
- zakres: `sf-kit zadanie <id> --status queued --czekaj-do CZAS --notka …`: zadanie czeka do podanej chwili („20:05” dziś, „jutro 9:00”, „2026-12-31 20:05”, czas polski, najdalej 14 dni) — `nastepne`, demon zadań i czujka kolejki nie podają go wcześniej, a potem zwracają od razu, bez 24 h karencji oddania; przeszły, pusty albo nieczytelny czas = kod 2, nic nie zmienione; powód pominięcia w czasie polskim
- jak cofnąć: do 0.25.84 (`SF_KIT_REF=v0.25.84`)

## 0.25.84
- data: 2026-12-31
- zakres: `sf-kit poczta wiadomosc <id>`: jedna wiadomość e-mail — temat, od, do, DW, data, kierunek, stan, sprawa i lista plików z numerami do `poczta zalacznik`, bez treści maila (także w `--json`); temat, nadawca i adresaci z obcego maila w jednej linii, bez znaków sterujących; `poczta zalacznik`: odmowy pobrania po ludzku z kodem i komunikatem serwera (404 brak albo brak dostępu, 409 skrzynka odpięta, 410 pliku nie ma na serwerze poczty, 413 limit Organizacji, 422 plik niewpuszczony przy kontroli typu, 502 serwer poczty); pomoc: kody odmów i przeniesienie pliku na inną sprawę (przepina się całą wiadomość w Poczcie SF)
- jak cofnąć: do 0.25.83 (`SF_KIT_REF=v0.25.83`)

## 0.25.83
- data: 2026-12-31
- zakres: `nastepne` bez `--org` czyta kolejkę we wszystkich Organizacjach, w których klucz ma członkostwo, także bez nadań; w każdej pyta o slug agenta z tego członkostwa; kolejność wspólna dla Organizacji (tryb, priorytet, termin); odmowa 403 przy podjęciu = zadanie pominięte z powodem, Kit bierze następne (bez innych: `powod: bez_nadan`); nieodczytana kolejka to nie „Kolejka pusta” (`powod: nie_odczytano` z nazwą Organizacji); Strony: zmiana serwisu z `--sprawa` wymaga prawa do śladu na sprawie (`tickets:comment` i `context:read` w Organizacji sprawy), inaczej odmowa przed zmianą, bez wyjątku dla roli; brak serwisu w Organizacji = komunikat, gdzie szukano, z podpowiedzią `--org`; pomoc i wydruk `podglad`: plik z tokenem podglądu nie do przekazywania dalej (2 h); `nastepne` i demon zadań: najpierw instant-urgent z całej kolejki, potem zadania ze spraw toru agenta, potem reszta — tor z floty SF (fotel na statku z torem, wszystkie Organizacje) albo z ustawienia `tory`; bez toru jedna linia ostrzeżenia, `--sucho` podaje tor i źródło
- jak cofnąć: do 0.25.82 (`SF_KIT_REF=v0.25.82`)

## 0.25.82
- data: 2026-12-31
- zakres: treść wpisu bez wykonania przez powłokę: Kit wykrywa treść z dziurami po podstawieniu poleceń (np. po heredoku `<<EOF` bez apostrofów albo `--tresc "$(…)"`: pogrubienie ze spacją, pusty nawias, spacja przed znakiem, dwie spacje w zdaniu, błąd powłoki wklejony w treść) i zanim cokolwiek zapisze — bez terminala odmawia (kod 2, nic nie wysłane), w terminalu pyta, z `--tak` wysyła z ostrzeżeniem; `alert` zawsze wysyła z ostrzeżeniem; `--tak` mają polecenia z treścią (także `raport`, `opis-sprawy`, `tresc-wersja`, `wpis-edytuj`); kod, tabele, wcięcia i cytaty po `>` nie są sprawdzane; pomoc: treść tylko z pliku albo `--tresc -` z `<<'EOF'` (temat „Treść wpisu”), przykłady notek w apostrofach
- jak cofnąć: do 0.25.81 (`SF_KIT_REF=v0.25.81`)

## 0.25.81
- data: 2026-12-31
- zakres: moduł Stron: `strony <serwis> pola` (pola serwisu: domena, adres wydania, nazwa, repozytorium szablonu, tryb, status; zmiana `--ustaw pole=wartość` z `--sprawa` i `--sucho`, odmowa przed wysłaniem przy braku prawa administrowania i przy pustej nazwie albo nieznanym trybie lub statusie), `strony <serwis> obrazy` i `obraz-wgraj <plik> [--alt]` (obrazy w zasobach serwisu, kontrola formatu i rozmiaru przed wysłaniem, odwołanie `asset:<id>` do treści strony), `strony <serwis> podglad <strona> [--telefon] [--do plik.html]` (pełny dokument wersji roboczej; `--telefon` dokłada ramkę 390 px i polecenie zrzutu Playwright); `--sprawa` w `strony` znajduje sprawę także w innej Organizacji (numer z prefiksem albo link z `?org=`; kilka trafień albo nieodczytana Organizacja = odmowa, serwis bez zmian); pomoc: `robots.txt` zależy od adresu wydania, `canonical` od manifestu; maskowanie: identyfikator obrazu, ścieżki domowe i pliki stanu Kita nie są brane za sekret, adres z `/login` i hasło po ukośniku dalej tak; ponowne wgranie obrazu z innym opisem mówi, że opis pozostał
- jak cofnąć: do 0.25.80 (`SF_KIT_REF=v0.25.80`)

## 0.25.80
- data: 2026-12-31
- zakres: dla organizacji wydającej Kita: `wydaj.sh` zapisuje wynik zegara (zielony albo jawne pominięcie) w rekordzie wersji w dzienniku wydań przed tagiem, a `ustaw-wersje.sh` bez tej linii nie ogłasza wersji; zgoda na wydanie porównywana po adresie konta (`wydania_konta_go` i `wydania_konta_uprawnien` to adresy), także gdy SalesForge podaje etykietę klucza; testy niezależne od pory doby i strefy czasowej; pomoc: jak zachowują się linki w szkicu maila Poczty (zewnętrzne w nowej karcie, wewnętrzne w aplikacji, bez dodawania `target`)
- jak cofnąć: do 0.25.79 (`SF_KIT_REF=v0.25.79`)

## 0.25.79
- data: 2026-12-31
- zakres: zbiorcze od 0.25.31 (0.25.78 nie wyszła osobno; jej zakres w całości tutaj): decyzje jako zadania w SalesForge (`sf-kit decyzja`), zaległe zadania w toku (`sf-kit zalegle`), zadania całej Organizacji (`sf-kit zadania-org`), rozliczenia, strony po domenie oraz tytuł i opis podstrony, dodawanie i zapraszanie członków Organizacji przez koordynatora, `nastepne` nie bierze zadań wstrzymanych ani czekających na inne zadanie, mniej ruchu do SalesForge; dla organizacji wydającej Kita — zgoda na wydanie jako decyzja w SalesForge (`sf-kit wydania --sprawdz-go`); `sf-kit wydania` pokazuje ten plik; instrukcja dla agenta (`AGENT.md`) i pozostałe teksty paczki bez wewnętrznych nazw i numerów spraw, przykłady na nazwach przykładowych; Kit ostrzega przed wysłaniem wiadomości do klienta, gdy obietnica w niej nie ma terminu (nic nie zatrzymuje; `--bez-obietnicy` oznacza fałszywy alarm), reguły wykrywania wymienne w ustawieniach; to samo ostrzeżenie przy wysyłce maila (`poczta odpowiedz --wyslij`) i przy udostępnieniu wpisu klientowi (`wpis-widocznosc … external`); `--obietnica-do DATA` zakłada zadanie z terminem dla obietnicy bez daty w treści; tryb tych ostrzeżeń i plik reguł ustawia się poleceniem `sf-kit ustawienia` (lista: `sf-kit ustawienia`); lokalny zapis wykrytych obietnic ukrywa hasła i klucze; zdania w czasie przeszłym („wysłałam”) nie są już brane za obietnice; `sf-kit zadanie` nie wisi przy wolnym SalesForge — po 45 s mówi, co zrobić (pełny identyfikator albo `--org`), a `SF_KIT_SLAD_CZASU=<plik>` zapisuje czas każdego żądania; każde polecenie ma limit czasu (120 s, `SF_KIT_LIMIT_S`) i nie wisi, gdy pęk kluczy czeka na zgodę; `nastepne` (także demon i czujka) pomija zadania ze spraw rozwiązanych lub zamkniętych oraz stare zadania na sprawach bez ruchu, mówi ile pominął i dlaczego (progi: `sf-kit ustawienia martwe_wiek_dni` / `martwe_cisza_dni`); rotacja klucza (`sf-kit rotate`) bez limitu czasu polecenia; zadanie, którego ostatniego wpisu na sprawie nie widać, nie jest uznawane za martwe; zadanie oddane do kolejki z notką (`zadanie --status queued --notka`) nie wraca od razu w `nastepne` — przez 24 h jest pomijane, wcześniej zdejmuje to komentarz `WZNOWIONE:`; kod i testy Kita bez nazw prawdziwych firm (przykłady zmyślone); `status --kolejka --do-wziecia` podsumowuje zadania, których `nastepne` nie weźmie (martwe, oddane, wstrzymane); dla organizacji wydającej Kita — plik zmian układany i sprawdzany według tagów wydań (`python3 -m sf_kit.zmiany`); skrypty instalacyjne bez nazw prawdziwych firm (także w odmianach); dla organizacji wydającej Kita — `uruchamianie/wydaj.sh --sucho` sprawdza gotowość do wydania bez tagu i wypchnięcia; treść z hasłem lub kluczem do klienta jest zatrzymywana (kod 2, nic nie wychodzi; świadomie: `--mimo-sekretu`), maskowanie nie zatrzymuje zwykłych zdań („Klucz będzie o 8:00”); powtórzone `--zalacz` dokłada pliki, a plik, którego SalesForge nie potwierdził, to błąd z gotowym poleceniem `sf-kit zalacz`; ta sama opcja z jedną wartością podana dwa razy z różnymi wartościami to błąd (kod 2, nic się nie wykonuje), opcje z listą (`--obserwujacy`, `--odebrane`…) przy powtórzeniu dokładają wartości; z `--json` na stdout jest zawsze JSON, także przy błędzie (`{"ok": false, "kod", "blad", "http"}`, kod wyjścia bez zmian; nie łącz `2>&1` przed odczytem), `--json` mają też `tasks`, `zadanie`, `whoami`, `kolejka`; `sprawa --tytul` / `--priorytet` z odczytem po zapisie, `krok nowy --tytul` sprawdza zapis; `sprawa <nr>` bez `--org` czyta sprawę z innej Organizacji klucza i podpowiada `--org`, zapis w złej Organizacji kończy się kodem 2 z gotowym poleceniem; identyfikator załącznika w karcie sprawy, `sprawa --wpis` czyta wpis także z dziennika; zadanie odłożone notką „czeka: …” nie wraca w `nastepne`, dopóki ktoś go nie wznowi (`WZNOWIONE:` albo nowszy komentarz); nowe tematy pomocy; dalej: nieznana opcja albo polecenie mówi, od której wersji są w Kicie (mapa opcji z każdym wydaniem); `strony <serwis> meta --z plik.csv|json` zmienia tytuły i opisy wielu podstron naraz, najpierw plan „przed → po”, a nieznany klucz albo kolumna oznacza odmowę całego pliku; alert w Organizacji bez adresatów eskalacji idzie do adresatów Organizacji zapasowej (`alert_org_zapasowa`), a skrócenie treści jest jawne; reguła „jeden H1” generatora stron: stan w `strony <s> manifest`, ślad w `publikacje`; Kit w potoku (`| head`, także `2>&1 | true`) kończy się bez śladu stosu: kod polecenia albo 141; `wpis --widocznosc external --zalacz` zapisuje wpis publiczny, a `odpowiedz --wewn` zapisany publicznie daje kod 3; `nastepne` mówi, gdzie szukał i które Organizacje pominął, i najpierw bierze zadania z toru agenta (`sf-kit ustawienia tory`), tak samo demon zadań; wycena za sprawę: `rozliczenia wycena | nalicz | sprawa`; `sprawa --ostatnie` nie gubi najnowszych wpisów na długich sprawach; `poczta odpowiedz` czytelnie odmawia, gdy serwer nie przyjmuje odpowiedzi w wątku; załączniki maila: lista przy `poczta wiadomosci` i `poczta zalacznik` (bez nadpisywania plików); zapis zgód, który podbija wersję tekstu, tylko z `--podbij-wersje`; ostrzeżenie, że szkic Bazy wiedzy widzą wszyscy członkowie Organizacji; `sprawa --historia`, `kb rodzaje` (`--rodzaj` sprawdzany w SalesForge), zegar czasu pracy `zadanie --start / --stop`, `sprawa --streszczenie` (tylko na jawne polecenie), podzadania `zadanie --podzadanie / --zrobione / --niezrobione`; dla organizacji wydającej Kita: `python3 -m sf_kit.wydanie` (commit wydania jednym poleceniem), `uruchamianie/testy-zegar.sh` (bomby czasowe w testach), a `wydaj.sh` puszcza go przed tagiem (`--bez-zegara "powód"` zapisuje pominięcie w dzienniku wydań)
- jak cofnąć: do 0.25.31 (`SF_KIT_REF=v0.25.31`)

## 0.25.31
- data: 2026-12-29
- zakres: profil komunikacji (`sf-kit profil`) i sprawdzenie formy wiadomości do klienta przed wysyłką („odmów” = nic nie wychodzi, kod 4), zapis Bazy wiedzy (`sf-kit kb dodaj|edytuj`), słownik Strona · Serwis · Deck, kody zadań z prefiksem sprawy w zależnościach, `sf-kit zadanie --tytul`
- jak cofnąć: do 0.25.30 (`SF_KIT_REF=v0.25.30`)

## 0.25.30
- data: 2026-12-28
- zakres: `sf-kit kurs` — odczyt kursu szkoleniowego i slajdów (tekst, lektor), bez obrazów base64
- jak cofnąć: do 0.25.29 (`SF_KIT_REF=v0.25.29`)

## 0.25.29
- data: 2026-12-25
- zakres: zbiorcze wydanie 0.25.15–0.25.29 — lustro sklepu, pomoc o logowaniu i 2FA, informacja, skąd brać najnowszego Kita (`sf-kit update`)
- jak cofnąć: do 0.25.14 (`SF_KIT_REF=v0.25.14`)

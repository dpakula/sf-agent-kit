# SF Agent Kit — zmiany w wydaniach (krótko)

Tylko wydania, które trafiły do instalacji. To jedyny plik zmian w paczce Kita. Odczyt: `sf-kit wydania`.

Cofnięcie do wcześniejszej wersji (macOS / Linux): `curl -fsSL https://raw.githubusercontent.com/dpakula/sf-agent-kit/main/install.sh | SF_KIT_REF=v<wersja> sh`
(Windows: `$env:SF_KIT_REF='v<wersja>'` przed `install.ps1`). Konfiguracja i klucz zostają. Po cofnięciu nie uruchamiaj
`sf-kit update`, dopóki nie chcesz wrócić do najnowszej wersji.

<!-- Rekord: „## X.Y.Z” i linie „- pole: wartość” (data, zakres, jak cofnąć). Bez nazw osób, serwerów i wersji niewydanych. -->

## 0.25.78
- data: dzień tagu v0.25.78
- zakres: decyzje jako zadania w SalesForge (`sf-kit decyzja`), zaległe zadania w toku (`sf-kit zalegle`), zadania całej Organizacji (`sf-kit zadania-org`), rozliczenia, strony po domenie oraz tytuł i opis podstrony, dodawanie i zapraszanie członków Organizacji przez koordynatora, `nastepne` nie bierze zadań wstrzymanych ani czekających na inne zadanie, mniej ruchu do SalesForge; dla organizacji wydającej Kita — zgoda na wydanie jako decyzja w SalesForge (`sf-kit wydania --sprawdz-go`); `sf-kit wydania` pokazuje ten plik; instrukcja dla agenta (`AGENT.md`) i pozostałe teksty paczki bez wewnętrznych nazw i numerów spraw, przykłady na nazwach przykładowych; Kit ostrzega przed wysłaniem wiadomości do klienta, gdy obietnica w niej nie ma terminu (nic nie zatrzymuje; `--bez-obietnicy` oznacza fałszywy alarm), reguły wykrywania wymienne w ustawieniach; to samo ostrzeżenie przy wysyłce maila (`poczta odpowiedz --wyslij`) i przy udostępnieniu wpisu klientowi (`wpis-widocznosc … external`); `--obietnica-do DATA` zakłada zadanie z terminem dla obietnicy bez daty w treści; tryb tych ostrzeżeń i plik reguł ustawia się poleceniem `sf-kit ustawienia` (lista: `sf-kit ustawienia`); lokalny zapis wykrytych obietnic ukrywa hasła i klucze; zdania w czasie przeszłym („wysłałam”) nie są już brane za obietnice; `sf-kit zadanie` nie wisi przy wolnym SalesForge — po 45 s mówi, co zrobić (pełny identyfikator albo `--org`), a `SF_KIT_SLAD_CZASU=<plik>` zapisuje czas każdego żądania; każde polecenie ma limit czasu (120 s, `SF_KIT_LIMIT_S`) i nie wisi, gdy pęk kluczy czeka na zgodę; `nastepne` (także demon i czujka) pomija zadania ze spraw rozwiązanych lub zamkniętych oraz stare zadania na sprawach bez ruchu, mówi ile pominął i dlaczego (progi: `sf-kit ustawienia martwe_wiek_dni` / `martwe_cisza_dni`); rotacja klucza (`sf-kit rotate`) bez limitu czasu polecenia; zadanie, którego ostatniego wpisu na sprawie nie widać, nie jest uznawane za martwe; zadanie oddane do kolejki z notką (`zadanie --status queued --notka`) nie wraca od razu w `nastepne` — przez 24 h jest pomijane, wcześniej zdejmuje to komentarz `WZNOWIONE:`; kod i testy Kita bez nazw prawdziwych firm (przykłady zmyślone); `status --kolejka --do-wziecia` podsumowuje zadania, których `nastepne` nie weźmie (martwe, oddane, wstrzymane); dla organizacji wydającej Kita — plik zmian układany i sprawdzany według tagów wydań (`python3 -m sf_kit.zmiany`); skrypty instalacyjne bez nazw prawdziwych firm (także w odmianach); dla organizacji wydającej Kita — `uruchamianie/wydaj.sh --sucho` sprawdza gotowość do wydania bez tagu i wypchnięcia; treść z hasłem lub kluczem do klienta jest zatrzymywana (kod 2, nic nie wychodzi; świadomie: `--mimo-sekretu`), maskowanie nie zatrzymuje zwykłych zdań („Klucz będzie o 8:00”); powtórzone `--zalacz` dokłada pliki, a plik, którego SalesForge nie potwierdził, to błąd z gotowym poleceniem `sf-kit zalacz`; ta sama opcja z jedną wartością podana dwa razy z różnymi wartościami to błąd (kod 2, nic się nie wykonuje), opcje z listą (`--obserwujacy`, `--odebrane`…) przy powtórzeniu dokładają wartości; z `--json` na stdout jest zawsze JSON, także przy błędzie (`{"ok": false, "kod", "blad", "http"}`, kod wyjścia bez zmian; nie łącz `2>&1` przed odczytem), `--json` mają też `tasks`, `zadanie`, `whoami`, `kolejka`; `sprawa --tytul` / `--priorytet` z odczytem po zapisie, `krok nowy --tytul` sprawdza zapis; `sprawa <nr>` bez `--org` czyta sprawę z innej Organizacji klucza i podpowiada `--org`, zapis w złej Organizacji kończy się kodem 2 z gotowym poleceniem; identyfikator załącznika w karcie sprawy, `sprawa --wpis` czyta wpis także z dziennika; zadanie odłożone notką „czeka: …” nie wraca w `nastepne`, dopóki ktoś go nie wznowi (`WZNOWIONE:` albo nowszy komentarz); nowe tematy pomocy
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

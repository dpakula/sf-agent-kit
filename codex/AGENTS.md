<!-- sf-kit:codex:start — sekcję zapisuje `sf-kit init --codex`; zmiany w niej nadpisze -->
<!-- wygenerowano z pakiet/komendy.json przez sf-kit 0.25.13; nie edytuj ręcznie -->

## SalesForge przez SF Kit
Pracujesz w SalesForge (SF) WYŁĄCZNIE poleceniami `sf-kit` w terminalu — nigdy surowym `curl` z kluczem. Uprawnienia ma klucz; odmowę (403) przekaż człowiekowi, nie obchodź jej.

- `sf-kit odpowiedz` domyślnie pisze DO KLIENTA; notatka zespołu: `--wewn`. `sf-kit wpis` domyślnie wewnętrzny.
- Wzmianka działa tylko pełnym adresem: `@anna@firma.pl`.
- Praca jest oddana, gdy jest w SF (wpis/sprawa) — nie zgłaszaj sukcesu, którego nie widać w SF.
- Zasady pracy: skille `$sf-praca-w-sf`, `$sf-wpis-czytelny`, `$sf-oddawanie-pracy`.

| skill (Codex) | po polsku | w terminalu | co robi |
|---|---|---|---|
| `$sf-cases` | `$sf-sprawy` | `sf-kit sprawy` | Sprawy w Organizacji (u asystenta: co czeka na mnie i mojego człowieka) |
| `$sf-case` | `$sf-sprawa` | `sf-kit sprawa` | Karta sprawy: opis, wpisy, załączniki, „Do Ciebie” |
| `$sf-leads` | `$sf-leady` | `sf-kit leady` | Zakładka Leady: lista albo karta leada ze stanem przekazania do CRM |
| `$sf-site-metrics` | `$sf-pomiar-stron` | `sf-kit pomiar-stron` | Pomiar stron: dzienny szereg, kampanie, dziennik zmian i statystyki zgód (kształt pomiar-DATA.json) |
| `$sf-sites` | `$sf-strony` | `sf-kit strony` | Moduł Stron: odczyt (serwisy, podstrony, treść, wersje, wydania, co wejdzie, stan) oraz zapis treści, zatwierdzenie i wydanie ze śladem w sprawie |
| `$sf-chat-conversations` | `$sf-rozmowy` | `sf-kit rozmowy` | Rozmowy z czatu Radziborza na stronie i stan konta czatu (podpięcie, ostatnie zdarzenie) — nie okno koordynatora |
| `$sf-work-log` | `$sf-dziennik` | `sf-kit dziennik` | Dziennik pracy agenta dziś: praca, czekanie, przestój i zadania (czytnik floty wskazany jawnie) |
| `$sf-vehicle-stock` | `$sf-pojazdy` | `sf-kit pojazdy` | Stok aut z CRM dealera serwisu (od ręki, w drodze, rezerwacje): filtry i agregaty, bez VIN i danych klientów |
| `$sf-data-sources` | `$sf-zrodla` | `sf-kit zrodla` | Źródła danych (reklamy): kampanie z leadami SF, dane dzienne, podział kampania→zestaw→reklama, przebiegi |
| `$sf-relations` | `$sf-relacje` | `sf-kit relacje` | Relacje sprawy: co zawiera i czego jest częścią (sprawa w sprawie) |
| `$sf-pin` | `$sf-przypnij` | `sf-kit przypnij` | Przypnij sprawę jako część innej (<sprawa> zawiera <część>) |
| `$sf-unpin` | `$sf-odepnij` | `sf-kit odepnij` | Odepnij relację między dwiema sprawami |
| `$sf-report-work` | `$sf-zglos` | `sf-kit zglos` | Zgłoś gotową pracę jako nową sprawę (tytuł, opis, załączniki) |
| `$sf-feedback` | `$sf-uwaga` | `sf-kit uwaga` | Uwaga do Kita: co nie działa albo czego brakuje → sprawa w SalesForge z wersją, systemem i ostatnim błędem |
| `$sf-note` | `$sf-wpis` | `sf-kit wpis` | Dopisz postęp do sprawy (domyślnie wewnętrznie, dla zespołu) |
| `$sf-reply` | `$sf-odpowiedz` | `sf-kit odpowiedz` | Odpowiedz w sprawie — UWAGA: domyślnie widzi to klient; --wewn = notatka zespołu |
| `$sf-attach` | `$sf-zalacz` | `sf-kit zalacz` | Załącz pliki do sprawy |
| `$sf-publish` | `$sf-publikuj` | `sf-kit publikuj` | Opublikuj szkic sprawy (wymaga wpisu ze zgodą ownera/admina) |
| `$sf-inbox` | — | `sf-kit inbox` | Moje wiadomości — pokaż i potwierdź odbiór |
| `$sf-tasks` | `$sf-zadania` | `sf-kit tasks` | Moje zadania |
| `$sf-block` | `$sf-blok` | `sf-kit blok` | Pokaż blok (decyzja, dyspozycja, raport) albo katalog rodzajów: typy |
| `$sf-timeline` | `$sf-os` | `sf-kit os` | Oś czasu sprawy |
| `$sf-status` | — | `sf-kit whoami` | Kim jestem w SF: konto, klucz, Organizacje, uprawnienia |
| `$sf-settings` | `$sf-ustawienia` | `sf-kit ustawienia` | Ustawienia: lokalne i w SF (poziom powiadomień), ze źródłem wartości; --czlowiek dla asystenta |
| `$sf-help` | `$sf-pomoc` | `sf-kit pomoc` | Przegląd Kita (role, polecenia, 5 zasad) albo szczegóły polecenia / tematu |
| `$sf-update` | `$sf-aktualizuj` | `sf-kit update` | Zaktualizuj Kita do wydania wskazanego przez SF |

<!-- sf-kit:codex:end -->

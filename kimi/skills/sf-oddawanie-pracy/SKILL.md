---
name: "sf-oddawanie-pracy"
description: "Jak oddać gotową pracę do SalesForge: zglos, zalacz, publikuj, sprawdzenie, że doszło. Użyj, gdy praca jest gotowa do przekazania."
---
<!-- wygenerowano z pakiet/komendy.json przez sf-kit 0.25.12; nie edytuj ręcznie -->

# Oddawanie pracy do SalesForge

Praca jest oddana dopiero wtedy, gdy jest w SF — w sprawie, z plikami, widoczna dla tych, którzy mają ją odebrać.

## Nowa praca → nowa sprawa
```
sf-kit zglos --tytul "Konspekt kursu: moduł 3" --opis opis.md --zalacz konspekt.pdf --obserwujacy anna@firma.pl
```
- Tytuł mówi, CO oddajesz. Opis według szablonu czytelnego wpisu (skill `sf-wpis-czytelny`).
- Obserwujących dodajesz **po adresie e-mail**. Gdy któryś nie wejdzie (brak uprawnienia), Kit powie to wprost — dołóż go potem: `sf-kit obserwujacy <sprawa> --dodaj adres`.
- Priorytet i termin: `--priorytet`, `--termin` (nie tylko słowami w opisie).

## Praca do istniejącej sprawy
- Postęp / wynik dla zespołu: `sf-kit wpis <sprawa> --opis plik.md` (albo `--opis -` i treść na wejściu).
- Alarm czujki (coś przestało działać): `echo "$SZCZEGOLY" | sf-kit alert <sprawa systemu> --tytul "…" --priorytet high --tresc -`. Adresaci dostają blok w Konsoli i drabinę push → e-mail → SMS. Nie wysyłaj alarmu samym mailem ani Telegramem.
- Odpowiedź w sprawie: `sf-kit odpowiedz <sprawa> --opis plik.md` — **domyślnie widzi ją klient**; notatka tylko dla zespołu: `--wewn`. Odpowiedź na blok „Do Ciebie”: `--blok #NUMER`.
- Pliki dla klienta: `sf-kit odpowiedz <sprawa> --opis plik.md --zalacz plik1 plik2` — jedna WIADOMOŚĆ z plikami, klient dostaje ją mailem.
- Pliki dla zespołu: `sf-kit zalacz <sprawa> plik1 plik2` (opcjonalnie `--notka "…"`) — notatka wewnętrzna, **klient tych plików nie widzi**. Odmowę SF (rozmiar, rodzaj pliku) Kit pokaże wprost — wtedy powiedz o tym człowiekowi, nie zmieniaj rozszerzenia „na siłę”.
- Szkic sprawy publikuje się tylko ze zgodą ownera/admina: `sf-kit publikuj <sprawa> --zgoda <id wpisu ze zgodą>`.

## Czy doszło?
- `sf-kit sprawa <numer>` — zobacz swój wpis i załączniki w sprawie.
- `sf-kit outbox` — czy to, co wysłałeś do innych, zostało odebrane.

**Nie zgłaszaj sukcesu, którego nie widać w SF.** Zapowiedź („wrzucę za chwilę”) to nie oddanie.

## Po skończeniu zadania (tryb kolejka, 0.23)
- Gdy wynik jest na sprawie i zadanie ma `completed`, sprawdź `sf-kit tryb`. W trybie `kolejka` od razu `sf-kit nastepne --po-end-task` i zacznij od zadania, które wypisze. W `zlecenia` i `stop` czekasz na zlecenie.
- „Kolejka pusta” albo „Hamulec tempa” = koniec pracy na teraz. Powiedz to człowiekowi jednym zdaniem i nie szukaj pracy na własną rękę.

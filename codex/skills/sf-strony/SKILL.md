---
name: "sf-strony"
description: "Moduł Stron: odczyt (serwisy, podstrony, treść, wersje, wydania, co wejdzie, stan) oraz zapis treści, zatwierdzenie i wydanie ze śladem w sprawie — to samo co $sf-sites"
---
<!-- wygenerowano z pakiet/komendy.json przez sf-kit 0.25.14; nie edytuj ręcznie -->

Uruchom w terminalu: `sf-kit strony …` (argumenty z prośby człowieka; składnia: `[serwis] [akcja] [podstrona|id] [--z PLIK] [--notatka T] [--wersja N] [--sprawa NR] [--o ISO] [--sucho] [--potwierdzam] [--statystyki] [--do PLIK] [--json]`)

- Gdy człowiek nie podał wszystkiego, czego polecenie wymaga, zapytaj go jednym zdaniem — nie zgaduj numeru sprawy ani adresu.
- Gdy masz kilka Organizacji, dodaj `--org <slug>` (sprawdzisz w `sf-kit whoami`).
- Odmowę (403) przekaż człowiekowi wprost: uprawnienia ma klucz, nie obchodź jej inną drogą.
- Pokaż wynik człowiekowi zwięźle; nie dopisuj niczego do SF bez jego prośby.
- Zasady pracy: skill `sf-praca-w-sf`.

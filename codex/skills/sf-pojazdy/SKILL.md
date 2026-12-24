---
name: "sf-pojazdy"
description: "Stok aut z CRM dealera serwisu (od ręki, w drodze, rezerwacje): filtry i agregaty, bez VIN i danych klientów — to samo co $sf-vehicle-stock"
---
<!-- wygenerowano z pakiet/komendy.json przez sf-kit 0.25.10; nie edytuj ręcznie -->

Uruchom w terminalu: `sf-kit pojazdy …` (argumenty z prośby człowieka; składnia: `<serwis> [--status od_reki|w_drodze|rezerwacja|wszystkie] [--model M] [--salon S] [--rocznik R] [--paliwo P] [--cena-do C] [--limit N] [--strona N] [--agregaty] [--json]`)

- Gdy człowiek nie podał wszystkiego, czego polecenie wymaga, zapytaj go jednym zdaniem — nie zgaduj numeru sprawy ani adresu.
- Gdy masz kilka Organizacji, dodaj `--org <slug>` (sprawdzisz w `sf-kit whoami`).
- Odmowę (403) przekaż człowiekowi wprost: uprawnienia ma klucz, nie obchodź jej inną drogą.
- Pokaż wynik człowiekowi zwięźle; nie dopisuj niczego do SF bez jego prośby.
- Zasady pracy: skill `sf-praca-w-sf`.

---
description: "Stok aut z CRM dealera serwisu (od ręki, w drodze, rezerwacje): filtry i agregaty, bez VIN i danych klientów — to samo co /sf-kit:vehicle-stock"
argument-hint: "<serwis> [--status od_reki|w_drodze|rezerwacja|wszystkie] [--model M] [--salon S] [--rocznik R] [--paliwo P] [--cena-do C] [--limit N] [--strona N] [--agregaty] [--json]"
allowed-tools: "Bash(sf-kit:*), PowerShell(sf-kit *)"
disable-model-invocation: true
---
<!-- wygenerowano z pakiet/komendy.json przez sf-kit 0.25.25; nie edytuj ręcznie -->

Uruchom w terminalu: `sf-kit pojazdy $ARGUMENTS`

- Gdy człowiek nie podał wszystkiego, czego polecenie wymaga, zapytaj go jednym zdaniem — nie zgaduj numeru sprawy ani adresu.
- Gdy masz kilka Organizacji, dodaj `--org <slug>` (sprawdzisz w `sf-kit whoami`).
- Odmowę (403) przekaż człowiekowi wprost: uprawnienia ma klucz, nie obchodź jej inną drogą.
- Pokaż wynik człowiekowi zwięźle; nie dopisuj niczego do SF bez jego prośby.
- Zasady pracy: skill `praca-w-sf`.

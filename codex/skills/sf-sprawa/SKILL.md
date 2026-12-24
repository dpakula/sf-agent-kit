---
name: "sf-sprawa"
description: "Karta sprawy: opis, wpisy, załączniki, „Do Ciebie” — to samo co $sf-case"
---
<!-- wygenerowano z pakiet/komendy.json przez sf-kit 0.25.18; nie edytuj ręcznie -->

Uruchom w terminalu: `sf-kit sprawa …` (argumenty z prośby człowieka; składnia: `<numer|link> [--wszystkie|--ostatnie N] [--wpis <id>]`)

- Gdy człowiek nie podał wszystkiego, czego polecenie wymaga, zapytaj go jednym zdaniem — nie zgaduj numeru sprawy ani adresu.
- Gdy masz kilka Organizacji, dodaj `--org <slug>` (sprawdzisz w `sf-kit whoami`).
- Odmowę (403) przekaż człowiekowi wprost: uprawnienia ma klucz, nie obchodź jej inną drogą.
- Pokaż wynik człowiekowi zwięźle; nie dopisuj niczego do SF bez jego prośby.
- Zasady pracy: skill `sf-praca-w-sf`.

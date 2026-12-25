---
name: "sf-blok"
description: "Pokaż blok (decyzja, dyspozycja, raport) albo katalog rodzajów: typy — to samo co $sf-block"
---
<!-- wygenerowano z pakiet/komendy.json przez sf-kit 0.25.27; nie edytuj ręcznie -->

Uruchom w terminalu: `sf-kit blok …` (argumenty z prośby człowieka; składnia: `<id bloku>|typy [--json]`)

- Gdy człowiek nie podał wszystkiego, czego polecenie wymaga, zapytaj go jednym zdaniem — nie zgaduj numeru sprawy ani adresu.
- Gdy masz kilka Organizacji, dodaj `--org <slug>` (sprawdzisz w `sf-kit whoami`).
- Odmowę (403) przekaż człowiekowi wprost: uprawnienia ma klucz, nie obchodź jej inną drogą.
- Pokaż wynik człowiekowi zwięźle; nie dopisuj niczego do SF bez jego prośby.
- Zasady pracy: skill `sf-wpis-czytelny`.

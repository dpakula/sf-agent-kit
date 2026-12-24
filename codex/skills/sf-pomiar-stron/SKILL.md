---
name: "sf-pomiar-stron"
description: "Pomiar stron: dzienny szereg, kampanie, dziennik zmian i statystyki zgód (kształt pomiar-DATA.json) — to samo co $sf-site-metrics"
---
<!-- wygenerowano z pakiet/komendy.json przez sf-kit 0.25.15; nie edytuj ręcznie -->

Uruchom w terminalu: `sf-kit pomiar-stron …` (argumenty z prośby człowieka; składnia: `[domena|id ...] [--wszystkie] [--od RRRR-MM-DD] [--do RRRR-MM-DD] [--json] [--zapisz PLIK]`)

- Gdy człowiek nie podał wszystkiego, czego polecenie wymaga, zapytaj go jednym zdaniem — nie zgaduj numeru sprawy ani adresu.
- Gdy masz kilka Organizacji, dodaj `--org <slug>` (sprawdzisz w `sf-kit whoami`).
- Odmowę (403) przekaż człowiekowi wprost: uprawnienia ma klucz, nie obchodź jej inną drogą.
- Pokaż wynik człowiekowi zwięźle; nie dopisuj niczego do SF bez jego prośby.
- Zasady pracy: skill `sf-praca-w-sf`.

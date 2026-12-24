---
description: "Ustawienia: lokalne i w SF (poziom powiadomień), ze źródłem wartości; --czlowiek dla asystenta — to samo co /sf-kit:settings"
argument-hint: "[klucz [wartość]] [--kanaly email,in_app,push] [--czlowiek | --osoba ID] [--historia]"
allowed-tools: "Bash(sf-kit:*), PowerShell(sf-kit *)"
disable-model-invocation: true
---
<!-- wygenerowano z pakiet/komendy.json przez sf-kit 0.25.15; nie edytuj ręcznie -->

Uruchom w terminalu: `sf-kit ustawienia $ARGUMENTS`

- Gdy człowiek nie podał wszystkiego, czego polecenie wymaga, zapytaj go jednym zdaniem — nie zgaduj numeru sprawy ani adresu.
- Gdy masz kilka Organizacji, dodaj `--org <slug>` (sprawdzisz w `sf-kit whoami`).
- Odmowę (403) przekaż człowiekowi wprost: uprawnienia ma klucz, nie obchodź jej inną drogą.
- Pokaż wynik człowiekowi zwięźle; nie dopisuj niczego do SF bez jego prośby.
- Zasady pracy: skill `praca-w-sf`.

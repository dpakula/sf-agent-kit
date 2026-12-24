# SF Agent Kit 0.25.21 — wydruk katalogu sklepu; zdania bezpieczeństwa 2FA pod testem

STAN: **COMMIT WYDANIA 24.12.2026, CZEKA NA BRAMKĘ.** Gałąź `ireneusz/kit-02521` nad 0.25.20 (`e94b3d3`, bramka
ZIELONA accb15d6). Linia 0.25.14–0.25.20 czeka na GO Damiana. Tag, push i ogłoszenie robi seweryn po bramce i GO.
Zadanie SF 58bed586 (ADVERTPR-1601).

## Skład

| składnik | commit |
|---|---|
| 0.25.20 (zielone, accb15d6) | `e94b3d3` |
| `sklep-lustro`: stan bez zbędnych zer, etykieta wariantu bez dubla (odczyt Szarlotki seweryna, 43bd6998) | `f81214b` |
| test zdań bezpieczeństwa 2FA: T1, T2, T4, T6, T7 (mutanty bramki 0.25.20) | `228a539` |
| SHA `5146b3e7` przy czerwonej bramce ekranu (pkt 2 zadania) | `b76214f` |
| commit wydania: `WERSJA` 0.25.21, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni |

## Czego tu nie ma

Pkt 3 zadania („Pliki w wydaniu”): wpisu borysa (2634a644 na ADVERTPR-1762) jeszcze nie ma — temat zostaje szkieletem
z 0.25.20; uzupełnię w kolejnym wydaniu.

## Bramka

`bash uruchamianie/testy.sh` w drzewie Kita.

## Zmiany zachowania

Wydruk `sklep-lustro` (stan, etykieta); `--json` bez zmian. `min` 0.20.2, `breaking` false.

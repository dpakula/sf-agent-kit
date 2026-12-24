# SF Agent Kit 0.25.15 — `sf-kit start` nie nadpisuje cudzej tożsamości (specyfikacja dariusza)

STAN: **COMMIT WYDANIA 24.12.2026, CZEKA NA BRAMKĘ (seweryn-sklep).** Gałąź `ireneusz/kit-02515` nad 0.25.14 (`4fae2dd`,
bramka zielona a0fa743d). Tag/push/ogłoszenie — seweryn po bramce i GO.

## Skład

| składnik | commit |
|---|---|
| 0.25.14 (baza) | `4fae2dd` |
| ochrona tożsamości w `start` / `start --odswiez`, `--wymuszam`, AGENT.md | `8dd000f` |
| commit wydania: `WERSJA` 0.25.15, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni |

## Źródło

Specyfikacja dariusza `spec-sf-kit-start-katalog-utwardzenie.md` (wpis fa7a9d2f na ADVERTPR-1601), incydent 23.12 07:01
(seweryn, wpis 7eb67964): `start --katalog` w pętli po 8 cudzych domach wpisał im tożsamość wołającego.

## Zachowanie

- Właściciel katalogu: e-maile z sekcji Kita („Piszesz jako …”, „Konto w SalesForge: …”) + `.claude/agent-id`.
  Agent-id porównywany z lokalną częścią e-maila klucza albo `--agent`, z tolerancją `-localhost`.
- Inny właściciel → `start` kod 1 i nic nie zapisane; `--wymuszam` → zapis z UWAGĄ.
- `start --odswiez`: per katalog; cudzy pominięty z komunikatem, reszta odświeżona, kod 0.
- Nieznany wołający (bez e-maila i nazwy) przy katalogu z właścicielem → odmowa.
- `min` 0.20.2, `breaking` false. Zmiana zachowania tylko tam, gdzie dotąd Kit nadpisywał cudzy katalog.

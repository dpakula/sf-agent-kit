# SF Agent Kit 0.25.17 — pomoc formatów `--z` (Strony etap C) + `uruchamianie/testy.sh` (ADVERTPR-1435)

STAN: **COMMIT WYDANIA 24.12.2026, CZEKA NA BRAMKĘ.** Gałąź `ireneusz/kit-02517` nad 0.25.16 (`2230976`, bramka
ZIELONA 3b8cad33). 0.25.14, 0.25.15 i 0.25.16 mają zielone bramki; 0.25.17 może wyjść razem z nimi albo osobno.
Tag, push i ogłoszenie robi seweryn po bramce i GO Damiana.

## Skład

| składnik | commit |
|---|---|
| 0.25.16 (zielone, 3b8cad33) | `2230976` |
| pomoc Stron etap C: tabela formatów `--z` (AGENT.md § 10i), opis `--z` w parserze | `1e9119e` |
| `uruchamianie/testy.sh` + testy luk z mutantów: K9 (0.25.15), C5, C8, C16 (0.25.16); test cudzej tożsamości bez pęku przy biegu pojedynczym | `4e32af4` |
| commit wydania: `WERSJA` 0.25.17, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni |

## Bramka: jedno polecenie

W drzewie Kita: `bash uruchamianie/testy.sh` (bez argumentów). Kody: 0 zielono, 1 czerwone albo pakiet niezgodny,
2 nie drzewo Kita, 3 zielono, ale była próba sięgnięcia do pęku. Log w `$TMPDIR/sf-kit-testy-<sha>-<czas>.log`.

## Zmiany zachowania

Brak: dokumentacja, opis `--z` w `pomoc`, testy i skrypt dla autorów. `min` 0.20.2, `breaking` false.

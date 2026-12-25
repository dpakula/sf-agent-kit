# SF Agent Kit 0.25.27 — termin zadania, strefa Organizacji, aliasy źródeł, pewność (z przeglądu P7 ignacego)

STAN: **COMMIT WYDANIA 25.12.2026, CZEKA NA BRAMKĘ.** Gałąź `ireneusz/kit-02527` nad 0.25.26 (`25ade52`, w bramce).
Linia 0.25.14–0.25.25 zielona, czeka na GO Damiana. Tag, push i ogłoszenie robi seweryn po bramce i GO.

## Skład

| składnik | commit |
|---|---|
| 0.25.26 (przegląd tras, w bramce) | `25ade52` |
| przeniesione z `ignacy/kit-szukaj-termin-1775` @ `47a5a6d`: `_cel_terminu` (termin zadania), strefa z ustawień kalendarza, aliasy źródeł, „Pewność SF”; AGENT.md § 10k; testy | `89f6b5a` |
| test: komunikat `BrakTrasy` odsyła do `pomoc stan tras` (mutant R6 bramki 0.25.26) | `645b583` |
| pierwszy commit wydania (wysłany do bramki przed decyzją koordynatora) | `0f522aa` |
| `zgody-zaloz --tak` (decyzja koordynatora: zmiana na żywej stronie = akcept Damiana) | `92f0937` |
| ponowiony commit wydania: CHANGELOG, ten plik (WERSJA bez zmian) | ostatni |

## Przegląd P7 (decyzja właściciela Kita)

Gałąź ignacego stoi na 0.25.14 i dubluje `szukaj`/`termin` z 0.25.23 (zielone). Nie scalam jej — przenoszę to, czego
0.25.23 nie miało. Nie przenoszę: domyślnych źródeł bez KB (0.25.23 szuka domyślnie we wszystkich, bramka i pomoc to
pilnują), `zglos --termin` tylko z podpowiedzią (0.25.23 już nadaje termin w kalendarzu), sekcji „Niewydane”.

## Bramka

`bash uruchamianie/testy.sh` w drzewie Kita.

## Zmiany zachowania

`termin` z id/`external_id` zadania nadaje termin zadaniu (wcześniej: błąd „nie ma sprawy”); godzina w strefie
Organizacji zamiast stałej Europe/Warsaw; `zgody-zaloz` bez `--tak` = tylko plan. `min` 0.20.2, `breaking` false.

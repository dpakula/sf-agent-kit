# SF Agent Kit 0.25.22 — Strony: pliki w wydaniu (ADVERTPR-1762); etykieta wariantu

STAN: **COMMIT WYDANIA 25.12.2026, CZEKA NA BRAMKĘ.** Gałąź `ireneusz/kit-02522` nad 0.25.21 (`3507f85`, bramka
ZIELONA 69b01a04). Linia 0.25.14–0.25.21 czeka na GO Damiana. Tag, push i ogłoszenie robi seweryn po bramce i GO.

## Skład

| składnik | commit |
|---|---|
| 0.25.21 (zielone, 69b01a04) | `3507f85` |
| `sklep-lustro`: dubel etykiety tylko przy osobnym słowie (uwaga seweryna z bramki 0.25.21) | `396835e` |
| § 10i „Pliki w wydaniu” wg odpowiedzi borysa z kodu (c3725da7; zamyka pkt 3 zadania 58bed586) | `47879a9`, `6429747` (treść uzgodniona, cb309a22) |
| commit wydania: `WERSJA` 0.25.22, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni |

## Źródło

borys-sf, wiadomość c3725da7 (24.12 23:56): `strony/builder.zbuduj` (copytree całej biblioteki), `DELETE …/assets/{id}`
(bez kosza), `publikowanie_service.przywroc_wydanie` (pliki z bieżącej biblioteki), `fs.wycofaj` (kosz, 3 wydania),
luka PDF (`dokumenty.KATALOG_W_BUILDZIE = "assets/dok"`, `assets.pliki_serwisu` niewołane) — potwierdzona budową na
danych testowych; sprawdzenie na PROD u seweryna.

## Do aktualizacji

Po poprawce luki PDF (borys) i ewentualnym miękkim usuwaniu: przepisać „Znana luka” i „Co mówić”.

## Bramka

`bash uruchamianie/testy.sh` w drzewie Kita.

## Zmiany zachowania

Dokumentacja; wydruk `sklep-lustro` (etykieta). `min` 0.20.2, `breaking` false.

# SF Agent Kit 0.25.23 — `szukaj`, `termin`, pomoc § 10k (audyt ADVERTPR-1775)

STAN: **COMMIT WYDANIA 25.12.2026, CZEKA NA BRAMKĘ.** Gałąź `ireneusz/kit-02523` nad 0.25.22 (`8fb96d5`, bramka
ZIELONA d319fff7). Linia 0.25.14–0.25.22 czeka na GO Damiana. Tag, push i ogłoszenie robi seweryn po bramce i GO.
Zadanie SF 38ac0fe9 (ADVERTPR-1601).

## Skład

| składnik | commit |
|---|---|
| 0.25.22 (zielone, d319fff7) | `8fb96d5` |
| test zdań P1/P6 „Pliki w wydaniu” (mutanty bramki 0.25.22) | `dcf2219` |
| `szukaj` (GET /szukaj, POST /retrieval/szukaj), `termin` (POST /calendar/terminy), `zglos --termin` w kalendarzu, AGENT.md § 10k, przegląd | `6e25b12` |
| przegląd: `szukaj` i `termin` w łączonej linii (limit 80) | `4741448` |
| commit wydania: `WERSJA` 0.25.23, `pakiet --zapisz`, CHANGELOG, ten plik | ostatni |

## Źródła (SF, linia PROD po SF-751, `036d1ded`)

- `search/router_kontekst.py`: `GET /kontekst` (W1), `GET /szukaj` (W2, zakresy sprawy/wpisy/kb, limit klucza 30/min).
- `retrieval/router.py` + `schemas.py`: `POST /retrieval/szukaj` (źródła kb_document, ticket, entry, ustalenie).
- `calendar/router.py` + `deadlines.py` + `models.EntityDeadline`: `POST /calendar/terminy` (entity_type ticket|task|
  plan_milestone, kind due|reminder|start, idempotentne po (encja, kind)).
- `ustalenia/router.py`: trasy rejestru ustaleń; `require_module("ustalenia")` → 404 przy wyłączonym module.

## Obserwacje dla zespołu SF (nie blokują)

- `POST /calendar/terminy` nie sprawdza uprawnienia ani istnienia encji w trasie — każdy principal Organizacji może
  nadać termin dowolnemu `entity_id` (do potwierdzenia u borysa).
- Szukanie wektorowe (e5-small) daje 0,88 trafieniom nie na temat (odczyt na żywo 25.12) — próg `min_wynik` 0,30
  niczego nie odsiewa.

## Bramka

`bash uruchamianie/testy.sh` w drzewie Kita.

## Zmiany zachowania

Nowe polecenia `szukaj` i `termin`; `zglos --termin` dodatkowo nadaje termin w kalendarzu SF (porażka = ostrzeżenie).
`min` 0.20.2, `breaking` false.

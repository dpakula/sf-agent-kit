# SF Agent Kit 0.25.11 — `pojazdy` (stok aut z CRM dealera) i pomoc „logowanie” (SF-751, SF-752)

STAN: **COMMIT WYDANIA 24.12.2026, CZEKA NA BRAMKĘ (seweryn-watcher).** Tag, push i ogłoszenie robi seweryn po zielonej
bramce i GO (polecenie Agaty 24.12). Gałąź `ireneusz/kit-02511` nad 0.25.10 (`f1aa22e`).

## Skład

| składnik | commit | bramka |
|---|---|---|
| 0.25.9 `zlec --statek` | `d252d85`, `fc7c333` | zgłoszona na 1767 (paczka kit-02510 obejmuje) |
| 0.25.10 dziennik pracy | `9bb7854`, `f1aa22e` | zgłoszona na 1768 |
| `sf-kit pojazdy` + temat „logowanie” (arek-sf) | `2206ba9` (bundle `kit-pojazdy-sf751.bundle`, b5c3 outgoing) | **wymaga bramki** (arek: testy własne 1464) |
| scalenie z linią 0.25.10 | `526d8db` | **wymaga bramki** |
| pomoc „logowanie” — uzupełnienie 24.12 | `c6f3033` | **wymaga bramki** |
| testy bez pęku macOS (`SF_KIT_BEZ_PEKU`), edycja init z kluczem w pliku, puls bez sztywnego okna | `b9a7003` | **wymaga bramki** |
| commit wydania: `WERSJA` 0.25.11, `pakiet --zapisz`, CHANGELOG, ten plik | commit nad `b9a7003` | **wymaga bramki** |

Jedna bramka na commicie wydania 0.25.11 może objąć 0.25.9 i 0.25.10, jeśli tamte jeszcze nie zapadły — wtedy wydanie
jedno: 0.25.11.

## Scalenie (konflikty — same dopiski)

- `cli.py`: `polecenie_dziennik` + `polecenie_pojazdy`, parsery obu.
- `pakiet/komendy.json`: `work-log` (mcp false) + `vehicle-stock` (mcp true); istniejących komend arek nie zmieniał.
- AGENT.md: sekcje arka 10e/10f → **10g (pojazdy) / 10h (logowanie)**, bo 10e = rozmowy (0.25.8), 10f = dziennik.
- Pliki generowane: `pakiet --zapisz`. Opisy arka „0.25.9” → 0.25.11 (0.25.9 = `zlec --statek`).

## Testy bez pęku (polecenie „testy bez pęku Damiana”)

- Do 0.25.10 pełny zestaw na macOS pisał klucze-atrapy do pęku logowania człowieka (`sf-agent-kit` / `claude-jkowalski`,
  `claude-jose` — utworzone 02.12 i 15.12, nadpisywane każdym biegiem). `TestInitEdycja` przechodził na macu tylko dzięki
  nim, na Linuksie padał (tło bramek od 0.25.6), a `onboarding_960` (2 × E) padał na macu, bo oczekiwał pliku.
- Teraz: `testy/test_000_bez_peku.py` ustawia `SF_KIT_BEZ_PEKU=1` (magazyn plikowy 600) na cały bieg; po biegu data
  modyfikacji wpisów w pęku bez zmian. Wynik na M1: **0 × E**; na Linuksie powinno zniknąć 1 F + 1 E `TestInitEdycja`.
- Wpisów-atrap w pęku M1 nie kasowałem (pęk człowieka) — komenda sprzątania w raporcie dla Damiana.

## Trasy SF (PROD 24.12)

- `GET /api/v1/pojazdy/{serwis}`: na PROD (bez klucza 401). Dostęp: członek Organizacji źródła (fixforum) albo
  Organizacji z udostępnieniem (autera).
- `/.well-known/webauthn` na PROD: subdomena SF panelu stoku i domena klienta (adresy w konfiguracji serwera).

## Zmiany zachowania

Nowe polecenie `pojazdy` (MCP read-only) i treść pomocy. `min` 0.20.2, `breaking` false.

## Po bramce (i po GO)

1. Tag `v0.25.11` na SHA commitu wydania, push `main` (fast-forward z `ca58388`) + tagi — seweryn z M5.
   (Czy tagować też v0.25.9 / v0.25.10 — decyzja seweryna/Agaty; ogłaszamy tylko 0.25.11.)
2. Ogłoszenie w SF (superadmin) 0.25.11; `sf-kit update` na maszynach.
3. Rollout ustawień dziennika (0.25.10) — osobne zadanie seweryna.
4. Pakiet Jose (AUTERA-77): po wystawieniu klucza Jose przez Damiana — test `sf-kit --org autera pojazdy baic-fixforum`
   kluczem Jose (ireneusz, ścieżka pliku 600).

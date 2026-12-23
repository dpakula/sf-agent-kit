# SF Agent Kit 0.25.10 — dziennik pracy agenta przez jawny hak (ADVERTPR-1768)

STAN: **COMMIT WYDANIA 23.12.2026, CZEKA NA BRAMKĘ (seweryn-watcher).** Tag, push i ogłoszenie po zielonej bramce
i osobnym GO. Gałąź `ireneusz/kit-02510` nad kandydatem 0.25.9 (`fc7c333`, bramka zgłoszona na 1767).

## Skład

| składnik | commit | bramka |
|---|---|---|
| 0.25.9 `zlec --statek` (baza) | `fc7c333` (+ `d252d85`) | zgłoszona na 1767 |
| dziennik pracy: hak, `sf-kit dziennik`, ustawienia, AGENT.md § 10f | `9bb7854` | **wymaga bramki** |
| commit wydania: `WERSJA` 0.25.10, `pakiet --zapisz`, CHANGELOG, ten plik | commit nad `9bb7854` | **wymaga bramki** |

Bramka 0.25.10 obejmuje też 0.25.9, jeśli tamta jeszcze nie zapadła — wtedy można wydać jedno (0.25.10).

## Kształt (uzgodniony z k-generalem na 1768)

- Hak tylko jawny: `dziennik.hak` / `SF_KIT_DZIENNIK_HAK`; brak = nic. Ustawić można tylko istniejący plik.
- Po udanym `PATCH /tasks/{id}` (status): in_progress → `zadanie_start`; completed → `zadanie_koniec COMPLETE`;
  failed → `zadanie_koniec BLOCKED`; on_hold → `czeka --rodzaj decyzja --szczegol on_hold`. Tylko gdy
  `assigned_agent_slug` = `.claude/agent-id` domu (± `-localhost`).
- Wywołanie: `python <hak> zapisz --dom D --zdarzenie Z --zadanie UUID --zrodlo kit [--sprawa NR] […]`, bez powłoki,
  stdin zamknięty, 3 s; błąd = UWAGA. Osłona wyjątków w module i w `api.ustaw_status`.
- `sf-kit dziennik [agent] [--json]` → czytnik: `pokaz <agent> --dzis` / `rozlicz --agent <agent> --dzis --json`.

## Zmiany zachowania

Bez ustawienia — żadnych. Nowe polecenie `dziennik` (bez MCP: uruchamia lokalny plik). `min` 0.20.2, `breaking` false.

## Po bramce (i po GO)

1. Tag `v0.25.10` na SHA commitu wydania, push `main` (fast-forward z `ca58388`, razem z 0.25.9) + tagi — seweryn z M5.
   Kontrola raw: `install.sh` / `install.ps1` = `v0.25.10`.
2. Ogłoszenie w SF (superadmin) — 0.25.10 (zawiera 0.25.9).
3. **Rollout ustawień na flocie (osobne zadanie dla seweryna):** w domu każdego agenta, jego kluczem:
   `sf-kit ustawienia dziennik.hak <dom>/.claude/hooks/dziennik_pracy.py` i
   `sf-kit ustawienia dziennik.czytnik <repo>/scripts/lib/dziennik-pracy.py` (albo env w `run.sh`).

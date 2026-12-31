#!/bin/bash
# uruchamianie/ustaw-wersje.sh — ogłoszenie wydania Kita w SF (`PUT /super-admin/kit/version`), po wydaj.sh.
# v1.2.0 (31.12.2026) - APro Agents / ireneusz-localhost · bez linii wyniku zegara w rekordzie wersji = STOP.
# v1.1.0 (26.12.2026) - APro Agents / ireneusz-localhost · zgoda sprawdzana mechanicznie; klucz superadmina z Pęku idzie
# do `curl` przez standardowe wejście (`-H @-`), nie w argumentach procesu. Cofnięcie: ten sam skrypt z poprzednią wersją.
#
# Użycie: bash uruchamianie/ustaw-wersje.sh <wersja> <sha> <klon sf-agent-kit> [min=0.20.2]
#   Env: SF_KIT_WYDANIA (dziennik wydań — linia „- testy-zegar: …” w rekordzie wersji), SF_KIT_AGENT, SF_KIT_SUPER_PEK.
set -euo pipefail
WERSJA="${1:?wersja}"; SHA="${2:?pełny SHA}"; KLON="${3:?klon sf-agent-kit}"; MIN="${4:-0.20.2}"
ZDALNY="$(git ls-remote https://github.com/dpakula/sf-agent-kit.git "refs/tags/v$WERSJA^{}" | cut -f1)"
[ "$ZDALNY" = "$SHA" ] || { echo "STOP: tag v$WERSJA na origin = '${ZDALNY:-brak}', oczekiwany $SHA — najpierw wydaj.sh"; exit 1; }
curl -fsSL "https://raw.githubusercontent.com/dpakula/sf-agent-kit/v$WERSJA/install.sh" | grep -q "SF_KIT_REF:-v$WERSJA" \
  || { echo "STOP: install.sh w tagu nie wskazuje v$WERSJA"; exit 1; }
cd "$KLON"
DRZEWO="$(mktemp -d)"; trap 'git worktree remove --force "$DRZEWO" >/dev/null 2>&1 || true' EXIT
git fetch -q origin "refs/tags/v$WERSJA:refs/tags/v$WERSJA" 2>/dev/null || true
git worktree add -q --detach "$DRZEWO" "$SHA"
python3 "$DRZEWO/sf-kit" ${SF_KIT_AGENT:+--agent "$SF_KIT_AGENT"} wydania --sprawdz-go "$SHA" \
  --autor "$(git log -1 --format=%ae "$SHA")" || { echo "STOP: brak zgody na $WERSJA @ ${SHA:0:7} — nie ogłaszam"; exit 1; }
# Zegar (1.2.0): rekord wersji w dzienniku musi mieć linię wyniku zegara dla tego commitu (zapisuje ją wydaj.sh 1.7.0).
# Bez niej wydanie przeszło obok wydaj.sh (ręczny tag, stara kopia) — nie ogłaszam (uwaga bramki b30bb548).
python3 -B "$(dirname "$0")/zegar/dziennik_zegara.py" sprawdz "${SF_KIT_WYDANIA:-}" "$WERSJA" "$SHA" \
  || { echo "STOP: brak wyniku zegara dla $WERSJA @ ${SHA:0:7} w dzienniku wydań (SF_KIT_WYDANIA) — nie ogłaszam"; exit 1; }
echo "tag, zgoda i zegar OK → ogłaszam $WERSJA"
# Klucz: env SF_SUPER_KEY albo Pęk (usługa/konto z SF_KIT_SUPER_PEK=usluga:konto). Nagłówek przez stdin — nie w `ps`.
PEK="${SF_KIT_SUPER_PEK:-}"
[ -n "${SF_SUPER_KEY:-}" ] || [ -n "$PEK" ] || { echo "STOP: podaj SF_KIT_SUPER_PEK=usluga:konto (wpis w Pęku) albo SF_SUPER_KEY"; exit 1; }
{ printf 'Authorization: Bearer %s\n' "${SF_SUPER_KEY:-$(security find-generic-password -s "${PEK%%:*}" -a "${PEK#*:}" -w)}"; } | \
curl -sS -w '\nHTTP %{http_code}\n' -X PUT https://sales-forge.pl/api/v1/super-admin/kit/version -H @- \
  -H 'Content-Type: application/json' -d "{
  \"latest\": \"$WERSJA\", \"min\": \"$MIN\", \"tag\": \"v$WERSJA\", \"commit\": \"$SHA\",
  \"released_at\": \"$(date -u +%Y-%m-%dT%H:%M:%SZ)\",
  \"notes_url\": \"https://github.com/dpakula/sf-agent-kit/releases/tag/v$WERSJA\", \"breaking\": false }"

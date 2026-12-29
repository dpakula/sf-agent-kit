#!/bin/bash
# uruchamianie/wydaj.sh — wydanie SF Agent Kit: sprawdzenie zgody (decyzja w SF) → tag → push `main` + tag.
# v1.3.0 (29.12.2026) - APro Agents / ireneusz-localhost · ZMIANY.md zgodny z tagami (`python3 -m sf_kit.zmiany --sprawdz`).
# v1.2.0 (27.12.2026) · cel cofnięcia z ZMIANY.md musi być tagiem na origin.
# v1.1.0 (26.12.2026) · tag z samym numerem wersji; autor wydania nie zatwierdza się sam.
#
# Użycie: bash uruchamianie/wydaj.sh <wersja> <sha> <klon sf-agent-kit> [bundle]
#   Env: SF_KIT_AGENT (profil Kita do odczytu SF), SF_KIT_WYDANIA (dziennik wydań — rekord commitu, bramka, uprawnienia).
# STOP (kod 1), gdy: origin/main nie jest przodkiem SHA, WERSJA/install.sh nie pasują, `sf-kit wydania --sprawdz-go SHA`
# (kodem Z WYDAWANEGO commitu) ≠ 0 — brak zgody (2) albo potrzebne konto z listy uprawnień (3).
set -euo pipefail
KIT_DIR="$(cd "$(dirname "$0")/.." && pwd)"      # kod narzędzia `sf_kit.zmiany` (kopia, z której wołasz wydaj.sh)
WERSJA="${1:?wersja, np. 0.25.52}"; SHA="${2:?pełny SHA commitu wydania}"; KLON="${3:?klon sf-agent-kit}"; BUNDLE="${4:-}"
cd "$KLON"; KLON="$(pwd)"                       # bezwzględnie: sprawdzenie ZMIANY.md idzie z katalogu Kita
git fetch -q origin
[ -n "$BUNDLE" ] && { git bundle verify "$BUNDLE" >/dev/null; git fetch -q "$BUNDLE" "+refs/heads/*:refs/remotes/bundle/*"; }
git cat-file -e "$SHA^{commit}" || { echo "STOP: nie mam commitu $SHA (podaj bundle)"; exit 1; }
git merge-base --is-ancestor origin/main "$SHA" || { echo "STOP: $SHA nie jest nad origin/main (nie fast-forward)"; exit 1; }
git show "$SHA:sf_kit/__init__.py" | grep -q "WERSJA = \"$WERSJA\"" || { echo "STOP: WERSJA w $SHA ≠ $WERSJA"; exit 1; }
git show "$SHA:install.sh" | grep -q "SF_KIT_REF:-v$WERSJA" || { echo "STOP: install.sh w $SHA nie wskazuje v$WERSJA"; exit 1; }
# Cel cofnięcia z ZMIANY.md (wpis tej wersji) musi być tagiem NA ORIGIN — data w pliku to deklaracja, nie dowód.
WPIS="$(git show "$SHA:ZMIANY.md" | awk -v w="## $WERSJA" '$0==w{t=1;next} /^## /{t=0} t')"
[ -n "$WPIS" ] || { echo "STOP: ZMIANY.md w $SHA nie ma wpisu ## $WERSJA"; exit 1; }
CEL="$(printf '%s\n' "$WPIS" | sed -n 's/^- jak cofnąć:.*do \([0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*\).*/\1/p' | head -1)"
[ -n "$CEL" ] || { echo "STOP: wpis $WERSJA w ZMIANY.md nie podaje „jak cofnąć: … do X.Y.Z”"; exit 1; }
git ls-remote --exit-code --tags origin "refs/tags/v$CEL" >/dev/null \
  || { echo "STOP: cel cofnięcia v$CEL z ZMIANY.md nie istnieje jako tag na origin (instalator dostałby 404)"; exit 1; }
echo "cofnięcie: tag v$CEL jest na origin"
# ZMIANY.md w wydawanym commicie ma pasować do tagów: cofnięcie do NAJNOWSZEGO wydanego, wpisy wydanych, bez niewydanych.
# Z katalogu Kita (w klonie `sf_kit/` z origin/main przesłoniłby moduł). Skrypt NIE poprawia pliku (tag ma iść na commit po bramce) — poprawka przed commitem wydania: `sf_kit.zmiany --zapisz`.
( cd "$KIT_DIR" && python3 -m sf_kit.zmiany "$WERSJA" --sprawdz --klon "$KLON" --z-commita "$SHA" ) \
  || { echo "STOP: ZMIANY.md w ${SHA:0:7} nie pasuje do tagów na origin — przed commitem wydania: python3 -m sf_kit.zmiany $WERSJA --zapisz"; exit 1; }
# GO kodem z WYDAWANEGO commitu (zainstalowany Kit może być starszy i nie znać --sprawdz-go)
DRZEWO="$(mktemp -d)"; trap 'git worktree remove --force "$DRZEWO" >/dev/null 2>&1 || true' EXIT
git worktree add -q --detach "$DRZEWO" "$SHA"
set +e
AUTOR="$(git log -1 --format=%ae "$SHA")"
GO="$(python3 "$DRZEWO/sf-kit" ${SF_KIT_AGENT:+--agent "$SF_KIT_AGENT"} wydania --sprawdz-go "$SHA" --autor "$AUTOR" 2>&1)"; KOD=$?
set -e
echo "$GO"
[ "$KOD" = 0 ] || { echo "STOP: brak zgody na $WERSJA @ ${SHA:0:7} (kod $KOD: 2 = brak zgody, 3 = potrzebne konto z listy uprawnień)"; exit 1; }
git tag -a "v$WERSJA" "$SHA" -m "SF Agent Kit $WERSJA"     # repo publiczne: w tagu sam numer, zgoda żyje w SF i w dzienniku
git push origin "$SHA:refs/heads/main"
git push origin "v$WERSJA"
echo "OK: main = $(git ls-remote origin refs/heads/main | cut -c1-12), tag v$WERSJA → $(git ls-remote origin "refs/tags/v$WERSJA^{}" | cut -c1-12)"
echo "Dalej: bash uruchamianie/ustaw-wersje.sh $WERSJA $SHA $KLON, potem rekord w dzienniku wydań i wpis na sprawie wydań."

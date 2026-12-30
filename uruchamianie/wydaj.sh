#!/bin/bash
# uruchamianie/wydaj.sh — wydanie SF Agent Kit: sprawdzenie zgody (decyzja w SF) → tag → push `main` + tag.
# v1.6.0 (30.12.2026) - APro Agents / ireneusz-localhost · bomby czasowe: `testy-zegar.sh` z drzewa wydawanego commitu
#   jako kontrola (kod ≠ 0 = STOP / NIE); pominięcie tylko `--bez-zegara "powód"`, zapisane w dzienniku wydań.
# v1.5.0 (30.12.2026) - APro Agents / ireneusz-localhost · kontrola mapy opcji (`sf_kit.opcje_wersje --sprawdz`).
# v1.4.0 (29.12.2026) - APro Agents / ireneusz-localhost · `--sucho`: pełna kontrola gotowości bez tagu i bez wypchnięcia.
# v1.3.0 (29.12.2026) · ZMIANY.md zgodny z tagami (`python3 -m sf_kit.zmiany --sprawdz`).
# v1.2.0 (27.12.2026) · cel cofnięcia z ZMIANY.md musi być tagiem na origin.
# v1.1.0 (26.12.2026) · tag z samym numerem wersji; autor wydania nie zatwierdza się sam.
#
# Użycie: bash uruchamianie/wydaj.sh [--sucho] [--bez-zegara "powód"] <wersja> <sha> <klon sf-agent-kit> [bundle]
#   Env: SF_KIT_AGENT (profil Kita do odczytu SF), SF_KIT_WYDANIA (dziennik wydań — rekord commitu, bramka, uprawnienia),
#   SF_KIT_TESTY_PY (interpreter testów, jak w testy.sh).
# STOP (kod 1), gdy: origin/main nie jest przodkiem SHA, WERSJA/install.sh nie pasują, ZMIANY.md nie pasuje do tagów,
# `sf-kit wydania --sprawdz-go SHA` (kodem Z WYDAWANEGO commitu) ≠ 0 — brak zgody (2) albo konto z listy uprawnień (3),
# `uruchamianie/testy-zegar.sh` z wydawanego commitu ≠ 0 albo go brak — bomba czasowa, kontrola +0 czerwona, zestaw nie
# dobiegł. Zegar idzie PO zgodzie (kilka minut; bez zgody nie ma po co), na świeżym drzewie dokładnie tego commitu.
# --bez-zegara "powód": zegar pominięty jawnie. Powód (co najmniej 15 znaków) trafia linią „- testy-zegar: POMINIĘTE …”
#   do rekordu `## <wersja>` w dzienniku SF_KIT_WYDANIA (rekord musi wskazywać ten commit) PRZED tagiem; bez dziennika,
#   bez rekordu albo przy nieudanym zapisie = STOP. Z --sucho: tylko sprawdzenie, dziennik nietknięty.
# --sucho: te same kontrole, ale WSZYSTKIE (bez przerwania na pierwszej), bez tagu i bez wypchnięcia; na końcu werdykt
#   „GOTOWY DO WYDANIA: TAK/NIE”. Kod: 0 = gotowy (z GO), 1 = kontrola nie przeszła, 2/3 = kontrole tak, zgody brak.
#   Dla kandydata zaraz po bramce: rozjazd widać od razu, a nie dopiero w chwili wydania.
set -euo pipefail
SUCHO=0; BEZ_ZEGARA=""; Z_FLAGA=0
while [ $# -gt 0 ]; do
    case "$1" in
        --sucho) SUCHO=1; shift ;;
        --bez-zegara) Z_FLAGA=1; BEZ_ZEGARA="${2:-}"; [ $# -ge 2 ] && shift 2 || shift ;;
        --bez-zegara=*) Z_FLAGA=1; BEZ_ZEGARA="${1#--bez-zegara=}"; shift ;;
        --) shift; break ;;
        -*) echo "Nieznana opcja: $1 (znane: --sucho, --bez-zegara \"powód\")" >&2; exit 2 ;;
        *) break ;;
    esac
done
if [ "$Z_FLAGA" = 1 ]; then
    POWOD_ZEGARA="$(printf '%s' "$BEZ_ZEGARA" | tr -s '[:space:]' ' ' | sed 's/^ //; s/ $//')"
    case "$POWOD_ZEGARA" in -*) POWOD_ZEGARA="" ;; esac      # następna opcja to nie powód
    if [ "$(printf '%s' "$POWOD_ZEGARA" | wc -m | tr -d ' ')" -lt 15 ]; then
        echo "--bez-zegara wymaga powodu (co najmniej 15 znaków), np. --bez-zegara \"commit sprzed testy-zegar.sh, zegar puszczony ręcznie na …\"" >&2
        exit 2
    fi
fi
KIT_DIR="$(cd "$(dirname "$0")/.." && pwd)"      # kod narzędzia `sf_kit.zmiany` (kopia, z której wołasz wydaj.sh)
WERSJA="${1:?wersja, np. 0.25.52}"; SHA="${2:?pełny SHA commitu wydania}"; KLON="${3:?klon sf-agent-kit}"; BUNDLE="${4:-}"
cd "$KLON"; KLON="$(pwd)"                       # bezwzględnie: sprawdzenie ZMIANY.md idzie z katalogu Kita
NIE=0
stop() {   # tryb zwykły: STOP i koniec; --sucho: zapisz powód i sprawdzaj dalej
    if [ "$SUCHO" = 1 ]; then echo "NIE: $1"; NIE=$((NIE + 1)); else echo "STOP: $1"; exit 1; fi
}
ok() { [ "$SUCHO" = 1 ] && echo "tak: $1" || true; }
git fetch -q origin
[ -n "$BUNDLE" ] && { git bundle verify "$BUNDLE" >/dev/null; git fetch -q "$BUNDLE" "+refs/heads/*:refs/remotes/bundle/*"; }
git cat-file -e "$SHA^{commit}" || { echo "STOP: nie mam commitu $SHA (podaj bundle)"; exit 1; }   # bez commitu nic dalej
if git merge-base --is-ancestor origin/main "$SHA"; then ok "nad origin/main (przewinięcie)"; else stop "$SHA nie jest nad origin/main (nie fast-forward)"; fi
if git show "$SHA:sf_kit/__init__.py" | grep -q "WERSJA = \"$WERSJA\""; then ok "WERSJA = $WERSJA"; else stop "WERSJA w $SHA ≠ $WERSJA"; fi
if git show "$SHA:install.sh" | grep -q "SF_KIT_REF:-v$WERSJA"; then ok "install.sh wskazuje v$WERSJA"; else stop "install.sh w $SHA nie wskazuje v$WERSJA"; fi
if git ls-remote --exit-code --tags origin "refs/tags/v$WERSJA" >/dev/null 2>&1; then stop "tag v$WERSJA już jest na origin (ta wersja wyszła)"; else ok "tagu v$WERSJA jeszcze nie ma"; fi
# Cel cofnięcia z ZMIANY.md (wpis tej wersji) musi być tagiem NA ORIGIN — data w pliku to deklaracja, nie dowód.
WPIS="$(git show "$SHA:ZMIANY.md" 2>/dev/null | awk -v w="## $WERSJA" '$0==w{t=1;next} /^## /{t=0} t')"
if [ -z "$WPIS" ]; then
    stop "ZMIANY.md w $SHA nie ma wpisu ## $WERSJA"
else
    CEL="$(printf '%s\n' "$WPIS" | sed -n 's/^- jak cofnąć:.*do \([0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*\).*/\1/p' | head -1)"
    if [ -z "$CEL" ]; then
        stop "wpis $WERSJA w ZMIANY.md nie podaje „jak cofnąć: … do X.Y.Z”"
    elif git ls-remote --exit-code --tags origin "refs/tags/v$CEL" >/dev/null; then
        echo "cofnięcie: tag v$CEL jest na origin"
    else
        stop "cel cofnięcia v$CEL z ZMIANY.md nie istnieje jako tag na origin (instalator dostałby 404)"
    fi
fi
# ZMIANY.md w wydawanym commicie ma pasować do tagów: cofnięcie do NAJNOWSZEGO wydanego, wpisy wydanych, bez niewydanych.
# Z katalogu Kita (w klonie `sf_kit/` z origin/main przesłoniłby moduł). Skrypt NIE poprawia pliku (tag ma iść na commit po bramce) — poprawka przed commitem wydania: `sf_kit.zmiany --zapisz`.
if ( cd "$KIT_DIR" && python3 -m sf_kit.zmiany "$WERSJA" --sprawdz --klon "$KLON" --z-commita "$SHA" ); then :; else
    stop "ZMIANY.md w ${SHA:0:7} nie pasuje do tagów na origin — przed commitem wydania: python3 -m sf_kit.zmiany $WERSJA --zapisz"
fi
# GO kodem z WYDAWANEGO commitu (zainstalowany Kit może być starszy i nie znać --sprawdz-go)
DRZEWO="$(mktemp -d)"; trap 'git worktree remove --force "$DRZEWO" >/dev/null 2>&1 || true' EXIT
git worktree add -q --detach "$DRZEWO" "$SHA"
# Mapa „polecenie/opcja → pierwsza wersja” (podpowiedź przy błędzie użycia u starszych instalacji) ma wydawaną WERSJĘ
# i cały parser wydawanego commitu. Poprawka przed commitem wydania: python3 -m sf_kit.opcje_wersje --zapisz.
# Commit bez modułu = Kit sprzed tej kontroli (jest od wydania po 0.25.78) — informacja, bez kontroli.
if [ ! -f "$DRZEWO/sf_kit/opcje_wersje.py" ]; then
    echo "mapa opcji: w ${SHA:0:7} nie ma jeszcze sf_kit/opcje_wersje.py (Kit sprzed mapy) — bez kontroli"
elif ( cd "$DRZEWO" && PYTHONDONTWRITEBYTECODE=1 python3 -B -m sf_kit.opcje_wersje --sprawdz ); then
    ok "mapa opcji = $WERSJA, cały parser"
else
    stop "mapa opcji w ${SHA:0:7} niepełna albo z inną wersją — przed commitem wydania: python3 -m sf_kit.opcje_wersje --zapisz"
fi
set +e
AUTOR="$(git log -1 --format=%ae "$SHA")"
GO="$(python3 "$DRZEWO/sf-kit" ${SF_KIT_AGENT:+--agent "$SF_KIT_AGENT"} wydania --sprawdz-go "$SHA" --autor "$AUTOR" 2>&1)"; KOD=$?
set -e
echo "$GO"
[ "$SUCHO" = 1 ] || [ "$KOD" = 0 ] || { echo "STOP: brak zgody na $WERSJA @ ${SHA:0:7} (kod $KOD: 2 = brak zgody, 3 = potrzebne konto z listy uprawnień)"; exit 1; }
# Bomby czasowe: test zielony dziś, czerwony za kilka dni bez zmiany kodu. `testy-zegar.sh` Z WYDAWANEGO commitu (jego
# testy i jego lista znanych artefaktów), na świeżym drzewie — wynik nie jest deklaracją z rekordu, tylko biegiem teraz.
if [ "$Z_FLAGA" = 1 ]; then
    echo "zegar: POMINIĘTY jawnie (--bez-zegara): $POWOD_ZEGARA"
    # Zapis do rekordu wydania. Wartości tylko przez env (powód to dowolny tekst), zapis atomowy.
    set +e
    ZAPIS="$(DZ="${SF_KIT_WYDANIA:-}" W="$WERSJA" S="$SHA" P="$POWOD_ZEGARA" SUCHE="$SUCHO" \
             KTO="${SF_KIT_AGENT:-$(id -un 2>/dev/null || echo nieznany)}" python3 -B - <<'PY'
import datetime, os, sys
dz, w, sha = os.environ["DZ"], os.environ["W"], os.environ["S"]
if not dz or not os.path.isfile(dz):
    print("pominięcie zegara musi trafić do dziennika wydań — podaj SF_KIT_WYDANIA=<plik dziennika>"
          + (f" (nie ma pliku {dz})" if dz else ""))
    sys.exit(1)
linie = open(dz, encoding="utf-8").read().split("\n")
try:
    i = linie.index(f"## {w}")
except ValueError:
    print(f"w dzienniku {dz} nie ma rekordu ## {w}")
    sys.exit(1)
j = i + 1
while j < len(linie) and not linie[j].startswith("## "):
    j += 1
if sha[:7] not in "\n".join(linie[i:j]):
    print(f"rekord ## {w} w dzienniku nie wskazuje commitu {sha[:7]}")
    sys.exit(1)
k = j
while k > i + 1 and not linie[k - 1].strip():
    k -= 1
teraz = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
nowa = f"- testy-zegar: POMINIĘTE ({teraz}, wydaj.sh --bez-zegara, {os.environ['KTO']}): {os.environ['P']}"
if os.environ["SUCHE"] == "1":
    print(f"zapisałbym w rekordzie ## {w}: {nowa}")
    sys.exit(0)
linie.insert(k, nowa)
tmp = dz + ".wydaj-tmp"
with open(tmp, "w", encoding="utf-8") as f:
    f.write("\n".join(linie))
os.replace(tmp, dz)
print(f"dziennik: rekord ## {w} ← {nowa}")
PY
)"; ZKOD=$?
    set -e
    echo "$ZAPIS"
    [ "$ZKOD" = 0 ] && ok "pominięcie zegara z powodem w dzienniku wydań" \
        || stop "pominięcia zegara nie zapisałem w dzienniku wydań — bez śladu nie wydaję"
elif [ ! -f "$DRZEWO/uruchamianie/testy-zegar.sh" ]; then
    stop "w ${SHA:0:7} nie ma uruchamianie/testy-zegar.sh (Kit sprzed kroku zegara) — pominięcie tylko jawnie: --bez-zegara \"powód\""
else
    echo "zegar: testy-zegar.sh na ${SHA:0:7} (domyślne przesunięcia; kilka minut)…"
    set +e
    ZEG="$(cd "$DRZEWO" && PYTHONDONTWRITEBYTECODE=1 bash uruchamianie/testy-zegar.sh 2>&1)"; ZKOD=$?
    set -e
    printf '%s\n' "$ZEG" | sed 's/^/  /'
    if [ "$ZKOD" = 0 ]; then
        echo "zegar: brak bomb czasowych (testy-zegar.sh kod 0)"
    else
        stop "testy-zegar.sh na ${SHA:0:7}: kod $ZKOD (1 = nowa bomba czasowa, 2 = kontrola +0 czerwona albo zestaw nie dobiegł) — kandydat nie wychodzi"
    fi
fi
if [ "$SUCHO" = 1 ]; then
    if [ "$NIE" -gt 0 ]; then
        echo "GOTOWY DO WYDANIA: NIE — kontrole: $NIE do poprawy (wyżej „NIE:”); zgoda: kod $KOD"
        exit 1
    fi
    if [ "$KOD" != 0 ]; then
        echo "GOTOWY DO WYDANIA: NIE — kontrole tak, zgody brak (kod $KOD: 2 = brak zgody, 3 = potrzebne konto z listy uprawnień)"
        [ "$KOD" = 3 ] && exit 3 || exit 2
    fi
    echo "GOTOWY DO WYDANIA: TAK — $WERSJA @ ${SHA:0:7} (bez --sucho: tag i wypchnięcie)"
    exit 0
fi
[ "$KOD" = 0 ] || { echo "STOP: brak zgody na $WERSJA @ ${SHA:0:7} (kod $KOD: 2 = brak zgody, 3 = potrzebne konto z listy uprawnień)"; exit 1; }
git tag -a "v$WERSJA" "$SHA" -m "SF Agent Kit $WERSJA"     # repo publiczne: w tagu sam numer, zgoda żyje w SF i w dzienniku
git push origin "$SHA:refs/heads/main"
git push origin "v$WERSJA"
echo "OK: main = $(git ls-remote origin refs/heads/main | cut -c1-12), tag v$WERSJA → $(git ls-remote origin "refs/tags/v$WERSJA^{}" | cut -c1-12)"
echo "Dalej: bash uruchamianie/ustaw-wersje.sh $WERSJA $SHA $KLON, potem rekord w dzienniku wydań i wpis na sprawie wydań."

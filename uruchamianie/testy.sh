#!/bin/bash
# testy.sh — JEDNO polecenie pełnego zestawu testów SF Agent Kit: dla autorów i bramek, do jednorazowego zatwierdzenia.
#
# v1.0.0 (24.12.2026) - APro Agents / ireneusz-localhost · ADVERTPR-1435 (GO Agaty na 5ecda438 pkt 1)
# v1.0.1 (24.12.2026) - podkładka zapisuje tylko `$1 $2` (przegląd seweryna-sklep, bramka 0.25.17)
# v1.1.0 (30.12.2026) - SF_KIT_MAPA_OPCJI=0: podpowiedź „od której wersji” przy błędzie użycia nie sięga do sieci
# v1.2.0 (30.12.2026) - interpreter z SF_KIT_TESTY_PY (domyślnie python3): bieg pod Pythonem 3.9 bez kopii skryptu
#   (`SF_KIT_TESTY_PY=/usr/bin/python3 bash uruchamianie/testy.sh`); bomby czasowe: uruchamianie/testy-zegar.sh
#
# Po co: bramki Kita stawały, bo tryb automatyczny sesji wstrzymywał „pełny bieg z podkładką i tymczasowym HOME”
# składany ręcznie za każdym razem inaczej (24.12: 0.25.15 i 0.25.16 u seweryna-sklep). Jedno stałe polecenie da się
# zatwierdzić raz. Przy okazji zamyka dwie pułapki z 24.12: nieaktualny .pyc po mutantach (fałszywie czerwony bieg)
# i testy sięgające do prawdziwego pęku kluczy na Macach Damiana (SF-696).
#
# Użycie (w katalogu drzewa Kita albo z dowolnego miejsca — skrypt sam znajduje swoje drzewo):
#     bash uruchamianie/testy.sh
# Bez argumentów — celowo: jedno niezmienne polecenie do zatwierdzenia. Inny interpreter: zmienna SF_KIT_TESTY_PY.
#
# Co robi (i niczego więcej):
#   1. sprawdza, że to drzewo Kita (sf_kit/__init__.py, testy/);
#   2. usuwa __pycache__ w sf_kit/ i testy/ (tylko tam);
#   3. środowisko testów: SF_KIT_BEZ_PEKU=1, PYTHONDONTWRITEBYTECODE=1, SF_KIT_MAPA_OPCJI=0 (błąd użycia bez sieci), BEZ klucza i haków (SF_KIT_KEY,
#      SF_KIT_DZIENNIK_HAK, SF_KIT_DZIENNIK_CZYTNIK, SF_API_KEY usunięte), HOME i XDG_* w katalogu tymczasowym
#      (prawdziwe ~/.config/sf-kit nietknięte), na początku PATH podkładka `security`, która ZAPISUJE próbę i odmawia;
#   4. `python3 -m sf_kit.pakiet --sprawdz` (tylko odczyt) i `python3 -B -m unittest discover -s testy </dev/null`;
#   5. wypisuje podsumowanie, liczbę prób sięgnięcia do pęku i ścieżkę logu; sprząta katalog tymczasowy (log zostaje).
# Sieć: testy Kita nie wołają SF (atrapy) — skrypt nie dodaje żadnego dostępu.
#
# Kody wyjścia: 0 = zestaw zielony, pakiet zgodny, 0 prób pęku; 1 = czerwone testy albo pakiet niezgodny;
#               2 = to nie drzewo Kita; 3 = testy zielone, ALE była próba sięgnięcia do pęku (błąd testów — zgłoś).
set -u

KORZEN="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$KORZEN" || exit 2
if [ ! -f sf_kit/__init__.py ] || [ ! -d testy ]; then
  echo "To nie jest drzewo SF Agent Kit: $KORZEN" >&2
  exit 2
fi

PY="${SF_KIT_TESTY_PY:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "Nie ma interpretera „${PY}” (SF_KIT_TESTY_PY)." >&2
  exit 2
fi
WERSJA="$($PY -c 'import sf_kit; print(sf_kit.WERSJA)' 2>/dev/null || echo '?')"
SHA="$(git rev-parse --short HEAD 2>/dev/null || echo '?')"

KATALOG_TMP="${TMPDIR:-/tmp}"
KATALOG_TMP="${KATALOG_TMP%/}"
TMP="$(mktemp -d "$KATALOG_TMP/sf-kit-testy.XXXXXX")"
LOG="$KATALOG_TMP/sf-kit-testy-${SHA}-$(date +%Y%m%dT%H%M%S)-$$.log"
trap 'rm -rf "$TMP"' EXIT

find sf_kit testy -name "__pycache__" -type d -prune -exec rm -rf {} +

mkdir -p "$TMP/bin" "$TMP/home" "$TMP/config" "$TMP/data" "$TMP/state" "$TMP/cache"
PROBY="$TMP/proby-security.log"
cat > "$TMP/bin/security" <<'PODKLADKA'
#!/bin/sh
# podkładka testy.sh: testy Kita NIE dotykają pęku macOS — każda próba jest zapisana i odrzucona
# Zapis tylko podpolecenia i pierwszej flagi — nigdy całego `$*` (gdyby ktoś podał `-w <wartość>`, log w $TMPDIR
# zatrzymałby sekret; uwaga seweryna-sklep z bramki 0.25.17).
echo "$1 $2" >> "$SF_KIT_TESTY_PROBY"
exit 44
PODKLADKA
chmod 755 "$TMP/bin/security"
: > "$PROBY"

uruchom() {
  env -u SF_KIT_KEY -u SF_API_KEY -u SF_KIT_DZIENNIK_HAK -u SF_KIT_DZIENNIK_CZYTNIK -u SF_KIT_AGENT \
      SF_KIT_BEZ_PEKU=1 PYTHONDONTWRITEBYTECODE=1 SF_KIT_MAPA_OPCJI=0 SF_KIT_TESTY_PROBY="$PROBY" \
      HOME="$TMP/home" XDG_CONFIG_HOME="$TMP/config" XDG_DATA_HOME="$TMP/data" XDG_STATE_HOME="$TMP/state" \
      XDG_CACHE_HOME="$TMP/cache" PATH="$TMP/bin:$PATH" "$@" </dev/null
}

{
  echo "SF Agent Kit $WERSJA @ $SHA — pełny zestaw ($(date '+%Y-%m-%d %H:%M:%S'))"
  echo "== pakiet --sprawdz"
} > "$LOG"
uruchom "$PY" -B -m sf_kit.pakiet --sprawdz >> "$LOG" 2>&1
PAKIET=$?
echo "== unittest" >> "$LOG"
uruchom "$PY" -B -m unittest discover -s testy >> "$LOG" 2>&1
TESTY=$?
ILE_PROB=$(wc -l < "$PROBY" | tr -d " ")
echo "== próby sięgnięcia do pęku (security): $ILE_PROB" >> "$LOG"
[ "$ILE_PROB" -gt 0 ] && sed 's/^/   /' "$PROBY" >> "$LOG"

echo "SF Agent Kit $WERSJA @ $SHA · $("$PY" -c 'import platform; print("Python", platform.python_version())' 2>/dev/null)"
echo "  pakiet --sprawdz: $([ $PAKIET -eq 0 ] && echo zgodny || echo NIEZGODNY)"
grep -E "^Ran [0-9]+ tests" "$LOG" | tail -1 | sed 's/^/  /'
grep -E "^(OK|FAILED)" "$LOG" | tail -1 | sed 's/^/  /'
grep -E "^(ERROR|FAIL):" "$LOG" | sed 's/^/    /' | head -20
echo "  próby sięgnięcia do pęku: $ILE_PROB"
echo "  log: $LOG"

if [ $TESTY -ne 0 ] || [ $PAKIET -ne 0 ]; then
  exit 1
fi
[ "$ILE_PROB" -gt 0 ] && exit 3
exit 0

#!/bin/bash
# testy-zegar.sh — pełny zestaw testów Kita z zegarem przesuniętym o N dni: szukanie BOMB CZASOWYCH przed wydaniem.
#
# v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost
#
# Po co: 30.12.2026 zielony kandydat zrobił się czerwony bez zmiany kodu — test liczył „godzin temu” od STAŁEJ daty,
# a kod Kita od zegara; po dobie wynik się odwrócił. Bramka znalazła potem dwie kolejne takie bomby (6.01.2027, koniec
# stycznia). Ten skrypt łapie je zawczasu: puszcza `testy.sh` (te same zabezpieczenia: podkładka pęku, tymczasowy HOME)
# z shimem `uruchamianie/zegar/sitecustomize.py` i porównuje czerwone testy z listą znanych artefaktów metody.
#
# STAŁY KROK przed każdym kandydatem do wydania (po zielonym testy.sh, przed sprawdzeniem kandydata): domyślne
# przesunięcia, kod 0 albo kandydat nie idzie dalej. Opis: AGENT.md § 10q (`sf-kit pomoc wydania`).
#
# Użycie:   bash uruchamianie/testy-zegar.sh            # przesunięcia 0 33 400 (0 = kontrola shimu)
#           bash uruchamianie/testy-zegar.sh 0 8 380   # własne przesunięcia w dniach
# Interpreter jak w testy.sh: SF_KIT_TESTY_PY (domyślnie python3).
#
# Kody wyjścia: 0 = brak nowych bomb (kontrola +0 zielona); 1 = nowa bomba (nazwa testu i przesunięcie na wyjściu);
#               2 = kontrola +0 czerwona (zestaw albo shim zepsuty — najpierw zwykłe testy.sh) albo to nie drzewo Kita.
# Artefakty (czas pliku prawdziwy, zegar przesunięty): uruchamianie/zegar/znane-artefakty.txt — padają przy każdym
# przesunięciu i NIE są bombami. Nowy test w tej grupie dopisz tam z uzasadnieniem w commicie.
set -u

KORZEN="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$KORZEN" || exit 2
if [ ! -f sf_kit/__init__.py ] || [ ! -d testy ] || [ ! -f uruchamianie/zegar/sitecustomize.py ]; then
  echo "To nie jest drzewo SF Agent Kit z uruchamianie/zegar: $KORZEN" >&2
  exit 2
fi
PY="${SF_KIT_TESTY_PY:-python3}"
ZNANE="uruchamianie/zegar/znane-artefakty.txt"
[ $# -gt 0 ] && DNI=("$@") || DNI=(0 33 400)
for d in "${DNI[@]}"; do
  case "$d" in *[!0-9]*|"") echo "Przesunięcie „${d}” — podaj liczbę dni (0, 33, 400…)." >&2; exit 2 ;; esac
done

KOD=0
for d in "${DNI[@]}"; do
  WYJ="$(PYTHONPATH="$KORZEN/uruchamianie/zegar${PYTHONPATH:+:$PYTHONPATH}" SF_KIT_ZEGAR_DNI="$d" \
         bash uruchamianie/testy.sh 2>&1)"
  RC=$?
  LOG="$(printf '%s\n' "$WYJ" | sed -n 's/^  log: //p' | tail -1)"
  PODSUMOWANIE="$(printf '%s\n' "$WYJ" | grep -E '^  (Ran|OK|FAILED)' | tr -s ' ' | tr '\n' ' ')"
  if [ -z "$LOG" ] || [ ! -f "$LOG" ]; then
    echo "+$d dni: nie mam logu testów (kod testy.sh $RC)" >&2
    exit 2
  fi
  # Bez „Ran … tests” zestaw nie dobiegł (zabity, brak pamięci, awaria importu) — cisza w logu to nie „brak bomb”.
  if ! grep -E '^Ran [0-9]+ tests? in ' "$LOG" > /dev/null; then
    echo "+$d dni: zestaw NIE DOBIEGŁ do końca (kod testy.sh $RC) — wynik nieważny. Log: $LOG" >&2
    exit 2
  fi
  if [ "$d" = 0 ]; then
    if [ "$RC" -ne 0 ]; then
      echo "+0 dni (kontrola): CZERWONE — najpierw zwykłe testy.sh; shim albo zestaw jest zepsuty. Log: $LOG" >&2
      exit 2
    fi
    echo "+0 dni (kontrola): zielone ·${PODSUMOWANIE}"
    continue
  fi
  NOWE="$("$PY" -B uruchamianie/zegar/porownaj.py "$LOG" "$ZNANE")"
  case $? in
    0) echo "+$d dni: brak nowych bomb ·${PODSUMOWANIE}(znane artefakty mtime pominięte)" ;;
    1) echo "+$d dni: NOWA BOMBA CZASOWA — testy czerwone tylko z przesuniętym zegarem:"
       printf '%s\n' "$NOWE" | sed 's/^/    /'
       echo "    log: $LOG"
       KOD=1 ;;
    *) echo "+$d dni: nie porównałem logu ($LOG)" >&2; exit 2 ;;
  esac
done
exit $KOD

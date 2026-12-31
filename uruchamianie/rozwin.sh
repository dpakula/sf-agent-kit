#!/bin/bash
# uruchamianie/rozwin.sh — instalacja wydanego Kita na maszynach organizacji (po wydaj.sh). Opis: rozwin.py.
# v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost
# Użycie: bash uruchamianie/rozwin.sh [--sucho] [--maszyny PLIK] [--czekaj-workery S] <wersja> <klon> [MASZYNA …]
exec python3 -I "$(cd "$(dirname "$0")" && pwd)/rozwin.py" "$@"

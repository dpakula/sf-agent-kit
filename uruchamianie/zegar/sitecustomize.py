"""Przesunięty zegar dla testów Kita — TYLKO dla `uruchamianie/testy-zegar.sh` (szukanie bomb czasowych w testach).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

Ładowany przez Pythona automatycznie, gdy ten katalog jest na `PYTHONPATH`. Działa wyłącznie przy ustawionym
`SF_KIT_ZEGAR_DNI=N`: przesuwa `time.time`/`time.time_ns` oraz `datetime.now/utcnow/today` i `date.today` o N dni
(N może być ułamkiem albo zerem — zero to kontrola, że sam shim niczego nie psuje). Bez zmiennej = nic nie robi.

Czego NIE przesuwa: czasu plików (mtime) i zegarów monotonicznych. Testy porównujące wiek pliku z zegarem padają więc
przy każdym przesunięciu — to artefakt metody, nie bomba; ich lista: `znane-artefakty.txt`.
"""
import datetime as _dt
import os
import time

_dni = os.environ.get("SF_KIT_ZEGAR_DNI")
if _dni is not None:
    _SEKUNDY = float(_dni) * 86400
    _time, _time_ns = time.time, time.time_ns
    time.time = lambda: _time() + _SEKUNDY
    time.time_ns = lambda: _time_ns() + int(_SEKUNDY * 1_000_000_000)

    class _DataCzas(_dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromtimestamp(time.time(), tz)

        @classmethod
        def utcnow(cls):
            return cls.utcfromtimestamp(time.time())

        @classmethod
        def today(cls):
            return cls.fromtimestamp(time.time())

    class _Data(_dt.date):
        @classmethod
        def today(cls):
            return cls.fromtimestamp(time.time())

    _DataCzas.__name__, _Data.__name__ = "datetime", "date"
    _dt.datetime, _dt.date = _DataCzas, _Data

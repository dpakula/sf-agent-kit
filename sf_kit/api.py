"""Rozmowa z SalesForge. Wyłącznie biblioteka standardowa — zero `pip install`.

v0.7 (29.12.2026) - APro Agents / klaudiusz-general
  0.7 — SF-622 E7 r3: `domyslni_obserwujacy_api` (`GET /engagement/ticket/config`) — kto dostaje mail „Nowe zgłoszenie”.
v0.6 (29.12.2026) - APro Agents / klaudiusz-general
  0.6 — SF-622 E7: `profil_sprawdz` (`POST /profile-komunikacji/sprawdz`; 404/405/503 sprzed E13 = `BrakTrasy`).

v0.5 (29.12.2026) - APro Agents / cezary-dpakula
  0.5 — SF-622 E6 (tor SF-4): profil komunikacji warstwowy — `profil_rozstrzygnij`, `profil_organizacji`,
        `profil_nadawcy`, `profile`, `profil_po_adresie`, `profil_utworz`, `profil_zmien` (z gałęzi 612 borysa
        `kontakt`, rozszerzone o zakresy organizacja/osoba/para; kontrakt API v1.0 SF-622).

v0.5 (25.12.2026) - APro Agents / ireneusz-localhost
  0.5 — SF-755 (watcher 74cabb94: Kit = główny ciężar API PROD): `Accept-Encoding: gzip` w `_wywolaj` (karta 1601
        422 KB → kilkadziesiąt), `sprawa(…, ostatnie=N)` = kontrakt A (`?wpisy=ostatnie&limit=`), karta z
        `by-number` przekazana do najbliższego `sprawa(id)` (bez drugiego pobrania), `zalaczniki_sprawy`.
v0.4 (14.12.2026) - APro Agents / arek-sf
  0.4 — SF-607 (recenzja 22a2bf9): `BrakOdpowiedzi` — żądanie wyszło, odpowiedzi brak (timeout odczytu,
        zerwane połączenie). Dotąd `TimeoutError`/`RemoteDisconnected` wychodziły z `_wywolaj` surowo
        (traceback, wyjście 1), a `BladAPI(kod=None)` znaczy tylko „nie połączyłem się” = nic nie wyszło.
v0.3 (01.12.2026) - APro Agents / borys-sf
  0.3 — SF-491 1b: poczta sprawy (wiadomości, karta, konta, szkic, akcept, wysyłka z Idempotency-Key);
        `_wywolaj(dodatkowe=)` — nagłówki pojedynczego żądania.
v0.2 (28.09.2026) - APro Agents / borys-sf
  0.2 — SF-86: `potwierdz_odbior(instancja, generacja)`, `dzierzawa()`; SF-87: `puls()`.
v0.1 (14.09.2026) - APro Agents / borys-sf

DLACZEGO `urllib`, A NIE `requests`
═══════════════════════════════════
Bo Kit ma się uruchomić u kogoś, kto nie zna ani nas, ani Pythona — u Codexa Damiana, u
pracownika Krzyśka, u Wójta Michała. Każda zależność to jedno miejsce, w którym uruchomienie
kończy się na `ModuleNotFoundError` zamiast na pracy. `urllib` jest brzydsze w użyciu i ta
brzydota siedzi w tym jednym pliku, żeby reszta Kitu jej nie widziała.

CO TEN MODUŁ ROBI Z BŁĘDAMI
Zamienia kody HTTP na wyjątki, które **mówią człowiekowi, co zrobić** — nie na `HTTPError:
403`. Worker chodzi bez nadzoru; komunikat „403" w logu o trzeciej w nocy nie pomoże nikomu,
a „brakuje uprawnienia tasks:own, poproś administratora" pomoże.
"""
from __future__ import annotations

import gzip
import http.client
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from . import WERSJA

#: Ile czekamy na odpowiedź. Minuta: `codex exec` bywa wolny, ale SAMO API nie ma prawa.
LIMIT_CZASU_S = 60

#: Osobny, dłuższy limit na wysyłkę załączników. Makieta HTML ze zrzutami to megabajty,
#: a zerwanie wysyłki w połowie zostawia sprawę z częścią plików.
LIMIT_CZASU_WYSYLKI_S = 300

#: Ile zadań bierzemy jednym pytaniem. 200 to sufit strony po stronie SalesForge — większa
#: liczba nie da większej strony, da 422.
NA_STRONE = 200

#: Zapisywacz wersji z nagłówków odpowiedzi (ADVERTPR-960, poprawka z przeglądu): serwer
#: niesie `X-Kit-Latest`/`X-Kit-Min` przy KAŻDEJ odpowiedzi na zapytanie z Kita — także
#: 401/403 — a jedynym miejscem, które widzi wszystkie odpowiedzi, jest `_wywolaj`.
#: Podpina się tu przy imporcie `aktualizacje` (`odswiez_z_naglowkow`); `None` = brak
#: zapisu (samodzielne użycie `Klient` bez modułu aktualizacji). Błąd zapisu NIGDY nie
#: przerwie żądania: pamięć podręczna wersji nie jest warunkiem pracy.
_odswiez_wersje_z_naglowkow = None


def podpin_odswiezanie_wersji(funkcja) -> None:
    """`funkcja(latest, min)` — wywoływana z nagłówków każdej odpowiedzi, gdy serwer je niesie."""
    global _odswiez_wersje_z_naglowkow
    _odswiez_wersje_z_naglowkow = funkcja


def _odswiez_wersje_z_naglowkow_jesli_sa(naglowki) -> None:
    """Wersje z nagłówków odpowiedzi → podpięty zapisywacz (patrz stała wyżej)."""
    if naglowki is None or _odswiez_wersje_z_naglowkow is None:
        return
    latest = naglowki.get("X-Kit-Latest")
    minimalna = naglowki.get("X-Kit-Min")
    if not latest and not minimalna:
        return
    try:
        _odswiez_wersje_z_naglowkow(latest, minimalna)
    except Exception:                      # noqa: BLE001 — pamięć podręczna, nie warunek pracy
        pass

#: Bezpiecznik przeglądania, nie limit projektowy. Dwadzieścia stron to 4000 zadań; kolejka,
#: która tego nie mieści, potrzebuje filtru po stronie serwera, a nie kolejnej pętli u klienta.
STRON_NAJWYZEJ = 20
#: SF-755: najmniejsza strona `moje_zadania` przy `ile_najwyzej` (worker: 20 kandydatów → strona 50, nie 200).
STRONA_KANDYDATOW = 50


@dataclass
class WynikSzukania:
    """Zadania znalezione + ILE kolejki przy tym przejrzano.

    Dwie liczby obok listy, bo „nie masz zadań" i „przejrzałem 4000 z 6200 i nie znalazłem"
    to dwie różne wiadomości dla człowieka — a wyglądają identycznie, gdy oddaje się samą
    pustą listę. Obcięcie ma być widoczne.
    """

    zadania: list[dict] = field(default_factory=list)
    przejrzano: int = 0
    wszystkich: int = 0

    @property
    def urwane(self) -> bool:
        """Czy skończyliśmy na bezpieczniku, nie na końcu kolejki."""
        return self.przejrzano < self.wszystkich

    def __iter__(self):
        """Żeby `for z in wynik` i `list(wynik)` dawały zadania — wołający pyta o nie najczęściej."""
        return iter(self.zadania)

    def __len__(self) -> int:
        return len(self.zadania)

    def __bool__(self) -> bool:
        return bool(self.zadania)


#: Ile ciała odpowiedzi błędu trzymamy. 422 niesie STRUKTURALNĄ listę błędów (raport SF-184), którą
#: Kit parsuje — obcięta w połowie JSON-a przestaje być czytelna; pozostałe kody są tylko pokazywane.
LIMIT_TRESCI_BLEDU = 500
LIMIT_TRESCI_BLEDU_422 = 8000


#: SF-755: ile sekund karta pobrana po numerze (`by-number`, pełna) czeka na `sprawa(id)` w tym samym procesie.
#: Krótko: to przekazanie „rozwiązałem numer → czytam kartę”, nie pamięć podręczna (worker żyje godzinami).
KARTA_PO_NUMERZE_S = 30
#: SF-755 kontrakt A: sufit `limit` przy `?wpisy=ostatnie` po stronie SF (`le=200`).
OKNO_KARTY_MAX = 200


def _tresc(odp) -> str:
    """Treść odpowiedzi jako tekst; rozpakowuje gzip (SF-755 — Kit prosi o niego w `_wywolaj`)."""
    dane = odp.read()
    naglowki = getattr(odp, "headers", None)
    if dane and naglowki is not None and (naglowki.get("Content-Encoding") or "").lower() == "gzip":
        dane = gzip.decompress(dane)
    return dane.decode("utf-8", errors="replace") if isinstance(dane, bytes) else str(dane or "")


def _limit_tresci_bledu(kod: int | None) -> int:
    return LIMIT_TRESCI_BLEDU_422 if kod == 422 else LIMIT_TRESCI_BLEDU


def _przytnij_blad(tresc: str, kod: int | None) -> str:
    """Treść błędu do limitu. SF-722 powtarza powód w `komunikat`, więc ciało z powodem ~230–480 znaków przekraczało limit,
    ucięty JSON był nieczytelny i `_detail` gubił powód odmowy. Za długie ciało najpierw traci pola dołożone przez SF-722."""
    limit = _limit_tresci_bledu(kod)
    if len(tresc) > limit:
        try:
            dane = json.loads(tresc)
        except (ValueError, TypeError):
            dane = None
        if isinstance(dane, dict) and "detail" in dane and "komunikat" in dane:
            tresc = json.dumps({k: v for k, v in dane.items() if k not in ("kod", "komunikat")}, ensure_ascii=False)
    return tresc[:limit]


def _brak_odpowiedzi(baza: str, metoda: str, sciezka: str, blad: BaseException) -> str:
    return (f"{baza} nie odpowiedział na {metoda} /{sciezka.lstrip('/')} ({type(blad).__name__}). "
            f"Żądanie wyszło — stan po stronie SF nieznany.")


#: Po 0.25.77 (`--json` = zawsze JSON): status HTTP ostatniej odmowy SF w tym poleceniu — pole `http` w `{"ok": false, …}`.
#: CLI zeruje je przed poleceniem; ustawia `Klient._na_wyjatek`.
STAN_BLEDU: dict = {"http": None}


def _trasa_nieznana(szczegoly: str | None) -> bool:
    """404 nieznanej trasy (FastAPI bez dopasowania): `detail` == "Not Found".

    Po 0.25.77: porównujemy samo `detail`, nie całe ciało. SF-722 dokłada do KAŻDEJ odpowiedzi błędu JSON `kod`
    i `komunikat` (`{"detail": "Not Found", "kod": "nie_znaleziono", "komunikat": "Not Found"}`), więc porównanie
    z `{"detail": "Not Found"}` przestałoby być prawdą i brak trasy wyglądałby jak brak obiektu. Gdy `kod` jest,
    musi być `nie_znaleziono`; sam `kod` nie wystarcza, bo brak obiektu ma ten sam `kod` z innym `detail`."""
    try:
        dane = json.loads(szczegoly or "{}")
    except (ValueError, TypeError):
        return False
    return (isinstance(dane, dict) and dane.get("detail") == "Not Found"
            and dane.get("kod", "nie_znaleziono") == "nie_znaleziono")


def bledy_raportu(blad) -> list[dict]:
    """Lista błędów bloków z odmowy 422 raportu (SF-184) albo pusta, gdy to inna odmowa."""
    try:
        dane = json.loads(getattr(blad, "szczegoly", "") or "{}")
    except (ValueError, TypeError):
        return []
    bledy = dane.get("bledy") if isinstance(dane, dict) else None
    return [b for b in bledy if isinstance(b, dict)] if isinstance(bledy, list) else []


def _detail(tresc: str | None):
    """`detail` z JSON-owej odpowiedzi błędu SF albo None."""
    try:
        return json.loads(tresc or "{}").get("detail")
    except (ValueError, AttributeError):
        return None


class BladAPI(RuntimeError):
    """Błąd rozmowy z SF, z komunikatem pisanym do człowieka."""

    def __init__(self, wiadomosc: str, *, kod: int | None = None, szczegoly: str = ""):
        super().__init__(wiadomosc)
        self.kod = kod
        self.szczegoly = szczegoly


class BrakTrasy(BladAPI):
    """404 `{"detail": "Not Found"}` — SF NIE ZNA tej trasy (FastAPI bez dopasowania), a nie „brak obiektu”.

    Przegląd tras 25.12 (ADVERTPR-1601): kilkanaście poleceń Kita woła trasy zbudowane na gałęziach SF, ale jeszcze
    niewgrane na PROD (organizator, flota/statki, dziennik floty, czujki, pomiar zachowania…). Zwykłe 404 mówiło
    wtedy „nie ma takiego obiektu albo nie masz dostępu”, co prowadziło w złą stronę. Kod zostaje 404, więc dotychczasowa
    obsługa `blad.kod == 404` działa bez zmian."""


class BrakUprawnienia(BladAPI):
    """403 — klucz działa, ale nie wolno mu tej rzeczy. Ponawianie nic nie da."""


class ZlyKlucz(BladAPI):
    """401 — klucz nieznany, wygasły albo niewysłany. Ponawianie nic nie da."""


class BrakOdpowiedzi(BladAPI):
    """Żądanie wyszło do SF, odpowiedź nie przyszła (timeout odczytu, zerwane połączenie, ucięta odpowiedź).

    Stan po stronie SF NIEZNANY: zapis mógł się wykonać. Inaczej niż `BladAPI(kod=None)` z `URLError`
    (odmowa połączenia, DNS, timeout łączenia) — tam żądanie do SF nie doszło.
    """


class PrzekroczonyCzas(BladAPI):
    """0.25.65 (ADVERTPR-1775): wyczerpany limit czasu CAŁEJ operacji (`Klient.termin_konca`) — kolejne żądanie nie
    wyszło albo nie zdążyło. Pojedynczy `timeout` urllib liczy się na operację gniazda, więc bez limitu całości
    kilka wolnych odpowiedzi (albo jedna sącząca się) potrafiło trzymać polecenie minutami bez słowa."""


class Konflikt(BladAPI):
    """409 — ktoś zmienił obiekt przed nami. Pobierz od nowa i spróbuj raz jeszcze."""


class PublikacjaWToku(Konflikt):
    """409 `publikacja_w_toku` (SF-716): serwis właśnie się publikuje — to nie „ktoś zmienił obiekt”.
    `publication_id` = trwająca publikacja (może być None). Czekać na jej koniec, nie ponawiać od razu."""

    def __init__(self, wiadomosc: str, *, kod: int | None = None, szczegoly: str = "",
                 publication_id: str | None = None):
        super().__init__(wiadomosc, kod=kod, szczegoly=szczegoly)
        self.publication_id = publication_id


import re as _re

#: Trzy kształty odmowy uprawnienia w SF (0.14.1): `API key lacks permission: X`,
#: `Missing permission: X or Y`, `Brak uprawnienia: X` — treść `detail` z odpowiedzi 403.
_WZOR_BRAKU = _re.compile(r"(?:lacks permission|Missing permission|Brak uprawnienia):\s*"
                          r"([a-z_]+:[a-z_:\-]+(?:\s+or\s+[a-z_]+:[a-z_:\-]+)*)")


def _detail(tresc: str) -> str:
    """Pole `detail` odpowiedzi błędu SF, gdy jest napisem (ADVERTPR-1561); inaczej ``""``."""
    try:
        d = json.loads(tresc or "")
    except (TypeError, ValueError):
        return ""
    w = d.get("detail") if isinstance(d, dict) else None
    return w.strip()[:400] if isinstance(w, str) else ""


def _brakujace_uprawnienie(tresc: str) -> str:
    """Nazwa brakującego uprawnienia z odpowiedzi 403 (`a` albo `a lub b`) albo ``""``."""
    m = _WZOR_BRAKU.search(tresc or "")
    return m.group(1).replace(" or ", " lub ") if m else ""


class Klient:
    """Cienka warstwa nad `urllib`. Trzyma klucz i Organizację; nic nie zapisuje na dysk."""

    def __init__(self, *, baza: str, klucz: str, organizacja: str = ""):
        self.baza = baza.rstrip("/")
        self._klucz = klucz                  # podkreślenie: nie jest częścią interfejsu
        self.organizacja = organizacja
        #: SF-170: e-mail człowieka, dla którego pracuje asystent — idzie do wpisów jako PODPIS
        #: (`na_rzecz`). Tylko tożsamość: prawa wpisu to nadal prawa tego klucza.
        self.na_rzecz: str | None = None
        #: SF-486: dziennik audytu zapisów (`audyt.Dziennik`) — `None` = nie piszemy nic.
        self.dziennik = None
        #: SF-755: `{ticket_id: (chwila, karta)}` — pełna karta z `by-number`, oddana RAZ najbliższemu `sprawa(id)`.
        self._karta_po_numerze: dict[str, tuple[float, dict]] = {}
        #: SF-755: numer → id w tym procesie (np. `wpis` rozwiązuje sprawę, potem ostrzega o szkicu).
        self.numery: dict[str, str] = {}
        #: 0.25.35: `{id: numer}` dla id wziętych Z PAMIĘCI numerów (`asystent._numer_bez_karty`). 404 na takim id
        #: = pamięć nieaktualna → zapominamy parę (także przy zapisie: `wpis`, `zalacz`…), żeby ponowienie trafiło.
        self.id_z_pamieci: dict[str, str] = {}
        #: SF-7 E1 (0.25.46): bramka wyjścia (`bramka.Bramka`) — po udanym wyjściu `external`/`public` analizuje treść
        #: (obietnice/terminy) i zakłada zadania-bramki. `None` = bez bramki. NIGDY nie przerywa operacji.
        self.bramka = None
        #: 0.25.47 (watcher 77c076d8): bramka w TLE — wpis wraca od razu (numer wpisu przed analizą), przy wyjściu
        #: z procesu Kit czeka ≤ `bramka.LIMIT_S`. `False` = synchronicznie (testy).
        self.bramka_w_tle = True
        #: 0.25.49: ostatnia odpowiedź `GET /me` tego klienta (z początku polecenia) — dla bramki, bez drugiego żądania.
        self.tozsamosc_odpowiedz: dict | None = None
        #: 0.25.65 (ADVERTPR-1775): `time.monotonic()`, po którym Kit nie wysyła kolejnych żądań (`PrzekroczonyCzas`),
        #: a każde żądanie dostaje najwyżej tyle czasu, ile zostało. `None` = bez limitu całości (jak dotąd).
        self.termin_konca: float | None = None
        #: 0.25.65: env `SF_KIT_SLAD_CZASU` = plik — linia na żądanie (czas, metoda, ścieżka, kod, ms; bez treści).
        import os as _os
        self.slad_czasu: str | None = _os.environ.get("SF_KIT_SLAD_CZASU") or None

    def _przed_wyjsciem(self, rodzaj: str, ticket_id: str, tresc: str | None, widocznosc: str) -> None:
        """SF-7 E2 (0.25.59): ostrzeżenie przed wysłaniem do kontrahenta. Lokalnie, bez SF; każdy błąd = linia na stderr.
        Po 0.25.77: najpierw sekret w treści (każda widoczność) — do klienta bez `--mimo-sekretu` = `SekretWTresci`."""
        from .sekrety import sprawdz_przed_wysylka
        sprawdz_przed_wysylka(tresc, widocznosc, rodzaj)
        if self.bramka is None or widocznosc not in ("external", "public") or not tresc:
            return
        try:
            self.bramka.przed_wyjsciem(rodzaj=rodzaj, ticket_id=ticket_id, tresc=tresc)
        except (Exception, SystemExit) as blad:                  # noqa: BLE001 — ostrzeżenie nie jest warunkiem wysyłki
            import sys as _sys
            print(f"bramka obietnic: analiza przed wysłaniem nie wyszła ({type(blad).__name__}: {blad})", file=_sys.stderr)

    def _po_wyjsciu(self, rodzaj: str, ticket_id: str, tresc: str | None, widocznosc: str, wynik) -> None:
        """Hak bramki SF-7 (E1 cień): tylko wyjścia do kontrahenta; każdy błąd = ostrzeżenie, operacja stoi."""
        if self.bramka is None or widocznosc not in ("external", "public") or not tresc:
            self._obietnica_do_bez_zadania(widocznosc, bez_tresci=self.bramka is not None and not tresc)
            return
        zrodlo = str(wynik.get("id") or "") if isinstance(wynik, dict) else ""
        bramka_ = self.bramka
        kopia = self.w_organizacji(self.organizacja)     # osobny obiekt: główny wątek może dalej zmieniać swój
        kopia.na_rzecz = self.na_rzecz
        kopia.bramka = None

        def _praca():
            bramka_.po_wyjsciu(kopia, rodzaj=rodzaj, ticket_id=ticket_id, tresc=tresc, zrodlo_id=zrodlo)
        if self.bramka_w_tle:
            from . import bramka as _bramka
            _bramka.w_tle(_praca)
            return
        try:
            _praca()
        except (Exception, SystemExit) as blad:                  # noqa: BLE001 — bramka w cieniu nie jest warunkiem wysyłki
            import sys as _sys
            print(f"bramka obietnic (cień): analiza nie wyszła ({type(blad).__name__}: {blad}) — wpis JEST wysłany",
                  file=_sys.stderr)

    def _obietnica_do_bez_zadania(self, widocznosc: str, bez_tresci: bool = False) -> None:
        """`--obietnica-do` podane, a zadania-bramki nie będzie — mówimy dlaczego (uwaga z przeglądu 27.12: milczało)."""
        from . import bramka as _bramka
        if not _bramka.OPCJE.get("obietnica_do"):
            return
        if widocznosc not in ("external", "public"):
            powod = (f"wpis jest {widocznosc or 'wewnętrzny'} — bramka obietnic działa tylko przy wiadomościach do klienta "
                     f"(`--widocznosc external`, `odpowiedz`, poczta)")
        elif bez_tresci:
            powod = "wiadomość nie ma treści (same pliki)"
        else:
            powod = ("bramka obietnic jest wyłączona (`sf-kit ustawienia bramka_tryb` albo env `SF_KIT_BRAMKA`; "
                     "u asystenta klienta domyślnie wyłączona)")
        import sys as _sys
        print(f"--obietnica-do: zadania-bramki nie założyłem, bo {powod}. Termin zapisz w treści albo zleć zadanie "
              f"(`sf-kit zlec … --termin`).", file=_sys.stderr)

    def _zapisz_w_dzienniku(self, metoda: str, sciezka: str, cialo, kod: int | None) -> None:
        if self.dziennik is None:
            return
        try:
            self.dziennik.zapisz(metoda, sciezka, cialo=cialo if isinstance(cialo, dict) else None,
                                 organizacja=self.organizacja, kod=kod)
        except Exception:                          # noqa: BLE001 — dziennik nie jest bramką
            pass

    def _naglowki(self) -> dict[str, str]:
        naglowki = {
            "Authorization": f"Bearer {self._klucz}",
            "Accept": "application/json",
            "User-Agent": f"sf-agent-kit/{WERSJA}",
        }
        # Nagłówek POMIJAMY, gdy Organizacji jeszcze nie znamy — a nie wysyłamy pustego.
        # `GET /me` działa bez niego od 15.09 (ADVERTPR-796) i to jest jedyny moment, w którym
        # Kit czyta cokolwiek przed wyborem Organizacji: pusty nagłówek znaczyłby dla serwera
        # „podaję Organizację i jest nią pustka", czyli 403 zamiast odpowiedzi.
        if self.organizacja:
            naglowki["X-Tenant-Id"] = self.organizacja
        return naglowki

    def _wywolaj(self, metoda: str, sciezka: str, *, cialo: dict | None = None,
                 dodatkowe: dict[str, str] | None = None) -> dict | list:
        adres = f"{self.baza}/api/v1/{sciezka.lstrip('/')}"
        dane = None
        # SF-755: gzip tylko tutaj (JSON), NIE w `_naglowki` — tamte nagłówki idą też do pobrania załącznika (bajty pliku).
        naglowki = {**self._naglowki(), "Accept-Encoding": "gzip", **(dodatkowe or {})}
        if cialo is not None:
            dane = json.dumps(cialo, ensure_ascii=False).encode("utf-8")
            naglowki["Content-Type"] = "application/json"

        zadanie = urllib.request.Request(adres, data=dane, headers=naglowki, method=metoda)
        limit = LIMIT_CZASU_S
        if self.termin_konca is not None:
            zostalo = self.termin_konca - time.monotonic()
            if zostalo <= 0:
                self._slad_czasu(metoda, sciezka, "limit", 0.0)
                raise PrzekroczonyCzas(f"limit czasu operacji wyczerpany przed {metoda} {sciezka.split('?')[0]}")
            limit = min(LIMIT_CZASU_S, max(1.0, zostalo))
        start = time.monotonic()
        try:
            with urllib.request.urlopen(zadanie, timeout=limit) as odp:
                tresc = _tresc(odp)
                _odswiez_wersje_z_naglowkow_jesli_sa(odp.headers)
                self._zapisz_w_dzienniku(metoda, sciezka, cialo, getattr(odp, "status", 200))
                self._slad_czasu(metoda, sciezka, getattr(odp, "status", 200), time.monotonic() - start)
                return json.loads(tresc) if tresc else {}
        except urllib.error.HTTPError as blad:
            self._slad_czasu(metoda, sciezka, blad.code, time.monotonic() - start)
            self._zapisz_w_dzienniku(metoda, sciezka, cialo, blad.code)
            tresc = ""
            try:
                tresc = _przytnij_blad(_tresc(blad), blad.code)
            except Exception:                      # noqa: BLE001 — treść błędu jest dodatkiem
                pass
            _odswiez_wersje_z_naglowkow_jesli_sa(getattr(blad, "headers", None))
            wyjatek = self._na_wyjatek(blad.code, metoda, sciezka, tresc, self.organizacja)
            if blad.code == 404:
                self._zapomnij_nieaktualny_numer(sciezka, wyjatek)
            raise wyjatek from None
        except urllib.error.URLError as blad:
            self._slad_czasu(metoda, sciezka, "brak-polaczenia", time.monotonic() - start)
            self._zapisz_w_dzienniku(metoda, sciezka, cialo, None)
            raise BladAPI(
                f"nie mogę połączyć się z {self.baza} ({blad.reason}). "
                f"Sprawdź adres i sieć — to nie jest problem z kluczem.") from None
        except (OSError, http.client.HTTPException) as blad:
            # `urlopen` owija w URLError tylko wysyłkę; `getresponse()`/`read()` rzucają surowo (TimeoutError,
            # RemoteDisconnected, IncompleteRead). Żądanie już wyszło — SF mógł je wykonać.
            self._slad_czasu(metoda, sciezka, "brak-odpowiedzi", time.monotonic() - start)
            self._zapisz_w_dzienniku(metoda, sciezka, cialo, None)
            raise BrakOdpowiedzi(_brak_odpowiedzi(self.baza, metoda, sciezka, blad)) from None

    def _slad_czasu(self, metoda: str, sciezka: str, kod, sekundy: float) -> None:
        """0.25.65: linia diagnostyczna na żądanie (bez treści, bez nagłówków); błąd zapisu = cisza."""
        if not self.slad_czasu:
            return
        try:
            with open(self.slad_czasu, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {metoda} {sciezka.split('?')[0]} {kod} "
                        f"{int(sekundy * 1000)}ms org={self.organizacja or '-'}\n")
        except OSError:
            pass

    def _zapomnij_nieaktualny_numer(self, sciezka: str, wyjatek: BaseException) -> None:
        """404 na `tickets/{id}…`, gdzie id przyszło z pamięci numerów → zapomnij parę i powiedz, że ponowienie trafi.
        Nie ponawiamy sami: zapis (wpis, plik) powtórzony automatem mógłby pójść dwa razy."""
        m = re.match(r"tickets/([0-9a-fA-F-]{36})", sciezka.lstrip("/"))
        numer = self.id_z_pamieci.pop(m.group(1), None) if m else None
        if not numer:
            return
        try:
            from .asystent import zapomnij_numer
            zapomnij_numer(self, numer)
        except Exception:                          # noqa: BLE001 — podpowiedź jest dodatkiem, 404 i tak idzie dalej
            return
        wyjatek.args = (f"{wyjatek.args[0] if wyjatek.args else wyjatek} — id sprawy {numer} było w pamięci Kita "
                        f"i jest nieaktualne; zapomniałem je, ponów polecenie.",)

    @staticmethod
    def _na_wyjatek(kod: int, metoda: str, sciezka: str, tresc: str, organizacja: str = "") -> BladAPI:
        """Kod HTTP → wyjątek z instrukcją. Treść odpowiedzi dokładamy, ale nie liczymy na nią.

        Uwaga: `tresc` pochodzi z serwera i MOŻE zawierać wartość pola, które odrzucił walidator
        (422 potrafi wydrukować to, co przysłaliśmy). Dlatego wołający nie powinien wrzucać jej
        do wpisu na sprawie bez zastanowienia — jest tu dla człowieka przy terminalu.
        """
        STAN_BLEDU["http"] = kod                       # `--json`: pole `http` w wyniku błędu
        gdzie = f"{metoda} /{sciezka.lstrip('/')}"
        if kod == 401:
            return ZlyKlucz(
                "klucz nie został przyjęty (401). Uruchom `sf-kit init` i wpisz go jeszcze raz; "
                "jeśli dalej nie działa, poproś administratora o nowy — ten mógł zostać odwołany.",
                kod=kod, szczegoly=tresc)
        if kod == 403:
            brak = _brakujace_uprawnienie(tresc)
            if brak:
                # 0.14.1 (ADVERTPR-976): jaki brak i kogo prosić — uczestnik szkolenia z samym
                # „nie wolno ci tej operacji” nie wie, czy zepsuł Kita, klucz, czy czego prosić.
                gdzie_org = f" w Organizacji {organizacja}" if organizacja else ""
                return BrakUprawnienia(
                    f"Twój klucz nie ma uprawnienia `{brak}`{gdzie_org} ({gdzie}, 403). Klucz działa, "
                    f"ale uprawnienia daje członkostwo w Organizacji — poproś administratora "
                    f"Organizacji o nadanie `{brak}` na Twoim członkostwie. Ponawianie nic nie da.",
                    kod=kod, szczegoly=tresc)
            # SF-694 (0.25.5): 403 bywa też ODMOWĄ Z POWODU (limit paczki plików, typ pliku — SF do wgrania poprawki
            # zwraca je jako ForbiddenError). Powód serwera pokazujemy zawsze; „nie wolno ci” bez niego wyglądało na
            # brak uprawnienia i seweryn szukał go po omacku (22 pliki > limit 20, ADVERTPR-1715).
            powod = _detail(tresc)
            podpowiedz = f" Serwer: {powod}" if powod else ""
            if "/tasks/" in gdzie and metoda == "PATCH":
                # ADVERTPR-1561 (0.24.2): SF mówi DOKŁADNIE, która z reguł `tasks:own` nie przeszła („pozwala
                # ustawić: …”, „nie jest przypisane do ciebie”, „wyłącznie status”). Do 0.24.1 Kit zgadywał
                # „jedno z dwojga” i powód serwera ginął — dariusz (on_hold, 12.12) i k-firma (07.12) szukali
                # przyczyny po omacku. Zgadywanie zostaje tylko jako zapas, gdy serwer nic nie powiedział.
                powod = _detail(tresc)
                podpowiedz = (f" Serwer: {powod}" if powod else
                              " Przy zmianie statusu zadania znaczy to jedno z dwojga: brak "
                              "uprawnienia `tasks:own` (nadawanego na członkostwie — README §2) "
                              "albo to zadanie nie jest przypisane do ciebie.")
            return BrakUprawnienia(
                f"nie wolno ci tej operacji ({gdzie}, 403).{podpowiedz}", kod=kod, szczegoly=tresc)
        if kod == 404 and _trasa_nieznana(tresc):          # samo `detail` (+ `kod` SF-722), nie całe ciało
            return BrakTrasy(
                f"ten serwer SF nie zna trasy {gdzie} (404 Not Found) — funkcja Kita czeka na wgranie po stronie SF "
                f"albo Kit woła złą trasę. Stan tras: `sf-kit pomoc stan tras`; zgłoś: sf-kit uwaga.",
                kod=kod, szczegoly=tresc)
        if kod == 404:
            return BladAPI(
                f"nie ma takiego obiektu albo nie masz do niego dostępu ({gdzie}, 404). "
                f"Te dwie rzeczy wyglądają tak samo celowo.", kod=kod, szczegoly=tresc)
        if kod == 409:
            # 0.25.14 (SF-716): `detail.kod = publikacja_w_toku` to trwające wydanie serwisu, nie konflikt wersji obiektu.
            try:
                szczeg = json.loads(tresc or "{}").get("detail")
            except (ValueError, AttributeError):
                szczeg = None
            if isinstance(szczeg, dict) and szczeg.get("kod") == "publikacja_w_toku":
                pid = szczeg.get("publication_id")
                return PublikacjaWToku(
                    f"ten serwis właśnie się publikuje ({gdzie}, 409 publikacja_w_toku"
                    + (f", trwa wydanie {pid}" if pid else "") + "). Poczekaj na jego koniec i ponów.",
                    kod=kod, szczegoly=tresc, publication_id=str(pid) if pid else None)
            return Konflikt(
                f"ktoś zmienił ten obiekt przed tobą ({gdzie}, 409). Pobierz go od nowa.",
                kod=kod, szczegoly=tresc)
        if kod == 422:
            return BladAPI(
                f"wysłałem coś w złym kształcie ({gdzie}, 422). Odpowiedź mówi, którego pola "
                f"brakuje: {tresc}", kod=kod, szczegoly=tresc)
        if kod == 429 or kod >= 500:
            return BladAPI(
                f"serwer nie dał rady ({gdzie}, {kod}). To nie jest twoja wina — odczekaj "
                f"i spróbuj później.", kod=kod, szczegoly=tresc)
        return BladAPI(f"nieoczekiwana odpowiedź ({gdzie}, {kod}): {tresc}",
                       kod=kod, szczegoly=tresc)

    # ── flota (SF-18) ────────────────────────────────────────────────────────

    def zapisz_migawke_rejestru(self, cialo: dict) -> dict:
        """`PUT /flota/rejestr` — migawka `agents.json` w CAŁOŚCI; oddaje `{przyjeto, rozjazdy}`.

        PUT, bo SF zastępuje migawkę Organizacji — powtórzenie tego samego ciała niczego nie
        psuje, więc tic może wołać to po każdej zmianie pliku bez liczenia, co już wysłał.
        """
        odp = self._wywolaj("PUT", "flota/rejestr", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    # ── zadania ──────────────────────────────────────────────────────────────

    def zadania(self, *, status: str = "queued", limit: int = 50,
                offset: int = 0, slug: str | None = None) -> dict:
        """Jedna STRONA zadań agentów o danym statusie; `slug` = tylko zadania tego agenta (filtr SERWERA).

        Oddaje całą odpowiedź serwera (`items`, `total`, `offset`), a nie samą listę: bez
        `total` wołający nie ma jak odróżnić „to wszystko" od „tyle zmieściło się na stronie".
        """
        parametry = {"assignee_kind": "agent", "status": status, "limit": limit, "offset": offset}
        if slug:
            parametry["assigned_agent_slug"] = slug   # SF-71 (27.09): `GET /tasks?assigned_agent_slug=`
        zapytanie = urllib.parse.urlencode(parametry)
        odp = self._wywolaj("GET", f"tasks?{zapytanie}")
        return odp if isinstance(odp, dict) else {"items": [], "total": 0}

    def szukaj_zadan(self, *, statusy: list[str] | tuple[str, ...], agent_slug: str | None = None,
                     limit: int = 200, offset: int = 0, q: str | None = None) -> dict:
        """Strona zadań kilku statusów naraz, opcjonalnie tylko jednego agenta — filtr PO STRONIE SERWERA
        (`status` wielowartościowy, `assigned_agent_slug`; ADVERTPR-1602, uwaga watchera: skrót id liczył się
        19 s, bo Kit przeglądał całą kolejkę status po statusie i odsiewał u siebie).

        `q` = SF szuka podciągu w tytule, opisie i `external_id` (ILIKE, `tasks/filtry.py`) — NIE w uuid. Kit używa go
        do `external_id` i sam sprawdza dokładną równość na wyniku (ADVERTPR-1602, tor koordynatora)."""
        pola: list[tuple[str, object]] = [("assignee_kind", "agent"), ("limit", limit), ("offset", offset)]
        pola += [("status", s) for s in statusy]
        if agent_slug:
            pola.append(("assigned_agent_slug", agent_slug))
        if q:
            pola.append(("q", q))
        odp = self._wywolaj("GET", f"tasks?{urllib.parse.urlencode(pola)}")
        return odp if isinstance(odp, dict) else {"items": [], "total": 0}

    def typy_blokow(self) -> list[dict]:
        """Katalog rodzajów bloku (`GET /blocks/typy`) — SF-7.

        Pierwsza trasa rdzenia bloków — działała już PRZED rewizją E1, bo rejestr typów
        mieszka w kodzie SF i nie czyta kolumn, których jeszcze nie ma.
        """
        odp = self._wywolaj("GET", "blocks/typy")
        return odp if isinstance(odp, list) else []

    def blok(self, blok_id: str) -> dict:
        """Jeden blok przez rdzeń (`GET /blocks/{id}`) — SF-7.

        Przyjmuje OBA identyfikatory, rdzeniowy i dziennikowy: rdzeń rozwiązuje je sam,
        więc człowiek wkleja ten, który akurat widzi na ekranie. 404 znaczy tu dwie rzeczy
        naraz — „nie ma" i „nie dla ciebie" — i tak ma zostać: rozróżnienie zdradzałoby
        istnienie bloku ponad poziomem pytającego.
        """
        odp = self._wywolaj("GET", f"blocks/{blok_id}")
        return odp if isinstance(odp, dict) else {}

    def os_obiektu(self, entity_type: str, entity_id: str, *, pelna: bool = True,
                   rozwin: str = "", limit: int = 50, kursor: str = "") -> dict:
        """Strona osi obiektu (`GET /timeline/{typ}/{id}`) — z E4a zwijaniem (SF-7).

        `pelna=True` jest domyślką SERWERA i zostaje domyślką Kita (decyzja Damiana 22.09):
        jedna domyślka dla wszystkich klientów, przełączenie na zwiniętą to osobna decyzja
        po UI kapsuły. Klient wiersza poleceń nie ma prawa rozstrzygać jej prywatnie —
        inaczej ta sama sprawa wygląda inaczej w panelu i w Kicie, a rozmowa „widzę osiem,
        a ty pięć" nie ma rozstrzygnięcia.

        `rozwin` działa TYLKO przy `pelna=False`; wysyłamy go wtedy i tylko wtedy, żeby
        serwer nie musiał zgadywać, co znaczy „rozwiń grupę na osi, która i tak jest pełna".
        """
        parametry = {"limit": limit, "pelna": "true" if pelna else "false"}
        if not pelna and rozwin:
            parametry["rozwin"] = rozwin
        if kursor:
            parametry["cursor"] = kursor
        zapytanie = urllib.parse.urlencode(parametry)
        odp = self._wywolaj("GET", f"timeline/{entity_type}/{entity_id}?{zapytanie}")
        return odp if isinstance(odp, dict) else {"entries": []}

    def moje_zadania(self, *, slug: str, status: str = "queued",
                     ile_najwyzej: int | None = None) -> WynikSzukania:
        """Moje zadania — filtr SERWERA po slugu, przez CAŁĄ kolejkę (0.25.3, AU-1 pkt 11).

        Od SF-71 (27.09) `GET /tasks` ma `assigned_agent_slug`. Do 0.25.2 Kit go nie używał (komentarz twierdził,
        że filtra nie ma) i przeglądał stronami kolejkę WSZYSTKICH agentów, odsiewając u siebie. Teraz pyta serwer
        o swoje, a odsiewanie u siebie ZOSTAJE jako bezpiecznik: serwer, który parametru nie zna, odda całą kolejkę
        — wynik nadal będzie poprawny, tylko wolniejszy.

        DLACZEGO STRONICOWANIE, A NIE WIĘKSZY `limit`
        ══════════════════════════════════════════════
        Wersja 0.1 pytała o pierwsze 50 zadań i odsiewała je u siebie. Przy 518 zadaniach
        w kolejce oznaczało to, że agent, którego zadanie stoi na pozycji 51 albo dalszej,
        **nigdy go nie zobaczy** — a worker wygląda wtedy na bezczynnego, nie na zepsutego.
        To jest najgorszy rodzaj usterki: cisza, którą łatwo wziąć za spokój.

        Sufit strony po stronie SF to 200, więc bierzemy po 200 i idziemy `offset`-em aż do
        `total` albo do znalezienia tego, po co przyszliśmy (`ile_najwyzej`). Worker potrzebuje
        JEDNEGO zadania, więc zwykle kończy na pierwszej stronie.

        `STRON_NAJWYZEJ` jest bezpiecznikiem na wypadek kolejki, która rośnie szybciej, niż ją
        czytamy — a nie limitem projektowym. Gdy się o niego obijemy, wynik mówi o tym wprost
        (`urwane`), bo przeszukanie części kolejki i przeszukanie całej dają ten sam wygląd:
        „brak zadań".
        """
        zebrane: list[dict] = []
        przejrzano = 0
        wszystkich = 0

        # SF-755: strona nie większa niż potrzeba — worker pyta co takt o 20 kandydatów, nie o 200 pełnych zadań.
        # Nie mniej niż `STRONA_KANDYDATOW`: serwer bez filtra po slugu (bezpiecznik niżej) przy stronie 1–20
        # przeglądałby kolejkę dziesiątkami żądań.
        na_strone = NA_STRONE if ile_najwyzej is None else max(STRONA_KANDYDATOW, min(NA_STRONE, int(ile_najwyzej)))
        for _ in range(STRON_NAJWYZEJ):
            strona = self.zadania(status=status, limit=na_strone, offset=przejrzano, slug=slug)
            pozycje = strona.get("items") or []
            wszystkich = int(strona.get("total") or 0)
            przejrzano += len(pozycje)

            zebrane.extend(z for z in pozycje
                           if (z.get("assigned_agent_slug") or "") == slug)

            if ile_najwyzej is not None and len(zebrane) >= ile_najwyzej:
                return WynikSzukania(zebrane[:ile_najwyzej], przejrzano, wszystkich)
            # Pusta strona kończy przeglądanie także wtedy, gdy `total` kłamie — inaczej
            # jedno przekłamanie licznika po stronie serwera dałoby dwadzieścia pustych pytań.
            if not pozycje or przejrzano >= wszystkich:
                break

        return WynikSzukania(zebrane, przejrzano, wszystkich)

    def zadanie(self, task_id: str) -> dict:
        return self._wywolaj("GET", f"tasks/{task_id}")

    def dodaj_podzadanie(self, task_id: str, tytul: str) -> dict:
        """`POST /tasks/{id}/subtasks {title}` — nowe podzadanie na końcu listy."""
        odp = self._wywolaj("POST", f"tasks/{task_id}/subtasks", cialo={"title": tytul})
        return odp if isinstance(odp, dict) else {}

    def zmien_podzadanie(self, task_id: str, subtask_id: str, **pola) -> dict:
        """`PATCH /tasks/{id}/subtasks/{sid}` — tylko podane pola (`title`, `completed`)."""
        odp = self._wywolaj("PATCH", f"tasks/{task_id}/subtasks/{subtask_id}", cialo=dict(pola))
        return odp if isinstance(odp, dict) else {}

    def zegar_start(self, task_id: str) -> dict:
        """`POST /tasks/{id}/time-entries/start` — otwarty wpis czasu (drugi start tej samej osoby = 409)."""
        odp = self._wywolaj("POST", f"tasks/{task_id}/time-entries/start", cialo={})
        return odp if isinstance(odp, dict) else {}

    def zegar_stop(self, task_id: str) -> dict:
        """`POST /tasks/{id}/time-entries/stop` — domyka otwarty wpis wołającego, SF przelicza `actual_hours` (brak = 404)."""
        odp = self._wywolaj("POST", f"tasks/{task_id}/time-entries/stop", cialo={})
        return odp if isinstance(odp, dict) else {}

    def ustaw_status(self, task_id: str, status: str, *, wersja: int | None = None) -> dict:
        """Zmiana statusu zadania. **Wymaga `tasks:own`** (ADVERTPR-778) — bez niego 403.

        `tasks:own` działa wyłącznie na zadaniu, którego jesteś wykonawcą, i wyłącznie na
        statusie. Prowadzący pracę ma szersze `plans:write`; worker go nie potrzebuje i nie
        powinien dostać, bo niesie kasowanie cudzych zadań.

        `wersja` (OCC) podawana, gdy ją znamy: serwer odrzuci zmianę, jeśli ktoś ruszył zadanie
        w międzyczasie. Lepszy konflikt niż ciche nadpisanie cudzej decyzji.
        """
        cialo: dict = {"status": status}
        if wersja is not None:
            cialo["version"] = wersja
        wynik = self._wywolaj("PATCH", f"tasks/{task_id}", cialo=cialo)
        # C5 (ADVERTPR-1220): lokalny ślad dla kolektora kosztów — po UDANEJ zmianie, nigdy nie psuje wyniku.
        from . import slad_zadan
        slad_zadan.zapisz(task_id, status, wynik if isinstance(wynik, dict) else None)
        # ADVERTPR-1768 (0.25.10): linia dziennika pracy przez JAWNY hak floty — tylko wykonawca, nigdy nie psuje wyniku.
        try:
            from . import dziennik_pracy
            dziennik_pracy.zapisz_status(task_id, status, wynik if isinstance(wynik, dict) else None)
        except Exception:                               # noqa: BLE001 — pomiar nigdy nie psuje zmiany statusu
            pass
        return wynik

    # ── profil komunikacji (ADVERTPR-612 → SF-622 warstwy) ───────────────────

    def _profil_trasa_622(self, sciezka: str):
        """GET trasy z E5. SF sprzed E13 ma `/profile-komunikacji/{profil_id}`, więc „rozstrzygnij”, „organizacja” i „nadawcy”
        bierze za identyfikator i odpowiada 422 `uuid_parsing`, a NIE 404 (sprawdzone na PROD 29.12). Kod E5 bez rewizji
        622 = 503. W obu wypadkach to brak trasy, nie zły kształt żądania."""
        try:
            return self._wywolaj("GET", sciezka)
        except BrakTrasy:
            raise
        except BladAPI as blad:
            tresc = blad.szczegoly or ""
            if (blad.kod == 422 and "uuid_parsing" in tresc and "profil_id" in tresc) or \
                    (blad.kod == 503 and "profile_komunikacji_622" in tresc):
                raise BrakTrasy(f"ten serwer SF nie ma jeszcze warstw profilu (GET /{sciezka.split('?')[0]}, {blad.kod})",
                                kod=404, szczegoly=tresc) from None
            raise

    def profil_rozstrzygnij(self, email: str | None, nadawca: str | None = None) -> dict:
        """`GET /profile-komunikacji/rozstrzygnij` — profil pole po polu z warstwą przy każdym polu. Bez `email` =
        warstwa Organizacji; `nadawca` (uuid) domyślnie = konto wołającego. Bez dostępu: domyślny, `dostep: brak`."""
        parametry = {k: v for k, v in (("email", email), ("nadawca", nadawca)) if v}
        sciezka = "profile-komunikacji/rozstrzygnij" + ("?" + urllib.parse.urlencode(parametry) if parametry else "")
        return self._profil_trasa_622(sciezka)

    def profil_sprawdz(self, tresc: str, odbiorcy: list[str], *, kanal: str | None = None,
                       sprawa: str | None = None) -> dict:
        """`POST /profile-komunikacji/sprawdz` (SF-622 E7, kontrakt §6): szkic wobec profilu każdego adresata, bez AI.

        Zawsze HTTP 200 (`wynik` ok/ostrzezenie/odmowa) — o wysyłce decyduje Kit. Nadawca = konto klucza. Serwer treści nie
        zapisuje ani nie loguje. SF bez tej trasy: 404 / 405 (dziś PROD: ścieżka pasuje do `/{profil_id}` innej metody)
        albo 503 kodu E5 sprzed rewizji 622 → `BrakTrasy`."""
        cialo: dict = {"odbiorcy": list(odbiorcy), "tresc": tresc}
        if kanal:
            cialo["kanal"] = kanal
        if sprawa:
            cialo["sprawa"] = sprawa
        try:
            return self._wywolaj("POST", "profile-komunikacji/sprawdz", cialo=cialo)
        except BrakTrasy:
            raise
        except BladAPI as blad:
            tresc_bledu = blad.szczegoly or ""
            if blad.kod == 405 or (blad.kod == 503 and "profile_komunikacji_622" in tresc_bledu) or \
                    (blad.kod == 422 and "uuid_parsing" in tresc_bledu and "profil_id" in tresc_bledu):
                raise BrakTrasy(f"ten serwer SF nie ma jeszcze sprawdzania profilu (POST /profile-komunikacji/sprawdz, "
                                f"{blad.kod})", kod=404, szczegoly=tresc_bledu) from None
            raise

    def profil_organizacji(self) -> dict | None:
        """Surowa warstwa Organizacji albo None (404 „nie ma jeszcze profilu”). Brak trasy (`BrakTrasy`) leci dalej."""
        try:
            return self._profil_trasa_622("profile-komunikacji/organizacja")
        except BrakTrasy:
            raise
        except BladAPI as blad:
            if blad.kod == 404:
                return None
            raise

    def profil_nadawcy(self) -> list[dict]:
        """`GET /nadawcy` — konta, które mogą być nadawcą pary (członkowie ∪ flota), bez adresów e-mail."""
        odp = self._profil_trasa_622("profile-komunikacji/nadawcy")
        return list(odp.get("items") or []) if isinstance(odp, dict) else []

    def profile(self, *, q: str = "", zakres: str | None = None, nadawca: str | None = None,
                limit: int = 200, offset: int = 0) -> dict:
        """Jedna strona surowych warstw Organizacji (`items`, `total`); filtr `zakres`, `nadawca` (SF-622)."""
        parametry = {"limit": limit, "offset": offset}
        for k, v in (("q", q), ("zakres", zakres), ("nadawca", nadawca)):
            if v:
                parametry[k] = v
        odp = self._wywolaj("GET", "profile-komunikacji?" + urllib.parse.urlencode(parametry))
        return odp if isinstance(odp, dict) else {"items": [], "total": 0}

    def profil_po_adresie(self, email: str) -> dict | None:
        """Warstwa osoby (`GET /po-adresie`, trasa 612 — jest na PROD) albo None (404 = brak profilu, a nie błąd)."""
        try:
            odp = self._wywolaj("GET", "profile-komunikacji/po-adresie?" + urllib.parse.urlencode({"email": email}))
        except BrakTrasy:
            raise
        except BladAPI as blad:
            if blad.kod == 404:
                return None
            raise
        return odp if isinstance(odp, dict) else None

    def profil_utworz(self, dane: dict) -> dict:
        """`POST` — ten sam żywy klucz zakresu = 409 (`Konflikt`). Profil Organizacji: admin Organizacji (403)."""
        return self._wywolaj("POST", "profile-komunikacji", cialo=dane)

    def profil_zmien(self, profil_id: str, wersja: int, zmiany: dict) -> dict:
        """`PATCH` z blokadą wersji: zmiana od naszego odczytu = 409 (`Konflikt`), nic nie nadpisane."""
        return self._wywolaj("PATCH", f"profile-komunikacji/{urllib.parse.quote(str(profil_id))}",
                             cialo={"wersja": int(wersja), **zmiany})

    def zmien_tytul(self, task_id: str, tytul: str, *, wersja: int) -> dict:
        """Nowy tytuł zadania (SF-779) — ZAWSZE z `version` (OCC): zmiana w międzyczasie = 409, nic nie nadpisze.

        Prawo: prowadzący (`plans:write` / `tasks:manage`). Wykonawca z `tasks:own` zmienia wyłącznie status — SF
        odpowie 403 z powodem (ADVERTPR-778). Długość tytułu waliduje SF (limit z kolumny, 422 z polem)."""
        return self._wywolaj("PATCH", f"tasks/{task_id}", cialo={"title": tytul, "version": int(wersja)})

    # ── sprawy: profil ASYSTENT (v0.3) ──────────────────────────────────────────

    def zaloz_sprawe(self, *, tytul: str, opis: str, priorytet: str = "medium",
                     kategoria: str | None = None,
                     obserwatorzy: list[str] | None = None,
                     szkic: bool = False, przypisany: str | None = None) -> dict:
        """Nowa sprawa w Organizacji klucza. Wymaga `tickets:write`.

        `obserwatorzy` to identyfikatory KONT (nie adresy) — SalesForge sprawdza przy tym
        członkostwo w tej Organizacji. Podajemy ich jawnie, bo backend przy kluczu API
        **nie dopisuje nikogo poza samym autorem** (`create_ticket`: „skip for API key").
        Sprawa założona przez agenta spoza floty bez obserwujących nie powiadomiłaby nikogo —
        czyli leżałaby, wyglądając na zgłoszoną.

        `szkic=True` (SF-4) zakłada sprawę w **wersji roboczej**: nie idzie żadne powiadomienie,
        sprawy nie ma na listach ani w licznikach, obserwujący siedzą w niej od początku i pocztę
        dostaną dopiero w chwili publikacji. **Publikacji agent nie wykona** — to akt człowieka
        (`POST /tickets/{id}/publikuj` odmawia kluczowi API). Po to właśnie jest szkic: agent
        przygotowuje, człowiek wpuszcza do obiegu.
        """
        cialo: dict = {"title": tytul, "description": opis, "priority": priorytet}
        if kategoria:
            cialo["category"] = kategoria
        if obserwatorzy:
            cialo["watcher_user_ids"] = list(obserwatorzy)
        if szkic:
            cialo["szkic"] = True
        if przypisany:                   # 0.19 (SF-496 pkt 4): TicketCreateRequest.assignee_user_id
            cialo["assignee_user_id"] = przypisany
        return self._wywolaj("POST", "tickets", cialo=cialo)

    #: Sufit strony `GET /tickets` (`per_page` ≤ 100 po stronie SF).
    SPRAW_NA_STRONE = 100

    def alert(self, cialo: dict) -> dict:
        """SF-598/SF-607 e1: `POST /console/alerty` — blok `info` u adresatów + drabina push → e-mail → SMS.
        → `{priorytet, bloki: [{id, numer, adresat}], plan}`; 422 = adresat spoza Organizacji / eskalacja wyłączona."""
        return self._wywolaj("POST", "console/alerty", cialo=cialo)

    def ustawienia_alertow(self) -> dict:
        """SF-598: `GET /console/alerty/ustawienia` — eskalacja Organizacji (adresaci, priorytet, plany); `console:read`."""
        return self._wywolaj("GET", "console/alerty/ustawienia")

    def zmien_ustawienia_alertow(self, zmiany: dict) -> dict:
        """SF-598: `PUT /console/alerty/ustawienia` — tylko podane pola; SF przyjmie od owner/admin Organizacji."""
        return self._wywolaj("PUT", "console/alerty/ustawienia", cialo=zmiany)

    def domyslni_obserwujacy_api(self) -> list[str] | None:
        """Adresy, które SF dopisuje jako obserwujących sprawy zakładanej KLUCZEM API (ADVERTPR-791), PRZED `ticket.created`
        — więc to oni dostają mail „Nowe zgłoszenie” z opisem. `GET /engagement/ticket/config` (odczyt: każdy uwierzytelniony).
        None = nie ustawiono (SF dopisuje koordynatora Organizacji, czyli zespół); `[]` = nikogo."""
        odp = self._wywolaj("GET", "engagement/ticket/config")
        wartosc = ((odp or {}).get("config") or {}).get("domyslni_obserwujacy_api") if isinstance(odp, dict) else None
        return [str(a).strip().lower() for a in wartosc if str(a).strip()] if isinstance(wartosc, list) else None

    def czlonek(self, email: str) -> dict:
        """SF-170: członek TEJ Organizacji po adresie → `{user_id, email, nazwa}`; 404 = nie członek."""
        return self._wywolaj("GET", "tenants/biezaca/czlonek?" + urllib.parse.urlencode({"email": email}))

    # ── przypisani sprawy (ADVERTPR-1625; SF: tickets/router.py, docs/API-PRZYPISANI.md) ──────────────
    # Klucz API potrzebuje `tickets:assign` (ADVERTPR-592 §7) do zapisu; odczyt — członkostwo.

    def przypisani(self, ticket_id: str) -> list[dict]:
        """`GET /tickets/{id}/przypisani` → lista osób `{user_id, nazwa, kind, glowny, …}`; pusto = bez wykonawcy."""
        odp = self._wywolaj("GET", f"tickets/{ticket_id}/przypisani")
        lista = odp.get("przypisani") if isinstance(odp, dict) else None
        return lista if isinstance(lista, list) else []

    def dopnij_przypisanego(self, ticket_id: str, user_id: str) -> list[dict]:
        """`POST /tickets/{id}/przypisani/{user_id}` — idempotentnie (już przypisany = 200)."""
        odp = self._wywolaj("POST", f"tickets/{ticket_id}/przypisani/{user_id}")
        return (odp.get("przypisani") or []) if isinstance(odp, dict) else []

    def odepnij_przypisanego(self, ticket_id: str, user_id: str) -> list[dict]:
        """`DELETE /tickets/{id}/przypisani/{user_id}` — idempotentnie; ostatni = sprawa bez wykonawcy."""
        odp = self._wywolaj("DELETE", f"tickets/{ticket_id}/przypisani/{user_id}")
        return (odp.get("przypisani") or []) if isinstance(odp, dict) else []

    def ustaw_przypisanych(self, ticket_id: str, user_ids: list[str]) -> list[dict]:
        """`PUT /tickets/{id}/przypisani` — pełny zestaw, pierwszy = główny."""
        odp = self._wywolaj("PUT", f"tickets/{ticket_id}/przypisani", cialo={"user_ids": list(user_ids)})
        return (odp.get("przypisani") or []) if isinstance(odp, dict) else []

    def sprawy_osoby(self, przypisany: str, *, limit: int = 100) -> tuple[list[dict], int | None, bool]:
        """SF-170: sprawy, w których osoba jest DOWOLNYM przypisanym → `(lista, poza_zasiegiem, zna_filtr)`.

        `zna_filtr=False` = SF sprzed SF-170: nieznany parametr FastAPI pomija po cichu i oddaje
        WSZYSTKIE sprawy (ta sama pułapka co `limit` przed 0.11). Rozpoznajemy to po braku
        `poza_zasiegiem` w odpowiedzi i mówimy wprost, zamiast podać całą Organizację jako „sprawy człowieka".
        """
        parametry = {"przypisany": przypisany, "page": 1, "per_page": min(self.SPRAW_NA_STRONE, limit)}
        odp = self._wywolaj("GET", f"tickets?{urllib.parse.urlencode(parametry)}")
        if not isinstance(odp, dict) or "poza_zasiegiem" not in odp:
            return [], None, False
        return list(odp.get("items") or [])[:limit], odp.get("poza_zasiegiem"), True

    def sprawy(self, *, limit: int = 50, szukaj: str | None = None, widok: str | None = None) -> list[dict]:
        """Sprawy widoczne dla tego klucza w jego Organizacji — do `limit`, strona po stronie.

        `GET /tickets` stronicuje przez `page`/`per_page` (≤ 100) i NIE ZNA `limit`: do 0.11
        Kit wysyłał `limit`, FastAPI go po cichu pomijał i wracało 25 ostatnich spraw. Skutek:
        `wpis`, `zalacz`, `os`, `odbierz` nie znajdowały sprawy starszej niż 25 ostatnich
        („nie znalazłem ADVERTPR-782 w tej Organizacji", choć jest). `szukaj` idzie jako
        `search` — SF dopasowuje nim także numer sprawy, więc zawęża listę do kandydatów.
        """
        wynik: list[dict] = []
        strona = 1
        while len(wynik) < limit:
            parametry = {"page": strona, "per_page": min(self.SPRAW_NA_STRONE, limit)}
            if szukaj:
                parametry["search"] = szukaj
            if widok:
                # 0.20.2 (SF-486 pkt 2): `widok=leady` — domyślna lista NIE pokazuje spraw rodzaju Lead.
                parametry["widok"] = widok
            odp = self._wywolaj("GET", f"tickets?{urllib.parse.urlencode(parametry)}")
            if isinstance(odp, dict):
                pozycje = odp.get("items") or odp.get("pozycje") or []
                stron = int(odp.get("pages") or 1)
            else:
                pozycje, stron = (odp if isinstance(odp, list) else []), 1
            wynik += pozycje
            if not pozycje or strona >= stron:
                break
            strona += 1
        return wynik[:limit]

    def lead(self, ticket_id: str) -> dict:
        """`GET /tickets/{id}/lead` (SF-488) — karta leada: osoba, formularz, źródło, zgody, stan przekazania do CRM."""
        odp = self._wywolaj("GET", f"tickets/{ticket_id}/lead")
        return odp if isinstance(odp, dict) else {}

    def powiadomienia_leadow(self) -> list[str]:
        """`GET /tickets/widoki/leady/powiadomienia` (STUDIO-2) — odbiorcy maila o nowym leadzie z formularza w Organizacji
        klucza. Czyta każdy członek; klucz API potrzebuje `tickets:read`. Pusta lista = SF nie wysyła maila o leadzie.
        ADVERTPR-1622 (k-przystan): tabela stanu czujek leadów (ADVERTPR-1581) bez ręcznego API."""
        odp = self._wywolaj("GET", "tickets/widoki/leady/powiadomienia")
        emaile = odp.get("emaile") if isinstance(odp, dict) else None
        return [str(e) for e in emaile] if isinstance(emaile, list) else []

    def integracje_sklepu(self) -> list[dict]:
        """`GET /shop/integrations` (ADVERTPR-1424) — integracje lustra sklepu z licznikiem 24 h.

        Trasa wpuszcza tylko ownera/admina Organizacji, resztę zbywa 404 (nie zdradza, co istnieje).
        """
        odp = self._wywolaj("GET", "shop/integrations")
        return odp if isinstance(odp, list) else []

    def zdarzenia_sklepu(self, integracja_id: str, *, limit: int = 20, tylko_odrzuty: bool = False) -> list[dict]:
        """`GET /shop/integrations/{id}/events` (ADVERTPR-1424) — ostatnie zdarzenia ingestu, najnowsze pierwsze.

        Serwer tnie `limit` do 200. `tylko_odrzuty` = same odrzucone, z `reject_reason`.
        """
        parametry = {"limit": limit}
        if tylko_odrzuty:
            parametry["tylko_odrzuty"] = "true"
        odp = self._wywolaj("GET", f"shop/integrations/{urllib.parse.quote(integracja_id, safe='')}/events?"
                                   f"{urllib.parse.urlencode(parametry)}")
        return odp if isinstance(odp, list) else []

    def katalog_sklepu(self, *, warianty: bool = False, szukaj: str | None = None, integracja_id: str | None = None,
                       tylko_aktywne: bool = False, limit: int = 50, offset: int = 0) -> dict:
        """`GET /shop/products/grouped` (produkty) albo `GET /shop/products` (warianty) — ADVERTPR-1772, tylko odczyt.

        Członek Organizacji z modułem `shop` (bez owner/admin). Odpowiedź `{razem, pozycje, zsynchronizowano}`;
        produkty dokładają `warstwa_grupujaca` i `wariantow_bez_kontenera`. Serwer: `limit` 1–200."""
        parametry: dict = {"limit": max(1, min(int(limit), 200)), "offset": max(0, int(offset))}
        if szukaj:
            parametry["szukaj"] = szukaj
        if integracja_id:
            parametry["integration_id"] = integracja_id
        if tylko_aktywne:
            parametry["tylko_aktywne"] = "true"
        trasa = "shop/products" if warianty else "shop/products/grouped"
        odp = self._wywolaj("GET", f"{trasa}?{urllib.parse.urlencode(parametry)}")
        return odp if isinstance(odp, dict) else {}

    def produkt_sklepu(self, produkt_id: str) -> dict:
        """`GET /shop/products/{id}` (ADVERTPR-1772) — produkt, jego warianty i ostatnie zamówienia."""
        odp = self._wywolaj("GET", f"shop/products/{urllib.parse.quote(produkt_id, safe='')}")
        return odp if isinstance(odp, dict) else {}

    def dokumenty_kb(self, *, q: str | None = None, limit: int = 200, offset: int = 0) -> list:
        """`GET /knowledge/documents` (SF-780) — dokumenty KB widoczne dla klucza, także szkice, archiwum i po
        ważności (`include_expired`); `q` = każde słowo w tytule/treści. `limit` ≤ 200."""
        parametry = {"include_expired": "true", "limit": max(1, min(int(limit), 200)), "offset": max(0, int(offset))}
        if q:
            parametry["q"] = q
        odp = self._wywolaj("GET", f"knowledge/documents?{urllib.parse.urlencode(parametry)}")
        return odp if isinstance(odp, list) else []

    def dokument_kb(self, dokument_id: str) -> dict:
        """`GET /knowledge/documents/{id}` (SF-780) — cały dokument (`body`, `blocks`, status, rodzaj)."""
        odp = self._wywolaj("GET", f"knowledge/documents/{urllib.parse.quote(dokument_id, safe='')}")
        return odp if isinstance(odp, dict) else {}

    def dodaj_dokument_kb(self, cialo: dict) -> dict:
        """`POST /knowledge/documents` (SF-780; `knowledge:write`). Serwer NIE pilnuje dubla tytułu — robi to Kit."""
        odp = self._wywolaj("POST", "knowledge/documents", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    def popraw_dokument_kb(self, dokument_id: str, cialo: dict) -> dict:
        """`PATCH /knowledge/documents/{id}` (SF-780; `knowledge:write`) — tylko podane pola."""
        odp = self._wywolaj("PATCH", f"knowledge/documents/{urllib.parse.quote(dokument_id, safe='')}", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    def kursy_szkolen(self) -> list:
        """`GET /admin/training/courses?status=all` (SF-776) — lista kursów Organizacji z metadanymi, także szkice
        i zarchiwizowane. Panel autora: `training:manage` albo owner/admin; inaczej 403."""
        odp = self._wywolaj("GET", "admin/training/courses?status=all")
        return odp if isinstance(odp, list) else []

    def kurs_szkolenia(self, kurs_id: str) -> dict:
        """`GET /admin/training/courses/{id}` (SF-776) — kurs ze slajdami (`blocks`, `tekst_lektora`). Tylko odczyt.
        NIE `/training/courses/{id}/play`: odtwarzacz zapisuje wołającego na kurs."""
        odp = self._wywolaj("GET", f"admin/training/courses/{urllib.parse.quote(kurs_id, safe='')}")
        return odp if isinstance(odp, dict) else {}

    def wariant_sklepu(self, wariant_id: str) -> dict:
        """`GET /shop/products/variants/{id}` (ADVERTPR-1772) — wariant, jego produkt (jeśli przyszedł) i zamówienia."""
        odp = self._wywolaj("GET", f"shop/products/variants/{urllib.parse.quote(wariant_id, safe='')}")
        return odp if isinstance(odp, dict) else {}

    def szukaj_doslownie(self, q: str, *, zakres: list[str], limit: int = 20, offset: int = 0) -> dict:
        """`GET /szukaj` (SF-349 W2) — dosłownie po sprawach, wpisach i KB; limit klucza 30/min (429)."""
        parametry = {"q": q, "zakres": ",".join(zakres), "limit": max(1, min(int(limit), 100)),
                     "offset": max(0, int(offset))}
        odp = self._wywolaj("GET", f"szukaj?{urllib.parse.urlencode(parametry)}")
        return odp if isinstance(odp, dict) else {}

    def szukaj_wektorowo(self, zapytanie: str, *, zrodla: list[str] | None = None, sprawa_id: str | None = None,
                         limit: int = 8) -> dict:
        """`POST /retrieval/szukaj` (ADVERTPR-634) — po znaczeniu; POST, żeby pytanie nie lądowało w logach adresów."""
        cialo: dict = {"zapytanie": zapytanie, "limit": max(1, min(int(limit), 50))}
        if zrodla:
            cialo["zrodla"] = zrodla
        if sprawa_id:
            cialo["sprawa_id"] = sprawa_id
        odp = self._wywolaj("POST", "retrieval/szukaj", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    def nadaj_termin(self, *, entity_type: str, entity_id: str, due_at: str, kind: str = "due",
                     all_day: bool = True, label: str | None = None) -> dict:
        """`POST /calendar/terminy` (tabela `entity_deadlines`) — nadaj albo przesuń termin; idempotentne po (encja, kind)."""
        cialo: dict = {"entity_type": entity_type, "entity_id": entity_id, "due_at": due_at, "kind": kind,
                       "all_day": all_day}
        if label:
            cialo["label"] = label[:120]
        odp = self._wywolaj("POST", "calendar/terminy", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    def rozmowy_czatu(self, *, stan: str | None = None, limit: int = 50, offset: int = 0) -> dict:
        """`GET /rozmowy-czatu` (SF-452 E2, ADVERTPR-1754) — rozmowy z czatu Przystani, najświeższe najpierw.

        `stan`: otwarte | trwa | czeka_na_czlowieka | zakonczona (brak = wszystkie); klucz API: `tickets:read`.
        Odpowiedź `{"pozycje": [...], "razem": N}`. To NIE jest `/rozmowy` (okno koordynatora, SF-44)."""
        parametry: dict = {"limit": limit, "offset": offset}
        if stan:
            parametry["stan"] = stan
        odp = self._wywolaj("GET", f"rozmowy-czatu?{urllib.parse.urlencode(parametry)}")
        return odp if isinstance(odp, dict) else {"pozycje": [], "razem": 0}

    # ── moduł Stron, etap B: zapis treści i wydania (ADVERTPR-1435; trasy PROD c5860555) ─────────────────────────

    def _sites(self, site_id: str, pod: str) -> str:
        return f"sites/{urllib.parse.quote(site_id, safe='')}/{pod.lstrip('/')}"

    def waliduj_blok(self, site_id: str, blok: dict) -> dict:
        """`POST /sites/{id}/bloki/waliduj` — bez zapisu; 200 z `poprawny` (nie 422)."""
        odp = self._wywolaj("POST", self._sites(site_id, "bloki/waliduj"), cialo={"blok": blok})
        return odp if isinstance(odp, dict) else {"poprawny": False, "blad": "nieoczekiwana odpowiedź"}

    def zapisz_tresc_strony(self, site_id: str, page_id: str, bloki: list, *, notatka: str | None = None,
                            etag: str | None = None) -> dict:
        """`PUT …/pages/{p}/tresc` — PEŁNA lista bloków = nowa wersja robocza (strona w sieci bez zmian).
        `etag` z odczytu → `If-Match`: gdy ktoś zmienił treść w międzyczasie, SF odda 409, a nie nadpisze."""
        cialo: dict = {"bloki": bloki}
        if notatka:
            cialo["notatka"] = notatka[:300]
        odp = self._wywolaj("PUT", self._sites(site_id, f"pages/{urllib.parse.quote(page_id, safe='')}/tresc"),
                            cialo=cialo, dodatkowe={"If-Match": etag} if etag else None)
        return odp if isinstance(odp, dict) else {}

    def zmien_meta_strony(self, site_id: str, page_id: str, cialo: dict, *, etag: str | None = None) -> dict:
        """`PATCH …/pages/{p}` (SF-760 cz. 2): `tytul` i/lub PEŁNY słownik `meta` — SF ZASTĘPUJE `meta` w całości
        (`setattr`), więc wołający scala go z odczytem. Zmiana od razu w bazie, w sieci po najbliższym wydaniu.
        `etag` → `If-Match`: rozjazd = 409 z aktualną stroną, nie ciche nadpisanie."""
        odp = self._wywolaj("PATCH", self._sites(site_id, f"pages/{urllib.parse.quote(page_id, safe='')}"),
                            cialo=cialo, dodatkowe={"If-Match": etag} if etag else None)
        return odp if isinstance(odp, dict) else {}

    def zatwierdz_strone(self, site_id: str, page_id: str) -> dict:
        """`POST …/pages/{p}/publikuj` — ZATWIERDZA wersję roboczą (wejdzie do najbliższego wydania)."""
        odp = self._wywolaj("POST", self._sites(site_id, f"pages/{urllib.parse.quote(page_id, safe='')}/publikuj"))
        return odp if isinstance(odp, dict) else {}

    def przywroc_wersje_strony(self, site_id: str, page_id: str, wersja_id: str, *, etag: str | None = None) -> dict:
        """`POST …/pages/{p}/przywroc` — wskazana wersja wraca jako NOWA wersja robocza (bieżący szkic zostaje)."""
        cialo: dict = {"wersja_id": wersja_id}
        if etag:
            cialo["wersja_bazowa"] = etag
        odp = self._wywolaj("POST", self._sites(site_id, f"pages/{urllib.parse.quote(page_id, safe='')}/przywroc"),
                            cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    def wydaj_serwis(self, site_id: str, *, kiedy: str | None = None, klucz_idempotencji: str | None = None) -> dict:
        """`POST …/publish` (teraz) albo `POST …/publikacje/zaplanuj` (`kiedy`, ISO) — wydanie z wersji ZATWIERDZONYCH.
        Budowa trwa minuty: brak odpowiedzi / 504 NIE znaczy błędu — stan czyta się z `publications`."""
        if kiedy:
            odp = self._wywolaj("POST", self._sites(site_id, "publikacje/zaplanuj"),
                                cialo={"kiedy": kiedy, "zakres": "cala", "tryb": "wewnetrzny"})
        else:
            # SF-716: `Idempotency-Key` — ponowienie z tym samym kluczem (24 h) oddaje TĘ SAMĄ publikację, nie nową.
            odp = self._wywolaj("POST", self._sites(site_id, "publish"), cialo={"tryb": "wewnetrzny"},
                                dodatkowe={"Idempotency-Key": klucz_idempotencji} if klucz_idempotencji else None)
        return odp if isinstance(odp, dict) else {}

    def przywroc_wydanie(self, site_id: str, publikacja_id: str) -> dict:
        """`POST …/publications/{pid}/przywroc` (pages:admin) — serwis ze SKŁADU wskazanego wydania (nowy wpis)."""
        odp = self._wywolaj("POST", self._sites(site_id, f"publications/{urllib.parse.quote(publikacja_id, safe='')}"
                                                         f"/przywroc"))
        return odp if isinstance(odp, dict) else {}

    def podglad_strony(self, site_id: str, page_id: str) -> dict:
        """SF-795: `POST /sites/{id}/podglad?pelny=1` z `page_id` — PEŁNY dokument wersji roboczej (bez zapisu).
        Odpowiedź `PodgladOut`: `html`, `blokow`, `pelny`."""
        odp = self._wywolaj("POST", self._sites(site_id, "podglad?pelny=1"), cialo={"page_id": page_id, "pelny": True})
        return odp if isinstance(odp, dict) else {}

    def zapis_ustawien_serwisu(self, site_id: str, metoda: str, pod: str, *, cialo: dict | None = None,
                               zapytanie: dict | None = None) -> dict:
        """Etap C (ADVERTPR-1435): `PUT/POST /sites/{id}/<zgody/*|analityka|nawigacja|manifest/*>` — pages:admin.
        Trasy i pola sprawdza `strony_modul.cialo_ustawien`; tu tylko wysyłka."""
        if metoda not in ("PUT", "POST"):
            raise ValueError(metoda)
        sciezka = self._sites(site_id, pod) + (f"?{urllib.parse.urlencode(zapytanie)}" if zapytanie else "")
        odp = self._wywolaj(metoda, sciezka, cialo=cialo if cialo is not None else ({} if metoda == "POST" else None))
        return odp if isinstance(odp, dict) else {}

    def zmien_pola_serwisu(self, site_id: str, zmiany: dict) -> dict:
        """SF-792: `PATCH /sites/{id}` (pages:admin) — pola serwisu (`domena`, `publikacja_base`, …); pole pominięte =
        bez zmian. Pola i wartości sprawdza `strony_modul.wczytaj_ustawienia_pol`; tu tylko wysyłka. Oddaje kartę po."""
        odp = self._wywolaj("PATCH", f"sites/{urllib.parse.quote(site_id, safe='')}", cialo=dict(zmiany))
        return odp if isinstance(odp, dict) else {}

    def wgraj_obraz_serwisu(self, site_id: str, plik, *, alt: str = "") -> dict:
        """SF-793: `POST /sites/{id}/assets` (pages:write), multipart: `plik` + `alt`. SF rozpoznaje format z bajtów;
        ten sam plik drugi raz = ten sam obraz (id = sha256[:32]). Oddaje `AssetOut`."""
        from . import multipart
        cialo, typ = multipart.zloz({"alt": alt or ""}, [plik], nazwa_pola_plikow="plik")
        odp = self._wywolaj_surowo("POST", self._sites(site_id, "assets"), dane=cialo, typ_tresci=typ)
        return odp if isinstance(odp, dict) else {}

    def wycofaj_serwis(self, site_id: str) -> dict:
        """`POST …/publications/wycofaj` (pages:admin) — GASI CAŁY publiczny adres serwisu. Treść zostaje w bazie;
        ponowne włączenie = wydanie (`publish`)."""
        odp = self._wywolaj("POST", self._sites(site_id, "publications/wycofaj"))
        return odp if isinstance(odp, dict) else {}

    def konta_kanalu(self, kanal: str) -> list[dict]:
        """`GET /kanaly/konta?kanal=` (SF-393) — konta kanału widoczne dla pytającego (konto Organizacji: rola odczyt).

        Przed migracją rejestru kanałów SF oddaje 503."""
        odp = self._wywolaj("GET", f"kanaly/konta?{urllib.parse.urlencode({'kanal': kanal})}")
        pozycje = odp.get("pozycje") if isinstance(odp, dict) else None
        return pozycje if isinstance(pozycje, list) else []

    def pojazdy(self, serwis: str, parametry: dict) -> dict:
        """`GET /pojazdy/{serwis}` (SF-751) — stok aut z CRM dealera: filtry, agregaty, limit ≤ 500.

        Członek Organizacji źródła stoku albo Organizacji, której stok udostępniono; inaczej 404 (jak nieznany serwis)."""
        odp = self._wywolaj("GET", f"pojazdy/{urllib.parse.quote(serwis, safe='')}?"
                                   f"{urllib.parse.urlencode(parametry)}")
        return odp if isinstance(odp, dict) else {}

    def strony(self) -> list[dict]:
        """`GET /sites` (SF-608) — strony Organizacji widoczne dla klucza (konto z zakresem widzi tylko swoje)."""
        odp = self._wywolaj("GET", "sites")
        return odp if isinstance(odp, list) else []

    def odczyt_serwisu(self, site_id: str, podsciezka: str = "") -> dict | list | None:
        """ADVERTPR-1435 etap A: `GET /sites/{id}[/podścieżka]` — tylko odczyt modułu Stron (karta, pages, tresc, wersje,
        publications, stan-sieci, wydanie/podglad, manifest, zgody, analityka, nawigacja). Odpowiedź bez zmian."""
        sciezka = f"sites/{urllib.parse.quote(site_id, safe='')}"
        if podsciezka:
            sciezka += "/" + podsciezka.lstrip("/")
        return self._wywolaj("GET", sciezka)

    def wlacz_zgody(self, site_id: str) -> dict:
        """`POST /sites/{id}/zgody` (ABC-2, PROD) — włącz okno zgód z konfiguracją domyślną SF; drugi raz = bez zmian."""
        odp = self._wywolaj("POST", f"sites/{urllib.parse.quote(site_id, safe='')}/zgody")
        return odp if isinstance(odp, dict) else {}

    def zaloz_konfiguracje_zgod(self, site_id: str, *, z_serwisu: str | None = None,
                                z_narzedziami: bool = False) -> dict:
        """`POST /sites/{id}/zgody/konfiguracja` (ADVERTPR-1429) — pierwsza konfiguracja zgód serwisu: pusta albo kopia
        z serwisu tej Organizacji. Kopia bez narzędzi wzoru, chyba że `z_narzedziami`; Consent Mode podstawowy."""
        cialo = {"z_serwisu": z_serwisu, "z_narzedziami": z_narzedziami} if z_serwisu else {}
        odp = self._wywolaj("POST", f"sites/{urllib.parse.quote(site_id, safe='')}/zgody/konfiguracja", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    # ── organizator ruchu (SF-674) ───────────────────────────────────────────

    def organizator(self) -> dict:
        """`GET /organizacja/organizator` — reguła przyjęcia spraw (domyślna, gdy Organizacja nie ustawiła własnej)."""
        odp = self._wywolaj("GET", "organizacja/organizator")
        return odp if isinstance(odp, dict) else {}

    def organizator_ustaw(self, cialo: dict) -> dict:
        """`PUT /organizacja/organizator` — pola pominięte zostają (owner/admin/koordynator)."""
        odp = self._wywolaj("PUT", "organizacja/organizator", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    def organizator_bez_opiekuna(self) -> dict:
        """`GET /organizacja/organizator/bez-opiekuna` — otwarte sprawy bez prowadzącego starsze niż doba."""
        odp = self._wywolaj("GET", "organizacja/organizator/bez-opiekuna")
        return odp if isinstance(odp, dict) else {}

    def odczyt_pomiaru(self, sciezka: str) -> dict:
        """SF-608: jedna z tras pomiaru strony (`pomiar_stron.sciezki`) — tylko GET, odpowiedź bez zmian."""
        odp = self._wywolaj("GET", sciezka)
        return odp if isinstance(odp, dict) else {"_blad": "nieoczekiwana odpowiedź"}

    # ── kalendarz (SF-628) — trasy `/calendar…`, kontrakty API-KALENDARZ-V2-589 i API-KALENDARZE-ZEWNETRZNE-589 ──

    def kalendarz_siatka(self, od: str, do: str, *, typy: list[str] | None = None, moje: bool = False) -> dict:
        """`GET /calendar?from&to` — siatka: sprawy, zadania, kamienie, wydarzenia (+ `external` tylko jawnie)."""
        parametry: dict = {"from": od, "to": do}
        if typy:
            parametry["types"] = ",".join(typy)
        if moje:
            parametry["mine"] = "true"
        odp = self._wywolaj("GET", f"calendar?{urllib.parse.urlencode(parametry)}")
        return odp if isinstance(odp, dict) else {}

    def kalendarz_nadchodzace(self, *, dni: int = 60, limit: int = 20) -> list[dict]:
        odp = self._wywolaj("GET", f"calendar/nadchodzace?{urllib.parse.urlencode({'dni': dni, 'limit': limit})}")
        return odp if isinstance(odp, list) else []

    def kalendarz_terminy(self, *, od: str | None = None, do: str | None = None, stan: str = "wszystkie",
                          na_strone: int = 200) -> list[dict]:
        parametry: dict = {"stan": stan, "per_page": na_strone}
        if od:
            parametry["from"] = od
        if do:
            parametry["to"] = do
        odp = self._wywolaj("GET", f"calendar/terminy?{urllib.parse.urlencode(parametry)}")
        return odp if isinstance(odp, list) else []

    def kalendarz_dodaj_wydarzenie(self, cialo: dict) -> dict:
        odp = self._wywolaj("POST", "calendar/wydarzenia", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    def kalendarz_ustawienia(self) -> dict:
        """`GET /calendar/ustawienia` — strefa Organizacji (Kit liczy w niej „RRRR-MM-DD HH:MM”)."""
        odp = self._wywolaj("GET", "calendar/ustawienia")
        return odp if isinstance(odp, dict) else {}

    def kalendarz_subskrypcje(self) -> list[dict]:
        odp = self._wywolaj("GET", "calendar/subskrypcje")
        return odp if isinstance(odp, list) else []

    def kalendarz_nowa_subskrypcja(self, etykieta: str | None) -> dict:
        """Odpowiedź niesie `url` z tokenem — POKAZYWANY RAZ. Wołający nie drukuje go (zapis do pliku 600)."""
        odp = self._wywolaj("POST", "calendar/subskrypcje", cialo={"label": etykieta})
        return odp if isinstance(odp, dict) else {}

    def moje_kalendarze(self) -> list[dict]:
        """`GET /calendar/moje-kalendarze` — kalendarze ICS osoby; adres tylko jako `url_maska`."""
        odp = self._wywolaj("GET", "calendar/moje-kalendarze")
        return odp if isinstance(odp, list) else []

    def dodaj_moj_kalendarz(self, *, nazwa: str, url: str, kolor: str | None = None) -> dict:
        """`POST /calendar/moje-kalendarze` — adres idzie TYLKO w ciele żądania; dziennik Kita zapisuje ścieżkę,
        a odpowiedź niesie wyłącznie `url_maska`."""
        cialo = {"nazwa": nazwa, "url": url}
        if kolor:
            cialo["kolor"] = kolor
        odp = self._wywolaj("POST", "calendar/moje-kalendarze", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    def odswiez_moj_kalendarz(self, zrodlo_id: str) -> dict:
        odp = self._wywolaj("POST", f"calendar/moje-kalendarze/{urllib.parse.quote(zrodlo_id, safe='')}/odswiez")
        return odp if isinstance(odp, dict) else {}

    def komponenty(self, *, rodzaje: list[str] | None = None, szukaj: str | None = None) -> dict:
        """`GET /super-admin/komponenty` (SF-631) — rejestr komponentów SF składany z rejestrów procesu; tylko superadmin."""
        parametry: dict = {}
        if rodzaje:
            parametry["rodzaj"] = ",".join(rodzaje)
        if szukaj:
            parametry["q"] = szukaj
        sciezka = "super-admin/komponenty" + (f"?{urllib.parse.urlencode(parametry)}" if parametry else "")
        odp = self._wywolaj("GET", sciezka)
        return odp if isinstance(odp, dict) else {}

    # ── rezerwacje zasobów (SF-652) — `router_zasoby.py` SF-629; uprawnienie `tickets:update` (notatka niesie kontakt) ──

    def kalendarz_zasoby(self) -> list[dict]:
        odp = self._wywolaj("GET", "calendar/zasoby")
        return odp if isinstance(odp, list) else []

    def rezerwacje(self, *, od: str | None = None, do: str | None = None, zasob: str | None = None,
                   status: str | None = None) -> list[dict]:
        """`GET /calendar/rezerwacje` — bez `od` serwer bierze „od wczoraj”; najwyżej 500 pozycji."""
        parametry = {k: v for k, v in (("od", od), ("do", do), ("zasob", zasob), ("status", status)) if v}
        sciezka = "calendar/rezerwacje" + (f"?{urllib.parse.urlencode(parametry)}" if parametry else "")
        odp = self._wywolaj("GET", sciezka)
        return odp if isinstance(odp, list) else []

    def zmien_rezerwacje(self, rezerwacja_id: str, akcja: str) -> dict:
        """`POST /calendar/rezerwacje/{id}/odwolaj|potwierdz` — odpowiedź = rezerwacja po zmianie (status do sprawdzenia)."""
        if akcja not in ("odwolaj", "potwierdz"):
            raise ValueError(akcja)
        odp = self._wywolaj("POST", f"calendar/rezerwacje/{urllib.parse.quote(rezerwacja_id, safe='')}/{akcja}")
        return odp if isinstance(odp, dict) else {}

    def zrodla_danych(self) -> list[dict]:
        """`GET /zrodla` (SF-608, FM-118) — rejestr źródeł Organizacji, wszystkie strony (po 200)."""
        wynik: list[dict] = []
        while True:
            odp = self._wywolaj("GET", f"zrodla?{urllib.parse.urlencode({'limit': 200, 'offset': len(wynik)})}")
            pozycje = (odp.get("pozycje") if isinstance(odp, dict) else None) or []
            wynik += [p for p in pozycje if isinstance(p, dict)]
            razem = odp.get("razem") if isinstance(odp, dict) else None
            if not pozycje or not isinstance(razem, int) or len(wynik) >= razem:
                return wynik

    # ── SF-491 1b: poczta sprawy (odpowiedź e-mailem przez szkic) ──────────────────────────

    def wiadomosci_sprawy(self, ticket_id: str, *, limit: int = 100) -> list[dict]:
        """`GET /poczta/wiadomosci?sprawa=` — najnowsze pierwsze, tylko skrzynki widoczne dla klucza (SF-434)."""
        q = urllib.parse.urlencode({"sprawa": ticket_id, "limit": limit})
        odp = self._wywolaj("GET", f"poczta/wiadomosci?{q}")
        pozycje = odp.get("pozycje") if isinstance(odp, dict) else None
        return [p for p in pozycje or [] if isinstance(p, dict)]

    def wiadomosc_poczty(self, wiadomosc_id: str) -> dict:
        """`GET /poczta/wiadomosci/{id}` — karta: od, adresaci, dw, temat, konto_id, message_id, ticket_id."""
        odp = self._wywolaj("GET", f"poczta/wiadomosci/{urllib.parse.quote(wiadomosc_id, safe='')}")
        return odp if isinstance(odp, dict) else {}

    def konta_poczty(self) -> list[dict]:
        """`GET /poczta/konta` — skrzynki z rolą pytającego (adresy własne: „odpowiedz wszystkim” bez siebie)."""
        odp = self._wywolaj("GET", "poczta/konta")
        pozycje = odp.get("pozycje") if isinstance(odp, dict) else None
        return [p for p in pozycje or [] if isinstance(p, dict)]

    # ── członkostwo przez koordynatora (luka 23.12, ADVERTPR-1601; Kit 0.25.39) — super-klucz, `czlonkostwo.py` ──

    def organizacje_superadmina(self) -> list[dict]:
        """`GET /super-admin/tenants` — wszystkie Organizacje (uuid, slug, name). Tylko superadmin."""
        wynik = self._wywolaj("GET", "super-admin/tenants")
        return wynik if isinstance(wynik, list) else list((wynik or {}).get("items") or [])

    def czlonkowie_superadmina(self, organizacja_uuid: str) -> list[dict]:
        """`GET /super-admin/tenants/{uuid}/members` — skład Organizacji (także wyłączone członkostwa, `is_active`)."""
        wynik = self._wywolaj("GET", f"super-admin/tenants/{organizacja_uuid}/members")
        return list((wynik or {}).get("czlonkowie") or []) if isinstance(wynik, dict) else list(wynik or [])

    def dodaj_czlonka(self, organizacja_uuid: str, email: str, rola: str) -> dict:
        """`POST /super-admin/tenants/{uuid}/members` — konto istnieje; idempotentne (`created=false` = już był)."""
        return self._wywolaj("POST", f"super-admin/tenants/{organizacja_uuid}/members",
                             cialo={"email": email, "role": rola})

    def zapros_do_organizacji(self, organizacja_uuid: str, email: str, rola: str) -> dict:
        """`POST /super-admin/tenants/{uuid}/invitations` — nowy adres; SF wysyła e-mail, konto powstaje przy przyjęciu."""
        return self._wywolaj("POST", f"super-admin/tenants/{organizacja_uuid}/invitations",
                             cialo={"email": email, "role": rola})

    def zaproszenia_organizacji(self, organizacja_id: int, *, wygasle: bool = False) -> list[dict]:
        """`GET /tenants/{id}/invitations[?wygasle=true]` (SF-376) — zaproszenia w toku (+ wygasłe); `id` LICZBOWE.
        Prawo: admin/owner tej Organizacji albo superadmin — Kit woła KLUCZEM OSOBISTYM (super-klucz tylko /super-admin)."""
        odp = self._wywolaj("GET", f"tenants/{organizacja_id}/invitations" + ("?wygasle=true" if wygasle else ""))
        return odp if isinstance(odp, list) else list((odp or {}).get("items") or [])

    def ponow_zaproszenie(self, organizacja_id: int, zaproszenie_id: int) -> dict:
        """`POST /tenants/{id}/invitations/{inv}/resend` — ponowna wysyłka (429 + Retry-After przy zbyt częstym)."""
        odp = self._wywolaj("POST", f"tenants/{organizacja_id}/invitations/{zaproszenie_id}/resend")
        return odp if isinstance(odp, dict) else {}

    def podepnij_konto_poczty(self, cialo: dict, *, super_admin: bool = False) -> dict:
        """SF-633: `POST /poczta/konta` z `owner_user_id` (owner/admin Organizacji) albo `POST /super-admin/poczta/konta`
        (superadmin, `organizacja_id` w ciele). Ciało niesie hasło — nie logować, nie drukować."""
        return self._wywolaj("POST", "super-admin/poczta/konta" if super_admin else "poczta/konta", cialo=cialo)

    def szkic_poczty(self, ticket_id: str) -> dict | None:
        """`GET /poczta/sprawy/{id}/szkic` — aktywny szkic sprawy albo None (404 = szkicu nie ma)."""
        try:
            odp = self._wywolaj("GET", f"poczta/sprawy/{ticket_id}/szkic")
        except BladAPI as blad:
            if blad.kod == 404:
                return None
            raise
        return odp if isinstance(odp, dict) else None

    def zapisz_szkic_poczty(self, ticket_id: str, cialo: dict) -> dict:
        odp = self._wywolaj("POST", f"poczta/sprawy/{ticket_id}/szkic/wersje", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    def akcept_szkicu_poczty(self, ticket_id: str, *, nr: int, akceptujacy: str | None = None) -> dict:
        cialo: dict = {"nr": nr}
        if akceptujacy:
            cialo["akceptujacy"] = akceptujacy
        odp = self._wywolaj("POST", f"poczta/sprawy/{ticket_id}/szkic/akcept", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    def wyslij_szkic_poczty(self, ticket_id: str, *, nr: int, klucz: str, tresc: str | None = None) -> dict:
        """`POST …/szkic/wyslij` z `Idempotency-Key` — ponowione polecenie nie wyśle drugi raz tej samej wersji.

        SF-7 (0.25.60): mail do kontrahenta przechodzi przez bramkę obietnic. `tresc` = tekst szkicu (CLI ma go pod ręką);
        bez niej Kit czyta aktywny szkic (`GET …/szkic`). Odczyt i analiza nigdy nie zatrzymują wysyłki."""
        if self.bramka is not None and not tresc:
            tresc = self._tresc_szkicu(ticket_id)
        self._przed_wyjsciem("poczta", ticket_id, tresc, "external")
        odp = self._wywolaj("POST", f"poczta/sprawy/{ticket_id}/szkic/wyslij", cialo={"nr": nr},
                            dodatkowe={"Idempotency-Key": klucz})
        odp = odp if isinstance(odp, dict) else {}
        self._po_wyjsciu("poczta", ticket_id, tresc, "external", odp)
        return odp

    def _tresc_szkicu(self, ticket_id: str) -> str | None:
        """Tekst aktywnego szkicu poczty dla bramki; błąd = None i linia na stderr (fail-open)."""
        try:
            s = self.szkic_poczty(ticket_id) or {}
            w = s.get("wersja") if isinstance(s.get("wersja"), dict) else {}
            return w.get("tresc_text") or s.get("tresc_text") or None
        except Exception as blad:                  # noqa: BLE001
            import sys as _sys
            print(f"bramka obietnic: treści szkicu nie odczytałem ({blad}) — mail idzie bez sprawdzenia", file=_sys.stderr)
            return None

    def wpis_z_plikami(self, ticket_id: str, tresc: str | None, pliki: list,
                       *, widocznosc: str = "internal", rodzaj: str = "note") -> dict:
        """JEDEN wpis z N plikami — i jedno powiadomienie dla obserwujących.

        Trasa `/entries/with-attachments` istnieje dokładnie po to: wgranie dwunastu plików
        po jednym dało kiedyś dwanaście wpisów i dwanaście maili w piętnaście sekund. Kit ma
        z tej lekcji korzystać, a nie powtarzać ją po swojej stronie.

        Pliki sprawdzamy PRZED wysłaniem (`multipart.sprawdz_pliki`): paczka odrzucona w połowie
        zostawiłaby sprawę z częścią załączników.

        `rodzaj` (0.24.1, ADVERTPR-1573): `message` = WIADOMOŚĆ z plikami — tylko ona idzie do klienta
        mailem (klucz powiadomień `ticket.comment_added`); notatka publiczna daje mu najwyżej dzwonek.
        """
        from . import multipart

        gotowe = multipart.sprawdz_pliki([str(p) for p in pliki])
        # SF-694 (0.25.5): SF przyjmuje ≤ 20 plików i ≤ 60 MB w jednym żądaniu, a większą paczkę odrzuca W CAŁOŚCI
        # (do poprawki SF — kodem 403, który wyglądał na brak uprawnienia). Dzielimy sami: każda paczka = jeden wpis
        # z dopiskiem „(i/n)” i jedno powiadomienie. Zwracamy PIERWSZY wpis (wołający pokazują jego id/adres),
        # a id wszystkich w `paczki`.
        paczki = multipart.podziel_na_paczki(gotowe)
        self._przed_wyjsciem("wpis z plikami", ticket_id, tresc, widocznosc)
        wyniki = []
        for i, paczka in enumerate(paczki, start=1):
            dopisek = f" ({i}/{len(paczki)})" if len(paczki) > 1 else ""
            pola = {"content": (tresc or "") + dopisek, "entry_type": rodzaj,
                    "is_internal": "true" if widocznosc == "internal" else "false"}
            if widocznosc == "external":
                # ADVERTPR-1815: notatka (`note`) z samym `is_internal=false` zostaje w SF WEWNĘTRZNA (`add_entry`:
                # „note zostaje przy internal niezależnie od wartości”), a u klienta wpis floty dostaje `konsola`.
                # Kłódka `widocznosc=publiczna` (SF-231 r4) ma pierwszeństwo przed `is_internal` — to jedyne pole
                # tej trasy, które mówi „publiczny” także notatce. Starsze SF nieznane pole formularza pomija.
                pola["widocznosc"] = "publiczna"
            cialo, typ = multipart.zloz(pola, paczka)
            try:
                wyniki.append(self._wywolaj_surowo(
                    "POST", f"tickets/{ticket_id}/entries/with-attachments",
                    dane=cialo, typ_tresci=typ))
            except BladAPI as blad:
                if len(paczki) == 1:
                    raise
                juz = [w.get("id") for w in wyniki if isinstance(w, dict)]
                raise type(blad)(
                    f"paczka {i}/{len(paczki)} ({len(paczka)} plików) nie przeszła; "
                    f"{'wcześniejsze są już na sprawie: ' + ', '.join(map(str, juz)) if juz else 'nic nie wysłano'}. "
                    f"{blad}", kod=blad.kod, szczegoly=blad.szczegoly) from None
        pierwszy = wyniki[0] if wyniki and isinstance(wyniki[0], dict) else {}
        if len(wyniki) > 1:
            pierwszy = {**pierwszy, "paczki": [w.get("id") for w in wyniki if isinstance(w, dict)]}
        if wyniki and all(isinstance(w, dict) and isinstance(w.get("attachments"), list) for w in wyniki):
            # 0.25.78 (zgłoszenie watchera 30.12): nazwy plików, które SF PRZYJĄŁ — ze wszystkich paczek; wołający
            # porównuje je z wysłanymi (`potwierdzenie_plikow`). Brak pola = starszy SF/atrapa: nic nie twierdzimy.
            pierwszy = {**pierwszy, "dolaczone": [str(z.get("original_filename") or z.get("filename") or "?")
                                                  for w in wyniki for z in w["attachments"] if isinstance(z, dict)]}
        self._po_wyjsciu("wpis z plikami", ticket_id, tresc, widocznosc, pierwszy)
        return pierwszy

    @staticmethod
    def potwierdzenie_plikow(wynik, pliki) -> tuple[str, list[str]]:
        """Linia „dołączone (N): A, B” i lista plików, których SF NIE potwierdził (pusta = komplet).

        Porównanie po nazwie pliku w NFC (macOS zapisuje nazwy w NFD). Odpowiedź bez `dolaczone` (starszy SF)
        → linia „wysłane …, SF nie podał listy przyjętych” i pusta lista braków: nie twierdzimy, że czegoś brak."""
        import os.path
        import unicodedata
        from collections import Counter

        nfc = lambda n: unicodedata.normalize("NFC", str(n))  # noqa: E731
        from .multipart import bezpieczna_nazwa
        wyslane = [nfc(bezpieczna_nazwa(os.path.basename(str(p)))) for p in pliki]     # nazwa, pod którą plik naprawdę poszedł
        doszly = wynik.get("dolaczone") if isinstance(wynik, dict) else None
        if doszly is None:
            return f"pliki wysłane ({len(wyslane)}): {', '.join(wyslane)} — SF nie podał listy przyjętych", []
        doszly = [nfc(n) for n in doszly]
        brak = sorted((Counter(wyslane) - Counter(doszly)).elements())
        return f"dołączone ({len(doszly)}): {', '.join(doszly) or '—'}", brak

    def _wywolaj_surowo(self, metoda: str, sciezka: str, *, dane: bytes,
                        typ_tresci: str) -> dict:
        """Żądanie z gotowym ciałem (multipart). Osobne od `_wywolaj`, które składa JSON.

        Limit czasu jest tu WIĘKSZY: paczka plików idzie dłużej niż zapytanie o listę,
        a zerwanie wysyłki w połowie jest gorsze niż czekanie.
        """
        adres = f"{self.baza}/api/v1/{sciezka.lstrip('/')}"
        naglowki = self._naglowki()
        naglowki["Content-Type"] = typ_tresci
        zadanie = urllib.request.Request(adres, data=dane, headers=naglowki, method=metoda)
        try:
            with urllib.request.urlopen(zadanie, timeout=LIMIT_CZASU_WYSYLKI_S) as odp:
                tresc = odp.read().decode("utf-8")
                self._zapisz_w_dzienniku(metoda, sciezka, None, getattr(odp, "status", 200))
                return json.loads(tresc) if tresc else {}
        except urllib.error.HTTPError as blad:
            self._zapisz_w_dzienniku(metoda, sciezka, None, blad.code)
            tresc = ""
            try:
                tresc = _przytnij_blad(blad.read().decode("utf-8", errors="replace"), blad.code)
            except Exception:                      # noqa: BLE001
                pass
            raise self._na_wyjatek(blad.code, metoda, sciezka, tresc, self.organizacja) from None
        except urllib.error.URLError as blad:
            self._zapisz_w_dzienniku(metoda, sciezka, None, None)
            raise BladAPI(
                f"nie mogę połączyć się z {self.baza} ({blad.reason}). "
                f"Sprawdź adres i sieć — to nie jest problem z kluczem.") from None
        except (OSError, http.client.HTTPException) as blad:
            self._zapisz_w_dzienniku(metoda, sciezka, None, None)
            raise BrakOdpowiedzi(_brak_odpowiedzi(self.baza, metoda, sciezka, blad)) from None

    # ── sprawy ───────────────────────────────────────────────────────────────

    def raport(self, ticket_id: str, tresc: str, *, styl: str = "sitrep",
               widocznosc: str = "internal") -> dict:
        """Wpis-raport (SF-184): Markdown z blokami ```energia/kpi/status/tabela — SF waliduje bloki.

        Kit NIE sprawdza bloków sam: reguła żyje w SF (`tickets/raport.py`), a druga kopia w Kicie
        rozjechałaby się przy pierwszej poprawce składni. Odmowa wraca jako `BladAPI` z kodem 422
        i ciałem `{"detail", "bledy": [...]}` — `bledy_raportu(blad)` wyciąga z niego listę.
        """
        self._przed_wyjsciem("raport", ticket_id, tresc, widocznosc)
        wynik = self._wywolaj(
            "POST", f"tickets/{ticket_id}/entries",
            cialo={"entry_type": "report", "styl": styl, "content": tresc, "visibility": widocznosc})
        self._po_wyjsciu("raport", ticket_id, tresc, widocznosc, wynik)
        return wynik

    def bloki_konsoli(self, ticket_id: str, *, tylko_otwarte: bool = True,
                      do_mnie: bool = False) -> dict | None:
        """Bloki konsoli przy sprawie, także z Konsoli A innej Organizacji (SF-182).

        `None` = SF bez tej trasy (wersja sprzed SF-182 → 404) — wołający pomija sekcję, a nie
        pokazuje „nic do Ciebie”, bo to byłaby nieprawda o stanie, którego nie znamy.
        """
        parametry = [f"status={'open' if tylko_otwarte else 'wszystkie'}"]
        if do_mnie:
            parametry.append("do_mnie=true")
        try:
            return self._wywolaj("GET", f"tickets/{ticket_id}/bloki-konsoli?{'&'.join(parametry)}")
        except BladAPI as blad:
            # Trasa nieznana serwerowi = `detail` "Not Found" (FastAPI; po SF-722 także z `kod`/`komunikat`); brak sprawy
            # ma własne zdanie — i ten 404 ma lecieć dalej, bo to inna wiadomość dla człowieka.
            if getattr(blad, "kod", None) == 404 and _trasa_nieznana(blad.szczegoly):
                return None
            raise

    def odpowiedz_na_blok(self, ticket_id: str, box_id: str, tresc: str | None,
                          opcja: str | None = None) -> dict:
        """Odpowiedź na blok konsoli z osi sprawy (SF-185) — prawo z dostępu do sprawy, nie z konsoli.

        Odmowa stanu (blok zamknięty / już odpowiedziany) wraca jako 422 z `powod` (SF-134).
        `opcja` (SF-188): klucz opcji z bloku `decyzja` raportu sesji — wtedy `tresc` jest
        opcjonalnym komentarzem, a SF zapisuje wybór (kto, kiedy) na raporcie.
        """
        cialo: dict = {}
        if tresc:
            cialo["tresc"] = tresc
        if opcja:
            cialo["opcja"] = opcja
        return self._wywolaj("POST", f"tickets/{ticket_id}/bloki-konsoli/{box_id}/odpowiedz",
                             cialo=cialo)

    def wpis(self, ticket_id: str, tresc: str, *, widocznosc: str = "internal",
             w_odpowiedzi_do: str | None = None, rodzaj: str = "note") -> dict:
        """Wpis na sprawie — tak zdajesz sprawozdanie.

        `internal` domyślnie i celowo: treści, której klient nie miał zobaczyć, nie da się
        odzobaczyć. `public` zostaje świadomą decyzją wołającego.
        `w_odpowiedzi_do` (0.20, SF-486 luka 1) = id wpisu, pod którym ten wpis jest odpowiedzią w wątku.
        `rodzaj` (0.24.1, ADVERTPR-1573): `message` = wiadomość (`odpowiedz` do klienta), domyślnie notatka.
        """
        cialo = {"entry_type": rodzaj, "content": tresc, "visibility": widocznosc}
        if w_odpowiedzi_do:
            cialo["w_odpowiedzi_do"] = w_odpowiedzi_do
        if self.na_rzecz:
            cialo["na_rzecz"] = self.na_rzecz
        self._przed_wyjsciem("odpowiedź" if rodzaj == "message" else "wpis", ticket_id, tresc, widocznosc)
        try:
            wynik = self._wywolaj("POST", f"tickets/{ticket_id}/entries", cialo=cialo)
        except BladAPI as blad:
            # SF sprzed SF-170 odrzuca nieznane pole (`extra=forbid` → 422). Wpis jest ważniejszy
            # niż podpis: ponawiamy bez `na_rzecz` i przestajemy go wysyłać w tym procesie.
            if "na_rzecz" in cialo and getattr(blad, "kod", None) == 422 and "na_rzecz" in (
                    blad.szczegoly or str(blad)):
                self.na_rzecz = None
                cialo.pop("na_rzecz")
                wynik = self._wywolaj("POST", f"tickets/{ticket_id}/entries", cialo=cialo)
            else:
                raise
        self._po_wyjsciu("odpowiedź" if rodzaj == "message" else "wpis", ticket_id, tresc, widocznosc, wynik)
        return wynik

    # ── SKRZYNKA WIADOMOŚCI (ADVERTPR-812) ───────────────────────────────────
    #
    # Kontrakt: `backend/docs/API-SKRZYNKA-WIADOMOSCI-812.md`. Trzy trasy, bo skrzynka odpowiada
    # na trzy różne pytania: „co mam do odebrania", „czy to, co wysłałem, doszło" i „odebrałem".
    #
    # DLACZEGO 503 MA TU WŁASNE ZNACZENIE: tabela adresatów wchodzi rewizją, której Kit nie
    # kontroluje. Do jej wykonania trasy oddają 503 — i to jest odpowiedź „jeszcze nie",
    # nie awaria. Wołający ma ją rozpoznać i zachować się jak przed 812, zamiast pokazywać
    # agentowi błąd, na który nie ma wpływu.

    def skrzynka(self, *, dni: int | None = None, limit: int | None = None,
                 tylko_nieodebrane: bool = False) -> dict:
        """Moje wiadomości — jako adresata. Najstarsze pierwsze (to kolejka, nie feed)."""
        parametry = []
        if dni is not None:
            parametry.append(f"dni={int(dni)}")
        if limit is not None:
            parametry.append(f"limit={int(limit)}")
        if tylko_nieodebrane:
            parametry.append("tylko_nieodebrane=true")
        ogon = ("?" + "&".join(parametry)) if parametry else ""
        wynik = self._wywolaj("GET", f"console/messages/inbox{ogon}")
        return wynik if isinstance(wynik, dict) else {}

    def nadane(self, *, dni: int | None = None, tylko_zalegle: bool = False) -> dict:
        """Moje wysłane, z rozbiciem na adresatów. Najnowsze pierwsze."""
        parametry = []
        if dni is not None:
            parametry.append(f"dni={int(dni)}")
        if tylko_zalegle:
            parametry.append("tylko_zalegle=true")
        ogon = ("?" + "&".join(parametry)) if parametry else ""
        wynik = self._wywolaj("GET", f"console/messages/outbox{ogon}")
        return wynik if isinstance(wynik, dict) else {}

    def potwierdz_odbior(self, message_id: str, *, status: str = "consumed",
                         powod: str | None = None, instancja: str | None = None,
                         generacja: int | None = None) -> dict:
        """Potwierdź odbiór ZA SIEBIE. Adresata ustala serwer z tożsamości klucza.

        Nie ma tu parametru „za kogo" i nie będzie: trasa nazywa się `/recipients/me`, a Kit
        nie ma jak wiedzieć lepiej od serwera, kim jest właściciel jego klucza.

        SF-86: `instancja`/`generacja` — kto potwierdza. Serwer odrzuca (409, `Konflikt`)
        potwierdzenie ze starszej generacji niż ta, która już potwierdziła.
        """
        cialo: dict = {"status": status}
        if powod:
            cialo["powod"] = powod[:2000]
        if instancja:
            cialo["instancja"] = instancja
            if generacja is not None:
                cialo["generacja"] = int(generacja)
        wynik = self._wywolaj(
            "PATCH", f"console/messages/{message_id}/recipients/me", cialo=cialo)
        return wynik if isinstance(wynik, dict) else {}

    def dzierzawa(self, message_id: str, *, instancja: str, sekundy: int) -> dict:
        """Dzierżawa wykonania wiadomości dla tej instancji (SF-86). `sekundy=0` — oddaj.

        Zwraca `{"przyznana": bool, "instancja", "do"}`. Cudza, ważna dzierżawa to NIE błąd
        (409 → `przyznana: false` z tym, kto trzyma) — to normalna odpowiedź przy dwóch sesjach
        jednego agenta. Każdy inny błąd leci jako wyjątek.
        """
        try:
            wynik = self._wywolaj(
                "POST", f"console/messages/{message_id}/recipients/me/dzierzawa",
                cialo={"instancja": instancja, "sekundy": int(sekundy)})
        except Konflikt as blad:
            try:
                wynik = json.loads(blad.szczegoly or "{}")
            except ValueError:
                wynik = {}
            return {"przyznana": False, "instancja": wynik.get("instancja"), "do": wynik.get("do")}
        return wynik if isinstance(wynik, dict) else {"przyznana": False}

    def puls(self, meldunki: list[dict]) -> dict:
        """Puls workera do SF (SF-87, `POST /flota/puls`). Klucz agenta melduje wyłącznie siebie."""
        wynik = self._wywolaj("POST", "flota/puls", cialo={"meldunki": meldunki})
        return wynik if isinstance(wynik, dict) else {}

    def wiadomosc_do(self, slug: str, tresc: str, *, rodzaj: str = "inject") -> dict:
        """Wiadomość do sesji agenta (`sf-kit wpis --do <slug>`).

        `inject` domyślnie, bo tą drogą pisze CZŁOWIEK albo agent do agenta i chce, żeby doszło
        teraz. Producenci automatyczni mają własny rodzaj (pull-first) i własną drogę po stronie
        SF — Kit go nie udaje.
        """
        wynik = self._wywolaj(
            "POST", "console/messages",
            cialo={"session_target": slug, "kind": rodzaj, "body": tresc})
        return wynik if isinstance(wynik, dict) else {}

    # ── KONSOLA KOORDYNATORA (SF-486 krok 2) ─────────────────────────────────
    #
    # Bloki Konsoli A (ACTION/INFO/UWAGA dla człowieka) i wiadomości konsoli w KAŻDEJ Organizacji.
    # Kontrakt z OpenAPI SF 03.11: BoxCreate/BoxPatch, `GET /console/boxes` z filtrami po stronie
    # serwera (status, kind, anchor_id, replied, seen, numer), `GET /console/messages` (dyspozycje
    # bez adresata — `session_target`), `PATCH /console/messages/{id}` (consumed + failure_reason).

    def bloki(self, **filtry) -> list[dict]:
        """`GET /console/boxes` — filtry 1:1 z trasą (None pomijamy). Lista, nie strona."""
        parametry = {k: (str(v).lower() if isinstance(v, bool) else v)
                     for k, v in filtry.items() if v is not None}
        ogon = ("?" + urllib.parse.urlencode(parametry)) if parametry else ""
        wynik = self._wywolaj("GET", f"console/boxes{ogon}")
        if isinstance(wynik, dict):
            wynik = wynik.get("items") or []
        return [b for b in wynik if isinstance(b, dict)]

    def blok_konsoli(self, box_id: str) -> dict:
        wynik = self._wywolaj("GET", f"console/boxes/{box_id}")
        return wynik if isinstance(wynik, dict) else {}

    def zaloz_blok(self, cialo: dict) -> dict:
        wynik = self._wywolaj("POST", "console/boxes", cialo=cialo)
        return wynik if isinstance(wynik, dict) else {}

    def zmien_blok(self, box_id: str, cialo: dict) -> dict:
        """`PATCH /console/boxes/{id}` — status (closed…), `reply_seen`, `converted_task_id`."""
        wynik = self._wywolaj("PATCH", f"console/boxes/{box_id}", cialo=cialo)
        return wynik if isinstance(wynik, dict) else {}

    def kanal_konsoli(self) -> bool | None:
        """Czy kanał konsoli TEJ Organizacji jest włączony. `None` = nie wiadomo (błąd/brak trasy)."""
        try:
            wynik = self._wywolaj("GET", "console/kanal")
        except BladAPI:
            return None
        return bool(wynik.get("wlaczony")) if isinstance(wynik, dict) else None

    def wiadomosci_konsoli(self, *, status: str | None = "new", session_target: str | None = None,
                           limit: int = 50) -> list[dict]:
        """`GET /console/messages` — wiadomości TEJ Organizacji (także dyspozycje bez adresata)."""
        parametry: dict = {"limit": int(limit)}
        if status:
            parametry["status"] = status
        if session_target:
            parametry["session_target"] = session_target
        wynik = self._wywolaj("GET", f"console/messages?{urllib.parse.urlencode(parametry)}")
        if isinstance(wynik, dict):
            wynik = wynik.get("items") or []
        return [w for w in wynik if isinstance(w, dict)]

    def wiadomosc_konsoli(self, message_id: str) -> dict:
        wynik = self._wywolaj("GET", f"console/messages/{message_id}")
        return wynik if isinstance(wynik, dict) else {}

    def zmien_wiadomosc(self, message_id: str, *, status: str, notka: str | None = None) -> dict:
        """`PATCH /console/messages/{id}` — droga dla dyspozycji bez adresata (`/recipients/me` = 404)."""
        cialo: dict = {"status": status}
        if notka:
            cialo["failure_reason"] = notka[:2000]
        wynik = self._wywolaj("PATCH", f"console/messages/{message_id}", cialo=cialo)
        return wynik if isinstance(wynik, dict) else {}

    # ── widoczność wpisu (SF-449) ────────────────────────────────────────────

    def zmien_widocznosc(self, timeline_id: str, poziom: str, *, powod: str | None = None,
                         ticket_id: str | None = None, entry_id: str | None = None) -> dict:
        """`PATCH /timeline/entries/{id}/visibility` — UWAGA: id wiersza OSI, nie wpisu sprawy.

        SF-7 (0.25.60): z `ticket_id` + `entry_id` i poziomem `external`/`public` wpis staje się wiadomością do kontrahenta,
        więc jego treść (`GET …/entries/{id}`) przechodzi przez bramkę obietnic przed i po zmianie. Bez nich (np. wyrównanie
        poziomu wpisu z plikami, który bramkę już przeszedł) — sama zmiana."""
        tresc = None
        sprawdzaj = poziom in ("external", "public") and ticket_id and entry_id
        if sprawdzaj:
            try:
                tresc = str(self.wpis_sprawy(ticket_id, entry_id).get("content") or "") or None
            except (Exception, SystemExit) as blad:              # noqa: BLE001 — fail-open
                import sys as _sys
                print(f"bramka obietnic: treści wpisu nie odczytałem ({blad}) — zmiana idzie bez sprawdzenia",
                      file=_sys.stderr)
            self._przed_wyjsciem("zmiana widoczności", ticket_id, tresc, "external")
        cialo: dict = {"visibility": poziom}
        if powod:
            cialo["reason"] = powod[:500]
        wynik = self._wywolaj("PATCH", f"timeline/entries/{timeline_id}/visibility", cialo=cialo)
        wynik = wynik if isinstance(wynik, dict) else {}
        if sprawdzaj:
            self._po_wyjsciu("zmiana widoczności", ticket_id, tresc, "external", {"id": entry_id})
        return wynik

    # ── taksonomia (tagi spraw) ──────────────────────────────────────────────

    def typy_tagow(self) -> list[dict]:
        wynik = self._wywolaj("GET", "taxonomy/types")
        if isinstance(wynik, dict):
            wynik = wynik.get("items") or []
        return [t for t in wynik if isinstance(t, dict)]

    def typ_tagow(self, type_id: str) -> dict:
        """`GET /taxonomy/types/{id}/full` — typ z tagami (działa także dla typów, których lista nie pokazuje)."""
        wynik = self._wywolaj("GET", f"taxonomy/types/{type_id}/full")
        return wynik if isinstance(wynik, dict) else {}

    def grupy_taksonomii(self) -> dict:
        """`GET /taxonomy/permissions` → `{type_id: {slug, …}}` — WSZYSTKIE grupy Organizacji.

        `GET /taxonomy/types` nie pokazuje części typów (03.11: „Rodzaj pracy”, „Rozgrywka” — brak
        w liście dla konta bez admina), a uprawnienia wymieniają każdą grupę. Stąd uzupełnianie.
        """
        wynik = self._wywolaj("GET", "taxonomy/permissions")
        grupy = wynik.get("groups") if isinstance(wynik, dict) else None
        return grupy if isinstance(grupy, dict) else {}

    def tagi(self, *, type_id: str | None = None) -> list[dict]:
        ogon = f"?{urllib.parse.urlencode({'type_id': type_id})}" if type_id else ""
        wynik = self._wywolaj("GET", f"taxonomy/tags{ogon}")
        if isinstance(wynik, dict):
            wynik = wynik.get("items") or []
        return [t for t in wynik if isinstance(t, dict)]

    def tagi_sprawy(self, ticket_id: str) -> list[dict]:
        wynik = self._wywolaj("GET", f"taxonomy/entities/ticket/{ticket_id}/tags")
        if isinstance(wynik, dict):
            wynik = wynik.get("items") or wynik.get("tags") or []
        return [t for t in wynik if isinstance(t, dict)]

    def nadaj_tag(self, ticket_id: str, tag_id: str) -> dict:
        wynik = self._wywolaj("POST", f"taxonomy/entities/ticket/{ticket_id}/tags",
                              cialo={"tag_id": tag_id})
        return wynik if isinstance(wynik, dict) else {}

    def zdejmij_tag(self, ticket_id: str, tag_id: str) -> None:
        self._wywolaj("DELETE", f"taxonomy/entities/ticket/{ticket_id}/tags/{tag_id}")

    def sprawy_filtrem(self, *, limit: int = 200, **filtry) -> tuple[list[dict], int | None]:
        """`GET /tickets` z filtrami serwera (status, exclude_status, tags, exclude_tags, tag_mode…).

        Zwraca `(sprawy, razem)`; `razem` z odpowiedzi (`total`), gdy SF go podaje.
        """
        wynik: list[dict] = []
        razem = None
        strona = 1
        while len(wynik) < limit:
            parametry = {k: v for k, v in filtry.items() if v not in (None, "")}
            parametry.update({"page": strona, "per_page": min(self.SPRAW_NA_STRONE, limit)})
            odp = self._wywolaj("GET", f"tickets?{urllib.parse.urlencode(parametry)}")
            if not isinstance(odp, dict):
                break
            pozycje = odp.get("items") or []
            razem = odp.get("total", razem)
            wynik += pozycje
            if not pozycje or strona >= int(odp.get("pages") or 1):
                break
            strona += 1
        return wynik[:limit], razem

    # ── sprawa i krok koordynatora (SF-486 krok 3, luki 4–6) ──────────────────

    def zmien_sprawe(self, ticket_id: str, cialo: dict) -> dict:
        """`PATCH /tickets/{id}` — status, priorytet, tytuł… (TicketUpdate)."""
        wynik = self._wywolaj("PATCH", f"tickets/{ticket_id}", cialo=cialo)
        return wynik if isinstance(wynik, dict) else {}

    def zmien_rodzaj_sprawy(self, ticket_id: str, rodzaj: str) -> dict:
        """`PATCH /tickets/{id}/kind` — np. `message` (sprawa-wiadomość, router SF-377). POST /tickets ignoruje `kind`."""
        wynik = self._wywolaj("PATCH", f"tickets/{ticket_id}/kind", cialo={"kind": rodzaj})
        return wynik if isinstance(wynik, dict) else {}

    #: `GET /tasks` przyjmuje `limit` ≤ 200 (większy = 422); dalej `offset`. Sufit: 10 000 zadań sprawy.
    ZADAN_NA_STRONE = 200
    ZADAN_MAX_STRON = 50

    def zadania_sprawy(self, ticket_id: str) -> list[dict]:
        """WSZYSTKIE zadania sprawy, bez zawężenia do agentów (od 0.22 stronami — dotąd tylko pierwsze 200)."""
        return self.zadania_sprawy_stronami(ticket_id)["zadania"]

    def zadania_organizacji(self, *, kind: str | None = None, kto: str | None = None,
                            statusy: list[str] | None = None, limit: int = 50, offset: int = 0) -> dict:
        """`GET /tasks` po Organizacji klucza (SF-363): `kind=do|decide`, `assignee_kind=human|agent`, statusy (wiele).
        Strona `{items, total, …}` — jedna, bez sklejania (do przeglądu decyzji wystarczy; `--limit` do 200)."""
        parametry: list = [("limit", max(1, min(int(limit), 200))), ("offset", max(0, int(offset)))]
        if kind:
            parametry.append(("kind", kind))
        if kto:
            parametry.append(("assignee_kind", kto))
        for s in statusy or []:
            parametry.append(("status", s))
        odp = self._wywolaj("GET", "tasks?" + urllib.parse.urlencode(parametry))
        if isinstance(odp, list):
            return {"items": odp, "total": len(odp)}
        return odp if isinstance(odp, dict) else {"items": [], "total": 0}

    def zadania_org(self, *, kind: str | None = None, assignee_kind: str | None = None, statusy=(),
                    ticket_id: str | None = None, q: str | None = None, limit: int = 200, offset: int = 0) -> dict:
        """`GET /tasks` z DOKŁADNIE podanymi filtrami — bez domyślnego `assignee_kind` (zadanie kit-sf-kit-zadania-org).
        `zadania()`, `szukaj_zadan()` i `moje_zadania()` wysyłają `assignee_kind=agent` (kolejka wykonawcy) i tak zostaje;
        widok całej Organizacji (decyzje ludzi + praca agentów) idzie tędy. Oddaje `{items, total, counts, …}`."""
        pola: list = [("limit", max(1, min(int(limit), 200))), ("offset", max(0, int(offset)))]
        for klucz, wartosc in (("kind", kind), ("assignee_kind", assignee_kind), ("ticket_id", ticket_id), ("q", q)):
            if wartosc:
                pola.append((klucz, wartosc))
        pola += [("status", st) for st in statusy or ()]
        odp = self._wywolaj("GET", "tasks?" + urllib.parse.urlencode(pola))
        if isinstance(odp, list):
            return {"items": odp, "total": len(odp), "counts": {}}
        return odp if isinstance(odp, dict) else {"items": [], "total": 0, "counts": {}}

    def uzupelnij_decyzje(self, task_id: str, cialo: dict) -> dict:
        """`PATCH /tasks/{id}/decyzja` (tor SF-7, zadanie 2 borysa; nazwy pól z 1e22d736: `uzasadnienie`,
        `oczekiwany_skutek`, `termin`, `zadania_wykonawcze` — schemat `DecyzjaUpdate`). Do wgrania trasy SF: `BrakTrasy`."""
        wynik = self._wywolaj("PATCH", f"tasks/{urllib.parse.quote(task_id, safe='')}/decyzja", cialo=cialo)
        return wynik if isinstance(wynik, dict) else {}

    def termin_zadania(self, task_id: str, deadline: str) -> dict:
        """`PATCH /tasks/{id}` `{deadline}` — termin zadania (także decyzji z bloku ACTION, tor SF-7)."""
        wynik = self._wywolaj("PATCH", f"tasks/{task_id}", cialo={"deadline": deadline})
        return wynik if isinstance(wynik, dict) else {}

    def zadania_sprawy_stronami(self, ticket_id: str) -> dict:
        """`{zadania, razem, kompletne}` — wszystkie strony `GET /tasks?ticket_id=` (ADVERTPR-1420).

        Stronicowanie offsetem nie jest migawką: zadanie założone albo przestawione między stronami
        może się zdublować lub wypaść. Dublety zdejmujemy po id, a gdy liczba nie zgadza się
        z `total`, czytamy RAZ jeszcze od zera. Dalej nie zgadza się → `kompletne: False`;
        wołający decyduje, co z tym zrobić, ale nie bierze kawałka za całość.
        """
        for _ in range(2):
            po_id: dict[str, dict] = {}
            razem: int | None = None
            for nr in range(self.ZADAN_MAX_STRON):
                offset = nr * self.ZADAN_NA_STRONE
                odp = self._wywolaj("GET", "tasks?" + urllib.parse.urlencode(
                    {"ticket_id": ticket_id, "limit": self.ZADAN_NA_STRONE, "offset": offset}))
                if isinstance(odp, dict):
                    pozycje = odp.get("items") or []
                    razem = int(odp["total"]) if odp.get("total") is not None else razem
                else:
                    pozycje = odp or []
                for z in pozycje:
                    if isinstance(z, dict):
                        po_id[str(z.get("id"))] = z
                dalej = offset + len(pozycje)
                if not pozycje or (dalej >= razem if razem is not None else len(pozycje) < self.ZADAN_NA_STRONE):
                    break
            else:
                break                                  # sufit stron — drugi przebieg nic nie zmieni
            if razem is None or len(po_id) == razem:
                return {"zadania": list(po_id.values()), "razem": len(po_id), "kompletne": True}
        return {"zadania": list(po_id.values()), "razem": razem if razem is not None else len(po_id),
                "kompletne": False}

    # ── rozliczenia P6 (`/billing/*`, SF-765/766, wariant A Agaty 26.12) ───────────────────────────────────
    # Zapisy (klient, zestawienie, wystawienie, obligacje, Tpay) SF wpuszcza tylko superadminowi (`superadmin only`);
    # odczyty pozycji, zestawień i wycen idą po RLS Organizacji z nagłówka. Kit niczego tu nie obchodzi.

    def rozl_klienci(self) -> list[dict]:
        odp = self._wywolaj("GET", "billing/customers")
        return [k for k in odp if isinstance(k, dict)] if isinstance(odp, list) else []

    def rozl_dodaj_klienta(self, cialo: dict) -> dict:
        """`POST /billing/customers` — `kind` tenant_portal (w kontekście Organizacji KLIENTA) albo project."""
        odp = self._wywolaj("POST", "billing/customers", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    def rozl_pozycje(self, *, okres: str | None = None) -> list[dict]:
        q = f"?{urllib.parse.urlencode({'period': okres})}" if okres else ""
        odp = self._wywolaj("GET", f"billing/items{q}")
        return [k for k in odp if isinstance(k, dict)] if isinstance(odp, list) else []

    def rozl_zestawienia(self, *, status: str | None = None, okres: str | None = None) -> list[dict]:
        par = {k: v for k, v in (("status", status), ("period", okres)) if v}
        odp = self._wywolaj("GET", "billing/statements" + (f"?{urllib.parse.urlencode(par)}" if par else ""))
        return [k for k in odp if isinstance(k, dict)] if isinstance(odp, list) else []

    def rozl_generuj(self, *, okres: str, projekt: str | None = None) -> dict:
        cialo: dict = {"period": okres}
        if projekt:
            cialo["project_id"] = projekt
        odp = self._wywolaj("POST", "billing/statements/generate", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    def rozl_wystaw(self, zestawienie_id: str) -> dict:
        """`POST /billing/statements/{id}/issue` — draft → issued (powiadomienie klienta robi SF)."""
        odp = self._wywolaj("POST", f"billing/statements/{urllib.parse.quote(zestawienie_id, safe='')}/issue", cialo={})
        return odp if isinstance(odp, dict) else {}

    def rozl_zobowiazania(self, *, status: str = "pending", po_terminie: bool = False) -> list[dict]:
        par = {"status": status, "overdue": "true" if po_terminie else "false"}
        odp = self._wywolaj("GET", f"billing/invoice-obligations?{urllib.parse.urlencode(par)}")
        return [k for k in odp if isinstance(k, dict)] if isinstance(odp, list) else []

    def rozl_wycena(self, cialo: dict) -> dict:
        """ADVERTPR-1789: `POST /billing/quotes` — wycena sprawy (superadmin; Organizacja = Organizacja sprawy klienta)."""
        odp = self._wywolaj("POST", "billing/quotes", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    def rozl_nalicz(self, wycena_id: str) -> dict:
        """ADVERTPR-1789: `POST /billing/quotes/{id}/nalicz` — przedpłata: pozycja z wyceny teraz (idempotentne)."""
        odp = self._wywolaj("POST", f"billing/quotes/{urllib.parse.quote(wycena_id, safe='')}/nalicz", cialo={})
        return odp if isinstance(odp, dict) else {}

    def rozl_rozliczenie_sprawy(self, ticket_id: str) -> dict:
        """ADVERTPR-1789: `GET /billing/tickets/{id}/settlement` — wyceny sprawy + link płatności zestawienia."""
        odp = self._wywolaj("GET", f"billing/tickets/{urllib.parse.quote(ticket_id, safe='')}/settlement")
        return odp if isinstance(odp, dict) else {}

    def tpay_konfig(self) -> dict:
        odp = self._wywolaj("GET", "billing/tpay/config")
        return odp if isinstance(odp, dict) else {}

    def tpay_tryb(self, tryb: str) -> dict:
        odp = self._wywolaj("PUT", "billing/tpay/config/mode", cialo={"mode": tryb})
        return odp if isinstance(odp, dict) else {}

    def tpay_test(self, srodowisko: str | None = None) -> dict:
        odp = self._wywolaj("POST", "billing/tpay/config/test", cialo={"env": srodowisko} if srodowisko else {})
        return odp if isinstance(odp, dict) else {}

    def tpay_klucze(self, cialo: dict) -> dict:
        """`PUT /billing/tpay/config/creds` — ciało niesie sekrety. Dziennik audytu zapisuje tylko metodę, ścieżkę
        i kod (`audyt.Dziennik.zapisz` nie wypisuje ciała); odpowiedź SF to sam stan konfiguracji, bez sekretów."""
        odp = self._wywolaj("PUT", "billing/tpay/config/creds", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    #: SF-755: powyżej tylu kodów zależności taniej przeczytać wszystkie zadania sprawy niż pytać o każdy kod.
    KODOW_NAJWYZEJ = 5

    def zadania_sprawy_dla_kodow(self, ticket_id: str, kody: list[str]) -> dict:
        """`{zadania, razem, kompletne}` jak `zadania_sprawy_stronami`, ale tylko zadania, których TYTUŁ może nieść
        któryś z `kody` — `GET /tasks?ticket_id=&q=<kod>` (SF ILIKE w tytule, `tasks/filtry.py`), po żądaniu na kod.

        SF-755: sprawdzenie zależności („Zależy od: W4”) czytało CAŁĄ listę zadań sprawy (1420: 924 zadania z
        treścią, 5 stron) co takt workera. Wynik jest NADZBIOREM potrzebnych (`%W4%` łapie też W40 i wzmianki) —
        dokładne dopasowanie robi dalej `kolejka._kody_zadania`. Więcej niż `KODOW_NAJWYZEJ` kodów albo odpowiedź
        przepełniona (więcej niż strona) → pełna lista, jak dotąd."""
        kody = [k for k in dict.fromkeys(k.strip() for k in kody) if k]
        if not kody or len(kody) > self.KODOW_NAJWYZEJ:
            return self.zadania_sprawy_stronami(ticket_id)
        po_id: dict[str, dict] = {}
        for kod in kody:
            odp = self._wywolaj("GET", "tasks?" + urllib.parse.urlencode(
                {"ticket_id": ticket_id, "q": kod, "limit": self.ZADAN_NA_STRONE, "offset": 0}))
            pozycje = (odp.get("items") or []) if isinstance(odp, dict) else (odp or [])
            razem = odp.get("total") if isinstance(odp, dict) else None
            if (razem is not None and int(razem) > len(pozycje)) or len(pozycje) >= self.ZADAN_NA_STRONE:
                return self.zadania_sprawy_stronami(ticket_id)
            for z in pozycje:
                if isinstance(z, dict):
                    po_id[str(z.get("id"))] = z
        return {"zadania": list(po_id.values()), "razem": len(po_id), "kompletne": True}

    def feed_osoby(self, osoby: list[str], *, od: str, limit: int = 100) -> list[dict]:
        """`GET /timeline/feed?osoba=…&since=…` — wpisy osoby (autor albo przypisany) w TEJ Organizacji (0.20)."""
        q = urllib.parse.urlencode([("osoba", o) for o in osoby] + [("since", od), ("limit", limit)])
        odp = self._wywolaj("GET", f"timeline/feed?{q}")
        return (odp or {}).get("items") or [] if isinstance(odp, dict) else []

    def krok_dzis(self, sedno: str | None) -> dict:
        """`POST /kroki/dzis` — nowy krok rozgrywki: SF nadaje kolejny numer z dzisiejszą datą."""
        wynik = self._wywolaj("POST", "kroki/dzis", cialo={"sedno": sedno} if sedno else {})
        return wynik if isinstance(wynik, dict) else {}

    def kroki_konsoli(self, *, dni: int = 2) -> list[dict]:
        """`GET /konsola/kroki?dni=` — kroki okna, najnowszy pierwszy: [{data, krok{id,numer,tytul}, bloki}] (SF-574)."""
        odp = self._wywolaj("GET", "konsola/kroki?" + urllib.parse.urlencode({"dni": dni, "filtr": "wszystko"}))
        return [d for d in ((odp or {}).get("dni") or []) if isinstance(d, dict)] if isinstance(odp, dict) else []

    def zadania_od(self, od: str, *, limit: int = 200) -> list[dict]:
        """`GET /tasks?date_field=created_at&date_from=` — zadania TEJ Organizacji założone od chwili `od` (SF-574)."""
        q = urllib.parse.urlencode({"date_field": "created_at", "date_from": od, "limit": limit})
        odp = self._wywolaj("GET", f"tasks?{q}")
        wynik = (odp or {}).get("items") or [] if isinstance(odp, dict) else odp or []
        return [z for z in wynik if isinstance(z, dict)]

    def presja(self, *, osoba: str | None = None, wymiar: str = "osoba", pozycje: bool = False) -> dict | None:
        """`GET /api/v1/presja` — jedno liczenie presji floty (ADVERTPR-1506 etap 2). `osoba` = uuid, slug agenta,
        e-mail albo `ja`. `None` = SF bez tej trasy (404, starsze wydanie) — wołający zostaje przy swoim liczeniu."""
        param = {"wymiar": wymiar}
        if osoba:
            param["osoba"] = osoba
        if pozycje:
            param["pozycje"] = 1
        try:
            odp = self._wywolaj("GET", f"presja?{urllib.parse.urlencode(param)}")
        except BladAPI as blad:
            if getattr(blad, "kod", None) == 404:
                return None
            raise
        return odp if isinstance(odp, dict) else None

    def presja_zadan(self) -> dict:
        """`GET /tasks/presja` — presja Organizacji na zadaniach (SF-363): razem, decyzje ważone, praca."""
        odp = self._wywolaj("GET", "tasks/presja")
        return odp if isinstance(odp, dict) else {}

    # ── sonda ────────────────────────────────────────────────────────────────

    def wersja_kita(self) -> dict:
        """`GET /kit/version` — jaka wersja Kita jest najnowsza, jaka wymagana (ADVERTPR-960).

        Działa na każdym ważnym kluczu i NIE ZNA nagłówka Organizacji — to jest droga,
        którą Kit dowiaduje się o własnych aktualizacjach, więc musi działać wcześnie
        i niezależnie od wyboru Organizacji. Serwer niesie tu też `tag` i `commit`:
        to SF wskazuje, CO zainstalować, i to zgodność z tym `commit`-em weryfikuje
        `sf-kit update` (ochrona przed przesuniętym tagiem).
        """
        odp = self._wywolaj("GET", "kit/version")
        return odp if isinstance(odp, dict) else {}

    # ── profil KOORDYNATOR (v0.4) ────────────────────────────────────────────

    def lustro_agentow(self) -> list[dict]:
        """`GET /agents/lustro` — stan floty ze strony SF: kluczy, zadań w toku, skrzynka (ostatnia, nieodebrane), uwagi.
        Odczyt dla członka Organizacji (C6 kolejki floty: sprawdzenie dostępów wykonawcy przy `zlec`)."""
        odp = self._wywolaj("GET", "agents/lustro")
        return odp if isinstance(odp, list) else []

    def agenci(self) -> list[dict]:
        """Agenci Organizacji (`kind='agent'`). Slug bywa pusty — i to jest stan do POKAZANIA.

        Członkostwo agenta bez sluga jest błędem konfiguracji, ale takie wiersze istnieją.
        Kit ma je wypisać z adnotacją „nie da się zawołać", a nie ukryć: ukryty agent wygląda
        jak nieistniejący, więc nikt nie wie, że jest coś do naprawienia.
        """
        wynik = self._wywolaj("GET", "agents")
        return wynik if isinstance(wynik, list) else []

    def zaloz_zadanie(self, *, tytul: str, agent_id: str, ticket_id: str,
                      tresc: str | None = None, skrot: str | None = None,
                      priorytet: str = "medium", termin: str | None = None,
                      projekt: str | None = None, kategoria: str | None = None,
                      tor: str | None = None, tryb_wykonania: str | None = None,
                      szacunek_h: float | None = None) -> dict:
        """Zadanie dla agenta, ZAWSZE na sprawie. To jedyna droga zakładania zadań w SF.

        `ticket_id` jest tu wymagany po stronie Kitu, choć API pozwala go pominąć — twarda
        strona polityki „twardo przy zakładaniu, miękko przy wykonaniu". Zadanie bez sprawy
        umie się wykonać, ale jego wynik nie ma gdzie wylądować, więc koordynator nie powinien
        takiego zakładać ani przez przypadek, ani „na chwilę".
        """
        cialo = {
            "title": tytul, "assigned_agent_id": agent_id, "ticket_id": ticket_id,
            "priority": priorytet,
        }
        for klucz, wartosc in (("body_md", tresc), ("short_desc", skrot),
                               ("deadline", termin), ("project_code", projekt),
                               ("category", kategoria), ("tor", tor), ("tryb_wykonania", tryb_wykonania)):
            if wartosc:
                cialo[klucz] = wartosc
        if szacunek_h is not None:                   # ADVERTPR-1436: `TaskCreate.estimated_hours`
            cialo["estimated_hours"] = szacunek_h
        return self._wywolaj("POST", "tasks", cialo=cialo)

    def relacje_bytu(self, typ: str, ident: str) -> list[dict]:
        """`GET /relacje?byt=typ:uuid` (SF-399) — żywe relacje bytu w obu kierunkach: `{rodzaj, zrodlo, cel, kierunek}`;
        drugi koniec poza prawem czytelnika = `dostepny: false`. Statusu drugiego końca SF tu NIE oddaje."""
        odp = self._wywolaj("GET", "relacje?" + urllib.parse.urlencode({"byt": f"{typ}:{ident}"}))
        return list((odp or {}).get("pozycje") or []) if isinstance(odp, dict) else list(odp or [])

    def relacja(self, *, zrodlo: tuple[str, str], cel: tuple[str, str], rodzaj: str) -> dict:
        """`POST /relacje` (SF-399): `zrodlo` <rodzaj> `cel`, np. zadanie A `blokuje` zadanie B (0.25, ADVERTPR-1506)."""
        return self._wywolaj("POST", "relacje", cialo={
            "zrodlo": {"typ": zrodlo[0], "id": zrodlo[1]}, "cel": {"typ": cel[0], "id": cel[1]}, "rodzaj": rodzaj})

    # ── flota: statki, fotele, zgłoszenia, dyspozytor (0.25, ADVERTPR-1506 E2) ─────────────────────

    def flota_zglos(self) -> dict:
        """`POST /flota/zgloszenia` — „szukam pracy”: przydzial | czekaj | brak_pracy | na_pokladzie."""
        return self._wywolaj("POST", "flota/zgloszenia")

    def flota_ja(self) -> dict:
        return self._wywolaj("GET", "flota/ja")

    def flota_statki(self) -> list:
        return self._wywolaj("GET", "flota/statki")

    def flota_statek(self, znak: str) -> dict:
        return self._wywolaj("GET", f"flota/statki/{urllib.parse.quote(znak)}")

    def flota_fotel(self, znak: str, miejsce: str, *, stan: str, agent: str | None, powod: str,
                    uslugowy: bool = False) -> dict:
        return self._wywolaj("PUT", f"flota/statki/{urllib.parse.quote(znak)}/fotele/{urllib.parse.quote(miejsce)}",
                             cialo={"stan": stan, "agent": agent, "powod": powod, "uslugowy": uslugowy})

    def flota_tory(self) -> list:
        return self._wywolaj("GET", "flota/tory")

    def flota_decyzje(self, *, wynik: str | None = None) -> list:
        return self._wywolaj("GET", "flota/decyzje" + (f"?wynik={urllib.parse.quote(wynik)}" if wynik else ""))

    def flota_rozstrzygnij(self, decyzja_id: int, statek: str | None) -> dict:
        return self._wywolaj("POST", f"flota/decyzje/{int(decyzja_id)}", cialo={"statek": statek})

    def flota_wysiadam(self) -> dict:
        return self._wywolaj("POST", "flota/loty/biezacy/koniec")

    def dodaj_czas(self, task_id: str, cialo: dict) -> dict:
        """`POST /tasks/{id}/time-entries` (ADVERTPR-1436) — SF przelicza `actual_hours` z wpisów czasu."""
        return self._wywolaj("POST", f"tasks/{task_id}/time-entries", cialo=cialo)

    def rodzaje_kb(self, *, status: str = "published") -> dict:
        """`GET /knowledge/rodzaje?status=` — rodzaje dokumentów z liczbą czytelnych dla klucza (`{status, rodzaje, razem}`)."""
        odp = self._wywolaj("GET", f"knowledge/rodzaje?status={urllib.parse.quote(status)}")
        return odp if isinstance(odp, dict) else {}

    def streszczenie_sprawy(self, ticket_id: str, *, zakres: str = "krotki") -> dict:
        """`GET /tickets/{id}/ai/recap?zakres=` — zapisany skrót; brak/nieaktualny = SF zleca przeliczenie (`liczy_sie`)."""
        odp = self._wywolaj("GET", f"tickets/{ticket_id}/ai/recap?zakres={urllib.parse.quote(zakres)}")
        return odp if isinstance(odp, dict) else {}

    def historia_statusow(self, ticket_id: str) -> dict:
        """`GET /tickets/{id}/historia-statusow` (SF-365): odcinki statusów, zmiany, wykonawcy — z wpisów widocznych dla klucza."""
        odp = self._wywolaj("GET", f"tickets/{ticket_id}/historia-statusow")
        return odp if isinstance(odp, dict) else {}

    def wpisy_sprawy(self, ticket_id: str, *, limit: int = 100, offset: int = 0) -> dict:
        """Dziennik sprawy — do sprawdzenia, czy wynik zadania w ogóle na niej wylądował."""
        return self._wywolaj(
            "GET", f"tickets/{ticket_id}/entries?limit={int(limit)}&offset={int(offset)}")

    # ── obserwujący sprawy (0.15.4) ───────────────────────────────────────────

    def obserwujacy(self, ticket_id: str) -> list[dict]:
        odp = self._wywolaj("GET", f"tickets/{ticket_id}/watchers")
        return odp if isinstance(odp, list) else []

    def dodaj_obserwujacego(self, ticket_id: str, email: str) -> dict:
        """`POST /tickets/{id}/watchers {email}` — SF przyjmuje ADRES (identyfikator konta daje 422).
        Klucz potrzebuje `tickets:watchers` (klucz osobisty człowieka ma je z członkostwa, SF-139)."""
        odp = self._wywolaj("POST", f"tickets/{ticket_id}/watchers", cialo={"email": email})
        return odp if isinstance(odp, dict) else {}

    def usun_obserwujacego(self, ticket_id: str, wskazanie: str) -> None:
        from urllib.parse import quote
        self._wywolaj("DELETE", f"tickets/{ticket_id}/watchers/{quote(wskazanie, safe='')}")

    # ── relacje spraw „sprawa w sprawie” (SF-174) ────────────────────────────

    def relacje_sprawy(self, ticket_id: str, *, historia: bool = False) -> dict:
        """`GET /tickets/{id}/relacje` → `{zawiera, czesc, liczniki}` — jeden poziom, bez rekurencji."""
        odp = self._wywolaj("GET", f"tickets/{ticket_id}/relacje" + ("?historia=true" if historia else ""))
        return odp if isinstance(odp, dict) else {}

    def przypnij_czesc(self, ticket_id: str, czesc_id: str) -> dict:
        """`POST /tickets/{id}/relacje {sprawa_id}` — `ticket_id` ZAWIERA `czesc_id`. 409 = para już aktywna."""
        odp = self._wywolaj("POST", f"tickets/{ticket_id}/relacje",
                            cialo={"rodzaj": "czesc", "sprawa_id": czesc_id})
        return odp if isinstance(odp, dict) else {}

    def odepnij_relacje(self, ticket_id: str, relacja_id: str) -> dict:
        """`DELETE /tickets/{id}/relacje/{relacja_id}` — z dowolnej strony; powtórzenie = 200 bez zmian."""
        odp = self._wywolaj("DELETE", f"tickets/{ticket_id}/relacje/{relacja_id}")
        return odp if isinstance(odp, dict) else {}

    # ── ustawienia powiadomień osoby (SF-173) ────────────────────────────────

    def ustawienia_skuteczne(self, user_id: str) -> dict:
        """`GET /users/{id}/notification-preferences/skuteczne` — co osoba dostaje i SKĄD ta wartość."""
        odp = self._wywolaj("GET", f"users/{user_id}/notification-preferences/skuteczne")
        return odp if isinstance(odp, dict) else {}

    def ustaw_poziom_powiadomien(self, user_id: str, poziom: str,
                                 kanaly: list[str] | None = None) -> dict:
        """`PUT …/poziom` — `cisza|wazne|wszystko`; mapowanie na zdarzenia robi SF, nie Kit."""
        cialo: dict = {"poziom": poziom}
        if kanaly:
            cialo["kanaly"] = kanaly
        odp = self._wywolaj("PUT", f"users/{user_id}/notification-preferences/poziom", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    def historia_ustawien(self, user_id: str, *, limit: int = 20) -> list[dict]:
        odp = self._wywolaj("GET", f"users/{user_id}/notification-preferences/historia?limit={int(limit)}")
        return odp if isinstance(odp, list) else []

    # ── kontekst sprawy dla wykonawcy (SF-38) ────────────────────────────────

    def sprawa(self, ticket_id: str, *, ostatnie: int | None = None) -> dict:
        """Karta sprawy (`TicketOut`): opis + wpisy z załącznikami W ZAKRESIE TEGO KLUCZA.

        Filtr widoczności robi serwer (clearance klucza) — Kit nie decyduje, co wykonawca może
        przeczytać, tylko podaje dalej to, co SF mu wydał.

        SF-755: `ostatnie=N` = kontrakt A (`?wpisy=ostatnie&limit=N`, N ≤ 200): N OSTATNICH widocznych wpisów
        + `wpisy_strona {razem, zwrocono, kursor_wczesniej}`. Bez niego — komplet jak dotąd (karta 1601 = 422 KB);
        tylko tam, gdzie wołający naprawdę potrzebuje całej osi (`--wszystkie`). Serwer bez kontraktu A parametr
        pomija i oddaje komplet bez `wpisy_strona` — wynik dalej poprawny, tylko większy.
        Karta pobrana przed chwilą po numerze (`sprawa_po_numerze`) wraca stąd bez drugiego żądania.
        """
        z_numeru = self._karta_po_numerze.pop(str(ticket_id), None)
        if z_numeru and time.monotonic() - z_numeru[0] <= KARTA_PO_NUMERZE_S:
            return z_numeru[1]
        sciezka = f"tickets/{ticket_id}"
        if ostatnie is not None:
            sciezka += f"?wpisy=ostatnie&limit={max(1, min(int(ostatnie), OKNO_KARTY_MAX))}"
        odp = self._wywolaj("GET", sciezka)
        return odp if isinstance(odp, dict) else {}

    def zalaczniki_sprawy(self, ticket_id: str) -> list[dict] | None:
        """`GET /tickets/{id}/zalaczniki` (SF-755 kontrakt A) — załączniki CAŁEJ sprawy bez treści wpisów.

        Lista pozycji albo `None`, gdy serwer tej trasy nie ma (404 — wołający wraca do pełnej karty)."""
        try:
            odp = self._wywolaj("GET", f"tickets/{ticket_id}/zalaczniki")
        except BladAPI as blad:
            if getattr(blad, "kod", None) == 404:
                return None
            raise
        if isinstance(odp, dict):
            return [p for p in odp.get("pozycje") or [] if isinstance(p, dict)]
        return [p for p in odp or [] if isinstance(p, dict)] if isinstance(odp, list) else None

    def sprawa_po_numerze(self, numer: str) -> dict:
        """Karta sprawy po numerze z prefiksem (`GET /tickets/by-number/FM-12`, ADVERTPR-792) — 0.25.3, AU-1 pkt 19.

        Widzi każdy rodzaj sprawy (leady, czaty, szkice), których domyślna lista nie oddaje. 404 = nie ma
        (także cudzy prefiks) albo serwer bez tej trasy — wołający wtedy wraca do szukania przez listę."""
        odp = self._wywolaj("GET", f"tickets/by-number/{urllib.parse.quote(numer, safe='')}")
        if isinstance(odp, dict) and odp.get("id"):
            # SF-755: trasa po numerze oddaje PEŁNĄ kartę — następne `sprawa(id)` w tym procesie dostaje ją stąd.
            self._karta_po_numerze[str(odp["id"])] = (time.monotonic(), odp)
            self.numery[numer.upper()] = str(odp["id"])
        return odp if isinstance(odp, dict) else {}

    def pobierz_zalacznik(self, attachment_id: str, cel, *, limit_bajtow: int) -> int:
        """Zapisz plik załącznika do `cel`. Oddaje liczbę bajtów; `BladAPI` przy odmowie/za dużym.

        Tą samą bramką co panel (`_bramka_zalacznika`: prawa pliku = prawa jego wpisu), więc
        klucz bez `context:read` nie pobierze pliku z wpisu wewnętrznego — i dobrze.
        Zapis do pliku tymczasowego i zamiana na końcu: przerwane pobieranie nie zostawia
        w katalogu roboczym połowy PDF-a, który wykonawca wziąłby za cały.
        """
        return self._pobierz_do_pliku(f"tickets/attachments/{attachment_id}", attachment_id, cel,
                                      limit_bajtow=limit_bajtow)

    def pobierz_zalacznik_maila(self, wiadomosc_id: str, part: str, cel, *, limit_bajtow: int) -> int:
        """SF-778: `GET /poczta/wiadomosci/{id}/zalaczniki/{part}` — plik maila do `cel` (tylko odczyt po stronie Kita).

        Pierwsze pobranie SF ściąga z IMAP skrzynki (kontrola typu, limity Organizacji), kolejne oddaje z magazynu.
        Odmowy SF (422 odrzucony, 409 skrzynka odpięta, 410 nie ma na serwerze, 413 limit) wracają jako `BladAPI`
        z komunikatem serwera — dlatego tu ciało błędu czytamy (w `pobierz_zalacznik` serwer nie mówi nic więcej).
        """
        q = urllib.parse.quote
        return self._pobierz_do_pliku(f"poczta/wiadomosci/{q(wiadomosc_id, safe='')}/zalaczniki/{q(part, safe='')}",
                                      f"{part} wiadomości {wiadomosc_id}", cel, limit_bajtow=limit_bajtow,
                                      z_trescia_bledu=True)

    def _pobierz_do_pliku(self, sciezka: str, opis: str, cel, *, limit_bajtow: int,
                          z_trescia_bledu: bool = False) -> int:
        import os
        from pathlib import Path

        attachment_id = opis
        adres = f"{self.baza}/api/v1/{sciezka}"
        zadanie = urllib.request.Request(adres, headers=self._naglowki(), method="GET")
        cel = Path(cel)
        if not cel.name or cel.is_dir():
            # ADVERTPR-1573: Kit 0.23.0 przy `--do .` wywalał gołe `ValueError` z `with_name` (pusta nazwa).
            # `cel_zalacznika` zamienia katalog na plik w nim; ta zapora łapie każdego innego wołającego.
            raise BladAPI(f"„{cel}” to katalog, a nie plik — podaj plik albo katalog zakończony `/`: "
                          f"sf-kit zalacznik <id> <nazwa> --do katalog/")
        tymczasowy = cel.with_name(cel.name + ".czesc")
        ile = 0
        try:
            with urllib.request.urlopen(zadanie, timeout=LIMIT_CZASU_WYSYLKI_S) as odp, \
                    open(tymczasowy, "wb") as plik:
                while True:
                    kawalek = odp.read(1 << 16)
                    if not kawalek:
                        break
                    ile += len(kawalek)
                    if ile > limit_bajtow:
                        raise BladAPI(f"załącznik {attachment_id} większy niż "
                                      f"{limit_bajtow // (1 << 20)} MB — pomijam")
                    plik.write(kawalek)
            os.replace(tymczasowy, cel)
            return ile
        except urllib.error.HTTPError as blad:
            tresc = ""
            if z_trescia_bledu:
                try:
                    tresc = blad.read(LIMIT_TRESCI_BLEDU).decode("utf-8", errors="replace")
                except (OSError, ValueError):
                    tresc = ""
            raise self._na_wyjatek(blad.code, "GET", sciezka, tresc) from None
        except urllib.error.URLError as blad:
            raise BladAPI(f"pobranie załącznika {attachment_id}: {blad.reason}") from None
        except (http.client.InvalidURL, ValueError):
            # ADVERTPR-1424: `http.client.InvalidURL` (podklasa HTTPException, NIE ValueError) leciała
            # tracebackiem, gdy w id trafiła spacja albo druga wartość. Wołający dostaje zdanie, nie stos.
            raise BladAPI(f"„{attachment_id}” nie jest identyfikatorem załącznika "
                          f"(id w nawiasie przy pliku w `sf-kit sprawa`)") from None
        finally:
            if tymczasowy.exists():
                tymczasowy.unlink()

    def w_organizacji(self, organizacja: str) -> "Klient":
        """Ten sam klucz, inna Organizacja w `X-Tenant-Id` (wynik na sprawę w innej Organizacji).

        Czy klucz TAM coś może, rozstrzyga serwer — klon nie daje żadnych praw, zmienia tylko
        to, o którą Organizację pytamy.
        """
        klon = type(self)(baza=self.baza, klucz=self._klucz, organizacja=organizacja)
        klon.dziennik = self.dziennik
        klon.bramka = self.bramka
        klon.bramka_w_tle = getattr(self, "bramka_w_tle", True)
        klon.tozsamosc_odpowiedz = getattr(self, "tozsamosc_odpowiedz", None)
        klon.termin_konca = getattr(self, "termin_konca", None)
        klon.slad_czasu = getattr(self, "slad_czasu", None)
        return klon

    # ── flow odpowiedzi i publikacji ze zgodą (SF-51, ADVERTPR-948) ───────────

    def zmien_opis_sprawy(self, ticket_id: str, opis: str) -> dict:
        """`PATCH /tickets/{id}` z `description` — jedyne pole, które to polecenie rusza.

        Strażnik długości mieszka w `flow.straznik_opisu` i stoi w CLI PRZED wywołaniem:
        serwer przyjmie każdy opis, a nie chodzi o to, co serwer przyjmie, tylko o to,
        czego Kit nie powinien wysłać.
        """
        return self._wywolaj("PATCH", f"tickets/{ticket_id}", cialo={"description": opis})

    def publikuj(self, ticket_id: str, *, zgoda: str) -> dict:
        """`POST /tickets/{id}/publikuj` — wprowadzenie szkicu do obiegu ZE ZGODĄ (SF-51).

        `zgoda` to PEŁNY identyfikator wpisu, w którym człowiek z rolą owner/admin wyraża
        zgodę na publikację. Wpis może leżeć na DOWOLNEJ sprawie tej Organizacji — w tym
        na oknie rozmowy z koordynatorem; serwer sam zweryfikuje Organizację, autora i wiek
        zgody (≤ 7 dni). Publikować może tylko klucz osobisty koordynatora.

        Kształt ciała jest z kontraktu (wpis 8ee30c11, backend scalony 3bb7f951): schemat
        ma `extra=forbid`, więc zgoda jako sam napis albo dodatkowe pole dostają 422.
        Kit pokazuje `detail` serwera bez zmian (403/422 — powód czytamy z odpowiedzi).
        """
        return self._wywolaj("POST", f"tickets/{ticket_id}/publikuj",
                             cialo={"zgoda": {"wpis_id": zgoda}})

    # ── edycja wpisu z historią (ADVERTPR-782) ───────────────────────────────

    def wpis_sprawy(self, ticket_id: str, entry_id: str) -> dict:
        """Jeden wpis w kształcie `EntryOut` — z `edited_count`/`last_edited_at`."""
        odp = self._wywolaj("GET", f"tickets/{ticket_id}/entries/{entry_id}")
        return odp if isinstance(odp, dict) else {}

    def edytuj_wpis(self, ticket_id: str, entry_id: str, cialo: dict) -> dict:
        """`PATCH …/entries/{id}` z `content` (+ `reason`). SF zapisuje stan SPRZED zmiany."""
        odp = self._wywolaj("PATCH", f"tickets/{ticket_id}/entries/{entry_id}", cialo=cialo)
        return odp if isinstance(odp, dict) else {}

    def wersje_wpisu(self, ticket_id: str, entry_id: str) -> list:
        """`GET …/entries/{id}/versions` — od najnowszej. Pusta lista = wpis nie był edytowany."""
        odp = self._wywolaj("GET", f"tickets/{ticket_id}/entries/{entry_id}/versions")
        return odp if isinstance(odp, list) else []

    def komentarz_zadania(self, task_id: str, tresc: str, *, wewnetrzny: bool = True) -> dict:
        """Komentarz pod ZADANIEM (nie pod sprawą). Ostatnia deska ratunku dla wyniku.

        Zadanie bez sprawy nie ma osi, na której dałoby się zdać sprawozdanie — a praca bywa
        już zrobiona. Komentarz jest wtedy jedynym miejscem, gdzie wynik zostaje; worker mówi
        wprost, że to NIE jest ślad na żadnej sprawie, żeby nikt nie szukał go później na osi.
        """
        return self._wywolaj(
            "POST", f"tasks/{task_id}/comments",
            cialo={"content": tresc, "is_internal": wewnetrzny})

    def slownik_uprawnien(self) -> dict:
        """`GET /permissions` — słownik uprawnień SF z nazwą po ludzku i opisem (SF-380); używa go `whoami` (SF-669)."""
        wynik = self._wywolaj("GET", "/permissions")
        return wynik if isinstance(wynik, dict) else {}

    def kim_jestem(self) -> dict:
        """`GET /me` — konto, klucz i WSZYSTKIE Organizacje z efektywnymi uprawnieniami.

        Działa BEZ nagłówka Organizacji (ADVERTPR-796) i to jest cała wartość tej trasy dla
        Kitu: agent czyta ją, **zanim** wie, co miałby w tym nagłówku wpisać. Do 15.09 jedyną
        odpowiedzią na „kim jestem" była próba odczytu zadań — czyli zgadywanie po skutku.

        Uprawnienia liczy po tamtej stronie ta sama funkcja, co bramka żądań, więc to, co tu
        widać, jest tym, co naprawdę przejdzie. Kit ma prawo na tym polegać przy ukrywaniu
        poleceń; nie ma prawa polegać na tym przy decyzjach o bezpieczeństwie — te zapadają
        po stronie serwera i tak.

        0.25.49: odpowiedź zostaje w `self.tozsamosc_odpowiedz` — bramka obietnic korzysta z niej zamiast pytać drugi raz.
        """
        wynik = self._wywolaj("GET", "me")
        if isinstance(wynik, dict):
            self.tozsamosc_odpowiedz = wynik
        return wynik

    def odnow_klucz(self, key_id: str) -> dict:
        """`POST /me/api-keys/{id}/odnow` — nowy sekret dla klucza, którym właśnie mówimy.

        Sekret jest w odpowiedzi i wraca RAZ. Dlatego ta metoda niczego z nim nie robi:
        oddaje surową odpowiedź wołającemu, który ma ją natychmiast zapisać (patrz `rotacja`).
        """
        return self._wywolaj("POST", f"me/api-keys/{key_id}/odnow")

    def podmien_klucz(self, klucz: str) -> None:
        """Mów dalej NOWYM sekretem, bez tworzenia drugiego klienta.

        Po odnowieniu stary sekret jest martwy, a worker ma w połowie pętli otwarte zadania
        i konfigurację. Tworzenie nowego klienta znaczyłoby przepisanie tego stanu; podmiana
        jednego pola znaczy, że następne żądanie po prostu przechodzi.
        """
        self._klucz = klucz

    def sprawdz_klucz(self) -> dict:
        """Czy klucz żyje i co nim wolno. Namiastka „kim jestem", którego SF nie ma.

        Sprawdzamy PRÓBUJĄC, a nie pytając o metadane — bo pytać nie ma gdzie, a poza tym
        próba mówi prawdę także wtedy, gdy metadane by kłamały (uprawnienie może istnieć
        na kluczu i nie działać, jeśli bramka patrzy na coś innego).

        Zmiany statusu NIE próbujemy naprawdę — sondowanie uprawnienia przez zepsucie cudzego
        zadania byłoby gorsze niż niewiedza. Mówimy wprost, że tego nie sprawdziliśmy.
        """
        wynik: dict = {"adres": self.baza, "organizacja": self.organizacja}
        try:
            strona = self.zadania(limit=1)
            wynik["odczyt_zadan"] = "działa"
            wynik["zadan_widocznych"] = str(strona.get("total") or 0)
        except BladAPI as blad:
            wynik["odczyt_zadan"] = f"NIE DZIAŁA — {blad}"
        return wynik

    # ── warstwa administracyjna: konta, nadania, klucze (ADVERTPR-879) ───────
    #
    # Wspólna pułapka tych trzech operacji: numer Organizacji w ścieżce to `tenants.id`
    # (liczba porządkowa), a nagłówek `X-Tenant-Id` niesie `uuid`. Dwa różne identyfikatory
    # tej samej Organizacji, w jednym żądaniu. Metody niżej przyjmują NUMER — tłumaczeniem
    # ze sluga zajmuje się `numer_organizacji`, żeby człowiek nigdy nie musiał go znać.

    def organizacje_z_numerem(self) -> list[dict]:
        """`GET /tenants` — Organizacje wołającego z `id` (numer), `uuid` i `slug`.

        To jest JEDYNA trasa oddająca numer porządkowy komuś, kto nie jest superadminem
        (sprawdzone kluczem członka 18.09). `GET /me` go nie ma — i właśnie dlatego
        koordynatorka przepisywała numery z panelu albo strzelała uuid-em w ścieżkę.
        """
        odp = self._wywolaj("GET", "tenants")
        return odp if isinstance(odp, list) else []

    def numer_organizacji(self, wskazanie: str = "") -> int:
        """Slug albo uuid → numer porządkowy. Bez wskazania: Organizacja bieżąca klienta.

        ODMAWIAMY, zamiast zgadywać. Numer wskazuje Organizację, w której powstanie konto
        albo pojadą nadania — pomyłka nie jest niedogodnością, tylko cudzym kontem z prawami.
        """
        szukane = (wskazanie or self.organizacja or "").strip().lower()
        if not szukane:
            raise BladAPI(
                "nie wiem, w której Organizacji mam to zrobić. Podaj `--org <slug>`.")
        lista = self.organizacje_z_numerem()
        for org in lista:
            if szukane in {str(org.get("slug", "")).lower(), str(org.get("uuid", "")).lower()}:
                numer = org.get("id")
                if not isinstance(numer, int):
                    raise BladAPI(
                        f"Organizacja {szukane} nie ma numeru porządkowego w odpowiedzi "
                        f"`GET /tenants` — to znaczy, że kontrakt tej trasy się zmienił.")
                return numer
        znane = ", ".join(sorted(str(o.get("slug", "?")) for o in lista)) or "żadnej"
        raise BladAPI(
            f"nie widzę Organizacji „{szukane}” wśród swoich. Masz dostęp do: {znane}.")

    def zaloz_agenta(self, numer: int, *, email: str, nazwa: str, slug: str,
                     uprawnienia: list[str] | None = None,
                     dodatkowe: dict | None = None) -> dict:
        """`POST /tenants/{numer}/agents` — konto + członkostwo + nadania + klucz, jednym aktem.

        Klucz wraca w odpowiedzi RAZ. Wołający MUSI go od razu przekazać dalej albo zapisać —
        drugiego odczytu nie ma, a klucza, którego nikt nie złapał, nie da się odzyskać,
        tylko wystawić od nowa.
        """
        cialo: dict = {"email": email, "full_name": nazwa, "agent_slug": slug}
        if uprawnienia is not None:
            cialo["permissions"] = uprawnienia
        # `dodatkowe` NIE jest dziurą w bramce — to jej druga połowa. Pole, które przeszło
        # sprawdzenie w `kontrakt.nieznane_pola`, musi NAPRAWDĘ pojechać; zgubienie go tutaj
        # byłoby tym samym cichym połknięciem, przed którym broni cała ta warstwa, tyle że
        # popełnionym przez Kit zamiast przez serwer.
        cialo.update(dodatkowe or {})
        return self._wywolaj("POST", f"tenants/{numer}/agents", cialo=cialo)

    def nadania(self, numer: int, konto: str) -> dict:
        """`GET /tenants/{numer}/users/{uuid}/permissions` — stan nadań na CZŁONKOSTWIE.

        Adres jest pod użytkownikiem, nie pod agentem. To dokładnie ta pomyłka, która
        18.09 dała wniosek „nie ma tras odczytu ani zapisu nadań".
        """
        return self._wywolaj("GET", f"tenants/{numer}/users/{konto}/permissions")

    def ustaw_nadania(self, numer: int, konto: str, *, uprawnienia: list[str] | None = None,
                      domyslne: bool = False, dodatkowe: dict | None = None) -> dict:
        """`PUT …/permissions` — ZASTĘPUJE wycinek uprawnień agenta na członkostwie.

        `domyslne=True` wygrywa z listą po stronie serwera, więc Kit nie wysyła obu naraz:
        wysłanie jednego i drugiego wyglądałoby jak suma, a jest nadpisaniem.
        """
        cialo: dict = {"ustaw_domyslne": True} if domyslne else {
            "permissions": sorted(set(uprawnienia or []))}
        cialo.update(dodatkowe or {})
        return self._wywolaj("PUT", f"tenants/{numer}/users/{konto}/permissions", cialo=cialo)

    def wystaw_klucz(self, *, nazwa: str, opis: str = "", zakres: str = "tenant",
                     wlasciciel: str = "", uprawnienia: list[str] | None = None,
                     wygasa: str = "", dodatkowe: dict | None = None) -> dict:
        """`POST /api-keys` — klucz w Organizacji z nagłówka. Pełny sekret wraca RAZ.

        `uprawnienia=None` wysyłamy jako jawne `null`, bo po tamtej stronie `null` i `[]` to
        DWIE RÓŻNE RZECZY: brak zawężenia kontra klucz, który nie może nic (kontrakt 545 §4.3).
        Zamiana jednego w drugie rodziła martwe sekrety — 201 przy wystawieniu i 403 na każdym
        żądaniu (ADVERTPR-776 usterka 9).
        """
        cialo: dict = {"source_name": nazwa, "scope": zakres, "permissions": uprawnienia}
        if opis:
            cialo["description"] = opis
        if wlasciciel:
            cialo["user_email"] = wlasciciel
        if wygasa:
            cialo["expires_at"] = wygasa
        cialo.update(dodatkowe or {})
        return self._wywolaj("POST", "api-keys", cialo=cialo)

    def napraw_agenta(self, numer: int, konto: str, *, slug: str = "", rodzaj: str = "",
                      katalog: str = "", dodatkowe: dict | None = None) -> dict:
        """`PATCH /tenants/{numer}/agents/{uuid}` — członkostwo istniejącego konta.

        Ta trasa NIE nadaje uprawnień, choć pole `permissions` przyjmie bez słowa skargi
        (potwierdzona usterka, ADVERTPR-879 — poprawiana po stronie API). Kit go tu nie
        wyśle: bramka `kontrakt.nieznane_pola` stoi przed wywołaniem.
        """
        cialo: dict = {}
        if slug:
            cialo["agent_slug"] = slug
        if rodzaj:
            cialo["kind"] = rodzaj
        if katalog:
            cialo["board_root"] = katalog
        cialo.update(dodatkowe or {})
        return self._wywolaj("PATCH", f"tenants/{numer}/agents/{konto}", cialo=cialo)

    def probne_wywolanie(self, klucz: str) -> dict:
        """`GET /me` CUDZYM kluczem — czy świeżo wystawiony sekret naprawdę działa.

        PO CO OSOBNA METODA, SKORO JEST `kim_jestem`: bo tamta pyta kluczem wołającego,
        a tu chodzi o klucz, który właśnie powstał. To jest różnica między „serwer odpowiedział
        201" a „tym kluczem da się pracować" — i dokładnie na tej różnicy poległa doba 18.09,
        gdy klucz wystawiony z polem `scope` dostał 201 i nie działał.
        """
        probny = Klient(baza=self.baza, klucz=klucz)   # bez Organizacji: `GET /me` jej nie chce
        return probny.kim_jestem()

"""Profil AUTOR — agent PCHA do SalesForge gotową pracę człowieka (v0.3).

v0.3 (15.09.2026) - APro Agents / borys-sf

RÓŻNICA WOBEC WORKERA, W JEDNYM ZDANIU
Worker CIĄGNIE zadania z kolejki i je wykonuje. Autor pracuje obok człowieka i **zgłasza
wynik**: postęp wpisami, a gotową rzecz — nową sprawą z plikami.

CO TU SIEDZI
Reguły, które nie zależą od tego, czy woła je polecenie, czy coś innego: jak nazywa się
sprawa („FM-12"), jak rozpoznać ją po tym, co podał człowiek, i co wpisać w opis, gdy
podał sam tytuł. Wywołania API są w `api.Klient`, wypisywanie na ekran w `cli`.

DLACZEGO OSOBNY MODUŁ, A NIE FUNKCJE W CLI
Bo narzędzie `sf` dla człowieka (ADVERTPR-787) ma być CIENKĄ nakładką na to samo. Reguła
zapisana w funkcji obsługującej polecenie byłaby nie do użycia bez udawania wiersza poleceń.
"""
from __future__ import annotations

import re

#: Tak wygląda numer sprawy podany przez człowieka: `FM-12`, `advertpr-777`, `777`.
#: Prefiks bywa pisany małymi literami — to jest to samo zgłoszenie.
WZORZEC_NUMERU = re.compile(r"^\s*(?:([A-Za-z][A-Za-z0-9]*)-)?(\d+)\s*$")

#: Identyfikator techniczny. Rozpoznajemy go, żeby nie szukać sprawy po liście, gdy człowiek
#: (albo skrypt) poda wprost UUID.
WZORZEC_UUID = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def numer_sprawy(sprawa: dict) -> str:
    """`FM-12` — nazwa sprawy do pokazania człowiekowi. Pusty napis, gdy sprawa jej nie ma."""
    prefiks = (sprawa.get("ticket_prefix") or "").strip()
    numer = sprawa.get("ticket_number")
    if not numer:
        return ""
    return f"{prefiks}-{numer}" if prefiks else str(numer)


def adres_sprawy(sprawa_id: str, *, baza: str, org: str | None) -> str:
    """Adres sprawy w przeglądarce. Liczony, nigdy nie zapisywany — jak `url` boxa w SF.

    SF-678: zawsze z `?org=` Organizacji SPRAWY (slug albo uuid — SF przyjmuje oba). Bez niego człowiek z kilkoma
    Organizacjami dostawał 404, gdy w oknie miał wybraną inną. `org` jest obowiązkowe z nazwy, żeby nowe miejsce
    wypisujące link nie mogło go po cichu pominąć; `None` tylko tam, gdzie Organizacji naprawdę nie znamy."""
    adres = f"{baza.rstrip('/')}/tickets/{sprawa_id}"
    return f"{adres}?org={org}" if org else adres


#: SF-755: tyle pozycji listy przy rozwiązywaniu PEŁNEGO numeru (`szukaj=ADVERTPR-1601` zawęża do numeru,
#: `external_id` i tytułu z tym napisem — zwykle 1–3 sprawy).
LISTA_DLA_NUMERU = 20


def _prawdziwy_klient(klient) -> bool:
    from .api import Klient
    return isinstance(klient, Klient)


def _zapamietaj_numer(klient, numer: str, ticket_id: str) -> None:
    """Para numer → id w procesie i (tylko prawdziwy klient, nie atrapa testu) na dysku agenta."""
    pamiec = getattr(klient, "numery", None)
    if isinstance(pamiec, dict):
        pamiec[numer.upper()] = ticket_id
    if _prawdziwy_klient(klient):
        from . import numery_spraw
        numery_spraw.zapamietaj(klient.baza, klient.organizacja, numer, ticket_id)


def zapomnij_numer(klient, numer: str | None) -> None:
    """Zdejmij parę numer → id (sprawa po id dała 404 — usunięta albo pamięć nieaktualna)."""
    if not numer:
        return
    pamiec = getattr(klient, "numery", None)
    if isinstance(pamiec, dict):
        pamiec.pop(numer.upper(), None)
    if _prawdziwy_klient(klient):
        from . import numery_spraw
        numery_spraw.zapomnij(klient.baza, klient.organizacja, numer)


def _numer_bez_karty(klient, numer: str) -> dict | None:
    """SF-755: id sprawy po PEŁNYM numerze bez pobierania karty — pamięć procesu, pamięć na dysku, potem krótka
    lista `szukaj=<numer>` (pozycje listy, bez wpisów). `None` = nie wiem → wołający pyta `by-number` (leady,
    czaty i szkice, których domyślna lista nie oddaje).

    Do 0.25.30 numer szedł zawsze przez `by-number` = pełna karta (1601: 422 KB), a wołający i tak czytał kartę
    drugi raz po id. Zwracamy `{"id", "ticket_prefix", "ticket_number"}` (z listy — jej pozycję) — tyle samo
    wołający dostawał przy wskazaniu linkiem albo uuid."""
    prefiks, _, cyfry = numer.partition("-")
    minimum = {"ticket_prefix": prefiks.upper(), "ticket_number": int(cyfry)}
    pamiec = getattr(klient, "numery", None)
    z_pamieci = getattr(klient, "id_z_pamieci", None)
    if isinstance(pamiec, dict) and pamiec.get(numer.upper()):
        if isinstance(z_pamieci, dict):
            z_pamieci[pamiec[numer.upper()]] = numer
        return {"id": pamiec[numer.upper()], **minimum, "_numer_z_pamieci": numer}
    if _prawdziwy_klient(klient):
        from . import numery_spraw
        znany = numery_spraw.znajdz(klient.baza, klient.organizacja, numer)
        if znany:
            if isinstance(pamiec, dict):
                pamiec[numer.upper()] = znany
            if isinstance(z_pamieci, dict):
                z_pamieci[znany] = numer
            return {"id": znany, **minimum, "_numer_z_pamieci": numer}
        # Lista tylko u prawdziwego klienta: atrapy testów znają `by-number` i mają go dostać jak dotąd.
        try:
            lista = klient.sprawy(limit=LISTA_DLA_NUMERU, szukaj=numer)
        except Exception:                       # noqa: BLE001 — lista to skrót, `by-number` niżej jest drogą pewną
            return None
        trafione = [s for s in lista or [] if isinstance(s, dict) and s.get("id")
                    and s.get("ticket_number") == minimum["ticket_number"]
                    and (s.get("ticket_prefix") or "").upper() == minimum["ticket_prefix"]]
        if len(trafione) == 1:
            _zapamietaj_numer(klient, numer, str(trafione[0]["id"]))
            return trafione[0]
    return None


def znajdz_sprawe(klient, wskazanie: str) -> dict:
    """Sprawa wskazana numerem (`FM-12`, `12`) albo identyfikatorem. Rzuca, gdy nie ma jednej.

    0.25.3 (AU-1 pkt 19): NUMER Z PREFIKSEM czytamy wprost `GET /tickets/by-number` (ADVERTPR-792) — jedno
    żądanie, każdy rodzaj sprawy (leady, czaty, szkice), bez zależności od stronicowania listy. Przy 404 albo
    starszym serwerze wracamy do dawnej drogi przez listę.

    Sam numer bez prefiksu (`12`) zostaje na liście: SF przy kilku sprawach o tym numerze (różne prefiksy po zmianie
    prefiksu Organizacji) nie umie odmówić, a my ODMAWIAMY i wypisujemy kandydatów — dopisanie postępu do
    niewłaściwej sprawy jest nie do odróżnienia od poprawnej pracy.
    """
    wskazanie = (wskazanie or "").strip()
    if WZORZEC_UUID.match(wskazanie):
        return {"id": wskazanie}

    trafienie = WZORZEC_NUMERU.match(wskazanie)
    if not trafienie:
        raise ValueError(
            f"nie rozumiem „{wskazanie}” — podaj numer sprawy (np. FM-12) "
            f"albo jej identyfikator.")

    prefiks, numer = trafienie.group(1), int(trafienie.group(2))

    if prefiks:
        znana = _numer_bez_karty(klient, f"{prefiks}-{numer}")
        if znana:
            return znana

    po_numerze = getattr(klient, "sprawa_po_numerze", None)
    if prefiks and callable(po_numerze):
        try:
            sprawa = po_numerze(f"{prefiks}-{numer}")
            if isinstance(sprawa, dict) and sprawa.get("id"):
                _zapamietaj_numer(klient, f"{prefiks}-{numer}", str(sprawa["id"]))
                return sprawa
        except Exception:                       # noqa: BLE001 — 404 / starszy SF / atrapa: dawna droga niżej
            pass

    def _pasuje(lista: list[dict]) -> list[dict]:
        return [s for s in lista
                if s.get("ticket_number") == numer
                and (prefiks is None or (s.get("ticket_prefix") or "").lower() == prefiks.lower())]

    # `szukaj=numer` zawęża po stronie SF (dopasowuje też numer) — bez tego szukaliśmy
    # w 25 ostatnich sprawach i starsze „nie istniały" (ADVERTPR-782, 24.09).
    kandydaci = _pasuje(klient.sprawy(limit=200, szukaj=str(numer)))
    if not kandydaci:
        # 0.20.2 (SF-486 pkt 2): domyślna lista SF chowa sprawy rodzaju Lead — „nie znalazłem FIX-40”,
        # choć lead jest. Drugie pytanie: ten sam numer w widoku Leady.
        try:
            kandydaci = _pasuje(klient.sprawy(limit=200, szukaj=str(numer), widok="leady"))
        except TypeError:                       # atrapa klienta bez `widok` (starsze testy)
            kandydaci = []
        except Exception:                       # noqa: BLE001 — brak widoku Leady w Org = zwykłe „nie znalazłem”
            kandydaci = []
    if not kandydaci:
        raise ValueError(
            f"nie znalazłem sprawy „{wskazanie}” w tej Organizacji. "
            f"Sprawdź `sf-kit sprawy`; być może należy do innej.")
    if len(kandydaci) > 1:
        nazwy = ", ".join(numer_sprawy(s) for s in kandydaci)
        raise ValueError(
            f"„{wskazanie}” pasuje do kilku spraw ({nazwy}) — podaj numer z prefiksem.")
    return kandydaci[0]


#: Układ opisu zgłoszenia. Trzy pytania, na które odbiorca i tak musi odpowiedzieć sobie sam,
#: gdy ich nie ma: co to jest, co dokładnie dostaję i jak to u siebie otworzyć.
SZABLON_OPISU = """**Sedno** — {tytul}.

**Co jest** — (co powstało: ile stron/widoków, w czym zrobione, czego NIE obejmuje)

**Jak odebrać** — (od którego pliku zacząć, czego potrzeba do otwarcia, na co zwrócić uwagę)
"""


def opis_domyslny(tytul: str) -> str:
    """Szkielet opisu, gdy człowiek podał sam tytuł.

    Pusty opis jest gorszy niż szkielet z nawiasami: przy szkielecie widać, czego brakuje,
    i widać to ZANIM zgłoszenie pójdzie dalej. Agent, który dostaje sam tytuł, ma te trzy
    rzeczy dopisać — README mówi mu to wprost.
    """
    return SZABLON_OPISU.format(tytul=tytul.rstrip("."))


def czy_opis_wymaga_uzupelnienia(opis: str) -> bool:
    """Czy w opisie zostały nawiasy ze szkieletu — czyli czy ktoś go nie wypełnił.

    Kit tego nie blokuje: bywa, że tytuł wystarcza, a zgłoszenie z pustymi nawiasami jest
    i tak lepsze niż praca, o której nikt nie wie. Ale mówi o tym na ekranie, żeby człowiek
    zdecydował świadomie.
    """
    return "(co powstało" in opis or "(od którego pliku" in opis


def ostatnia_zmiana(sprawa: dict) -> str:
    """Kiedy sprawa ostatnio drgnęła — `RRRR-MM-DD GG:MM` albo pusty napis.

    `ostatnia_edycja` jest SŁOWNIKIEM (kto, kiedy, awatar), nie napisem — pierwsza wersja
    tego kodu próbowała je pociąć jak tekst i wywracała `sf-kit sprawy` wyjątkiem
    `KeyError: slice(...)`. Żaden test jednostkowy tego nie widział, bo wszystkie karmiły
    funkcje uproszczonym kształtem sprawy; złapał to dopiero test odbiorczy na prawdziwych
    danych. Stąd ta funkcja: jedno miejsce, które zna prawdziwy kształt.
    """
    edycja = sprawa.get("ostatnia_edycja")
    kiedy = edycja.get("kiedy") if isinstance(edycja, dict) else edycja
    kiedy = kiedy or sprawa.get("updated_at") or ""
    return str(kiedy)[:16].replace("T", " ")

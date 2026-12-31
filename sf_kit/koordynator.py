"""Profil KOORDYNATOR — zlecanie pracy flocie i odbieranie jej (SF Agent Kit v0.4, część C).

v0.4 (15.09.2026) - APro Agents / borys-sf

CZYM SIĘ RÓŻNI OD DWÓCH POZOSTAŁYCH PROFILI
`worker` CIĄGNIE zadania z kolejki, `autor` PCHA do SF gotową pracę człowieka, a koordynator
**rozdaje pracę innym i ją odbiera**. Jedyny z trzech, który działa na cudzych zadaniach —
i dlatego jedyny, w którym pomyłka kosztuje czyjś dzień pracy, a nie własny.

Z tego biorą się trzy zasady tego pliku:

1. **Zadanie ZAWSZE ma sprawę.** Twarda strona polityki „twardo przy zakładaniu, miękko przy
   wykonaniu" (Damian, 15.09). Zadanie bez sprawy da się wykonać, ale jego wynik nie ma gdzie
   wylądować — koordynator nie ma go zakładać ani przez przypadek, ani „na chwilę".
2. **Sprawa musi być dostępna WYKONAWCY**, nie tylko zlecającemu. Zlecenie pracy na sprawie,
   której agent nie zobaczy, kończy się zadaniem niewykonalnym — a wygląda na wysłane.
3. **`odbierz` sprawdza, czy wynik JEST, zanim zamknie.** Zamknięcie na słowo znaczy, że
   „zrobione" przestaje cokolwiek znaczyć: zadania schodzą z tablicy niezależnie od tego,
   czy coś po nich zostało.

GATING — PO UPRAWNIENIU Z `/me`, NIE PO POLU `profil` W PLIKU
Profil w konfiguracji jest deklaracją człowieka („tak zamierzam pracować"). O tym, co wolno,
rozstrzyga klucz — a od 15.09 widać to wprost (`GET /me`, ADVERTPR-796). Polecenie, które
pokazuje się w pomocy i kończy 403, jest gorsze od polecenia, którego nie ma: pierwsze każe
zgadywać, czy to usterka narzędzia, czy brak prawa.
"""
from __future__ import annotations

import re

from dataclasses import dataclass

#: Uprawnienie, które NAPRAWDĘ gatuje zakładanie zadań w SF (`POST /api/v1/tasks` →
#: `_require_manager` → `PERM_PLANS_WRITE`). Sprawdzone w kodzie SF 15.09, nie zgadnięte —
#: `task.yml` przewidywał `tasks:write`/`tasks:assign` i takich uprawnień w SF nie ma.
#: Gdyby Kit gatował po nieistniejącej nazwie, ukrywałby polecenia PRZED wszystkimi.
UPRAWNIENIE_ZLECANIA = "plans:write"

#: Statusy zadań, które znaczą „jeszcze się dzieje". Lista mieszka tutaj, bo to koordynator
#: pyta „co jest w toku", a nie SF.
W_TOKU = ("queued", "in_progress", "on_hold")


class Odmowa(RuntimeError):
    """Nie da się tego zrobić — i komunikat mówi, co zrobić zamiast tego. `podobne` = podpowiedzi (np. slugi) dla JSON."""

    def __init__(self, tekst: str = "", *, podobne: list[str] | None = None):
        super().__init__(tekst)
        self.podobne = list(podobne or [])


@dataclass(frozen=True)
class Agent:
    user_id: str
    slug: str | None
    nazwa: str
    email: str

    @property
    def wolalny(self) -> bool:
        """Czy da się do niego zlecić. Członkostwo bez sluga = agent widoczny, ale nie do zawołania."""
        return bool(self.slug)

    def opis(self) -> str:
        if not self.wolalny:
            return f"{'(bez sluga)':<22} {self.nazwa:<28} ⚠ nie da się zlecić"
        return f"{self.slug:<22} {self.nazwa:<28} {self.email}"


def czy_wolno_zlecac(uprawnienia: list[str]) -> bool:
    """Czy w TEJ Organizacji ten klucz może zakładać zadania."""
    return UPRAWNIENIE_ZLECANIA in (uprawnienia or [])


def flota(klient) -> list[Agent]:
    """Agenci Organizacji, w kolejności: najpierw ci, których da się zawołać."""
    agenci = [
        Agent(user_id=str(a.get("user_id") or ""), slug=a.get("agent_slug"),
              nazwa=a.get("full_name") or a.get("email") or "(bez nazwy)",
              email=a.get("email") or "")
        for a in klient.agenci()
    ]
    return sorted(agenci, key=lambda a: (not a.wolalny, (a.slug or a.nazwa).lower()))


_UUID_RE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def id_czlonka(klient, kto: str) -> dict:
    """Członek TEJ Organizacji po slugu agenta, adresie e-mail albo id konta → `{user_id, slug, nazwa, email}`.

    ADVERTPR-1625 (Agata, 14.12): sprawy z czujki „bez przypisania” nie dało się przypisać wykonawcy Kitem, a id członka
    po slugu nie miało prostego odczytu. Slug → `GET /agents` (członkostwo wystarcza), e-mail → `GET /tenants/biezaca/
    czlonek` (404 = nie członek), uuid → sprawdzamy wśród agentów, a gdy go tam nie ma, przyjmujemy jak jest (człowiek
    bez sluga) — SF i tak odrzuci nie-członka. Nieznany slug = `Odmowa` z podpowiedzią (najbliższe slugi)."""
    from .api import BladAPI

    w = (kto or "").strip()
    if not w:
        raise Odmowa("Podaj, kogo — slug agenta, e-mail członka albo id konta.")
    if "@" in w:
        try:
            c = klient.czlonek(w)
        except BladAPI as blad:
            if getattr(blad, "kod", None) == 404:
                raise Odmowa(f"„{w}” nie jest członkiem tej Organizacji.") from None
            raise
        return {"user_id": str(c.get("user_id") or ""), "slug": None, "nazwa": c.get("nazwa") or w,
                "email": c.get("email") or w}
    agenci = flota(klient)
    if _UUID_RE.fullmatch(w):
        for a in agenci:
            if a.user_id.lower() == w.lower():
                return {"user_id": a.user_id, "slug": a.slug, "nazwa": a.nazwa, "email": a.email}
        return {"user_id": w, "slug": None, "nazwa": w, "email": ""}
    trafione = [a for a in agenci if (a.slug or "").lower() == w.lower()]
    if not trafione:
        podobne = [a.slug for a in agenci if a.slug and (w.lower() in a.slug.lower() or a.slug.lower() in w.lower())]
        rada = f" Może: {', '.join(podobne)}?" if podobne else " Lista: `sf-kit flota`."
        raise Odmowa(f"W tej Organizacji nie ma agenta o slugu „{w}”.{rada}")
    a = trafione[0]
    return {"user_id": a.user_id, "slug": a.slug, "nazwa": a.nazwa, "email": a.email}


#: C6 kolejki floty (B6, 15.12): po ilu dniach ciszy Kita agenta ostrzegamy, że zlecenie może nie dotrzeć.
KIT_CISZA_DNI = 3


def ostrzezenia_dostepu(surowy: dict | None, lustro: dict | None, *, teraz=None) -> list[str]:
    """Co może zatrzymać wykonawcę, zanim zacznie — Kit mówi to ZLECAJĄCEMU (B6: dariusz 14.12 bez dostępu, ignacy 15.12
    bez klucza SF; obaj stanęli z pytaniem, którego nikt nie czytał). Ostrzeżenia, nie odmowa: zlecający decyduje."""
    from datetime import datetime, timezone

    teraz = teraz or datetime.now(timezone.utc)
    out: list[str] = []
    s = surowy or {}
    if lustro is not None and int(lustro.get("kluczy") or 0) == 0:
        out.append("wykonawca nie ma w tej Organizacji żadnego klucza API — Kitem zadania nie odbierze ani nie zamknie")
    widziany = s.get("kit_seen_at")
    if not widziany:
        out.append("Kit wykonawcy nigdy nie odezwał się w SF — sprawdź klucz i instalację Kita, zanim zlecisz")
    else:
        try:
            dni = (teraz - datetime.fromisoformat(str(widziany).replace("Z", "+00:00"))).total_seconds() / 86400
            if dni >= KIT_CISZA_DNI:
                out.append(f"Kit wykonawcy milczy od {int(dni)} dni (ostatnio {str(widziany)[:16]}) — może nie słuchać")
        except ValueError:
            pass
    if s.get("kit_below_min"):
        out.append(f"Kit wykonawcy {s.get('kit_version') or '?'} jest poniżej minimalnej wersji — niech zrobi `sf-kit update`")
    # Nieodebrane w skrzynce SF liczy sam (lustro `uwagi`: „61 nieodebranych wiadomości przy 4 zadaniach w toku”) — nie
    # dublujemy progu po stronie Kita.
    for u in (lustro or {}).get("uwagi") or []:
        out.append(f"SF o wykonawcy: {u}")
    return out


def z_organizacja(odmowa: Exception, org) -> str:
    """Zdanie odmowy z nazwą Organizacji zamiast „W tej Organizacji” (zadanie 2fea23df) — bez zmiany sygnatury
    `znajdz_agenta`, którą podmieniają testy i skrypty."""
    slug = getattr(org, "slug", None) or (org if isinstance(org, str) else None)
    tekst = str(odmowa)
    return tekst.replace("W tej Organizacji", f"W Organizacji {slug}", 1) if slug else tekst


def dublety_zlecenia(zadania: list[dict], *, tytul: str, slug: str | None) -> list[dict]:
    """Otwarte (W_TOKU) zadania tego samego wykonawcy o tym samym tytule (bez wielkości liter i nadmiarowych odstępów)."""
    def _n(t) -> str:
        return " ".join(str(t or "").split()).casefold()
    cel = _n(tytul)
    if not cel or not slug:
        return []
    return [z for z in zadania or [] if isinstance(z, dict) and z.get("status") in W_TOKU
            and z.get("assigned_agent_slug") == slug and _n(z.get("title")) == cel]


def znajdz_agenta(agenci: list[Agent], wskazanie: str) -> Agent:
    """Agent po slugu albo identyfikacie konta. Rzuca `Odmowa` z listą do wyboru.

    Po slugu, nie po nazwisku ani mailu: slug jest tym, co wskazuje board agenta, i tym, co
    człowiek widzi w SF. Dopasowanie po nazwie bywa niejednoznaczne — dwoje ludzi o tym samym
    imieniu to nie jest przypadek teoretyczny, a zadanie wysłane nie temu, komu trzeba, wygląda
    jak wysłane.
    """
    w = (wskazanie or "").strip().lower()
    if not w:
        raise Odmowa("Nie wiadomo, komu zlecić — podaj slug agenta (`--agent-slug`).")
    trafienia = [a for a in agenci if w in {(a.slug or "").lower(), a.user_id.lower()}]
    if not trafienia:
        lista = "\n".join(f"  {a.opis()}" for a in agenci) or "  (żadnego)"
        # ADVERTPR-1625: `zlec --agent-slug radoslaw` (14.12) — slug to `radoslaw-localhost`; podpowiedź zamiast szukania w liście.
        podobne = [a.slug for a in agenci if a.slug and (w in a.slug.lower() or a.slug.lower() in w)]
        rada = f" Może: {', '.join(podobne)}?" if podobne else ""
        # 31.12 (zadanie 2fea23df): podpowiedzi też w polu `podobne` (JSON) — skrypt czytający z `--json` samo `task_id`
        # nie pokazywał zdania, więc „zlec nic nie wypisał”. Nazwę Organizacji wstawia wołający (`z_organizacja`).
        raise Odmowa(f"W tej Organizacji nie ma agenta „{wskazanie}”.{rada}\nFlota:\n{lista}", podobne=podobne)
    agent = trafienia[0]
    if not agent.wolalny:
        raise Odmowa(
            f"Agent „{agent.nazwa}” nie ma ustawionego sluga w tej Organizacji, więc nie ma "
            f"jak wskazać jego boardu. Poproś administratora o uzupełnienie członkostwa."
        )
    return agent


def sprawdz_sprawe_dla_wykonawcy(klient, *, ticket_id: str, agent: Agent) -> None:
    """Czy WYKONAWCA zobaczy tę sprawę. Rzuca `Odmowa` z podpowiedzią.

    Sprawdzamy to, czego da się sprawdzić z tej strony: czy sprawa w ogóle istnieje w tej
    Organizacji. Pełnej odpowiedzi „czy zobaczy ją TEN agent" Kit nie ma jak dać — widoczność
    zależy od uprawnień agenta i od poziomu wpisów, a tego z zewnątrz nie policzy. Dlatego
    mówimy dokładnie tyle, ile wiemy, i podpowiadamy wyjście, zamiast udawać pewność.
    """
    from .api import BladAPI

    try:
        klient.wpisy_sprawy(ticket_id, limit=1)
    except BladAPI as blad:
        raise Odmowa(
            f"Nie mogę odczytać tej sprawy w bieżącej Organizacji ({blad}).\n"
            f"Jeśli sprawa należy do innej Organizacji niż ta, w której pracuje "
            f"„{agent.slug}” — załóż sprawę pomocniczą w JEGO Organizacji i zleć na niej. "
            f"Zadanie na niewidocznej sprawie jest niewykonalne, a wygląda na wysłane."
        ) from None


#: Statusy przeszukiwane przy szukaniu zadania po identyfikatorze — w kolejności od
#: najbardziej prawdopodobnego. Odbiera się zwykle to, co właśnie się skończyło.
#: SF-656 (0.24.2): + `failed` — tam ląduje anulowanie hurtem; bez niego drugie `odbierz --hurt` mówiło „nie znalazłem”.
STATUSY_SZUKANIA = ("in_progress", "completed", "queued", "on_hold", "failed")
#: SF-656: najkrótszy skrót uuid zadania przyjmowany jako wskazanie (8 znaków = to, co pokazują listy Kita i SF).
MIN_SKROT_ID = 8
#: SF-654: strona dziennika sprawy przy szukaniu dowodu (serwer oddaje do 100) i bezpiecznik stron (≈ 10 000 wpisów).
WPISY_NA_STRONE = 100
WPISY_STRON_NAJWYZEJ = 100


@dataclass(frozen=True)
class Znalezione:
    """Wynik szukania zadania. `urwane` znaczy, że NIE przejrzeliśmy wszystkiego."""
    zadanie: dict | None
    przejrzano: int
    urwane: bool

    def powod_braku(self, wskazanie: str) -> str:
        """Zdanie do pokazania, gdy nie znaleziono — rozróżnia „nie ma" od „nie doszedłem"."""
        if self.urwane:
            return (f"Nie znalazłem zadania „{wskazanie}” wśród {self.przejrzano} "
                    f"przejrzanych — ale kolejka jest dłuższa, więc to NIE znaczy, że go nie ma. "
                    f"Podaj pełny identyfikator albo sprawdź w panelu.")
        # ADVERTPR-1602: external_id filtruje SF (`q`), więc 0 kandydatów to zwykłe „nie ma” — liczba tylko, gdy coś było.
        ile = f" (podobnych: {self.przejrzano})" if self.przejrzano else ""
        return (f"Nie znalazłem zadania „{wskazanie}” w tej Organizacji{ile}. Sprawdź identyfikator albo wskaż inną "
                f"Organizację przez --org.")


def znajdz_zadanie(klient, wskazanie: str) -> Znalezione:
    """Zadanie po `external_id` albo identyfikatorze — przez CAŁĄ kolejkę, nie pierwszą stronę.

    Pierwsza wersja `odbierz` brała jedną stronę na status. Przy dłuższej kolejce znaczyłoby to
    „nie znalazłem zadania", choć zadanie istnieje — czyli odmowę odbioru pracy, która JEST
    zrobiona, z komunikatem sugerującym literówkę. Ta sama pułapka, którą worker miał w 0.1
    (zadanie na pozycji 51 nie istniało dla agenta) i która wygląda na spokój, nie na usterkę.

    Gdy bezpiecznik stron przerwie przeglądanie, mówimy to wprost — brak dowodu nie jest
    dowodem braku.
    """
    w = (wskazanie or "").strip()
    if not w:
        raise Odmowa("Podaj identyfikator zadania.")

    # SF-656: skrót uuid (≥ 8 znaków szesnastkowych) — listy pokazują 8 znaków, a odbiór pełnego uuid był jedyną drogą.
    skrot = w.lower() if len(w) >= MIN_SKROT_ID and re.fullmatch(r"[0-9a-fA-F-]+", w) and len(w) < 36 else None
    if skrot:
        # ADVERTPR-1602: skrót szukany etapami po stronie serwera (otwarte → zamknięte), nie całą kolejką status po statusie.
        return Znalezione(zadanie=znajdz_po_skrocie(klient, skrot), przejrzano=0, urwane=False)
    if len(w) == 36 and WZORZEC_PELNEGO_ID.fullmatch(w):
        # ADVERTPR-1602: pełne uuid = bezpośredni odczyt, nie przegląd kolejki (do 0.25.x pięć statusów stronami).
        from .api import BladAPI
        try:
            return Znalezione(zadanie=klient.zadanie(w), przejrzano=1, urwane=False)
        except BladAPI as blad:
            if getattr(blad, "kod", None) == 404:
                return Znalezione(zadanie=None, przejrzano=0, urwane=False)
            raise
    z, przejrzano, urwane = po_external_id(klient, w)
    return Znalezione(zadanie=z, przejrzano=przejrzano, urwane=urwane)


#: Pełny identyfikator zadania (uuid z myślnikami) — czytany wprost `GET /tasks/{id}`.
WZORZEC_PELNEGO_ID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def po_external_id(klient, external_id: str, *, statusy=None) -> tuple[dict | None, int, bool]:
    """Zadanie Organizacji (także cudze) po `external_id` → `(zadanie|None, przejrzano, urwane)`.

    ADVERTPR-1602 (tor koordynatora, SF-637): jedno zapytanie z `q` (SF filtruje podciąg `external_id` po swojej
    stronie), Kit bierze tylko DOKŁADNĄ równość. Do 0.25.x `odbierz EXT-ID` przeglądało całą kolejkę status po
    statusie, a `zadanie EXT-ID` widziało tylko własne zadania — koordynator robił surowy PATCH."""
    w = (external_id or "").strip()
    pozycje, urwane = strony_zadan(klient, statusy=statusy or STATUSY_SZUKANIA, q=w)
    # Bez rozróżniania wielkości liter — jak dotąd w Kicie i jak `ILIKE` po stronie SF.
    trafione = {str(z.get("id")): z for z in pozycje if str(z.get("external_id") or "").lower() == w.lower()}
    if len(trafione) > 1:
        raise Odmowa(f"„{w}” jest external_id {len(trafione)} zadań — podaj pełne id:\n"
                     + "\n".join(f"  {z.get('id')}  {z.get('status')}" for z in trafione.values()))
    return (next(iter(trafione.values())) if trafione else None), len(pozycje), urwane


#: ADVERTPR-1602 (uwaga watchera: 19 s w jednej Organizacji, 1 min 41 s bez --org): skrót szukamy ETAPAMI, od
#: najmniejszego zbioru — własne zadania (filtr serwera po slugu), potem otwarte, na końcu zamknięte (tysiące).
#: Pierwszy etap z trafieniem kończy szukanie; dwa trafienia W TYM SAMYM etapie = odmowa z listą.
OTWARTE_ZADANIA = ("queued", "in_progress", "on_hold")
ZAMKNIETE_ZADANIA = ("completed", "failed")


#: ADVERTPR-1602 (bramka watchera e25e3a9: cudze zamknięte 36 s – 1 min 39 s, nieistniejący skrót 1 min 23 s): strony
#: etapu czytamy RÓWNOLEGLE. Pierwsza strona mówi, ile jest wszystkich; resztę pobiera pula. `q` listy SF nie pomoże —
#: szuka w tytule, opisie i `external_id`, nie w uuid (tasks/filtry.py), więc skrót wciąż wymaga przejrzenia stron.
WATKI_STRON = 8


def strony_zadan(klient, *, statusy, agent_slug: str | None = None, q: str | None = None) -> tuple[list[dict], bool]:
    """Wszystkie zadania danych statusów (opcjonalnie jednego agenta) → `(pozycje, urwane)`.

    Pierwsza strona sekwencyjnie (daje `total`), pozostałe naraz w puli `WATKI_STRON`. Bezpiecznik `STRON_NAJWYZEJ`
    zostaje; gdy przetnie listę, `urwane=True` — brak dowodu nie jest dowodem braku."""
    from concurrent.futures import ThreadPoolExecutor

    from .api import NA_STRONE, STRON_NAJWYZEJ

    statusy = tuple(statusy)
    filtr = {"q": q} if q else {}           # bez `q` wołamy jak dotąd — atrapy i starsze wywołania go nie znają
    pierwsza = klient.szukaj_zadan(statusy=statusy, agent_slug=agent_slug, limit=NA_STRONE, offset=0, **filtr)
    pozycje = list(pierwsza.get("items") or [])
    wszystkich = int(pierwsza.get("total") or 0)
    if not pozycje or len(pozycje) >= wszystkich:
        return pozycje, False
    sufit = NA_STRONE * STRON_NAJWYZEJ
    przesuniecia = list(range(len(pozycje), min(wszystkich, sufit), NA_STRONE))
    if przesuniecia:
        with ThreadPoolExecutor(max_workers=min(WATKI_STRON, len(przesuniecia))) as pula:
            for strona in pula.map(lambda o: klient.szukaj_zadan(statusy=statusy, agent_slug=agent_slug,
                                                                  limit=NA_STRONE, offset=o, **filtr), przesuniecia):
                pozycje += strona.get("items") or []
    return pozycje, wszystkich > sufit


def znajdz_po_skrocie(klient, skrot: str, *, agent_slug: str | None = None) -> dict | None:
    """Zadanie po początku uuid (≥ `MIN_SKROT_ID`) albo `None`. Rzuca `Odmowa` przy niejednoznaczności
    i wtedy, gdy bezpiecznik stron przeciął etap, a nic nie pasowało (nie udajemy „nie ma”)."""
    from .api import NA_STRONE, STRON_NAJWYZEJ

    s = (skrot or "").strip().lower()
    etapy: list[tuple[tuple[str, ...], str | None]] = []
    if agent_slug:
        etapy.append((OTWARTE_ZADANIA + ZAMKNIETE_ZADANIA, agent_slug))
    etapy += [(OTWARTE_ZADANIA, None), (ZAMKNIETE_ZADANIA, None)]
    urwany_etap = False
    for statusy, slug in etapy:
        trafione: dict[str, dict] = {}
        pozycje, urwane = strony_zadan(klient, statusy=statusy, agent_slug=slug)
        urwany_etap = urwany_etap or urwane
        for z in pozycje:
            if str(z.get("id") or "").lower().startswith(s) and (not slug or z.get("assigned_agent_slug") in (None, slug)):
                trafione[str(z["id"])] = z
        if len(trafione) > 1:
            raise Odmowa(f"Skrót „{skrot}” pasuje do {len(trafione)} zadań — podaj dłuższy albo external_id:\n"
                         + "\n".join(f"  {z.get('id')}  {z.get('external_id')}" for z in trafione.values()))
        if trafione:
            return next(iter(trafione.values()))
    if urwany_etap:
        raise Odmowa(f"Skrót „{skrot}” nie pasuje do przejrzanych zadań, ale lista była dłuższa niż "
                     f"{NA_STRONE * STRON_NAJWYZEJ} pozycji i nie przejrzałem jej całej. Podaj pełne id albo external_id.")
    return None


def _wskazuje_zadanie(tresc: str, external_id: str, task_id: str | None) -> bool:
    """SF-654: wpis wskazuje zadanie, gdy ma w treści jego `external_id`, pełne id albo 8-znakowy skrót id jako
    osobne słowo (tak id podają listy; skrót w środku innego ciągu szesnastkowego nie liczy się)."""
    if external_id and external_id in tresc:
        return True
    tid = (task_id or "").lower()
    if not tid:
        return False
    niskie = tresc.lower()
    if tid in niskie:
        return True
    return bool(re.search(rf"(?<![0-9a-f-]){re.escape(tid[:MIN_SKROT_ID])}(?![0-9a-f])", niskie))


def wynik_jest_na_sprawie(klient, *, ticket_id: str, external_id: str, task_id: str | None = None) -> tuple[bool, str]:
    """Czy na sprawie widać ślad po tym zadaniu. Zwraca `(jest, co_znaleziono)`.

    Szukamy po `external_id` zadania w treści wpisów ALBO po jakimkolwiek załączniku dołożonym
    po jego stronie. Worker wpisuje identyfikator zadania w sprawozdaniu (v0.1) i od v0.4
    dokłada pliki — więc jedno z dwojga musi być.

    Świadomie NIE ufamy samemu statusowi zadania: `completed` mówi, że ktoś je zamknął, a nie
    że cokolwiek z niego zostało. Właśnie po to `odbierz` istnieje.
    """
    from .api import BladAPI

    # SF-654 (dariusz, 14.12): do 0.24.1 czytaliśmy JEDNĄ stronę (100 najstarszych wpisów) — na sprawie z > 100
    # wpisami świeży wpis z wynikiem był zawsze poza zasięgiem, a odmowa mówiła „nie ma wpisu”. Ten sam błąd,
    # co w `znajdz_zadanie` przed 960c0c4. Teraz cały dziennik stronami, z bezpiecznikiem i uczciwym „urwane”.
    zalaczniki = 0
    ukryte = 0
    przejrzano = 0
    urwane = True

    def strona(offset: int) -> list[dict] | str:
        try:
            d = klient.wpisy_sprawy(ticket_id, limit=WPISY_NA_STRONE, offset=offset)
        except BladAPI as blad:
            return f"nie udało się odczytać dziennika sprawy ({blad})"
        nonlocal ukryte
        ukryte = max(ukryte, int(d.get("ukryte") or 0))
        strona.razem = d.get("razem", d.get("total"))
        return d.get("pozycje") or []

    def szukaj(pozycje: list[dict]) -> str | None:
        nonlocal zalaczniki
        for wpis in pozycje:
            tresc = str(wpis.get("content") or wpis.get("tresc") or "")
            pliki = wpis.get("attachments") or wpis.get("zalaczniki") or []
            if _wskazuje_zadanie(tresc, external_id, task_id):
                return f"wpis z {len(pliki)} załącznikami" if pliki else "wpis bez załączników"
            zalaczniki += len(pliki)
        return None

    # Pierwsza strona mówi, ile wpisów ma sprawa (`razem`). Dowód jest zwykle ŚWIEŻY, a dziennik idzie od najstarszych
    # (raport dariusza sf654-format-odbierz, rekomendacja) — więc gdy `razem` jest znane, dalsze strony czytamy od
    # KOŃCA: na ADVERTPR-1420 (3890 wpisów) 2 zapytania zamiast 39. Bez `razem` — po kolei, jak `wpisy.py`.
    pierwsza = strona(0)
    if isinstance(pierwsza, str):
        return False, pierwsza
    znalezione = szukaj(pierwsza)
    if znalezione:
        return True, znalezione
    przejrzano = len(pierwsza)
    razem = strona.razem
    if len(pierwsza) < WPISY_NA_STRONE or (isinstance(razem, int) and razem <= przejrzano):
        urwane = False
    elif isinstance(razem, int):
        offsety = list(range(((razem - 1) // WPISY_NA_STRONE) * WPISY_NA_STRONE, 0, -WPISY_NA_STRONE))
        for offset in offsety[:WPISY_STRON_NAJWYZEJ - 1]:
            pozycje = strona(offset)
            if isinstance(pozycje, str):
                return False, pozycje
            znalezione = szukaj(pozycje)
            if znalezione:
                return True, znalezione
            przejrzano += len(pozycje)
        urwane = len(offsety) > WPISY_STRON_NAJWYZEJ - 1
    else:
        for _ in range(WPISY_STRON_NAJWYZEJ - 1):
            pozycje = strona(przejrzano)
            if isinstance(pozycje, str):
                return False, pozycje
            znalezione = szukaj(pozycje)
            if znalezione:
                return True, znalezione
            przejrzano += len(pozycje)
            if len(pozycje) < WPISY_NA_STRONE:
                urwane = False
                break
    if urwane:
        return False, (f"przejrzałem {przejrzano} wpisów i nie widzę śladu po {external_id}, ale dziennik jest "
                       f"dłuższy — sprawdź w panelu")

    if ukryte:
        # Wpisy poza naszym poziomem widoczności mogą zawierać wynik — nie twierdzimy, że go nie ma.
        return False, (f"nie widzę śladu po {external_id}, ale {ukryte} wpisów jest poza moim "
                       f"poziomem widoczności — sprawdź w panelu")
    if zalaczniki:
        return False, (f"na sprawie są załączniki ({zalaczniki}), ale żaden wpis nie wskazuje "
                       f"{external_id}")
    return False, f"na sprawie nie ma wpisu wskazującego {external_id}"

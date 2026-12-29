"""Co dana operacja potrafi i jakich pól wymaga — wiedza, którą Kit niesie ze sobą.

v0.6.1 (29.12.2026) - APro Agents / cezary-dpakula · SF-780: `wiedza` wskazuje `sf-kit kb dodaj|edytuj`
v0.6 (18.09.2026) - APro Agents / borys-sf

PO CO TEN PLIK ISTNIEJE
═══════════════════════
ADVERTPR-879, wymaganie 1: *„polecenie, które wypisuje, co dana operacja potrafi i jakich pól
wymaga — żeby nie trzeba było strzelać w adresy"*. Powód powstania sprawy jest twardy: trzy razy
w ciągu jednej doby koordynatorka ogłosiła „tego się nie da", a funkcja istniała pod adresem,
w który akurat nie strzeliła. Za każdym razem kosztem była fałszywa diagnoza wpisana do sprawy.

DLACZEGO KATALOG JEST TUTAJ, A NIE POBIERANY Z SERWERA
══════════════════════════════════════════════════════
Agata (18.09, wpis 19:34): *„narzędzie ma czytać kontrakt z serwera, a nie z plików rozjeżdżających
się między sobą o trzy tygodnie"*. Zgadzam się z zasadą i sprawdziłem, czy da się ją dziś spełnić:

    GET https://sf.dpakula.pl/openapi.json  →  HTTP 200 … i treścią jest STRONA FRONTU.

Kod 200 kłamie: `/openapi.json` łapie SPA, bo nginx nie przepuszcza tej ścieżki do backendu.
Sam dokument istnieje i jest poprawny — widać go pod `127.0.0.1:8010/openapi.json`, czyli tylko
z maszyny. Do czasu, aż ktoś dołoży `location` w nginksie (prośba do Seweryna, ADVERTPR-879),
Kit nie MOŻE czytać kontraktu z serwera i udawanie, że czyta, byłoby gorsze niż jego brak.

Dlatego układ jest taki: katalog operacji mieszka tutaj i działa bez sieci, a `kontrakt --sprawdz`
porównuje go z żywym `openapi.json`, gdy tylko ten stanie się osiągalny. **Zawartość tego pliku
jest więc kandydatem do rozjazdu i wie o tym** — dlatego każdy wpis niesie datę sprawdzenia
w kodzie, a nie w dokumentacji.

CZEGO TU ŚWIADOMIE NIE MA: DRUGIEJ BRAMKI
══════════════════════════════════════════
Kit NIE waliduje nazw uprawnień u siebie. Katalog nadawalnych uprawnień żyje po stronie SF
(`NADAWALNE_UPRAWNIENIA_AGENTA`) i trasa nadań odrzuca nieznane sama, 422 z nazwą uprawnienia
i pełną listą dozwolonych — czyli czytelnie. Druga kopia listy w drugim repozytorium byłaby
pierwszą rzeczą, która rozjedzie się po zmianie po tamtej stronie, i odrzucałaby uprawnienia,
które serwer już zna. Lista niżej jest PODPOWIEDZIĄ dla człowieka, nie warunkiem.

Bramka Kita stoi gdzie indziej i pilnuje czegoś innego: **pól, których trasa nie zna**
(wymaganie 3 ze sprawy). To jest pytanie o kształt żądania, a ten Kit zna — w odróżnieniu od
słownika wartości, który rośnie po stronie serwera.
"""
from __future__ import annotations

from dataclasses import dataclass, field

#: Dzień, w którym katalog przeszedł porównanie z kodem produkcyjnym
#: (`/var/www/apps/salesforge-prod/backend/app/modules/auth/`). Data stoi w kodzie, bo to ona
#: mówi, jak bardzo wolno temu plikowi wierzyć — a dokumentacja starzeje się cicho.
SPRAWDZONO = "2026-09-18"


@dataclass(frozen=True)
class Operacja:
    """Jedna operacja administracyjna: adres, pola, pułapki i sposób sprawdzenia, że wyszło."""

    nazwa: str
    tytul: str
    metoda: str
    trasa: str
    kto_moze: str
    #: Pola ciała żądania, bez których trasa odpowie 422.
    wymagane: tuple[str, ...] = ()
    #: Pola ciała żądania, które trasa przyjmie i użyje.
    opcjonalne: tuple[str, ...] = ()
    #: Pola, które ktoś rozsądnie może wysłać, a ta trasa ich NIE OBSŁUGUJE — z adresem tego,
    #: co naprawdę je przyjmuje. Klucz to nazwa pola, wartość to zdanie dla człowieka.
    odrzucane: dict[str, str] = field(default_factory=dict)
    #: Rzeczy, które wyglądają inaczej, niż działają. Idą do komunikatów, nie do tabeli.
    pulapki: tuple[str, ...] = ()
    #: Czym Kit DOMYKA operację. Kod 201 nie jest dowodem — dzisiejsza wpadka z `scope`
    #: polegała właśnie na tym, że serwer odpowiedział 201 na konfigurację, która nie działa.
    weryfikacja: str = ""

    def opis(self) -> str:
        linie = [
            f"{self.nazwa} — {self.tytul}",
            f"  {self.metoda} {self.trasa}",
            f"  kto może: {self.kto_moze}",
        ]
        if self.wymagane:
            linie.append(f"  pola wymagane:   {', '.join(self.wymagane)}")
        if self.opcjonalne:
            linie.append(f"  pola opcjonalne: {', '.join(self.opcjonalne)}")
        if self.odrzucane:
            linie.append("  pola, których ta trasa NIE obsługuje:")
            linie += [f"    {pole} — {powod}" for pole, powod in sorted(self.odrzucane.items())]
        if self.pulapki:
            linie.append("  pułapki:")
            linie += [f"    • {p}" for p in self.pulapki]
        if self.weryfikacja:
            linie.append(f"  Kit domyka to przez: {self.weryfikacja}")
        return "\n".join(linie)


#: Pułapka wspólna dla wszystkich tras administracyjnych — i jedyna, którą Kit USUWA, zamiast
#: o niej ostrzegać. Numer w ścieżce to `tenants.id` (liczba porządkowa), a nie `tenant_id`
#: (uuid) z nagłówka `X-Tenant-Id`. Koordynatorka nigdy go nie wpisuje: podaje slug albo nic,
#: a Kit tłumaczy go przez `GET /tenants` (ta trasa oddaje `id` obok `uuid` także zwykłemu
#: członkowi — sprawdzone kluczem członka 18.09, nie tylko superadminem).
PULAPKA_NUMERU = (
    "numer Organizacji w ścieżce to liczba porządkowa (`tenants.id`), a NIE uuid z nagłówka "
    "`X-Tenant-Id` — Kit tłumaczy slug na numer sam, nie wpisuj go z palca"
)

KATALOG: tuple[Operacja, ...] = (
    Operacja(
        nazwa="agent-dodaj",
        tytul="załóż konto agenta razem z członkostwem, nadaniami i kluczem",
        metoda="POST",
        trasa="/api/v1/tenants/{numer}/agents",
        kto_moze="wyłącznie superadmin SF",
        wymagane=("email", "full_name", "agent_slug"),
        opcjonalne=("permissions",),
        odrzucane={
            "scope": "zakres klucza ustala ta trasa sama (`user`) — nie da się go tu wybrać",
            "role": "rola członkostwa to zawsze `user` (najmniejsze uprawnienia); "
                    "zmiana roli to `PATCH /tenants/{numer}/users/{uuid}`",
            "password": "agent nie loguje się formularzem — kanałem jest klucz API",
            "board_root": "katalog boardu wynika ze sluga; nadpisanie to "
                          "`PATCH /tenants/{numer}/agents/{uuid}`",
        },
        pulapki=(
            PULAPKA_NUMERU,
            "`agent_slug` to nazwa KATALOGU boardu, nie etykieta — małe litery, cyfry "
            "i myślniki; dwa konta z tym samym slugiem w Organizacji to odmowa 409",
            "uprawnienia spoza katalogu serwera są ODSIEWANE po cichu, nie odrzucane — "
            "Kit porównuje to, o co prosiłaś, z polem `nadania` w odpowiedzi i mówi, co odpadło",
            "klucz wraca w odpowiedzi RAZ i nigdzie go potem nie odczytasz",
        ),
        weryfikacja="odczyt nadań (`nadaj --pokaz`) i próbne `GET /me` świeżym kluczem",
    ),
    Operacja(
        nazwa="nadaj",
        tytul="odczytaj albo ustaw uprawnienia konta w tej Organizacji",
        metoda="GET / PUT",
        trasa="/api/v1/tenants/{numer}/users/{uuid}/permissions",
        kto_moze="owner Organizacji u siebie, superadmin wszędzie",
        wymagane=("permissions",),
        opcjonalne=("ustaw_domyslne",),
        odrzucane={
            "scope": "nadania nie mają zakresu — zakres ma klucz "
                     "(`POST /api-keys`, pole `scope`)",
            "role": "rola to inna trasa: `PATCH /tenants/{numer}/users/{uuid}`",
            "agent_slug": "slug siedzi na członkostwie i zmienia go "
                          "`PATCH /tenants/{numer}/agents/{uuid}`",
        },
        pulapki=(
            PULAPKA_NUMERU,
            "to jest adres UŻYTKOWNIKA w Organizacji, nie agenta — pytanie pod "
            "`/agents/{uuid}/permissions` da 404 i wygląda jak „trasy nie ma”",
            "`ustaw_domyslne: true` WYGRYWA z listą w ciele — nie wysyłaj obu naraz",
            "PUT ZASTĘPUJE cały wycinek uprawnień agenta; żeby coś dołożyć, najpierw odczytaj",
            "uprawnienia spoza wycinka agenta (np. `console:*`) zostają nietknięte — "
            "tej trasy nie używa się do konsoli",
            "członkostwo zawieszone = 404, nie pusta lista: nadanie na nim i tak nic by nie dało",
        ),
        weryfikacja="odczyt GET po zapisie i pokazanie różnicy (nadane / odebrane)",
    ),
    Operacja(
        nazwa="klucz-wystaw",
        tytul="wystaw klucz API w tej Organizacji i sprawdź, że działa",
        metoda="POST",
        trasa="/api/v1/api-keys",
        kto_moze="admin Organizacji i wyżej (klucz `super_admin` — tylko superadmin)",
        wymagane=("source_name",),
        opcjonalne=("description", "permissions", "scope", "user_email", "expires_at",
                    "allowed_ips", "webhook_url"),
        odrzucane={
            "agent_slug": "klucz nie ma sluga — slug jest na członkostwie konta",
            "role": "klucz nie niesie roli; przy kluczu osobistym rolę bierze się "
                    "z członkostwa właściciela",
            "tenant_id": "Organizację klucza wyznacza nagłówek `X-Tenant-Id` żądania, "
                         "nie pole w ciele",
        },
        pulapki=(
            "`scope` i `permissions` to DWA RÓŻNE WYMIARY: `scope` mówi, jak daleko klucz "
            "sięga w Organizacjach, `permissions` — co nim wolno zrobić. `scope=user` "
            "z `permissions=null` to działająca konfiguracja, nie błąd",
            "`permissions: null` = brak zawężenia (pełne prawa właściciela); "
            "`permissions: []` = klucz, który nie może NIC. To nie jest to samo",
            "klucz osobisty (`scope=user`) potrzebuje `user_email` — bez właściciela "
            "nie ma czyich praw pożyczyć",
            "pełny klucz wraca RAZ, w odpowiedzi; drugi raz go nie zobaczysz",
        ),
        weryfikacja="próbne `GET /me` NOWYM kluczem — pokazuje właściciela, zakres "
                    "i Organizacje, w których klucz naprawdę działa",
    ),
    Operacja(
        nazwa="agent-napraw",
        tytul="popraw członkostwo ISTNIEJĄCEGO konta (slug, rodzaj, katalog boardu)",
        metoda="PATCH",
        trasa="/api/v1/tenants/{numer}/agents/{uuid}",
        kto_moze="wyłącznie superadmin SF",
        opcjonalne=("agent_slug", "kind", "board_root"),
        odrzucane={
            "permissions": "ta trasa NIE nadaje uprawnień — idą przez "
                           "`PUT /tenants/{numer}/users/{uuid}/permissions` (`sf-kit nadaj`)",
            "email": "adresu konta się tędy nie zmienia",
            "scope": "zakres dotyczy klucza, nie członkostwa",
        },
        pulapki=(
            PULAPKA_NUMERU,
            "to trasa NAPRAWY, nie zakładania — nieistniejące konto daje 404, "
            "bo założenie konta niesie klucz do przekazania",
            "`kind='agent'` bez `agent_slug` jest odrzucane 422: plakietka agenta bez "
            "katalogu boardu to delegacja, która wygląda na działającą i nie działa",
            "podanie nagłówka `X-Tenant-Id` innego niż numer w adresie to 400, nie "
            "ciche rozstrzygnięcie na korzyść jednego z nich",
        ),
        weryfikacja="odczyt stanu członkostwa z odpowiedzi trasy",
    ),
    # ADVERTPR-1435 etap B (24.12.2026, ireneusz): moduł Stron — trasy z PROD c5860555, `modules/strony/router.py`.
    Operacja(
        nazwa="strony",
        tytul="zapisz treść podstrony jako nową wersję roboczą (`sf-kit strony <serwis> tresc <podstrona> --z plik`)",
        metoda="PUT",
        trasa="/api/v1/sites/{site_id}/pages/{page_id}/tresc",
        kto_moze="redaktor stron (`pages:write`) albo owner/admin Organizacji",
        wymagane=("bloki",),
        opcjonalne=("notatka", "migawka", "wersja_bazowa"),
        odrzucane={
            "tytul": "tytuł i meta podstrony zmienia `PATCH /sites/{site_id}/pages/{page_id}`, nie zapis treści",
            "sciezka": "ścieżki podstrony nie da się zmienić — nowa podstrona, przeniesienie treści, usunięcie starej",
            "menu": "menu i stopka żyją w manifeście szablonu (repo), nie w treści — zmiana w repo + `manifest/import`",
        },
        pulapki=(
            "`bloki` to PEŁNA lista — brakujący blok znika z wersji; zawsze zaczynaj od odczytu (`tresc … --do`)",
            "każdy blok musi mieć własne `id` i `typ`; pola sprawdza `POST /sites/{site_id}/bloki/waliduj` (200 z "
            "`poprawny: false`, nie 422) — Kit woła to przed zapisem",
            "zapis tworzy wersję ROBOCZĄ: strona w sieci się nie zmienia, dopóki nie zatwierdzisz (`…/publikuj`) "
            "i nie wydasz serwisu (`/publish`)",
            "`If-Match` z ETagu odczytu: gdy ktoś zmienił treść w międzyczasie — 409 z aktualną treścią zamiast "
            "nadpisania; Organizacja może wymagać wersji bazowej (428)",
            "`notatka` ≤ 300 znaków; błąd treści = 422 z listą `bledy` przy polach",
        ),
        weryfikacja="odczyt GET …/tresc po zapisie: `wersja_id` równa id zapisanej wersji (inaczej kod 3)",
    ),
    Operacja(
        nazwa="strony-wydanie",
        tytul="wydaj serwis na żywą domenę, cofnij do wcześniejszego wydania albo zgaś adres "
              "(`sf-kit strony <serwis> wydaj | przywroc-wydanie <id> | wycofaj --potwierdzam`, zawsze z `--sprawa`)",
        metoda="POST",
        trasa="/api/v1/sites/{site_id}/publish",
        kto_moze="wydanie: redaktor (`pages:write`); cofnięcie i wycofanie: administrator stron (`pages:admin`)",
        opcjonalne=("tryb",),
        odrzucane={
            "strony": "wydanie zawsze buduje CAŁY serwis z wersji zatwierdzonych — pojedynczą stronę zatwierdza "
                      "`POST …/pages/{page_id}/publikuj`, a nie wydanie",
        },
        pulapki=(
            "wydanie bierze WYŁĄCZNIE wersje zatwierdzone; szkic do wydania nie wchodzi — co wejdzie: "
            "`GET …/wydanie/podglad`",
            "budowa trwa minuty: 504 po ~2 min albo brak odpowiedzi to NIE błąd — nie ponawiaj, czytaj "
            "`GET …/publications`, aż nowe wydanie będzie `gotowa` (albo `blad`); Kit robi to sam",
            "nieudana budowa nie rusza tego, co stoi w sieci — odwiedzający widzą poprzednie wydanie",
            "`publications/{pid}/wycofaj` i `publications/wycofaj` GASZĄ CAŁY serwis (adres przestaje działać), "
            "`pid` wskazuje tylko wpis historii; cofnięcie do wcześniejszego wydania to `…/{pid}/przywroc`",
            "plan zamiast „teraz”: `POST …/publikacje/zaplanuj` (`kiedy`, `zakres`, `tryb`); nowy plan zastępuje "
            "poprzedni (status `zastapiona`)",
            "cofnięcie: `POST …/publications/{pid}/przywroc` (nowy wpis ze składem wskazanego wydania); zgaszenie: "
            "`POST …/publications/wycofaj` — obie wymagają `pages:admin`",
            "zgody i narzędzia pomiaru (`/zgody/*`) działają bez wydania — zmiana idzie na żywo od razu",
            "SF-716: jedna publikacja serwisu naraz — gdy trwa inna (ręczna, z planu, przebudowa, przywrócenie), "
            "`publish` i `…/przywroc` oddają 409 z `detail.kod = publikacja_w_toku` i `publication_id` trwającej; "
            "to NIE jest konflikt wersji obiektu — czekać na jej koniec i ponowić",
            "nagłówek `Idempotency-Key` przy `publish`: ponowienie z tym samym kluczem w 24 h oddaje TĘ SAMĄ publikację "
            "(ten sam klucz z innym zakresem stron → 422); Kit wysyła nowy klucz na każde wywołanie `wydaj`",
        ),
        weryfikacja="odczyt `GET …/publications` do statusu końcowego + wpis na `--sprawa`: co weszło, id wydania, "
                    "poprzednie wydanie i polecenie cofnięcia, plik „przed”",
    ),
    Operacja(
        nazwa="strony-ustawienia",
        tytul="ustawienia serwisu: analityka (`sf-kit strony <serwis> analityka --z plik --sprawa`); zgody, nawigacja, "
              "manifest — w pułapkach",
        metoda="PUT",
        trasa="/api/v1/sites/{site_id}/analityka",
        kto_moze="administrator stron (`pages:admin`); część pól tylko OSOBA w panelu (nie klucz API)",
        opcjonalne=("meta_pixel_id", "ads", "tryb_zgody", "capi_wlaczony", "meta_tryb_testowy", "meta_test_event_code",
                    "pomiar_wlasny", "potwierdzam"),
        odrzucane={
            "capi_token": "token CAPI nigdy nie jest polem — w odczycie `capi_token` to stan (`jest_w_magazynie`)",
        },
        pulapki=(
            "pole pominięte = bez zmian; `\"\"`/`null` przy ID = usuń; co najmniej jedno pole",
            "`tryb_zgody: zawsze` i `potwierdzam` potwierdza tylko OSOBA w panelu — klucz API dostaje 403 "
            "`potwierdza_osoba`; Kit odmawia przed żądaniem",
            "zgody: `PUT …/zgody/ui` (tryb pasek|modal, odmowa, akcent, kolory…), `…/zgody/teksty` "
            "(`{teksty: {pl: {klucz: tekst}}, ponow_pytanie}`, scalane per klucz), `…/zgody/kategorie` (CAŁA lista, ≤ 3; "
            "`ponow_pytanie` = nowa wersja tekstu), `…/zgody/narzedzia` (gtm, google_ads[], meta_piksele[], "
            "openai_piksel, rejestr, polityka; pole pominięte = bez zmian, `\"\"`/`[]` = usuń) — działają NA ŻYWO od razu, "
            "bez wydania",
            "`PUT …/zgody/consent-mode {tryb}`: `zaawansowany` (tag Google przed zgodą) tylko OSOBA",
            "`PUT …/nawigacja {nawigacja, manifest_id}`: `manifest_id` = wersja bazowa z `GET …/nawigacja`; inna aktywna "
            "= 409; zapis = NOWA wersja manifestu, na stronie po wydaniu",
            "`POST …/manifest/import {notatka}` wciąga manifest z repo szablonu (treści nie przyjmuje); "
            "`POST …/manifest/aktywuj?manifest_id=` przełącza wersję — oba widać na stronie po wydaniu",
        ),
        weryfikacja="odczyt po zapisie (ta sama trasa GET) + wpis na `--sprawa`: pola, kiedy działa, jak cofnąć; "
                    "plik „przed” i — gdzie się da — gotowy plik cofnięcia `--z`",
    ),
)

#: Rzeczy, o które koordynatorka pyta, a których tą drogą nie ma — z POWODEM. Bo „nie da się"
#: bez powodu wraca następnego dnia jako to samo pytanie, a wpisane do sprawy jest fałszywą
#: diagnozą do prostowania. Trzy pierwsze pozycje to wykluczenia z zakresu Kimiego (18.09).
CZEGO_NIE_MA: dict[str, str] = {
    # Audyt ignacego P9 + sonda kluczem API (25.12, advertpro-co): poprzednie „API nie wystawia” było nieaktualne.
    "opinie": "trasy SĄ (`/reviews*`: lista, karta, zaproszenia, statystyki, ustawienia, moduł Opinie); Kit ich jeszcze "
              "nie obsługuje. W Organizacji bez modułu Opinie SF odpowiada 404 (advertpro-co 25.12) — wtedy decyduje "
              "właściciel Organizacji, nie uprawnienie klucza.",
    "rozliczenia": "trasy `/billing/*`; Kit 0.25.34: `sf-kit rozliczenia klient|pozycje|zestawienie|wystaw|status|tpay` (`sf-kit pomoc "
                   "rozliczenia`). Zapisy SF wpuszcza tylko superadminowi („superadmin only”) — klucz agenta i admin "
                   "Organizacji dostają 403. Wycena i link Tpay po scaleniu poprawek P6 (ADVERTPR-1366).",
    "leady": "zakładka Leady jest w Kicie: `sf-kit leady` (lista i karta leada ze stanem przekazania do CRM). Moduł "
             "leadów `/api/v3/leads/*` ma trasy, ale Kit go nie obsługuje.",
    "kursy": "odczyt kursu jest w Kicie: `sf-kit kurs <id|tytuł> [--slajdy 9,53]` (trasy `/admin/training/courses*`, "
             "wymaga `training:manage` albo owner/admin; bez tego 403). Zapisu kursów i `/delegacje/radziborz/kursy/*` "
             "Kit nie obsługuje.",
    "niezobaczone": "trasa niezobaczonych spraw jest CELOWO sesyjna (liczy się na sesję "
                    "człowieka). Klucz API dostanie 403 i to jest zachowanie zamierzone, "
                    "nie usterka do zgłoszenia.",
    "konsola": "boxy konsoli mają własne trasy i własną bramkę (`console:*`, nadawane "
               "osobno od uprawnień agenta). Kit ich jeszcze nie obsługuje — "
               "świadomie, ADVERTPR-879.",
    "plany": "plany i cele: trasy istnieją, Kit ich jeszcze nie obsługuje — "
             "świadomie, ADVERTPR-879.",
    "wiedza": "odczyt Bazy wiedzy: `sf-kit szukaj FRAZA --zrodla kb` (po słowach) albo `--wektorowo` (po znaczeniu); "
              "zapis: `sf-kit kb dodaj TYTUŁ --plik X.md` (kontrola dubla tytułu, domyślnie szkic) i "
              "`sf-kit kb edytuj ID|TYTUŁ --plik X.md | --dopisz-na-poczatku TEKST` (kopia przed, odczyt po; SF-780). "
              "Trasy `POST/PATCH /knowledge/documents` wymagają `knowledge:write`; usuwania i reindeksu Kit nie obsługuje.",
}


def znajdz(nazwa: str) -> Operacja | None:
    """Operacja po nazwie. Bez dopasowania po podobieństwie — pomyłka ma być widoczna."""
    szukane = (nazwa or "").strip().lower()
    for op in KATALOG:
        if op.nazwa == szukane:
            return op
    return None


def podpowiedz_nie_ma(nazwa: str) -> str | None:
    """Czy pytanie trafia w coś, czego świadomie nie ma — i dlaczego."""
    szukane = (nazwa or "").strip().lower()
    for haslo, powod in CZEGO_NIE_MA.items():
        if haslo in szukane:
            return powod
    return None


def nieznane_pola(op: Operacja, dane: dict) -> list[tuple[str, str]]:
    """Pola, których ta trasa nie obsłuży — z powodem. Wymaganie 3 ze sprawy ADVERTPR-879.

    Odrzucamy PRZED wysłaniem, bo po wysłaniu jest za późno na rozpoznanie pomyłki: serwer
    albo takie pole cicho pominie (potwierdzona usterka `PATCH …/agents/{uuid}` z polem
    `permissions` — HTTP 200 i zero skutku), albo odpowie 422 bez wskazania, gdzie to pole
    naprawdę mieszka.

    Pole spoza katalogu, którego nie umiemy nazwać, też zgłaszamy — z ostrożniejszym zdaniem.
    Cisza jest tu gorsza od fałszywego alarmu: alarm kosztuje jedno spojrzenie, cisza kosztuje
    noc szukania, czemu nadanie „poszło", a agent dalej dostaje 403.
    """
    znane = set(op.wymagane) | set(op.opcjonalne)
    wynik: list[tuple[str, str]] = []
    for pole in dane:
        if pole in znane:
            continue
        powod = op.odrzucane.get(
            pole,
            f"trasa {op.metoda} {op.trasa} nie wymienia tego pola — "
            f"zostałoby przyjęte i zignorowane",
        )
        wynik.append((pole, powod))
    return sorted(wynik)


def spis() -> str:
    """Wszystkie operacje jedną linijką każda — punkt wejścia dla kogoś, kto nie zna nazw."""
    linie = [f"Operacje administracyjne, które Kit zna (stan katalogu: {SPRAWDZONO}):", ""]
    linie += [f"  {op.nazwa:<14} {op.tytul}" for op in KATALOG]
    linie += [
        "",
        "  sf-kit kontrakt <nazwa>     — pola, pułapki i sposób weryfikacji",
        "  sf-kit kontrakt --sprawdz   — porównaj katalog z żywym serwerem",
        "",
        "Czego tą drogą NIE ma (i dlaczego): " + ", ".join(sorted(CZEGO_NIE_MA)),
    ]
    return "\n".join(linie)

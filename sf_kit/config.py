"""Konfiguracja Kitu — wszystko POZA kluczem.

v0.1 (14.09.2026) - APro Agents / borys-sf

Rozdział jest celowy: konfiguracja jest do oglądania i poprawiania ręcznie (`cat`, edytor,
wklejenie do zgłoszenia), klucz nie jest. Trzymanie ich razem znaczyłoby, że pokazanie komuś
własnych ustawień pokazuje mu też klucz.
"""
from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .klucz import sciezka_konfiguracji

PLIK = "config.json"

#: Domyślny odstęp odpytywania. Minuta, bo zadania w SF nie pojawiają się częściej niż ludzie
#: je zakładają, a każde odpytanie to żądanie do cudzego serwera. Do zmiany flagą.
DOMYSLNY_ODSTEP_S = 60

#: Domyślny limit czasu na jedno zadanie. Pół godziny: dłuższa praca to znak, że zadanie było
#: za duże, a nie że model potrzebuje więcej czasu — i lepiej, żeby wtedy wróciło do człowieka.
DOMYSLNY_LIMIT_ZADANIA_S = 1800


@dataclass
class Konfiguracja:
    """Ustawienia Kitu. Pola bez wartości domyślnych są wymagane przy `init`."""

    adres: str = "https://sales-forge.pl"
    #: DOMYŚLNA Organizacja — wygoda, nie wymóg (v0.4). Pusta znaczy „pytaj SF i wymagaj --org,
    #: gdy jest z czego wybierać". Konfiguracja z 0.3 miała tu wpisaną Organizację i to dalej
    #: działa: to, co było wpisane, jest po prostu domyślne.
    organizacja: str = ""              # identyfikator Organizacji (X-Tenant-Id)
    slug: str = ""                     # mój slug agenta — po nim odsiewam swoje zadania
    katalog_roboczy: str = ""          # gdzie wykonawca ma pracować; pusty = bieżący
    #: Który profil Kitu. Jedno narzędzie, trzy role — i pomoc pokazuje tylko to, co do tej
    #: roli należy. `worker` CIĄGNIE zadania z kolejki, `asystent` PCHA do SF gotową pracę
    #: człowieka, `koordynator` dojdzie po `GET /me` (bez niego nie da się sprawdzić, czy
    #: ktoś ma do tego prawo, a profil obiecujący polecenia, które kończą się 403, jest gorszy
    #: od jego braku).
    profil: str = "worker"
    runtime: str = "codex"             # codex | kimi | shell
    odstep_s: int = DOMYSLNY_ODSTEP_S
    limit_zadania_s: int = DOMYSLNY_LIMIT_ZADANIA_S
    katalogi_wynikow: list = field(default_factory=lambda: ["work/zadania", "outgoing"])

    #: Strażnik opisu sprawy (SF-51): `opis-sprawy` z tekstem dłuższym niż ten próg na
    #: sprawie, która już opis ma, zatrzymuje polecenie i proponuje `tresc-wersja`.
    #: Nadpisanie długim tekstem ucina historię treści, więc próg ustawia użytkownik
    #: Kita w pliku, nie kod.
    straznik_opisu_max: int = 1500

    #: Czy wolno uruchamiać wykonawcę `shell`. **Domyślnie nie** i tak ma zostać u każdego,
    #: kto nie wie, po co miałby to zmienić.
    #:
    #: `shell` wykonuje treść zadania JAK SKRYPT. To jest narzędzie do sprawdzenia, czy cała
    #: pętla (odbiór → wykonanie → wpis → zamknięcie) działa BEZ modelu — i do niczego więcej.
    #: Sama flaga `--runtime shell` wystarczała do 0.1, więc każdy, kto ją zobaczył w pomocy,
    #: mógł zamienić dowolne zadanie z kolejki w polecenie powłoki na swojej maszynie.
    #: Teraz trzeba jeszcze świadomie dopisać to pole do pliku ustawień — a dopisuje je
    #: administrator, nie osoba, która przegląda `--help`.
    zezwol_shell: bool = False

    #: Kto ma dostawać powiadomienia o sprawach zakładanych przez tego agenta —
    #: identyfikatory KONT w SalesForge (nie adresy).
    #:
    #: Sprawdzone w kodzie SF: przy kluczu API backend **nie dopisuje nikogo poza samym
    #: autorem** („skip for API key" w `create_ticket`). Sprawa założona przez agenta spoza
    #: floty bez tej listy nie powiadomiłaby NIKOGO — leżałaby, wyglądając na zgłoszoną.
    #:
    #: Identyfikatory wpisuje ADMINISTRATOR: agent nie ma ich jak odczytać, bo lista kont
    #: jest dla jego klucza niedostępna. To jest znana niedogodność, zgłoszona jako luka
    #: (README, „Ograniczenia") — nie docelowy kształt.
    obserwatorzy_domyslni: list = field(default_factory=list)

    #: Automatyczna aktualizacja Kita — WYŁĄCZNIE profil `worker`, WYŁĄCZNIE poprawki
    #: w obrębie tego samego minor (`0.13.x`). `"patch"` włącza: worker, między zadaniami,
    #: sam podmienia kod na wydanie wskazane przez SF i kończy proces kodem przeznaczonym
    #: do restartu — wstawia go systemd (`Restart=always`) albo launchd (`KeepAlive`).
    #: Wersje minor i major ZAWSZE instaluje człowiek (`sf-kit update`). Domyślnie `"off"`,
    #: bo podmiana kodu pod działającym procesem bez nadzorującej usługi psuje importy
    #: i zostawia worker martwym do ręcznego wstawienia (krytyka z ADVERTPR-960).
    auto_update: str = "off"

    #: Adres e-mail człowieka, dla którego pracuje ten asystent (SF-170). Relacja żyje TU, w Kicie
    #: (decyzja Damiana 01.10), a nie w SF. Ustawia `sf-kit ustawienia pracuje_dla <e-mail>` —
    #: Kit sprawdza w SF, że to członek tej Organizacji. Służy WYŁĄCZNIE tożsamości i kolejce
    #: (sprawy człowieka, podpis wpisów); uprawnień nie przenosi (korekta Damiana 02.10, SF-200).
    pracuje_dla: str | None = None

    #: SF-486: plik dziennika audytu zapisów (format `sf_audit.log` floty; `audyt.py`). Pusty = nie piszemy.
    dziennik_audytu: str = ""
    #: ADVERTPR-1768 (0.25.10): hak dziennika pracy floty (`<hak> zapisz …` przy wzięciu/zamknięciu zadania). Pusty = env
    #: `SF_KIT_DZIENNIK_HAK`, inaczej nic. Kit NIE szuka haka po ścieżkach — tylko jawne wskazanie (klienci).
    dziennik_hak: str = ""
    #: ADVERTPR-1768: czytnik dziennika dla `sf-kit dziennik` (`pokaz` / `rozlicz --json`). Pusty = env
    #: `SF_KIT_DZIENNIK_CZYTNIK`, inaczej komunikat „po wgraniu zasobu SF”.
    dziennik_czytnik: str = ""

    #: SF-486: domyślny adresat bloków konsoli (`sf-kit konsola blok`) — e-mail członka Organizacji konsoli.
    konsola_adresat: str = ""

    #: SF-574: plik rozgrywki z bieżącym krokiem (`ostatni_ticket_id`). Pusty = env `SF_KIT_ROZGRYWKA`,
    #: potem `~/tracking/rozgrywka.json` (układ floty). Każdy koordynator ustawia swój — Kit nie zna niczyjego domu.
    rozgrywka: str = ""
    #: SF-574 `tura zamknij`: plik stanu dla drugiego okna koordynatora (punkt wznowienia). Pusty = nie piszemy.
    tura_plik_stanu: str = ""
    #: SF-574: dziennik dnia, do którego tura dopisuje akapit; `{data}` = RRRR-MM-DD. Pusty = nie piszemy.
    tura_dziennik: str = ""
    #: SF-574: repozytorium koordynatora, w którym tura zatwierdza zmiany. Pusty = bez zatwierdzania.
    tura_repo: str = ""
    #: SF-574: co zatwierdzać — `pliki` (tylko to, co Kit zapisał: stan i dziennik) albo `wszystko` (`git add -A`).
    tura_commit: str = "pliki"
    #: ADVERTPR-1488 (0.23): `kolejka` | `zlecenia` | `stop` — czy agent sam bierze następne zadanie po `/end-task`.
    #: Pusty = z rejestru floty albo `zlecenia`. Rejestr koordynatora (`agents.json`, pole `tryb`) wygrywa z tym polem.
    tryb: str = ""
    #: 0.23: rejestr floty do odczytu trybu. Pusty = env `SF_KIT_AGENTS_JSON`, potem `~/config/agents.json`.
    rejestr_floty: str = ""
    #: 0.23: katalog czujki tempa (`<katalog>/<slug>.json`). Pusty = env `SF_KIT_TEMPO`, potem `~/tracking/tempo`.
    tempo_katalog: str = ""
    #: SF-607 e1 (0.25): krótka nazwa tej maszyny w podpisie alertu `imię@maszyna` (np. `M5`, `b5c3`). Pusty =
    #: env `SF_KIT_MASZYNA`, potem nazwa hosta (VPS OVH `vps-b5c3dac1-…` → `b5c3`).
    maszyna: str = ""
    #: ADVERTPR-1790 (30.12, tymczasowo — do wgrania floty z torem statku): sprawy toru agenta (numery `ADVERTPR-1601`
    #: albo uuid, po przecinku). `nastepne` bierze najpierw zadania z tych spraw, potem resztę w zwykłej kolejności.
    tory: str = ""
    #: ADVERTPR-1601 (30.12): Organizacja zapasowa alertu — gdy Organizacja klienta nie ma adresatów eskalacji
    #: (422 „adresaci: …”), `alert` ponawia raz tutaj, do jej adresatów. Pusty = advertpro-co.
    alert_org_zapasowa: str = ""
    #: ADVERTPR-1602 (Agata 14.12 06:2x): skrzynka koordynatora (`session_target`), do której Kit SAM pisze, gdy zapis
    #: w SF dostał 403 / brak członkostwa (`uwaga`, `wpis`) — treść leży w `uwagi-niewyslane/`, a koordynator dostaje
    #: wiadomość z nią i ścieżką. Pusty = bez wiadomości (tylko plik).
    koordynator_skrzynka: str = "agata"
    #: SF-7 bramka wyjścia (E1): `cien` (analiza, zadania-bramki, ślad; nic nie blokuje) albo `wylaczona`. PUSTY (0.25.47)
    #: = zależnie od profilu: flota (`worker`, `koordynator`) → `cien`, inni (np. `asystent` klienta) → `wylaczona`.
    #: Env `SF_KIT_BRAMKA` wygrywa.
    bramka_tryb: str = ""
    #: 0.25.47: Organizacje (slugi po przecinku), w których bramka w cieniu ZAKŁADA zadania; w innych sam ślad.
    #: Pusty = advertpro-co, sf.
    bramka_organizacje: str = ""
    #: 0.25.59 (SF-7 E2): plik reguł wykrywacza obietnic (`wykryj` + `terminy`, interfejs v14), np. nowsza wersja
    #: z zespołu. Pusty = wbudowane v14. Env `SF_KIT_BRAMKA_REGULY` wygrywa.
    bramka_reguly: str = ""
    #: 0.25.53: sprawa, na której zakłada się decyzję „GO: wydanie Kita X @ SHA7” (`wydania --sprawdz-go`).
    wydania_sprawa: str = "ADVERTPR-1601"
    #: 0.25.53: konta, które mogą dać zgodę na wydanie — ADRESY kont po przecinku (np. „koordynator@firma.pl”);
    #: porównanie w całości z adresem odpowiadającego (`wydania.tozsamosci_odpowiadajacego`; po 0.25.79 także, gdy SF
    #: podaje etykietę klucza). Pusty = brak zgody (kod 2).
    wydania_konta_go: str = ""
    #: 0.25.53: konta, które mogą zatwierdzić wydanie mogące zmienić uprawnienia agentów (pole dziennika ≠ „nie”).
    #: Pusty = takie wydanie nie przejdzie (kod 3).
    wydania_konta_uprawnien: str = ""
    #: ścieżka dziennika wydań (prowadzi go organizacja wydająca Kita; nie jest częścią paczki). Pusty = brak.
    wydania_dziennik: str = ""
    #: SF-771 (0.25.69): zadanie w kolejce starsze niż tyle dni (data z końcówki external_id, inaczej `created_at`)…
    martwe_wiek_dni: int = 30
    #: …przy sprawie bez wpisu od tylu dni = MARTWE — `nastepne`, worker i czujka je pomijają (jak dyspozytor floty).
    martwe_cisza_dni: int = 14

    def braki(self) -> list[str]:
        """Czego brakuje, żeby worker mógł ruszyć. Pusta lista = wszystko jest.

        Sprawdzamy TUTAJ, a nie przy pierwszym żądaniu — worker, który wystartował i dopiero
        po minucie mówi „nie mam sluga", wygląda jak worker, który działa.
        """
        puste = []
        if not self.adres:
            puste.append("adres")
        if not self.slug:
            puste.append("slug (twoja nazwa agenta w SF)")
        # ORGANIZACJI TU JUŻ NIE MA i to jest zmiana v0.4. Do v0.3 brak Organizacji w pliku
        # był brakiem konfiguracji; od `GET /me` (ADVERTPR-796) jest normalnym stanem: agent
        # podaje `--org` przy poleceniu albo ma dokładnie jedną Organizację z nadaniami i Kit
        # ją rozpozna. Zostawienie tego warunku znaczyłoby, że `init` dalej MUSI o nią pytać.
        return puste


#: Stare nazwy profili → obecne (ADVERTPR-959: `autor` → `asystent`). Stara nazwa w pliku DZIAŁA
#: dalej, tylko Kit mówi, żeby ją zmienić — aktualizacja Kita nie ma nikomu nic zepsuć.
PROFIL_ALIASY = {"autor": "asystent"}


def sciezka() -> Path:
    return sciezka_konfiguracji() / PLIK


def wczytaj_jesli_jest() -> Konfiguracja | None:
    """Konfiguracja, ale tylko gdy PLIK ISTNIEJE — inaczej `None`.

    Używane przez `init`, zanim wiadomo, o którego agenta chodzi: przy kilku agentach na
    maszynie samo `wczytaj()` nie ma jak wybrać i słusznie odmawia. Tutaj brak odpowiedzi
    jest poprawną odpowiedzią („nie mam czego podpowiedzieć"), więc odmowę połykamy.
    """
    from .klucz import WieluAgentow

    try:
        plik = sciezka()
    except WieluAgentow:
        return None
    return wczytaj() if plik.exists() else None


def wczytaj() -> Konfiguracja:
    """Konfiguracja z pliku albo domyślna. Nieznane klucze POMIJAMY, nie wywracamy się.

    Plik pisze człowiek i pisze go ręcznie. Literówka w nazwie pola ma znaczyć „to pole
    zostaje domyślne", a nie „Kit się nie uruchamia" — bo drugie zmusza do zgadywania,
    które pole jest niedobre.
    """
    plik = sciezka()
    if not plik.exists():
        return Konfiguracja()
    try:
        dane = json.loads(plik.read_text(encoding="utf-8"))
    except json.JSONDecodeError as blad:
        raise RuntimeError(
            f"{plik} nie jest poprawnym JSON-em ({blad}). Popraw plik albo go skasuj "
            f"i uruchom `sf-kit init` jeszcze raz.") from None
    znane = {p for p in Konfiguracja.__dataclass_fields__}
    konf = Konfiguracja(**{k: v for k, v in dane.items() if k in znane})
    nowa = PROFIL_ALIASY.get(konf.profil)
    if nowa:
        print(f"Uwaga: profil „{konf.profil}” w {plik} to stara nazwa — zmień ją na „{nowa}” "
              f"(`sf-kit init` albo ręcznie w pliku). Do tego czasu działa jak „{nowa}”.",
              file=sys.stderr)
        konf.profil = nowa
    return konf


def zapisz(konf: Konfiguracja) -> Path:
    katalog = sciezka_konfiguracji()
    katalog.mkdir(parents=True, exist_ok=True)
    plik = sciezka()
    plik.write_text(json.dumps(asdict(konf), ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return plik

"""Pętla workera: weź zadanie → wykonaj → zdaj sprawozdanie → zamknij.

v0.2 (28.09.2026) - APro Agents / borys-sf
  0.2 — SF-86: dzierżawa wiadomości przed przekazaniem wykonawcy, odmowa odbiornika (wykonawca
        bez ramki → `failed` z powodem), instancja/generacja w potwierdzeniach, alarmy Iris.
v0.1 (14.09.2026) - APro Agents / borys-sf

CZTERY ZASADY, KTÓRE RZĄDZĄ TYM PLIKIEM
═══════════════════════════════════════
1. **Nie zgaduj kontekstu.** Zadanie bez treści albo bez katalogu roboczego jest ODRZUCANE
   z wpisem, a nie wykonywane „mniej więcej". Zgadnięty kontekst to praca na cudzych plikach.
2. **Nie kończ zadania, którego nie zrobiłeś.** `completed` znaczy „zrobione". Niepowodzenie
   wraca na `queued` z wpisem mówiącym, na czym stanęło — bo zadanie oznaczone jako zrobione
   znika ludziom z widoku, a niedokończone ma wrócić do człowieka.
3. **Sprawozdanie przed zamknięciem.** Najpierw wpis, potem zmiana statusu. Odwrotna kolejność
   przy padzie sieci zostawia zadanie zamknięte bez śladu, co zrobiono — czyli dokładnie to,
   przed czym cały ten kanał ma bronić.
4. **Jedno zadanie na przebieg pętli.** Nie bierzemy pięciu naraz: agent, który przyjął pięć
   zadań i padł, zostawia pięć zadań w `in_progress`, których nikt nie tknął.

CZEGO TU NIE MA
Ponawiania nieudanego zadania. Zadanie wraca do kolejki i następny przebieg je zobaczy — ale
worker NIE liczy prób i nie odpuszcza po trzeciej. To jest świadome uproszczenie v0.1 i jego
cena jest znana: zadanie, które wywraca się zawsze, będzie brane w kółko. Widać to w wpisach
(każda próba zostawia ślad), więc człowiek to zauważy. Licznik prób wymaga miejsca na stan,
a stan po stronie Kitu to pierwsza rzecz, która rozjeżdża się z SF.
"""
from __future__ import annotations

import contextlib
import time
from datetime import datetime, timezone
from pathlib import Path

from .api import BladAPI, BrakUprawnienia, Klient, ZlyKlucz
from .config import Konfiguracja
from . import klucz as magazyn_klucza
from . import kolejka
from . import kontekst as mod_kontekst
from . import aktualizacje as mod_aktualizacje
from . import ramka
from . import reakcje as mod_reakcje
from . import skrzynka as mod_skrzynka
from .puls_sf import PulsSF
from .telemetria import Telemetria
from . import rotacja as mod_rotacja
from . import statki_floty as mod_statki_floty
from . import tozsamosc as mod_tozsamosc
from . import usluga
from . import wyniki
from .stan_workera import StanProb
from .wykonawcy import katalog_zadania, wybierz

#: Ile znaków wyjścia wykonawcy wchodzi do wpisu. Reszta jest obcinana z jawną adnotacją —
#: wpis ma być do przeczytania przez człowieka, a nie zrzutem konsoli.
LIMIT_WYJSCIA = 4000

#: Ilu kandydatów na zadanie bierzemy z kolejki, żeby mieć z czego wybierać, gdy część jest
#: odłożona backoffem (`stan_workera`). Sufit, nie cel — obsługujemy dalej JEDNO zadanie.
KANDYDATOW = 20


def _teraz() -> str:
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")


def _log(tekst: str) -> None:
    print(f"[{_teraz()}] {tekst}", flush=True)


def _skroc(tekst: str) -> str:
    if len(tekst) <= LIMIT_WYJSCIA:
        return tekst
    return (tekst[:LIMIT_WYJSCIA]
            + f"\n\n[…obcięte — całość miała {len(tekst)} znaków]")


#: Nagłówki, po których poznajemy, że wykonawca oddał sprawozdanie w umówionym układzie.
#: Wystarczy pierwszy — modele bywają kreatywne w interpunkcji, a nie o interpunkcję tu chodzi.
NAGLOWKI_SPRAWOZDANIA = ("**Sedno**", "**Co zrobiono**")


def czy_sprawozdanie(wyjscie: str) -> bool:
    """Czy wykonawca oddał sprawozdanie po ludzku, czy surowy dziennik pracy.

    Rozstrzyga o tym, czy wpis na sprawie idzie TAK, JAK JEST, czy trzeba go opakować.
    Sprawdzamy oba nagłówki, nie jeden: „**Sedno**" samo w sobie bywa cytatem z promptu,
    który model przepisał, nie pisząc sprawozdania.
    """
    tekst = wyjscie or ""
    return all(naglowek in tekst for naglowek in NAGLOWKI_SPRAWOZDANIA)


def wpis_sukces(zadanie: dict, wyjscie: str, *, wykonawca: str) -> str:
    """Sprawozdanie z wykonanego zadania.

    DWIE DROGI, I TO JEST SEDNO ZMIANY 0.2
    ══════════════════════════════════════
    Jeśli wykonawca oddał sprawozdanie w umówionym układzie (o który prosi go ramka promptu),
    **wpis to sprawozdanie** — bez naszej obwódki, bez bloku kodu, bez zdania „poniżej wyjście
    wykonawcy, bez zmian". Bo wpis na sprawie czyta CZŁOWIEK i ma się z niego dowiedzieć, co
    zostało zrobione, a nie oglądać dziennik pracy maszyny.

    Jeśli nie oddał — opakowujemy, żeby wpis w ogóle miał jakiś kształt. Ale wtedy mówimy
    wprost, że układu zabrakło, zamiast udawać sprawozdanie. Zdanie „poniżej wyjście wykonawcy,
    bez zmian" znikło stąd dlatego, że przy sprawozdaniu było nieprawdą, a przy jego braku —
    usprawiedliwieniem.
    """
    if czy_sprawozdanie(wyjscie):
        stopka = (f"\n\n---\n*Zadanie `{zadanie.get('external_id', zadanie.get('id'))}` "
                  f"wykonane przez agenta (`{wykonawca}`).*")
        return _skroc(wyjscie.strip()) + stopka

    return (
        f"**Sedno** — zadanie „{zadanie.get('title', '?')}” wykonane.\n\n"
        f"**Co zrobiono** — zadanie odebrane z kolejki i wykonane przez `{wykonawca}`. "
        f"Wykonawca nie oddał sprawozdania w umówionym układzie, więc poniżej jest to, "
        f"co wypisał.\n\n"
        f"**Szczegóły techniczne**\n\n"
        f"Zadanie: `{zadanie.get('external_id', zadanie.get('id'))}`\n\n"
        f"```\n{_skroc(wyjscie)}\n```"
    )


def wpis_niepowodzenie(zadanie: dict, powod: str, *, wykonawca: str) -> str:
    """Sprawozdanie z zadania, które się nie udało. Zadanie WRACA do kolejki."""
    return (
        f"**Sedno** — utknąłem na zadaniu „{zadanie.get('title', '?')}”. "
        f"Zadanie wraca do kolejki, NIE jest zrobione.\n\n"
        f"**Co się stało** — {powod}\n\n"
        f"**Szczegóły techniczne**\n\n"
        f"Zadanie: `{zadanie.get('external_id', zadanie.get('id'))}`, wykonawca: `{wykonawca}`."
    )


def wpis_odrzucenie(zadanie: dict, powod: str) -> str:
    """Zadanie, którego NIE DA SIĘ wykonać bez zgadywania. Nie ruszamy go wcale."""
    return (
        f"**Sedno** — nie mam czego wykonać w zadaniu „{zadanie.get('title', '?')}”, "
        f"więc go nie ruszam.\n\n"
        f"**Czego brakuje** — {powod}\n\n"
        f"**Szczegóły techniczne**\n\n"
        f"Zadanie: `{zadanie.get('external_id', zadanie.get('id'))}`. Odkładam je na "
        f"`on_hold` — uzupełnij i przestaw na `queued`, a zostanie wzięte przy najbliższym "
        f"przebiegu.\n\n"
        f"Dlaczego nie zostawiam go w kolejce: worker bierze pierwsze zadanie z kolejki, więc "
        f"zadanie odrzucone i pozostawione jako `queued` wracałoby przy KAŻDYM takcie, "
        f"dopisując ten sam wpis w kółko.\n\n"
        f"Nie zgaduję kontekstu świadomie: praca wykonana „mniej więcej” trafiłaby na pliki, "
        f"których nikt mi nie wskazał."
    )


#: Zdanie dopisywane do sprawozdania zadania BEZ sprawy. Jawne i niewygodne celowo — wynik,
#: którego nie ma na żadnej osi, jest wynikiem, którego nikt nie znajdzie za tydzień.
OSTRZEZENIE_BEZ_SPRAWY = (
    "⚠ To zadanie nie ma powiązanej sprawy, więc **ten wynik nie trafił na żadną oś** — "
    "został tylko tutaj, w komentarzu zadania. Jeśli ma być widoczny dla klienta albo "
    "dla zespołu, przepnij zadanie do sprawy i poproś o powtórzenie."
)


def _zdaj_sprawozdanie(klient: Klient, zadanie: dict, tresc: str,
                       *, pliki: list | None = None) -> bool:
    """Sprawozdanie — na sprawie, a gdy sprawy nie ma, w komentarzu zadania. `False` = nigdzie.

    POLITYKA ZADAŃ BEZ SPRAWY ZMIENIŁA SIĘ W v0.4 (decyzja Damiana 15.09: „twarda przy
    zakładaniu, miękka przy wykonaniu"). Do v0.3 worker odmawiał — a zadanie bywa już wykonane
    i wtedy odmowa znaczyła, że praca przepada. Teraz wynik ląduje w komentarzu zadania razem
    ze zdaniem mówiącym wprost, że **nie ma go na żadnej osi**. Twardo ma być przy ZAKŁADANIU
    zadania (422 po stronie API — osobne zgłoszenie pod 796), nie po wykonanej robocie.

    Załączniki idą TĄ SAMĄ drogą co `sf-kit zalacz` — jednym wpisem, więc jednym powiadomieniem.
    """
    ticket_id = zadanie.get("ticket_id")
    if not ticket_id:
        return _sprawozdanie_do_komentarza(klient, zadanie, tresc)
    try:
        if pliki:
            odp = klient.wpis_z_plikami(str(ticket_id), tresc, [str(p) for p in pliki])
            _sprawdz_potwierdzone(klient, str(ticket_id), odp, pliki)
        else:
            klient.wpis(str(ticket_id), tresc)
        return True
    except BladAPI as blad:
        _log(f"   nie udało się zapisać wpisu: {blad}")
        if pliki:
            # Wpis z plikami padł — próbujemy jeszcze raz BEZ nich. Sprawozdanie bez
            # załącznika jest gorsze od sprawozdania z załącznikiem, ale nieporównanie
            # lepsze od pracy, po której nie ma żadnego śladu.
            _log("   próbuję zapisać samo sprawozdanie, bez załączników")
            try:
                klient.wpis(str(ticket_id), tresc + "\n\n_(załączników nie udało się wysłać)_")
                return True
            except BladAPI as drugi:
                _log(f"   to też się nie udało: {drugi}")
        return False


def _sprawdz_potwierdzone(klient: Klient, ticket_id: str, odp, pliki: list) -> None:
    """SF-38: ile plików SF POTWIERDZIŁ w odpowiedzi — a nie ile próbowaliśmy wysłać.

    „Załączam wynik" w logu mówiło, co worker ZAMIERZAŁ. Obserwacja „wpis bez załączników"
    z 24.09 nie dała się potem ani potwierdzić, ani obalić z samego logu. Od teraz log mówi,
    co serwer przyjął, a rozjazd trafia na sprawę notką zamiast zostać cichym sukcesem.
    Odpowiedź bez pola `attachments` (starszy SF, atrapa) → nie wiemy, więc nic nie twierdzimy.
    """
    if not isinstance(odp, dict) or "attachments" not in odp:
        return
    przyjete = len(odp.get("attachments") or [])
    _log(f"   SF potwierdził załączniki: {przyjete} z {len(pliki)}")
    if przyjete < len(pliki):
        nazwy = {Path(str(p)).name for p in pliki}
        doszly = {a.get("original_filename") for a in odp.get("attachments") or []}
        brak = ", ".join(sorted(nazwy - doszly)) or f"{len(pliki) - przyjete} plików"
        try:
            klient.wpis(ticket_id, f"**Załącznik NIE dołączony ({len(pliki) - przyjete} z "
                                   f"{len(pliki)}):** {brak}. Serwer przyjął wpis, ale nie te pliki — "
                                   f"leżą w katalogu wyników workera.")
        except BladAPI as blad:
            _log(f"   notka o brakujących załącznikach też nie przeszła: {blad}")


def _cel_wyniku(klient: Klient, zadanie: dict):
    """SF-38 pkt 4: `SPRAWA_WYNIKU: <uuid>` (+ opcjonalnie `ORGANIZACJA_WYNIKU: <uuid>`) w treści.

    Incydent 927: zadanie stało przy sprawie POMOCNICZEJ (Organizacja wykonawcy), a odbiór był na
    GŁÓWNEJ w Organizacji klienta — wynik doszedł, tylko nie tam, gdzie go szukano. Autor zadania
    wskazuje więc sprawę wyniku wprost, tą samą konwencją co `WYNIK: <plik>`.
    Oddaje `(klient_docelowy, ticket_id)` albo `None` (wynik tam, gdzie zadanie — jak dotąd).
    """
    import re
    tresc = zadanie.get("body_md") or ""
    sprawa = re.search(r"^\s*[-*]?\s*SPRAWA_WYNIKU\s*:\s*([0-9a-fA-F-]{36})\s*$", tresc, re.M)
    if not sprawa:
        return None
    org = re.search(r"^\s*[-*]?\s*ORGANIZACJA_WYNIKU\s*:\s*([0-9a-fA-F-]{36})\s*$", tresc, re.M)
    docelowy = klient.w_organizacji(org.group(1)) if org else klient
    return docelowy, sprawa.group(1)


def _sprawozdanie_na_cel(klient: Klient, zadanie: dict, tresc: str, pliki: list) -> bool | None:
    """Wynik na sprawę wskazaną w zadaniu + notka na sprawie zadania. `None` = brak wskazania.

    Gdy wskazana sprawa odmówi (brak dostępu klucza w tamtej Organizacji, zły numer), wynik NIE
    przepada: wraca na sprawę zadania z powodem odmowy — tak jak dotąd, plus zdanie „dlaczego tu".
    """
    cel = _cel_wyniku(klient, zadanie)
    if cel is None:
        return None
    docelowy, sprawa = cel
    _log(f"   wynik na wskazaną sprawę {sprawa}"
         + (f" (Organizacja {docelowy.organizacja})" if docelowy is not klient else ""))
    try:
        if pliki:
            odp = docelowy.wpis_z_plikami(sprawa, tresc, [str(p) for p in pliki])
            _sprawdz_potwierdzone(docelowy, sprawa, odp, pliki)
        else:
            odp = docelowy.wpis(sprawa, tresc)
    except BladAPI as blad:
        _log(f"   wskazana sprawa odmówiła ({blad}) — wynik zostaje przy sprawie zadania")
        return _zdaj_sprawozdanie(
            klient, zadanie,
            f"{tresc}\n\n_(Wynik miał trafić na sprawę `{sprawa}`, ale ta odmówiła: {blad}.)_",
            pliki=pliki)
    wpis_id = odp.get("id") if isinstance(odp, dict) else None
    if zadanie.get("ticket_id") and str(zadanie["ticket_id"]) != sprawa:
        try:
            klient.wpis(str(zadanie["ticket_id"]),
                        f"Wynik zadania `{zadanie.get('external_id') or zadanie.get('id')}` "
                        f"zapisany na wskazanej sprawie `{sprawa}`"
                        + (f" (wpis `{wpis_id}`)" if wpis_id else "")
                        + (f", {len(pliki)} załączników" if pliki else "") + ".")
        except BladAPI as blad:
            _log(f"   notka na sprawie zadania nie przeszła: {blad}")
    return True


def _sprawozdanie_do_komentarza(klient: Klient, zadanie: dict, tresc: str) -> bool:
    """Zadanie bez sprawy: wynik do komentarza zadania, z ostrzeżeniem. `False` = nie wyszło."""
    _log("   zadanie NIE MA sprawy — wynik idzie do komentarza zadania, nie na oś")
    try:
        klient.komentarz_zadania(str(zadanie.get("id")), f"{tresc}\n\n{OSTRZEZENIE_BEZ_SPRAWY}")
        return True
    except BladAPI as blad:
        _log(f"   nie udało się nawet zapisać komentarza zadania: {blad}")
        return False



def _moj_mail(klient: Klient) -> str | None:
    """E-mail konta, którym chodzi worker — do pomijania WŁASNYCH komentarzy.

    Pytamy `GET /me` raz i pamiętamy **na obiekcie klienta**, nie w zmiennej modułu. Pamięć
    modułowa przeżywa proces, więc w pakiecie testów jeden przypadek podawałby odpowiedź
    następnemu — a to jest ten rodzaj zależności między testami, który ujawnia się dopiero
    przy zmianie kolejności i wygląda wtedy na błąd w kodzie.

    Awaria tego zapytania nie może wywrócić pracy: najwyżej policzymy własne komentarze
    jako nierozpoznane, co jest brzydkie, ale niegroźne.
    """
    zapamietany = getattr(klient, "_sf_kit_moj_mail", None)
    if zapamietany is None:
        try:
            odpowiedz = klient.kim_jestem()
            zapamietany = ((odpowiedz.get("user") or {}).get("email")
                           or odpowiedz.get("email") or "")
        except Exception:                      # noqa: BLE001 — diagnostyka nie może blokować pracy
            zapamietany = ""
        try:
            klient._sf_kit_moj_mail = zapamietany
        except AttributeError:                 # atrapa bez __dict__ — trudno, zapytamy znowu
            pass
    return zapamietany or None


def _zajrzyj_do_komentarzy(klient: Klient, zid: str, *, po: datetime) -> "mod_reakcje.Reakcje":
    """Co człowiek powiedział od chwili `po`. Błąd odczytu = brak reakcji, nie awaria.

    Kanał reakcji jest dodatkiem do pracy, nie jej warunkiem: zadanie ma się wykonać także
    wtedy, gdy akurat nie da się pobrać komentarzy.
    """
    try:
        szczegoly = klient.zadanie(zid)
    except BladAPI as blad:
        _log(f"   nie udało się sprawdzić komentarzy: {blad}")
        return mod_reakcje.Reakcje()
    return mod_reakcje.rozpoznaj(
        szczegoly.get("comments") or [], po=po, autor_wlasny=_moj_mail(klient))

def obsluz_zadanie(klient: Klient, konf: Konfiguracja, zadanie: dict,
                   *, stan_prob: StanProb | None = None,
                   teraz: datetime | None = None,
                   katalog_skrzynki: Path | None = None,
                   puls_sf: PulsSF | None = None) -> str:
    """Jedno zadanie od początku do końca. Zwraca krótki opis wyniku (do logu)."""
    tytul = zadanie.get("title", "?")
    zid = str(zadanie.get("id"))
    _log(f"→ {zadanie.get('external_id')}: {tytul}")

    # 1. Czy jest co wykonywać. PRZED przyjęciem zadania — przyjęte i odrzucone zadanie
    #    zostawiałoby ślad „ktoś to wziął i oddał", którego nikt nie prosił.
    tresc = (zadanie.get("body_md") or "").strip()
    if not tresc:
        _zdaj_sprawozdanie(klient, zadanie,
                           wpis_odrzucenie(zadanie, "zadanie ma pustą treść (`body_md`)"))
        _odloz_do_czlowieka(klient, str(zadanie.get("id")))
        return "odrzucone: pusta treść"

    katalog, powod = katalog_zadania(zadanie, domyslny=konf.katalog_roboczy)
    if powod:
        _zdaj_sprawozdanie(klient, zadanie, wpis_odrzucenie(zadanie, powod))
        _odloz_do_czlowieka(klient, str(zadanie.get("id")))
        return f"odrzucone: {powod}"

    wykonawca = wybierz(konf.runtime)
    dostepny, czemu = wykonawca.dostepny()
    if not dostepny:
        # To NIE jest wina zadania — nie piszemy wpisu o odrzuceniu, bo zadanie jest w porządku.
        # Worker ma stanąć i powiedzieć człowiekowi, że jest źle skonfigurowany.
        raise SystemExit(f"Wykonawca „{konf.runtime}” nie jest gotowy: {czemu}")

    # 2. Przyjmij zadanie. Tu najczęściej pada 403 — i to jest moment, w którym worker ma
    #    powiedzieć wprost, czego brakuje, zamiast kręcić się w pętli.
    try:
        klient.ustaw_status(zid, "in_progress", wersja=zadanie.get("version"))
    except BrakUprawnienia as blad:
        raise SystemExit(
            f"Nie mogę przyjąć zadania: {blad}\n\n"
            f"Worker zatrzymuje się celowo — bez tego uprawnienia wykonałby pracę, której "
            f"nie da się zamknąć, a zadanie wyglądałoby na nietknięte.") from None
    except BladAPI as blad:
        _log(f"   nie udało się przyjąć zadania: {blad}")
        return f"pominięte: {blad}"

    # 3. Wykonaj. Wykonawca dostaje treść zadania W RAMCE — kim jest, gdzie pracuje, czego
    #    nie wolno i co ma oddać na końcu. Samo `body_md` było pisane przez człowieka do
    #    człowieka i nie mówi modelowi żadnej z tych rzeczy.
    # Znacznik startu — po nim poznamy, co w `outgoing/` jest wynikiem TEGO zadania, a co
    # zostało z poprzedniego. Bez tego pliki jednego klienta trafiłyby do sprawy drugiego.
    start = time.time()
    wziete_o = datetime.now(timezone.utc)

    # Telemetria (807 C2): cztery kroki — odbiór, wykonanie, sprawozdanie, zamknięcie.
    # Pierwszy idzie zawsze: „wziąłem i zaczynam" mówi, że worker żyje i że to on to wziął.
    # Wyłączona przy zadaniu BEZ SPRAWY: tam komentarz zadania jest jedynym miejscem, w którym
    # zostaje wynik, a telemetria dopisana obok przykryłaby właśnie jego.
    puls = Telemetria(klient, zid, krokow=4, wlaczona=bool(zadanie.get("ticket_id")))
    puls.krok(1, f"zadanie przyjęte, przygotowuję wykonanie przez `{wykonawca.nazwa}`")

    # 3a. PUNKT KONTROLNY: co człowiek powiedział, odkąd wziąłem zadanie (807 C1).
    #     Tutaj, a NIE w trakcie wywołania modelu: przerwanie go w połowie zostawiłoby
    #     katalog w stanie, którego nikt nie opisał.
    reakcje = _zajrzyj_do_komentarzy(klient, zid, po=wziete_o)
    if reakcje.przerwal:
        _zdaj_sprawozdanie(klient, zadanie, mod_reakcje.wpis_przerwania(
            zadanie, reakcje.przerwal, stan="po odbiorze, przed wykonaniem — nic nie zdążyło powstać"))
        _wroc_do_kolejki(klient, zid)
        return f"przerwane przez {reakcje.przerwal} (przed wykonaniem)"
    if reakcje.nierozpoznane:
        _log(f"   {reakcje.nierozpoznane} komentarzy, których nie rozumiem — pomijam")

    # 3b. SKRZYNKA WIADOMOŚCI (ADVERTPR-812 D) — W TYM SAMYM PUNKCIE KONTROLNYM.
    #
    # Ta sama droga, którą worker czyta komentarze, i to jest cała decyzja: jedno miejsce
    # w takcie, w którym zagląda po informacje od ludzi. Drugie miejsce znaczyłoby drugi
    # moment, w którym można przerwać pracę — a przerwanie w trakcie wywołania modelu
    # zostawia katalog w stanie, którego nikt nie opisał.
    #
    # KOLEJNOŚĆ: pokazujemy (doklejamy do polecenia) DOPIERO POTEM potwierdzamy odbiór.
    # Potwierdzenie przy samym odczycie znaczyłoby „odebrane" dla treści, która poszła
    # w powietrze razem z procesem — ta sama zasada, co przy bramce floty (`write` + `fsync`,
    # dopiero potem ack).
    #
    # Wiadomości NIE PRZERYWAJĄ zadania, nawet gdy ktoś napisze w nich „przerwij": poleceniom
    # służy kanał komentarzy pod zadaniem (807 C1), który ma na to jedno słowo i własne reguły.
    # Skrzynka niesie kontekst („przypisano Cię", „odpowiedź na boxa"), a mieszanie tych dwóch
    # znaczeń dałoby dwa kanały poleceń i żadnego pewnego.
    poczta = mod_skrzynka.pobierz(klient, limit=mod_skrzynka.LIMIT_TAKTU)
    instancja, generacja = mod_skrzynka.ta_instancja(konf.slug)
    if poczta.cos_jest and wykonawca.chce_ramke:
        # SF-86: dzierżawa PRZED doklejeniem do polecenia — druga sesja tego samego agenta nie
        # może dostać tej samej wiadomości do swojego zadania. Na czas zadania z zapasem.
        poczta = mod_skrzynka.zadzierzaw(klient, poczta, instancja=instancja,
                                         sekundy=konf.limit_zadania_s + 120)
        if poczta.u_innej_instancji:
            _log(f"   skrzynka: {len(poczta.u_innej_instancji)} wiadomości ma inna sesja "
                 f"(dzierżawa) — nie doklejam")
    elif poczta.cos_jest:
        # SF-86: ODMOWA ODBIORNIKA — wykonawca bez ramki nie może przyjąć kontekstu (polski
        # akapit w skrypcie powłoki to błąd składni). Do SF idzie `failed` z powodem: licznik
        # prób rośnie i czujka widzi, DLACZEGO wiadomość stoi — zamiast cichego `delivered`.
        mod_skrzynka.odmowa(
            klient, poczta, instancja=instancja, generacja=generacja,
            powod=f"wykonawca `{wykonawca.nazwa}` nie przyjmuje ramki — skrzynka nieprzekazana")
        _log(f"   skrzynka: {len(poczta.wiadomosci)} wiadomości zgłoszonych jako odmowa "
             f"odbiornika (wykonawca bez ramki)")
    if poczta.powod_braku:
        _log(f"   skrzynka niedostępna: {poczta.powod_braku}")
    elif poczta.cos_jest:
        _log(f"   skrzynka: {len(poczta.wiadomosci)} nowych"
             + (f", zalega {poczta.zalegle}" if poczta.zalegle else "")
             + (f", {poczta.ile_dalej} zostaje na potem" if poczta.ile_dalej else ""))
    if poczta.wygasle:
        _log(f"   skrzynka: {poczta.wygasle} po terminie ważności — nie wykonuję")

    _log(f"   wykonuję przez `{wykonawca.nazwa}` w {katalog} (limit {konf.limit_zadania_s} s)")
    # SF-38: gdzie worker SZUKA wyników — w logu przy starcie, żeby rozjazd katalogów
    # (mac: outgoing/, VPS: work/zadania/outgoing/) był widoczny od pierwszej linii zadania.
    _log(f"   wyniki zbieram z: {', '.join(str(Path(katalog) / k) for k in konf.katalogi_wynikow)}")
    puls.krok(2, f"wykonuję w katalogu roboczym (limit {konf.limit_zadania_s} s)")
    polecenie = (ramka.zbuduj(zadanie, slug=konf.slug, katalog=katalog)
                 if wykonawca.chce_ramke else tresc)
    if wykonawca.chce_ramke:
        # SF-38: kontekst sprawy PRZED startem — pliki do `inbox/<external_id>/`, opis i ostatnie
        # wpisy do ramki. Tylko dla wykonawców z ramką: powłoka dostaje skrypt, a blok po polsku
        # byłby dla niej błędem składni (ta sama zasada co przy uwagach i skrzynce niżej).
        pakiet = mod_kontekst.przygotuj(klient, zadanie, katalog_roboczy=katalog)
        if pakiet.tekst:
            _log(f"   kontekst sprawy: {len(pakiet.pliki)} plików w "
                 f"{pakiet.katalog}" + (f", {len(pakiet.pominiete)} pominiętych"
                                        if pakiet.pominiete else ""))
            for powod in pakiet.pominiete:
                _log(f"   nie pobrano — {powod}")
            polecenie += "\n\n" + pakiet.tekst
    if reakcje.uwagi and wykonawca.chce_ramke:
        # Uwagi doklejamy TYLKO do ramki. Powłoka wykonuje to, co dostaje, więc polski akapit
        # doklejony do skryptu jest dla niej błędem składni, a nie wskazówką.
        _log(f"   uwzględniam {len(reakcje.uwagi)} uwag(i) od człowieka")
        polecenie += mod_reakcje.opis_uwag(reakcje.uwagi)
    poczta_poszla = poczta.cos_jest and wykonawca.chce_ramke
    if poczta_poszla:
        # Też tylko do ramki, z tego samego powodu co uwagi. Wykonawca powłokowy dostaje
        # skrypt — akapit po polsku byłby dla niego błędem składni. Skutek uboczny jest
        # zamierzony: skoro treść NIE dotarła do agenta, odbioru też nie potwierdzamy.
        polecenie += "\n\n" + mod_skrzynka.opis(poczta)

    # SF-87: na czas wykonania puls do SF idzie z wątku co minutę — wykonawca blokuje, a bez
    # tego ekran floty pokazałby „brak sygnału” przy workerze, który właśnie pracuje.
    with (puls_sf.w_trakcie(zadanie) if puls_sf is not None else contextlib.nullcontext()):
        wynik = wykonawca.wykonaj(polecenie, katalog=katalog, limit_s=konf.limit_zadania_s)

    # POTWIERDZENIE ODBIORU DOPIERO TUTAJ — PO wywołaniu wykonawcy, nie przed nim.
    #
    # Pierwsza wersja potwierdzała zaraz po doklejeniu treści do polecenia i to było o jedną
    # szczelinę za wcześnie: proces ubity między ack a wywołaniem modelu zostawiał wiadomość
    # oznaczoną „odebrana", której nikt nigdy nie przeczytał — czyli dokładnie ten stan,
    # który ta sprawa likwiduje. Złapał to test kolejności, nie przegląd.
    #
    # Potwierdzamy TAKŻE gdy wykonanie się nie udało: treść dotarła do wykonawcy, a to jest
    # fakt, o którym mówi „odebrana". Niepowodzenie zadania ma własny ślad i własną drogę.
    if poczta_poszla:
        mod_skrzynka.potwierdz(klient, poczta, instancja=instancja, generacja=generacja)
        if katalog_skrzynki is not None:
            mod_skrzynka.zdejmij_z_kolejki(katalog_skrzynki, poczta)
        if poczta.niepotwierdzone:
            _log(f"   {len(poczta.niepotwierdzone)} wiadomości bez potwierdzenia odbioru "
                 f"— wrócą w następnym takcie")

    # 4. Sprawozdanie PRZED zmianą statusu — patrz zasada 3 w nagłówku.
    if not wynik.udalo_sie:
        powod = wynik.powod_niepowodzenia
        if stan_prob is None:
            _zdaj_sprawozdanie(klient, zadanie,
                               wpis_niepowodzenie(zadanie, powod, wykonawca=wykonawca.nazwa))
            _wroc_do_kolejki(klient, zid)
            return f"niepowodzenie: {powod[:120]}"

        poprzednie = int(stan_prob.proby.get(zid, {}).get("liczba", 0))
        numer = poprzednie + 1
        if numer >= 3:
            _zdaj_sprawozdanie(klient, zadanie, f"3 nieudane próby: {powod}")
            zmienione = {}
            try:
                zmienione = klient.ustaw_status(zid, "failed")
            except BladAPI as blad:
                _log(f"   nie udało się oznaczyć zadania jako failed: {blad}")
                zmienione = _wroc_do_kolejki(klient, zid)
            wersja = zmienione.get("version") if isinstance(zmienione, dict) else None
            stan_prob.niepowodzenie(zid, powod, version=wersja, teraz=teraz)
            return f"niepowodzenie po 3 próbach: {powod[:120]}"

        _zdaj_sprawozdanie(klient, zadanie,
                           wpis_niepowodzenie(zadanie, powod, wykonawca=wykonawca.nazwa))
        odlozone = _wroc_do_kolejki(klient, zid)
        wersja = odlozone.get("version") if isinstance(odlozone, dict) else None
        stan_prob.niepowodzenie(zid, powod, version=wersja, teraz=teraz)
        return f"niepowodzenie: {wynik.powod_niepowodzenia[:120]}"

    # 4b. WYNIK JAKO ZAŁĄCZNIK (v0.4, ADVERTPR-799). Ścieżka pliku na maszynie workera jest
    #     bezużyteczna dla każdego, kto tej maszyny nie ma — plik do kliknięcia w sprawie nie.
    zebrane = wyniki.zbierz(
        f"{tresc}\n{wynik.wyjscie}", katalog=katalog, od_czasu=start,
        katalogi_swiezych=konf.katalogi_wynikow)
    if zebrane.pliki:
        _log(f"   załączam wynik: {', '.join(p.name for p in zebrane.pliki)}")
    for powod in zebrane.pominiete:
        _log(f"   nie załączam — {powod}")

    # 4c. PUNKT KONTROLNY: człowiek mógł się odezwać W TRAKCIE wykonania (807 C1).
    #     „Przerwij" po fakcie NIE kasuje pracy — praca już jest i skasowanie jej byłoby
    #     gorsze niż zignorowanie polecenia. Znaczy tyle: nie zamykaj, oddaj do kolejki
    #     z opisem, żeby człowiek zobaczył wynik i sam zdecydował, co dalej.
    po_wykonaniu = _zajrzyj_do_komentarzy(klient, zid, po=wziete_o)
    uwagi_razem = reakcje.uwagi + po_wykonaniu.uwagi

    sprawozdanie = wpis_sukces(zadanie, wynik.wyjscie, wykonawca=wykonawca.nazwa)
    opis_uwag = mod_reakcje.opis_do_wpisu(uwagi_razem)
    if opis_uwag:
        sprawozdanie = f"{sprawozdanie}\n\n{opis_uwag}"
    opis_plikow = wyniki.opis_dla_wpisu(zebrane)
    if opis_plikow:
        sprawozdanie = f"{sprawozdanie}\n\n{opis_plikow}"
    if po_wykonaniu.przerwal:
        sprawozdanie = (f"{sprawozdanie}\n\n**{po_wykonaniu.przerwal} poprosił(a) o przerwanie "
                        f"w trakcie wykonania.** Praca była już zrobiona, więc jej nie kasuję — "
                        f"oddaję zadanie do kolejki zamiast je zamykać.")

    puls.krok(3, "wykonane, zdaję sprawozdanie na sprawie")
    # SF-38 pkt 4: wynik na sprawę wskazaną w zadaniu (`SPRAWA_WYNIKU:`), a bez wskazania — jak dotąd.
    zapisano = _sprawozdanie_na_cel(klient, zadanie, sprawozdanie, zebrane.pliki)
    if zapisano is None:
        zapisano = _zdaj_sprawozdanie(klient, zadanie, sprawozdanie, pliki=zebrane.pliki)
    wyniki.posprzataj(zebrane)
    if not zapisano:
        # Praca wykonana, sprawozdania nie ma. NIE zamykamy: zadanie zamknięte bez śladu
        # wygląda jak zrobione i nikt nie wie, co się stało.
        _wroc_do_kolejki(klient, zid)
        return "wykonane, ale bez sprawozdania — zadanie wróciło do kolejki"

    # 5. Zamknij — chyba że w trakcie padło „przerwij" (patrz 4c).
    if po_wykonaniu.przerwal:
        _wroc_do_kolejki(klient, zid)
        return f"wykonane i opisane, ale {po_wykonaniu.przerwal} przerwał(a) — wróciło do kolejki"

    # 4d. ZADANIE, KTÓRE OBIECAŁO PRODUKT I GO NIE ODDAŁO, NIE JEST ZROBIONE (ADVERTPR-777)
    # ════════════════════════════════════════════════════════════════════════════════════
    # Damian, 18.09: jedno zadanie zamknęło się jako zrobione z ZEROWYM produktem.
    #
    # Bramka jest WĄSKA i to jest jej sedno: nie sprawdzamy „czy powstały jakieś pliki", bo
    # zadanie typu „sprawdź X i opisz" słusznie nie produkuje żadnych — jego produktem jest
    # sprawozdanie i ono poszło (`zapisano` wyżej). Sprawdzamy węziej: **autor zadania napisał
    # `WYNIK: <plik>` i tego pliku nie ma.** Wtedy `completed` jest nieprawdą, niezależnie od
    # tego, jak dobrze wygląda wyjście wykonawcy.
    #
    # Dopiero od dziś da się to powiedzieć w SF: status `failed` wszedł do `TASK_STATUSES`
    # tą samą sprawą. Wcześniej jedynym wyjściem byłoby `on_hold` — czyli „czeka na człowieka",
    # co myli zadanie nietknięte z zadaniem, które padło.
    if zebrane.niedotrzymane:
        brakuje = ", ".join(zebrane.niedotrzymane)
        _log(f"   zadanie obiecało wynik, którego nie ma: {brakuje}")
        _zdaj_sprawozdanie(
            klient, zadanie,
            f"**Zadanie nie oddało obiecanego wyniku.** Treść wskazywała `WYNIK: {brakuje}`, "
            f"a pliku nie ma w katalogu roboczym po zakończeniu pracy.\n\n"
            f"Wykonawca zakończył się bez błędu, więc sprawozdanie z jego przebiegu jest wyżej — "
            f"ale zamknięcie tego jako zrobione byłoby nieprawdą. Zadanie oznaczam jako nieudane; "
            f"do decyzji człowieka, czy wynik miał inną nazwę, czy praca naprawdę nie powstała.")
        try:
            klient.ustaw_status(zid, "failed")
        except BladAPI as blad:
            # SF sprzed ADVERTPR-777 nie zna `failed`. Nie zamykamy wtedy jako `completed` —
            # zadanie wraca do kolejki, co jest gorsze, ale nie jest kłamstwem.
            _log(f"   nie mogę oznaczyć jako failed ({blad}) — oddaję do kolejki")
            _wroc_do_kolejki(klient, zid)
        return f"nieudane: brak obiecanego wyniku ({brakuje[:80]})"
    puls.krok(4, "zamykam zadanie")
    try:
        klient.ustaw_status(zid, "completed")
    except BladAPI as blad:
        _log(f"   praca zrobiona i opisana, ale nie mogę zamknąć zadania: {blad}")
        return "wykonane, niezamknięte"
    if stan_prob is not None:
        stan_prob.wyczysc(zid)
    return "zrobione"


def _wroc_do_kolejki(klient: Klient, zid: str) -> dict:
    """Odłóż zadanie z powrotem. Błąd tutaj tylko logujemy — praca i tak jest opisana."""
    try:
        wynik = klient.ustaw_status(zid, "queued")
        return wynik if isinstance(wynik, dict) else {}
    except BladAPI as blad:
        _log(f"   nie udało się oddać zadania do kolejki: {blad}")
        return {}


def _odloz_do_czlowieka(klient: Klient, zid: str) -> None:
    """Zadanie, którego NIE DA SIĘ wykonać — na `on_hold`, nie z powrotem do kolejki.

    ADVERTPR-850. Do dziś odrzucenie kończyło się zostawieniem zadania w `queued` i to była
    **pętla**: worker bierze pierwsze zadanie z kolejki, odrzuca je, zostawia w kolejce —
    i przy następnym takcie bierze DOKŁADNIE TO SAMO. Przy takcie minutowym (design Bita)
    znaczyłoby to wpis o odrzuceniu co minutę, bez końca, na tej samej sprawie.

    `on_hold`, bo to jedyny status w `TASK_STATUSES` (`queued`, `in_progress`, `on_hold`,
    `completed`), który mówi prawdę: zadanie czeka na człowieka. Sprawdzone w modelu SF —
    **`rejected` ani `failed` w enumie NIE MA**. `completed` byłoby kłamstwem: zadanie nie
    zostało wykonane, a metryki domknięć liczyłyby je jako zrobione.
    """
    try:
        klient.ustaw_status(zid, "on_hold")
    except BladAPI as blad:
        # Zadanie zostaje w kolejce i wróci — logujemy, bo wtedy pętla JEST możliwa
        # i człowiek ma wiedzieć, skąd się wzięła.
        _log(f"   nie udało się odłożyć zadania na on_hold: {blad} "
             f"— UWAGA: zadanie wróci w następnym takcie")


#: Ostatni powód braku skrzynki — logujemy ZMIANĘ, nie każdy takt. Przy 422 (klucz bez sluga)
#: log co 60 s przez dobę to 1440 identycznych linii, w których ginie wszystko inne.
_ostatni_powod_braku: str | None = None


#: Jedna instancja pulsu na agenta w procesie — licznik `nr_sekw` musi rosnąć przez cały proces,
#: a nie zaczynać się od zera w każdym takcie (SF odrzuciłby wtedy każdy meldunek po pierwszym).
_pulsy: dict[str, PulsSF] = {}


def _puls_dla(klient: Klient, konf: Konfiguracja) -> PulsSF:
    puls = _pulsy.get(konf.slug)
    if puls is None:
        puls = _pulsy[konf.slug] = PulsSF(klient, konf.slug, loguj=_log)
    else:
        # Nowy obiekt klienta (np. po rotacji klucza) — ten sam proces, więc ta sama generacja
        # i licznik idzie DALEJ. Nowy `PulsSF` zacząłby od `nr_sekw` 1 i SF odrzucałby każdy
        # meldunek jako nieaktualny aż do restartu procesu.
        puls._klient = klient
    return puls


def _przyjmij_skrzynke(klient: Klient, katalog: Path, slug: str = "") -> None:
    """SF-86 etap 3: skrzynka w KAŻDYM takcie, nie tylko przy zadaniu. Nigdy nie przerywa taktu."""
    global _ostatni_powod_braku
    try:
        przyjete = mod_skrzynka.przyjmij(klient, katalog, slug=slug)
    except Exception as blad:       # noqa: BLE001 — dysk pełny, brak praw: takt idzie dalej
        przyjete = mod_skrzynka.Odebrane(powod_braku=f"{type(blad).__name__}: {blad}")
    if przyjete.powod_braku:
        if przyjete.powod_braku != _ostatni_powod_braku:
            _log(f"skrzynka niedostępna: {przyjete.powod_braku}")
        _ostatni_powod_braku = przyjete.powod_braku
        return
    _ostatni_powod_braku = None
    if przyjete.wiadomosci:
        _log(f"skrzynka: przyjęto {len(przyjete.wiadomosci)} do kolejki ({katalog}) — "
             f"odbiór przy najbliższym zadaniu")
    if przyjete.alarmy:
        _log(f"skrzynka: {przyjete.alarmy} alarm(ów) Iris (pilne / eskalacja)")


def _zadania_sprawy(klient: Klient, zadanie: dict):
    """Zadania sprawy kandydata → (lista|None, błąd|None) dla `kolejka.pierwsze_do_wziecia` (jak w `nastepne`)."""
    try:
        # SF-755: tylko zadania z kodami zależności w tytule, nie cała lista sprawy co takt.
        wynik = kolejka.zadania_z_kodami(klient, str(zadanie.get("ticket_id")), zadanie)
    except BladAPI as blad:
        return None, str(blad)
    if not wynik.get("kompletne", True):
        return None, f"lista zadań sprawy niekompletna ({len(wynik.get('zadania') or [])} z {wynik.get('razem')})"
    return wynik.get("zadania") or [], None


#: ADVERTPR-1782: komentarze zadania (notka „czeka na”) — pamięć na takty workera, żeby kontrola notki nie dokładała
#: żądania co takt (SF-755). Wstrzymanie zdjęte nowym komentarzem worker zobaczy najpóźniej po tym czasie.
KOMENTARZE_WAZNE_S = 60   # 0.25.35 (bramka f0f7a476): 300 s przeoczało świeże wstrzymanie
_KOMENTARZE: dict[str, tuple[float, list]] = {}


def _komentarze(klient: Klient, zadanie: dict) -> list:
    import time as _time
    klucz = f"{zadanie.get('id')}|{zadanie.get('version')}"
    teraz = _time.monotonic()
    pamiec = _KOMENTARZE.get(klucz)
    if pamiec and teraz - pamiec[0] < KOMENTARZE_WAZNE_S:
        return pamiec[1]
    czytaj = getattr(klient, "zadanie", None)
    lista = kolejka.komentarze_z_odpowiedzi(czytaj(str(zadanie["id"]))) if callable(czytaj) else []
    _KOMENTARZE[klucz] = (teraz, lista)
    return lista


#: Ostatni zalogowany powód pominięcia per zadanie — demon pyta co takt, a ten sam powód w logu co minutę
#: zagłuszyłby resztę. Logujemy nowe pominięcie i ZMIANĘ powodu (np. „W4 (queued)” → „W4 (in_progress)”).
_ZALOGOWANE_POMINIECIA: dict[str, str] = {}


def _loguj_pominiete(pominiete: list[tuple[dict, str]]) -> None:
    for z, powod in pominiete:
        klucz = str(z.get("id") or z.get("external_id") or "")
        if _ZALOGOWANE_POMINIECIA.get(klucz) != powod:
            _ZALOGOWANE_POMINIECIA[klucz] = powod
            _log(f"pomijam {z.get('external_id') or klucz}: {powod} — nie biorę")


def przebieg(klient: Klient, konf: Konfiguracja, *, plik_stanu=None,
             teraz: datetime | None = None) -> int:
    """Jeden przebieg: weź NAJWYŻEJ JEDNO zadanie.

    Zwraca liczbę obsłużonych zadań (0 albo 1) albo **-1**, gdy nie udało się nawet pobrać
    kolejki. Trzecia wartość jest tu po to, żeby `--once` mógł zakończyć się kodem błędu:
    „nie miałem co robić" i „nie dodzwoniłem się do SF" to dwie różne rzeczy, a proces, który
    na obie odpowiada zerem, nie nadaje się do niczyjego nadzoru (cron, launchd, systemd).
    """
    try:
        # Bierzemy JEDNO zadanie na przebieg, ale kandydatów potrzeba kilku: pierwszy z brzegu
        # może być odłożony backoffem. Stąd `ile_najwyzej=KANDYDATOW`, a nie `1` (jak do v0.5.5)
        # i nie brak limitu — bez limitu każdy takt przeglądałby CAŁĄ kolejkę do `total`, czyli
        # przy 518 zadaniach trzy żądania zamiast jednego, co takt, u każdego agenta floty.
        # Dwudziestu kandydatów starczy: tylu zadań naraz jeden agent nie ma odłożonych.
        wynik = klient.moje_zadania(slug=konf.slug, ile_najwyzej=KANDYDATOW)
    except ZlyKlucz as blad:
        raise SystemExit(f"Klucz przestał działać: {blad}") from None
    except BladAPI as blad:
        _log(f"nie mogę pobrać zadań: {blad}")
        return -1

    if plik_stanu is None:
        from .config import sciezka as sciezka_konfiguracji
        plik_stanu = sciezka_konfiguracji().with_name("state.json")
    katalog_skrzynki = Path(plik_stanu).with_name(f"skrzynka-{konf.slug}")
    _przyjmij_skrzynke(klient, katalog_skrzynki, konf.slug)
    puls_sf = _puls_dla(klient, konf)

    if not wynik:
        if wynik.urwane:
            # Cisza z powodu bezpiecznika wygląda jak cisza z powodu braku pracy. Mówimy
            # o tym wprost, bo to jedyny moment, w którym da się to zauważyć.
            _log(f"brak moich zadań w przejrzanych {wynik.przejrzano} z {wynik.wszystkich} "
                 f"pozycji kolejki — przeglądanie urwał bezpiecznik stron")
        puls_sf.melduj("bezczynny", przyczyna="brak zadań w kolejce")
        return 0
    stan = StanProb(plik_stanu)
    gotowe = [z for z in wynik.zadania if stan.gotowe(z, teraz=teraz)]
    # ADVERTPR-1790 (jak `nastepne`, jedna definicja): instant-urgent → tor agenta → reszta. Tor z floty SF albo
    # z ustawienia `tory` (`statki_floty.tory_agenta`, pamięć 5 min — demon nie pyta SF o flotę co takt).
    tory_, _ = mod_statki_floty.tory_agenta([(getattr(klient, "organizacja", "") or "", klient)], konf.slug,
                                            getattr(konf, "tory", "") or "", pamiec=True)
    gotowe = kolejka.najpierw_tory(gotowe, tory_)
    if not gotowe:
        puls_sf.melduj("bezczynny", przyczyna="zadania odłożone do ponowienia")
        return 0
    # Uwaga watchera (bramka 99baeb5, 14.12): demon brał pierwsze gotowe zadanie bez bramki startu (ADVERTPR-1615)
    # i bez zależności (SF-637) — to samo sprawdzanie co `nastepne`, leniwie (do pierwszego do wzięcia).
    zadanie, pominiete = kolejka.pierwsze_do_wziecia(gotowe, lambda z: _zadania_sprawy(klient, z),
                                                     lambda z: _komentarze(klient, z),
                                                     blokery=kolejka.blokery_klientem(klient),
                                                     martwe=kolejka.martwe_klientem(klient,
                                                                                    **kolejka.progi_martwych(konf)))
    _loguj_pominiete(pominiete)
    if zadanie is None:
        # SF-771: martwe liczymy osobno — „czeka” przy sprawie rozwiązanej wprowadza w błąd.
        martwych = sum(1 for _, p in pominiete if kolejka.czy_martwy_powod(p))
        puls_sf.melduj("bezczynny", przyczyna=f"{len(pominiete)} w kolejce czeka (bramka startu albo zależności"
                                              f"{f'; martwe: {martwych} — do koordynatora' if martwych else ''})")
        return 0
    _log(f"   wynik: {obsluz_zadanie(klient, konf, zadanie, stan_prob=stan, teraz=teraz, katalog_skrzynki=katalog_skrzynki, puls_sf=puls_sf)}")
    return 1


#: Ile najwyżej czekamy między próbami, gdy SalesForge nie odpowiada. Kwadrans: dłuższe
#: milczenie i tak wymaga człowieka, a krótsze nie odciąża serwera, który właśnie ma awarię.
MAX_ODSTEP_AWARII_S = 900


def odstep_po_awarii(odstep_bazowy: int, nieudanych: int) -> int:
    """Ile czekać po `nieudanych` nieudanych próbach pobrania kolejki.

    PO CO WYCOFYWANIE
    ═════════════════
    Bez niego worker pyta co minutę niezależnie od tego, czy serwer ma chwilową czkawkę, czy
    leży od trzech godzin. Przy kilku agentach na jednej instalacji daje to stały ostrzał
    maszyny, która właśnie ma awarię — czyli dokładnie wtedy, gdy najmniej go potrzebuje.
    README mówił o zwiększaniu odstępu (30 s, 60 s, 120 s) jako o instrukcji dla człowieka
    wołającego API ręcznie; worker sam tego nie robił.

    Podwajanie od odstępu bazowego, z sufitem. `nieudanych=0` (czyli po udanej próbie) wraca
    do odstępu bazowego natychmiast — awaria, która minęła, nie ma prawa spowalniać pracy
    przez następne pół godziny.
    """
    if nieudanych <= 0:
        return odstep_bazowy
    # Wykładniczo, ale bez wchodzenia w astronomiczne liczby przy długiej awarii: sufit
    # obcina to zanim `2 ** nieudanych` zacznie cokolwiek znaczyć.
    return min(odstep_bazowy * (2 ** min(nieudanych, 10)), MAX_ODSTEP_AWARII_S)


#: Jak często worker pyta o ważność własnego klucza. Raz na dobę: termin nie zmienia się
#: częściej, a pytanie co przebieg to jedno żądanie na minutę za informację, która i tak
#: będzie ta sama.
ODSTEP_SPRAWDZENIA_KLUCZA_S = 24 * 3600


def ostrzez_o_kluczu(klient: Klient, *, teraz: datetime | None = None) -> str | None:
    """Powiedz w dzienniku, że klucz zaraz wygaśnie — i zwróć to zdanie (albo `None`).

    ADVERTPR-779. Bez tego wygaśnięcie klucza wygląda z zewnątrz jak awaria SalesForge:
    worker przestaje brać zadania, w dzienniku stoi odmowa serwera, a człowiek szuka usterki
    w kodzie. Ostrzeżenie zamienia awarię w termin, o którym wiadomo z wyprzedzeniem.

    FAIL-SOFT: to jest informacja, nie warunek pracy. Każdy błąd po drodze (brak sieci,
    zmieniony kształt `GET /me`, klucz bez prawa do tej trasy) kończy się ciszą, a nie
    zatrzymaniem workera — zatrzymać go ma dopiero SF, gdy naprawdę odmówi.
    """
    try:
        # `klient.kim_jestem()`, NIE `klient.me()`. Do 19.09 stało tu `me()`, którego `Klient`
        # nigdy nie miał — atrapa w teście miała, więc jedenaście testów było zielonych, a na
        # prawdziwym kliencie `AttributeError` wpadał w to `except` i ostrzeżenie NIE POSZŁO
        # ani razu. Fail-soft połknął literówkę; test niżej pilnuje, że nazwa istnieje naprawdę.
        toz = mod_tozsamosc.z_odpowiedzi(klient.kim_jestem())
    except Exception:
        return None
    zdanie = mod_tozsamosc.ostrzezenie_o_waznosci(toz, teraz=teraz)
    if zdanie:
        _log(zdanie)
    return zdanie


def zadbaj_o_klucz(klient: Klient, *, teraz: datetime | None = None,
                   zapis=None) -> str | None:
    """Odnów klucz, jeśli SF na to pozwala; jeśli nie — ostrzeż. Zwraca zdanie albo `None`.

    ADVERTPR-779 zakres B. Kolejność jest treścią: najpierw PRÓBUJEMY odnowić, a dopiero gdy
    się nie da, mówimy człowiekowi, że musi wejść. Odwrotna kolejność (ostrzegaj, odnawiaj
    tylko gdy wiemy, że wolno) wymagałaby liczenia okna i uprawnień po stronie Kitu — czyli
    drugiej kopii reguły, która rozjedzie się z pierwszą przy pierwszej poprawce.

    Poza oknem T-7 SF odmawia (409) i to jest normalny, oczekiwany stan — wtedy nie mówimy
    nic. Dopiero ostrzeżenie o ważności ma prawo się odezwać i ono decyduje, kiedy.

    FAIL-SOFT jak przy ostrzeganiu: brak sieci albo zmieniony kształt odpowiedzi kończy się
    ciszą. Worker ma pracować dopóki SF go wpuszcza.
    """
    try:
        # `zapis` wstrzykiwany z tego samego powodu, co wysyłka powiadomień w zakresie C: test
        # ma sprawdzać DECYZJĘ (odnawiać czy ostrzegać), nie zapisywać sekretu do prawdziwego
        # pęku kluczy. Pierwsza wersja tego testu zapisała „sk_live_nowy" do realnego magazynu
        # na tej maszynie — atrapa kończyła się o jeden krok za wcześnie.
        wynik = mod_rotacja.rotuj(klient, zapis=zapis)
    except Exception:                      # noqa: BLE001 — informacja, nie warunek pracy
        return ostrzez_o_kluczu(klient, teraz=teraz)

    if wynik.odnowiony:
        _log(wynik.zdanie)
        return wynik.zdanie

    # Nieudane odnowienie nie jest samo w sobie wiadomością: „za wcześnie" słyszymy codziennie
    # przez pierwsze trzy tygodnie życia klucza. Mówimy o nim TYLKO wtedy, gdy termin jest już
    # blisko — czyli wtedy, gdy ostrzeżenie o ważności i tak ma coś do powiedzenia.
    zdanie = ostrzez_o_kluczu(klient, teraz=teraz)
    if zdanie:
        _log(f"   samoodnowienie nie doszło do skutku: {wynik.zdanie}")
    return zdanie


def uruchom(klient: Klient, konf: Konfiguracja, *, raz: bool = False) -> int:
    """Pętla workera. `raz=True` robi jeden przebieg i kończy."""
    _log(f"worker startuje: agent „{konf.slug}”, wykonawca `{konf.runtime}`, "
         f"odstęp {konf.odstep_s} s, {konf.adres}")
    # Przy starcie, zanim cokolwiek weźmiemy: jeśli klucz dożywa ostatnich dni, człowiek ma
    # się o tym dowiedzieć z pierwszych linii dziennika, a nie z odmowy za tydzień.
    zadbaj_o_klucz(klient)
    # Tętno pod nazwą NA TEJ MASZYNIE — tak samo nazywa się usługa, a czujka łączy jedno
    # z drugim (`worker-heartbeat.sh <nazwa>` → `sf-kit-worker@<nazwa>`). Slug z SF bywa inny.
    nazwa = magazyn_klucza.nazwa_lokalna(konf.slug)
    if raz:
        return 0 if przebieg(klient, konf) >= 0 else 1

    ostatnie_sprawdzenie = time.monotonic()
    nieudanych = 0
    while True:
        if time.monotonic() - ostatnie_sprawdzenie >= ODSTEP_SPRAWDZENIA_KLUCZA_S:
            zadbaj_o_klucz(klient)
            ostatnie_sprawdzenie = time.monotonic()
        # Przebieg potrafi trwać dłużej niż próg martwoty (zadanie ma własny limit), a tętna
        # w trakcie wykonania nie odświeżamy. Mówimy więc czujce WPROST, do kiedy ten stan
        # jest legalny — inaczej restartowałaby workera w połowie pracy modelu.
        usluga.zapisz_tetno(slug=nazwa, stan="pracuję",
                            wazne_przez_s=konf.limit_zadania_s + usluga.PROG_MARTWOTY_S)
        wynik = przebieg(klient, konf)
        if wynik < 0:
            nieudanych += 1
            odstep = odstep_po_awarii(konf.odstep_s, nieudanych)
            # Mówimy o tym w dzienniku, bo worker, który nagle pyta co kwadrans zamiast co
            # minutę, wygląda z zewnątrz na zepsuty. Tu widać, że to decyzja, nie usterka.
            _log(f"   nie mogę pobrać kolejki ({nieudanych}. raz z rzędu) — "
                 f"następna próba za {odstep} s")
        else:
            if nieudanych:
                _log(f"   połączenie wróciło po {nieudanych} nieudanych próbach — "
                     f"odstęp z powrotem {konf.odstep_s} s")
            nieudanych = 0
            odstep = konf.odstep_s
        # ADVERTPR-960: automatyczna aktualizacja MIĘDZY zadaniami, nigdy w trakcie — i tylko
        # gdy przed chwilą doszło do SF (`wynik >= 0`): bez łączności sprawdzenie i takby nie
        # przeszło. Worker kończy się kodem restartu, który wstawia systemd (`Restart=always`)
        # albo launchd (`KeepAlive`) — nowy proces startuje już na nowym kodzie, bo podmiana
        # pod działającym procesem psułaby importy (ta sama zasada co ręczny restart po 0.13.2).
        if wynik >= 0:
            kod_restartu = mod_aktualizacje.auto_patch(klient, konf, mow=_log)
            if kod_restartu is not None:
                _log(f"auto_update: kod podmieniony, kończę się kodem {kod_restartu} — "
                     f"wstawia mnie usługa, wstanę na nowej wersji")
                usluga.zapisz_tetno(slug=nazwa, stan="restart po aktualizacji Kitu",
                                    wazne_przez_s=odstep + usluga.PROG_MARTWOTY_S)
                raise SystemExit(kod_restartu)
        usluga.zapisz_tetno(slug=nazwa, stan=f"czekam {odstep} s",
                            wazne_przez_s=odstep + usluga.PROG_MARTWOTY_S)
        time.sleep(odstep)

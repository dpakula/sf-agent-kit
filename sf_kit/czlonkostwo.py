"""Członkostwo w Organizacji SF: dodanie konta, które już jest (`czlonek --dodaj`), i zaproszenie nowego adresu (`zapros`).

Luka z 23.12.2026 (ADVERTPR-1601): koordynatorka dodawała członków biblioteką `sf_add_member` (curl), bo Kit tego nie
umiał — Michał czekał wtedy 10 h. Trasy SF (`app/modules/auth/users_router.py`):

- `POST /super-admin/tenants/{uuid}/members` `{email, role}` — konto MUSI istnieć (404), idempotentne (już członek →
  200 z `created=false`, rola zaktualizowana). Domyślna rola SF to `admin` — Kit zawsze wysyła rolę jawnie.
- `POST /super-admin/tenants/{uuid}/invitations` `{email, role}` — nowy adres: zaproszenie e-mailem, konto powstaje
  przy przyjęciu. 409 = już członek albo zaproszenie w toku, 429 = dzienny limit zaproszeń.
- `GET /super-admin/tenants` — wszystkie Organizacje (slug → uuid), bo koordynator nie musi być członkiem docelowej.
- `GET /super-admin/tenants/{uuid}/members` — skład PRZED `--dodaj` (0.25.40, uwaga watchera a71ca818): SF przy
  istniejącym członku USTAWIA rolę z żądania, więc „dodaj dla pewności” bez `--rola` zdegradowałby admina do `user`.

Roli `owner` tędy nie ma (SF: tylko transfer-ownership, roles-canon A3) — Kit odmawia, zanim cokolwiek wyśle.

KLUCZ: wyłącznie super-klucz koordynatora, nigdy klucz z argumentu wiersza poleceń ani z logu. Kolejność:
zmienna `SF_KIT_SUPER_KEY` (albo `SF_SUPER_KEY`, zgodnie z biblioteką koordynatorki) → pęk kluczy macOS:
usługa `sf-agent-kit` / konto `<agent>-super`, potem usługa `<agent>-sf-api-key` / konto `<agent>` (konwencja floty).
Wartość czyta `security … -w` ze standardowego wyjścia — klucz nie trafia do argumentów procesu. Dziennik audytu Kita
zapisuje metodę i ścieżkę (z uuid Organizacji) i kod odpowiedzi — bez nagłówków i bez e-maila.

@version 1.4.0 (26.12.2026, Kit 0.25.45 — `zapros --lista/--ponow`, ślad `--sprawa`, `--sucho`; id liczbowe Org)
@author  ireneusz@localhost on claude-opus-5-5
"""
from __future__ import annotations

import os
import re
import subprocess

from . import klucz as magazyn_klucza

#: Role, które koordynator nadaje tymi trasami. `owner` — tylko przekazanie własności w SF.
ROLE = ("user", "admin", "coordinator")
ROLA_DOMYSLNA = "user"

ZMIENNE_KLUCZA = ("SF_KIT_SUPER_KEY", "SF_SUPER_KEY")

_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Odmowa(Exception):
    """Kit nic nie wysłał: zły profil, brak super-klucza, zła rola, adres albo nieznana Organizacja."""


def sprawdz_email(email: str) -> str:
    e = (email or "").strip()
    if not _EMAIL.match(e):
        raise Odmowa(f"„{email}” nie wygląda na adres e-mail — członkostwo i zaproszenie idą po adresie konta.")
    return e


def sprawdz_role(rola: str | None) -> str:
    r = (rola or ROLA_DOMYSLNA).strip().lower()
    if r == "owner":
        raise Odmowa("roli owner nie nadaje się członkostwem ani zaproszeniem — tylko przekazanie własności w SF "
                     "(roles-canon A3).")
    if r not in ROLE:
        raise Odmowa(f"rola „{rola}” nieznana — dozwolone: {' | '.join(ROLE)}.")
    return r


def kandydaci_peku(konto: str) -> list[tuple[str, str]]:
    """Wpisy pęku kluczy macOS (usługa, konto), w których może leżeć super-klucz tego agenta — w kolejności prób."""
    return [(magazyn_klucza.USLUGA, f"{konto}-super"), (f"{konto}-sf-api-key", konto)]


def _z_peku(usluga: str, konto: str) -> str | None:
    wynik = subprocess.run(["security", "find-generic-password", "-s", usluga, "-a", konto, "-w"],
                           text=True, stdin=subprocess.DEVNULL, capture_output=True)
    return (wynik.stdout.strip() or None) if wynik.returncode == 0 else None


def super_klucz(*, srodowisko=None, czytaj_pek=None) -> tuple[str, str]:
    """`(klucz, skąd)` — `skąd` to opis źródła BEZ wartości (do komunikatu). Brak klucza → `Odmowa`."""
    env = os.environ if srodowisko is None else srodowisko
    for zm in ZMIENNE_KLUCZA:
        if (env.get(zm) or "").strip():
            return env[zm].strip(), f"zmienna {zm}"
    proby: list[str] = []
    pek_dostepny = magazyn_klucza.czy_macos() and not env.get("SF_KIT_BEZ_PEKU")
    if pek_dostepny or czytaj_pek is not None:
        czytaj = czytaj_pek or _z_peku
        for usluga, konto in kandydaci_peku(magazyn_klucza.konto_w_peku()):
            proby.append(f"pęk „{usluga}” / „{konto}”")
            kl = czytaj(usluga, konto)
            if kl:
                return kl, f"pęk kluczy („{usluga}” / „{konto}”)"
    gdzie = "; ".join(proby) if proby else "pęk kluczy niedostępny na tym systemie"
    raise Odmowa("brak super-klucza koordynatora. Szukałem: zmienne " + ", ".join(ZMIENNE_KLUCZA) + f"; {gdzie}. "
                 "Klucz `super_admin` zapisz w pęku (nie podawaj go w poleceniu) albo przekaż zmienną środowiskową.")


def organizacja(klient, wskazanie: str) -> tuple[str, str, int | None]:
    """`(uuid, slug, id)` Organizacji ze sluga albo uuid — `GET /super-admin/tenants` (koordynator nie musi być członkiem).
    `id` (liczba, `Tenant.id`) potrzebują trasy `/tenants/{id}/invitations…` (lista, ponowienie); `None` = nieznane."""
    w = (wskazanie or "").strip()
    if not w:
        raise Odmowa("podaj Organizację jawnie: `sf-kit --org <slug|uuid> czlonek --dodaj …` (zasada 1).")
    lista = klient.organizacje_superadmina()
    for t in lista:
        if str(t.get("uuid")) == w.lower() or t.get("slug") == w:
            ident = t.get("id")
            return str(t["uuid"]), str(t.get("slug") or w), (int(ident) if isinstance(ident, int) else None)
    if _UUID.match(w):
        return w.lower(), w, None
    podobne = [str(t.get("slug")) for t in lista if w.lower() in str(t.get("slug") or "").lower()][:5]
    raise Odmowa(f"nie ma Organizacji „{w}”." + (f" Może: {', '.join(podobne)}?" if podobne else ""))


def plan_dodania(sklad: list[dict], email: str, rola_jawna: str | None) -> tuple[str | None, str]:
    """Co wysłać na `/members`, zanim cokolwiek wyjdzie: `(rola, "")` = wyślij; `(None, komunikat)` = nic nie wysyłaj.

    - aktywny członek bez `--rola` → nic (SF nadpisałby rolę domyślną `user` — degradacja admina);
    - właściciel → odmowa zawsze (rolę ownera zmienia tylko przekazanie własności, SF i tak odda 409);
    - wyłączone członkostwo bez `--rola` → przywrócenie z DAWNĄ rolą;
    - brak w składzie → `--rola` albo `user`."""
    # 0.25.41 (watcher 3ffc9b00): każda Organizacja ma właściciela — pusty skład albo wiersze bez `user_email`/`role`
    # to nieudany odczyt, nie „nowa osoba” (inaczej wraca degradacja do `user`).
    # 0.25.42 (watcher a2362ad1): konto z samym telefonem ma `user_email: null` + `telefon_maska` — takiego wiersza nie
    # da się pomylić z adresem e-mail, więc go pomijamy zamiast blokować całą Organizację; bez właściciela = błąd odczytu.
    jest_wlasciciel = any(c.get("role") == "owner" for c in sklad or [])     # 0.25.43: także konto „tylko telefon”
    sklad = [c for c in sklad or [] if c.get("user_email") or not c.get("telefon_maska")]
    if not all(c.get("user_email") and c.get("role") for c in sklad) or not jest_wlasciciel:
        raise Odmowa("SF oddał pusty albo niepełny skład Organizacji (brak `user_email`/`role` albo właściciela) — "
                     "nie wiem, czy to nowa osoba, więc nic nie wysłałem.")
    e = email.strip().lower()
    czlonek = next((c for c in sklad if str(c.get("user_email") or "").strip().lower() == e), None)
    if czlonek is None:
        return (rola_jawna or ROLA_DOMYSLNA), ""
    rola_teraz = str(czlonek.get("role") or "")
    if rola_teraz == "owner":
        return None, (f"{email} jest WŁAŚCICIELEM tej Organizacji — jego roli nie zmienia się członkostwem, tylko "
                      "przekazaniem własności w SF. Nic nie wysłałem.")
    if czlonek.get("is_active", True):
        if rola_jawna is None:
            return None, (f"{email} już jest aktywnym członkiem (rola {rola_teraz}) — nic nie zmieniłem. "
                          f"Zmiana roli: dodaj `--rola user|admin|coordinator`.")
        if rola_jawna == rola_teraz:
            return None, f"{email} już jest aktywnym członkiem z rolą {rola_teraz} — nic do zmiany."
        return rola_jawna, ""
    return (rola_jawna or rola_teraz or ROLA_DOMYSLNA), ""


def uuid_organizacji(klient, wskazanie: str) -> tuple[str, str]:
    """`(uuid, slug)` — zgodność z 0.25.39–44; `organizacja()` oddaje też id liczbowe."""
    uuid, slug, _ = organizacja(klient, wskazanie)
    return uuid, slug


def linie_zaproszen(zaproszenia: list[dict]) -> list[str]:
    """`zapros --lista`: id · e-mail (albo maska telefonu) · rola · status wysyłki · ważne do."""
    if not zaproszenia:
        return ["(brak zaproszeń w toku)"]
    wynik = []
    for z in zaproszenia:
        stan = (z.get("zaproszenie") or {}).get("status") or "—"
        kto = z.get("email") or z.get("telefon_maska") or "?"
        wynik.append(f"{z.get('id')}\t{kto}\t{z.get('role')}\t{stan}\tważne do {z.get('expires_at')}")
    return wynik


def tresc_sladu(*, operacja: str, email: str, slug: str, rola: str | None, wynik: str) -> str:
    """Wpis `internal` na `--sprawa`: co zmieniono w członkostwie. Bez klucza i bez danych spoza operacji."""
    return (f"**Członkostwo (sf-kit, koordynator): {operacja}** · Organizacja `{slug}`\n\n"
            f"- kto: {email}\n" + (f"- rola: {rola}\n" if rola else "") + f"- wynik: {wynik}\n")


def rola_teraz(sklad: list[dict], email: str) -> str | None:
    """Obecna rola osoby w składzie („wyłączony” przy nieaktywnym członkostwie) albo `None`."""
    e = (email or "").strip().lower()
    for c in sklad or []:
        if str(c.get("user_email") or "").strip().lower() == e:
            return str(c.get("role") or "?") + ("" if c.get("is_active", True) else ", wyłączony")
    return None


def opis_dodania(wynik: dict) -> str:
    stan = "dodany" if wynik.get("created") else "członkostwo przywrócone albo rola zmieniona"
    return (f"{wynik.get('user_email')} → {wynik.get('tenant_slug')}: {stan} (rola {wynik.get('role')}, "
            f"aktywny: {'tak' if wynik.get('is_active') else 'nie'})")


def opis_zaproszenia(wynik: dict, slug: str) -> str:
    return (f"zaproszenie {wynik.get('id')} → {wynik.get('email')} do {slug} (rola {wynik.get('role')}, "
            f"ważne do {wynik.get('expires_at')}). Konto powstanie, gdy adresat przyjmie zaproszenie z maila.")

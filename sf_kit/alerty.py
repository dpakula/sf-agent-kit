"""Alert z eskalacją jednym poleceniem: `sf-kit alert` (SF-607 etap 1).

v1.1.1 (30.12.2026) - APro Agents / ireneusz-localhost · bramka 6c958356: skrócenie treści jawne, nie po cichu
v1.1.0 (30.12.2026) - APro Agents / ireneusz-localhost · ADVERTPR-1601 (alert urgent klienta 30.12 13:02 przepadł: 422)
v1.0.0 (11.12.2026) - APro Agents / borys-sf · kickoff Agaty 11.12 12:18 (zadanie 554911f2), odprawa 1608

PO CO
═════
Inwentaryzacja czujek (SF-607, wpis 0934b4c6): 15 czujek floty alarmuje czterema drogami (mail na jeden adres,
Telegram, wpis w SF, sam dziennik), do koordynatora dochodzą 4, a dwie z nich gubiły alarm, bo z crona `sf-kit`
nie miał klucza. SF od SF-598 ma jedną drogę dla każdej Organizacji: `POST /api/v1/console/alerty` — blok
w Konsoli u adresatów + drabina push → e-mail → SMS według priorytetu. Tego polecenia nikt nie wołał, bo nie
było go w Kicie. Czujka (dowolna, w dowolnej Organizacji) woła teraz jedną linię:

    echo "$SZCZEGOLY" | sf-kit --org sf alert SF-607 --tytul "Dysk b5c3 91%" --priorytet high --tresc -

ZASADY
══════
- **Adresat tylko członek Organizacji.** `--do` przyjmuje e-mail albo id konta; e-mail rozwiązujemy w SF
  (`tenants/biezaca/czlonek`) i nie-członek to kod 2 bez wysyłki. Bez `--do` SF bierze adresatów
  z ustawień eskalacji Organizacji (`alerty.eskalacja.adresaci_user_ids`).
- **Treść nie w argv.** `--tresc -` / `--opis -` czytają stdin (szczegóły czujki bywają cudze: adresy, logi);
  klucz z crona — `SF_KIT_KEY` w środowisku (z pliku 600), nigdy argument.
- **Kto mówi = imię@maszyna** (Damian 11.12 11:28): prefiks SMS-a i podpis bloku. Domyślnie slug agenta
  (albo część adresu konta przed `@`) i maszyna z ustawienia `maszyna`, zmiennej `SF_KIT_MASZYNA`
  albo nazwy hosta (`vps-b5c3dac1-…` → `b5c3`, jak flota nazywa serwery OVH).
- **Organizacja bez adresatów eskalacji** (v1.1.0). SF odrzuca alert bez `--do` (422 `alert_odrzucony`
  „adresaci: …”), gdy Organizacja nie ustawiła `alerty.eskalacja.adresaci_user_ids` — alert nocnej czujki klienta
  ginął. Kit ponawia go RAZ w Organizacji zapasowej (ustawienie `alert_org_zapasowa`, pusty = advertpro-co) do
  jej adresatów eskalacji: tytuł z `[slug]` Organizacji klienta, w treści numer i link sprawy. Bez `ticket_id`:
  SF nie sprawdza, czy sprawa należy do Organizacji żądania, a blok z kotwicą sprawy innej Organizacji prowadziłby
  donikąd. Wpis na sprawie zostaje w Organizacji klienta i mówi, dokąd alert poszedł. Inne odrzucenia
  (eskalacja wyłączona, adresat spoza Organizacji) NIE są przekierowywane — to decyzja Organizacji.
- **Ślad na sprawie.** Ze SPRAWĄ alert kotwiczy blok na niej i Kit dopisuje wpis wewnętrzny (dziennik na osi);
  `--bez-wpisu` go pomija. Sukces = odpowiedź SF (`bloki` niepuste), nie argument.
"""
from __future__ import annotations

import os
import re
import socket

PRIORYTETY = ("urgent", "high", "medium", "low")
#: Organizacja zapasowa dla alertów z Organizacji bez adresatów eskalacji (ustawienie `alert_org_zapasowa`).
ORG_ZAPASOWA = "advertpro-co"
#: Sufity po stronie SF (`console/eskalacja.py`: TYTUL_MAX, TRESC_MAX; `AlertIn.autor` ≤ 60, `zrodlo` ≤ 120).
TYTUL_MAX = 200
TRESC_MAX = 7000
AUTOR_MAX = 60
ZRODLO_MAX = 120
ADRESATOW_MAX = 20

_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
#: Nazwy hostów VPS OVH: `vps-b5c3dac1-vps-ovh-net` / `vps-98a0f928.vps.ovh.net` → `b5c3` / `98a0`.
_VPS_OVH = re.compile(r"^vps-([0-9a-f]{4})[0-9a-f]{4}\b", re.I)


class ZleWejscie(ValueError):
    """Błąd danych wejściowych — kod 2, nic nie wysłane."""


def maszyna(ustawiona: str = "", *, env: dict | None = None, host: str | None = None) -> str:
    """Krótka nazwa maszyny: ustawienie > `SF_KIT_MASZYNA` > nazwa hosta (VPS OVH → 4 znaki, reszta do kropki)."""
    env = os.environ if env is None else env
    for kandydat in (ustawiona, env.get("SF_KIT_MASZYNA", "")):
        if kandydat and kandydat.strip():
            return kandydat.strip()
    host = (socket.gethostname() if host is None else host).strip()
    m = _VPS_OVH.match(host)
    if m:
        return m.group(1).lower()
    return host.split(".")[0] or "?"


def autor(*, podany: str | None, slug: str | None, email: str | None, maszyna_: str) -> str:
    """`imię@maszyna`. Jawny `--autor` wygrywa (przycięty do sufitu SF); bez niego slug agenta albo adres
    konta przed `@`. Brak obu = sama maszyna (alert z kluczem bez nazwy i tak ma powiedzieć skąd)."""
    if podany and podany.strip():
        return " ".join(podany.split())[:AUTOR_MAX]
    kto = (slug or "").strip() or ((email or "").split("@")[0].strip())
    return (f"{kto}@{maszyna_}" if kto else maszyna_)[:AUTOR_MAX]


def cialo(*, tytul: str, tresc: str | None, priorytet: str | None, autor_: str, zrodlo: str | None,
          adresaci: list[str], ticket_id: str | None) -> dict:
    """Ciało `AlertIn` (extra=forbid po stronie SF — tylko znane pola). Walidacja PRZED siecią."""
    tytul = " ".join((tytul or "").split())
    if not tytul:
        raise ZleWejscie("alert bez tytułu nie powie nikomu, co się stało — podaj --tytul \"…\"")
    if len(tytul) > TYTUL_MAX:
        raise ZleWejscie(f"tytuł ma {len(tytul)} znaków, SF przyjmie najwyżej {TYTUL_MAX} — szczegóły daj w --tresc")
    if priorytet is not None and priorytet not in PRIORYTETY:
        raise ZleWejscie(f"priorytet: {'|'.join(PRIORYTETY)}")
    if tresc is not None and len(tresc) > TRESC_MAX:
        raise ZleWejscie(f"treść ma {len(tresc)} znaków, SF przyjmie najwyżej {TRESC_MAX}")
    if len(adresaci) > ADRESATOW_MAX:
        raise ZleWejscie(f"najwyżej {ADRESATOW_MAX} adresatów jednego alertu")
    c: dict = {"tytul": tytul, "autor": autor_, "adresaci": list(dict.fromkeys(adresaci))}
    if tresc and tresc.strip():
        c["tresc"] = tresc.strip()
    if priorytet:
        c["priorytet"] = priorytet
    if zrodlo and zrodlo.strip():
        c["zrodlo"] = zrodlo.strip()[:ZRODLO_MAX]
    if ticket_id:
        c["ticket_id"] = ticket_id
    return c


def czy_uuid(wskazanie: str) -> bool:
    return bool(_UUID.match((wskazanie or "").strip()))


def tresc_wpisu(c: dict) -> str:
    """Wpis wewnętrzny na sprawie (dziennik na osi) — to samo, co dostali adresaci, plus kto i z czego."""
    naglowek = f"**Alert {c.get('priorytet') or '(priorytet Organizacji)'} · {c['tytul']}** · {c['autor']}"
    if c.get("zrodlo"):
        naglowek += f" · `{c['zrodlo']}`"
    return naglowek + ("\n\n" + c["tresc"] if c.get("tresc") else "")


def org_zapasowa(konf=None) -> str:
    """Slug Organizacji zapasowej: ustawienie `alert_org_zapasowa` albo `ORG_ZAPASOWA`."""
    return (getattr(konf, "alert_org_zapasowa", "") or "").strip() or ORG_ZAPASOWA


def _pola_bledu(szczegoly: str) -> tuple[str, str]:
    """`(kod, komunikat)` z ciała błędu SF: `detail` jako obiekt (trasa alertów) albo poziom główny (SF-722)."""
    import json
    try:
        d = json.loads(szczegoly or "")
    except (TypeError, ValueError):
        return "", ""
    if not isinstance(d, dict):
        return "", ""
    for zrodlo in (d.get("detail"), d):
        if isinstance(zrodlo, dict) and zrodlo.get("kod"):
            return str(zrodlo.get("kod") or ""), str(zrodlo.get("komunikat") or "")
    return "", ""


def brak_adresatow(blad) -> bool:
    """Czy odmowa SF to 422 `alert_odrzucony` z powodu braku adresatów (Organizacja bez
    `alerty.eskalacja.adresaci_user_ids` albo wszyscy z listy odeszli). Inne odrzucenia — nie."""
    if getattr(blad, "kod", None) != 422:
        return False
    kod, komunikat = _pola_bledu(getattr(blad, "szczegoly", "") or "")
    return kod == "alert_odrzucony" and komunikat.strip().startswith("adresaci:")


def znacznik_skrocenia(sprawa: str | None, *, wpis_na_sprawie: bool) -> str:
    """Koniec skróconej treści: odsyła do wpisu na sprawie tylko wtedy, gdy Kit ten wpis pisze (sprawa, bez --bez-wpisu)."""
    if sprawa and wpis_na_sprawie:
        return f"… (skrócone — całość we wpisie na sprawie {sprawa})"
    return "… (skrócone)"


def cialo_zastepcze(c: dict, *, org_klienta: str, sprawa: str | None = None, link: str | None = None,
                    wpis_na_sprawie: bool = True) -> dict:
    """Ciało alertu dla Organizacji zapasowej: bez adresatów (= jej ustawienia eskalacji) i bez `ticket_id`,
    tytuł z `[org_klienta]` (SMS mówi, czyj to alert), skąd i jaka sprawa — na początku treści.

    Bramka 6c958356: nagłówek + treść ponad `TRESC_MAX` ucinały koniec treści po cichu. Teraz skracamy TREŚĆ (nagłówek
    zostaje cały) i kończymy ją jawnym znacznikiem; pełna treść jest we wpisie na sprawie (gdy Kit go pisze)."""
    z = {k: v for k, v in c.items() if k not in ("ticket_id", "adresaci")}
    z["adresaci"] = []
    z["tytul"] = f"[{org_klienta}] {c['tytul']}"[:TYTUL_MAX]
    skad = f"Organizacja {org_klienta} nie ma adresatów eskalacji — alert przekierowany."
    if sprawa or link:
        skad += f"\nSprawa: {' '.join(x for x in (sprawa, link) if x)}"
    skad = skad[:TRESC_MAX]
    oryginal = c.get("tresc") or ""
    if not oryginal:
        z["tresc"] = skad
        return z
    tresc = skad + "\n\n" + oryginal
    if len(tresc) > TRESC_MAX:
        znacznik = znacznik_skrocenia(sprawa or link, wpis_na_sprawie=wpis_na_sprawie)
        miejsce = max(0, TRESC_MAX - len(skad) - 2 - len(znacznik))
        tresc = (skad + "\n\n" + oryginal[:miejsce].rstrip() + znacznik)[:TRESC_MAX]
    z["tresc"] = tresc
    return z


def podpowiedz_braku(org_klienta: str, *, jak_wolac: str = "sf-kit") -> str:
    """Co zrobić, gdy alertu nie dało się wysłać ani w Organizacji klienta, ani w zapasowej."""
    return (f"teraz: ponów z adresatem — `{jak_wolac} --org {org_klienta} alert … --do <e-mail członka {org_klienta}>`; "
            f"na stałe: właściciel albo administrator {org_klienta} ustawia adresatów eskalacji — "
            f"`{jak_wolac} --org {org_klienta} alert-ustawienia --adresaci <e-mail> [--adresaci <e-mail> …]`")


def podsumowanie(odp: dict, adresatow: int) -> tuple[bool, str]:
    """`(sukces, zdanie)` z ODPOWIEDZI SF. Brak bloków = nikt nie dostał alertu, choćby kod był 201."""
    bloki = odp.get("bloki") if isinstance(odp, dict) else None
    pr = (odp or {}).get("priorytet") if isinstance(odp, dict) else None
    if not bloki:
        return False, "SF przyjęło żądanie, ale nie założyło żadnego bloku — alert do nikogo nie trafił"
    kto = f"{len(bloki)} adresat" + ("ów" if len(bloki) != 1 else "")
    zrodlo = "" if adresatow else " (z ustawień eskalacji Organizacji)"
    return True, f"alert {pr or '?'} → {kto}{zrodlo}"

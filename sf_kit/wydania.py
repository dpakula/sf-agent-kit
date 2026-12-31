"""Dziennik audytu wydań Kita (`sf-kit wydania`) i sprawdzenie zgody na wydanie (`--sprawdz-go`).

Dziennik jest plikiem Markdown (najnowsze na górze) prowadzonym przez organizację wydającą Kita — NIE jest częścią paczki.
Ścieżka: env `SF_KIT_WYDANIA` > `wydania_dziennik` w config.json > `WYDANIA.md` obok kodu (zgodność wstecz). Rekord = nagłówek `## <wersja>` i linie
`- pole: wartość`. Kit nie trzyma drugiej kopii — to, co pokazuje `sf-kit wydania`, jest dokładnie tym, co w pliku
(i w wpisie na sprawie Kita przy wydaniu).

@version 1.4.0 (26.12.2026, Kit 0.25.56 — paczka bez CHANGELOG.md i notatek wydań: jedyny plik zmian to ZMIANY.md)
@version 1.3.0 (26.12.2026, Kit 0.25.54 — `ZMIANY.md` w paczce (krótko, bez nazw), pełne słowa w polach uprawnień i bramki)
@version 1.2.0 (26.12.2026, Kit 0.25.53 — `sprawdz_go`: lista kont uprawnionych porównywana w całości, autor nie daje sobie
  zgody, decyduje najnowsza decyzja, bramka musi być zielona, uprawnienia ≠ „nie” = konto z listy uprawnień; ADVERTPR-1601)
@author  ireneusz@localhost on claude-opus-5-5
"""
from __future__ import annotations

import re
from pathlib import Path

PLIK = "WYDANIA.md"
POLA = ("status", "commit", "data commitu wydania", "zakres", "uprawnienia agentów w SF", "bramka", "testy", "GO",
        "maszyny", "cofnięcie", "cofnięcia")
_NAGLOWEK = re.compile(r"^##\s+(\d+\.\d+\.\d+)\s*$")
_POLE = re.compile(r"^-\s+([^:]+):\s*(.*)$")


def sciezka(katalog: Path | None = None, *, konf=None) -> Path | None:
    """Ścieżka dziennika albo `None` (Kit bez dziennika — np. u klienta). `katalog` = jawny katalog (testy)."""
    import os
    if katalog is not None:
        return Path(katalog) / PLIK
    jawna = (os.environ.get("SF_KIT_WYDANIA") or getattr(konf, "wydania_dziennik", "") or "").strip()
    if jawna:
        return Path(jawna).expanduser()
    from . import instalacja
    obok = instalacja.katalog_tego_kodu() / PLIK
    return obok if obok.is_file() else None


PLIK_ZMIAN = "ZMIANY.md"


def data_tagu(katalog: Path, wersja: str) -> str | None:
    """Data tagu `v<wersja>` z gita instalacji (klon) albo `None` — dla „data: dzień tagu …” w `ZMIANY.md`."""
    import subprocess
    try:
        w = subprocess.run(["git", "-C", str(katalog), "log", "-1", "--format=%cs", f"v{wersja}"], capture_output=True,
                           text=True, timeout=5)
        return w.stdout.strip() or None if w.returncode == 0 else None
    except Exception:                                   # noqa: BLE001 — brak gita / nie klon
        return None


def linie_zmian(rekordy: list[dict], katalog: Path | None = None) -> list[str]:
    """`ZMIANY.md` (w paczce): wersja · data · zakres. „dzień tagu” → data tagu z gita, gdy jest; inaczej „przed wydaniem”."""
    wynik = []
    for r in rekordy:
        data = r.get("data") or "—"
        if data.startswith("dzień tagu"):
            data = (data_tagu(katalog, r["wersja"]) if katalog else None) or "przed wydaniem"
        wynik.append(f"{r['wersja']:<8} {data:<14} {_krotko(r.get('zakres'), 90)}")
    return wynik or ["(brak wpisów)"]


def czytaj(tekst: str) -> list[dict]:
    """Rekordy w kolejności pliku (najnowsze pierwsze): `{"wersja": …, <pole>: wartość}`. Linie spoza rekordu pomija."""
    rekordy: list[dict] = []
    biezacy: dict | None = None
    for linia in tekst.splitlines():
        m = _NAGLOWEK.match(linia.strip())
        if m:
            biezacy = {"wersja": m.group(1)}
            rekordy.append(biezacy)
            continue
        if linia.startswith("## "):
            biezacy = None                          # inny nagłówek drugiego poziomu kończy rekord
            continue
        if biezacy is not None:
            p = _POLE.match(linia.strip())
            if p:
                pole = p.group(1).strip()
                if pole.strip("* ").lower() == POLE_NOWE_UPRAWNIENIA.lower():   # „Nowe …”, „**nowe …**”: pole decyduje, nie ginie po cichu
                    pole = POLE_NOWE_UPRAWNIENIA
                biezacy[pole] = p.group(2).strip()
    return rekordy


def brakujace_pola(rekord: dict) -> list[str]:
    return [p for p in POLA if not rekord.get(p)]


def _krotko(tekst: str | None, n: int) -> str:
    t = (tekst or "—").strip()
    return t if len(t) <= n else t[: n - 1] + "…"


def linie_listy(rekordy: list[dict]) -> list[str]:
    """Tabela: wersja · status · commit · bramka · GO (skrócone)."""
    if not rekordy:
        return ["(dziennik pusty)"]
    wynik = []
    for r in rekordy:
        wynik.append(f"{r['wersja']:<8} {_krotko(r.get('status'), 44):<44} {str(r.get('commit') or '—')[:7]:<7}  "
                     f"bramka: {_krotko(r.get('bramka'), 40)} · GO: {_krotko(r.get('GO'), 40)}")
    return wynik


def linie_rekordu(r: dict) -> list[str]:
    linie = [f"## {r['wersja']}"] + [f"- {p}: {r.get(p) or 'brak danych'}" for p in POLA]
    if r.get("nowe uprawnienia agentów w SF") is not None:      # 0.25.78: pole decydujące o liście uprawnień
        i = 1 + POLA.index("uprawnienia agentów w SF")
        linie.insert(i, f"- nowe uprawnienia agentów w SF: {r['nowe uprawnienia agentów w SF']}")
    return linie


# ── zgoda na wydanie jako zadanie decyzji (`kind=decide`) ───────────────────────────────────────────────────────────
#
# Zgoda (GO) = ZAKOŃCZONE zadanie decide na sprawie wydań (`wydania_sprawa`) z SHA (7 znaków) w tytule. SF wpisuje wybór
# do `decyzja.odpowiedz` („Wybór: A — GO”) i podaje, kto odpowiedział (`decyzja.odpowiedzial`). Zasady:
#   * liczy się NAJNOWSZA zakończona decyzja dla SHA (GO, potem STOP = STOP);
#   * odpowiedzieć musi konto z listy `konta_go`, porównane W CAŁOŚCI (po zdjęciu prefiksu „api:”/„user:”), i nie może
#     to być autor wydania (`autor`);
#   * rekord commitu w dzienniku musi istnieć, a jego bramka być ZIELONA;
#   * pole „nowe uprawnienia agentów w SF” (0.25.78; gdy go brak — „uprawnienia agentów w SF”) inne niż wyraźne „nie”
#     → zgoda musi pochodzić z konta z listy `konta_uprawnien` (definicja przy POLE_NOWE_UPRAWNIENIA).
# Kody: 0 = zgoda, 2 = brak zgody / brak rekordu / bramka nie zielona / zgoda nieuprawniona, 3 = potrzebne konto z listy
# uprawnień.

GO_JEST, GO_BRAK, GO_UPRAWNIENIA = 0, 2, 3
_WYBOR = re.compile(r"Wyb[óo]r:\s*([A-Za-z0-9]+)\s*[—–-]\s*([^\n]+)", re.I)


def rekord_commitu(rekordy: list[dict], sha: str) -> dict | None:
    s = (sha or "").strip().lower()
    if len(s) < 7:
        return None
    for r in rekordy:
        c = str(r.get("commit") or "").strip().lower()
        if c and not c.startswith("brak") and (c.startswith(s) or s.startswith(c)):
            return r
    return None


#: Pole rekordu, które DECYDUJE, czy zgodę musi dać konto z listy `wydania_konta_uprawnien` (0.25.78). Definicja:
#: NOWE UPRAWNIENIA AGENTÓW W SF = nadania w SF — zakresy (scopes) kluczy API agentów albo członkostwa/role agentów
#: w Organizacjach, które wydanie zakłada lub poszerza. NIE są nimi polecenia Kita, które zapisują coś w SF wyłącznie
#: kluczem, który już ma prawo to zrobić (np. superadmina albo koordynatora) — agent nie dostaje nic, czego nie miał.
POLE_NOWE_UPRAWNIENIA = "nowe uprawnienia agentów w SF"
#: Starsze pole (do 0.25.77): opis, liczony szerzej (także polecenia zapisu członkostw = „tak”). Gdy rekord nie ma pola
#: POLE_NOWE_UPRAWNIENIA, decyduje ono — rekordy sprzed zmiany zachowują się jak dotąd.
POLE_UPRAWNIENIA = "uprawnienia agentów w SF"
#: Myślnik tylko oddzielony spacjami („nie — opis”): „nie-wiadomo” to nie jest wyraźne „nie”.
_NIE = re.compile(r"^nie(?:\s*(?:$|[(,;.])|\s+[—–-]\s)")


def wymaga_uprawnien(rekord: dict) -> bool:
    """Tylko „nie” jako CAŁE pierwsze słowo (samo albo z nawiasem/przecinkiem/myślnikiem) zwalnia z listy uprawnień;
    „nie sprawdzono”, „nie wiadomo”, „brak danych”, puste, „tak” — wymagają konta z listy (uwaga watchera e1a34f6d).
    0.25.78: decyduje POLE_NOWE_UPRAWNIENIA, a gdy go brak — POLE_UPRAWNIENIA (jak dotąd)."""
    pole = POLE_NOWE_UPRAWNIENIA if rekord.get(POLE_NOWE_UPRAWNIENIA) is not None else POLE_UPRAWNIENIA
    t = str(rekord.get(pole) or "").strip().lower()
    return not _NIE.match(t)


def pole_uprawnien(rekord: dict) -> str:
    """Nazwa pola, które zdecydowało (do komunikatów `--sprawdz-go`)."""
    return POLE_NOWE_UPRAWNIENIA if rekord.get(POLE_NOWE_UPRAWNIENIA) is not None else POLE_UPRAWNIENIA


def bramka_zielona(rekord: dict) -> bool:
    """Werdykt jako CAŁE słowo „ZIELONA/ZIELONY/ZIELONO” („NIEZIELONA” to nie zielona) i bez „DO POPRAWKI”/„CZERWON”."""
    b = str(rekord.get("bramka") or "").upper()
    return (bool(re.search(r"(?<![A-ZĄĆĘŁŃÓŚŹŻ])ZIELON(?:A|Y|O|E)\b", b))
            and not any(z in b for z in ("DO POPRAWKI", "CZERWON", "JESZCZE NIE", "NIEZIELON")))


def tozsamosc(odpowiedzial) -> str:
    """„api:ireneusz-localhost@dpakula.pl” → „ireneusz-localhost@dpakula.pl”; porównania W CAŁOŚCI, małe litery."""
    t = str(odpowiedzial or "").strip().lower()
    for prefiks in ("api:", "user:", "konto:"):
        if t.startswith(prefiks):
            t = t[len(prefiks):].strip()
    return t


#: Adres konta w tekście (`odpowiedzial` bywa „api:adres@…”, a bywa etykietą klucza bez adresu).
_ADRES = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def tozsamosci_odpowiadajacego(zadanie: dict) -> tuple[set[str], str]:
    """(tożsamości, do pokazania) osoby, która odpowiedziała na decyzję — porównanie z listami kont PO ADRESIE.

    SF podaje w `decyzja.odpowiedzial` adres konta („api:agent@firma.pl”) ALBO etykietę klucza API, która adresu nie ma
    i może mieć przecinek („api:koordynator klucz osobisty (okno, rozmowy)”) — wtedy lista „po przecinku”
    rozbijała etykietę i zgoda nie przechodziła (wydanie 0.25.79). Adres z etykiety bierzemy z `created_by` zadania,
    ale TYLKO gdy nie da się go pomylić z kimś innym:
      * decyzja skierowana do samej siebie: adresat (`assigned_agent_slug`) = część adresu twórcy przed „@”;
      * etykieta klucza zaczyna się od tej samej nazwy (pierwsze słowo).
    Twórca bloku to nie zawsze odpowiadający (blok do kogoś innego, cudzy klucz zamyka blok) — wtedy zostaje sama
    etykieta i adres twórcy się NIE liczy. Surowa etykieta zostaje w zbiorze (zgodność z listą podaną jako JSON).
    Właściwe źródło: adres odpowiadającego w odpowiedzi SF (do zgłoszenia po stronie SF)."""
    d = zadanie.get("decyzja") or {}
    surowa = tozsamosc(d.get("odpowiedzial"))
    if not surowa:
        return set(), ""
    # Etykieta klucza („api:…”) to dowolny tekst, więc adres W ŚRODKU etykiety nie jest tożsamością: „agent-x (kopia dla
    # koordynator@firma.pl)” dawałoby zgodę koordynatora. Dla klucza liczy się tylko etykieta będąca w całości adresem.
    klucz_api = str(d.get("odpowiedzial") or "").strip().lower().startswith("api:")
    m = _ADRES.fullmatch(surowa) or (None if klucz_api else _ADRES.search(surowa))
    if m:
        return {surowa, m.group(0).lower()}, m.group(0).lower()
    tworca = tozsamosc(zadanie.get("created_by"))
    adresat = str(zadanie.get("assigned_agent_slug") or "").strip().lower()
    if _ADRES.fullmatch(tworca):
        lokalna = tworca.split("@", 1)[0]
        pierwsze = re.split(r"[\s,(]+", surowa, maxsplit=1)[0]
        if adresat and adresat == lokalna and pierwsze == lokalna:
            return {surowa, tworca}, f"{tworca} (klucz „{surowa}”)"
    return {surowa}, surowa


def lista_kont(tekst) -> set[str]:
    if isinstance(tekst, (list, tuple, set)):
        return {tozsamosc(x) for x in tekst if str(x).strip()}
    return {tozsamosc(x) for x in str(tekst or "").split(",") if x.strip()}


def wybor(decyzja: dict | None) -> tuple[str | None, str | None]:
    """(klucz, etykieta) wybranej opcji: „Wybór: X — etykieta” z odpowiedzi (pierwszeństwo), inaczej pole SF."""
    d = decyzja or {}
    m = _WYBOR.search(str(d.get("odpowiedz") or ""))
    if m:
        return m.group(1), m.group(2).strip()
    for pole in ("wybrana", "wybor"):
        if d.get(pole):
            return str(d[pole]), None
    return None, None


def _uzasadnienie(decyzja: dict) -> str:
    for linia in str(decyzja.get("odpowiedz") or "").splitlines():
        if linia.lower().startswith("uzasadnienie:"):
            return linia.split(":", 1)[1].strip()
    return ""


def sprawdz_go(sha: str, zadania: list[dict], rekordy: list[dict], *, konta_go="", konta_uprawnien="",
               autor: str = "") -> tuple[int, str, dict | None]:
    """(kod, opis, zadanie zgody albo None). `zadania` = zadania sprawy wydań z polem `decyzja`."""
    rekord = rekord_commitu(rekordy, sha)
    if rekord is None:
        return GO_BRAK, f"brak rekordu dla {sha[:7]} w dzienniku wydań — dziennik najpierw", None
    if not bramka_zielona(rekord):
        return GO_BRAK, f"bramka w dzienniku nie jest ZIELONA ({rekord.get('bramka') or 'pusta'})", None
    krotki = sha.strip().lower()[:7]
    decyzje = [z for z in zadania if z.get("kind") == "decide" and z.get("status") == "completed"
               and krotki in str(z.get("title") or "").lower()]
    if not decyzje:
        return GO_BRAK, f"brak zgody dla {krotki}: nie ma zakończonej decyzji z tym SHA w tytule", None
    ostatnia = max(decyzje, key=lambda z: str((z.get("decyzja") or {}).get("odpowiedziano_at") or ""))
    d = ostatnia.get("decyzja") or {}
    klucz, etykieta = wybor(d)
    if (etykieta or klucz or "").strip().upper() != "GO":
        return GO_BRAK, f"najnowsza decyzja dla {krotki} to nie GO („{etykieta or klucz or '?'}”, {d.get('odpowiedziano_at')})", None
    kim, kto = tozsamosci_odpowiadajacego(ostatnia)
    if not kto:
        return GO_BRAK, "zgoda bez wskazanej osoby (`odpowiedzial` puste) — nie liczy się", None
    if autor and tozsamosc(autor) in kim:
        return GO_BRAK, f"zgodę dał autor wydania ({kto}) — autor nie zatwierdza własnego wydania", None
    uprawnieni = lista_kont(konta_go)
    if not uprawnieni:
        return GO_BRAK, "nie ustawiono, kto może dać zgodę (`wydania_konta_go`)", None
    if wymaga_uprawnien(rekord):
        lista_upr = lista_kont(konta_uprawnien)
        if not lista_upr:
            return GO_UPRAWNIENIA, (f"wydanie może zmieniać uprawnienia agentów (pole „{pole_uprawnien(rekord)}” ≠ „nie”) — "
                                    "zgoda tylko z konta z listy `wydania_konta_uprawnien`, a lista jest pusta"), None
        if not kim & lista_upr:
            return GO_UPRAWNIENIA, (f"wydanie może zmieniać uprawnienia agentów (pole „{pole_uprawnien(rekord)}” ≠ „nie”) — "
                                    f"zgoda od {kto}, a wymagane konto z listy `wydania_konta_uprawnien`"), None
    elif not kim & uprawnieni:
        return GO_BRAK, f"zgodę dał {kto}, którego nie ma na liście `wydania_konta_go`", None
    opis = (f"zadanie decide {ostatnia.get('id')} (blok #{d.get('numer')}, {kto}, {d.get('odpowiedziano_at')}): "
            f"„{_uzasadnienie(d) or 'bez uzasadnienia'}”")
    return GO_JEST, opis, ostatnia

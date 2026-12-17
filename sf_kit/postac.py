"""Ekran statusu „jak w grze” — MANA, ENERGIA, PRESJA, ZDROWIE z rozbiciem i podpowiedziami.

v0.7 (17.12.2026) - ADVERTPR-1506 etap 2 (borys-sf): PRESJA z SF `GET /api/v1/presja` (jedno liczenie floty), gdy SF
     ją zna i wołający widzi osobę — także dla agentów spoza Damiana/Agaty (dotąd „brak danych, SF-289”). SF bez trasy
     (404), osoba ukryta (Damian przed zgodą `zespol`, P7) albo błąd = stare liczenie bez zmian. Tendencja z wskazniki.py.

v0.6 (03.11.2026) - ADVERTPR-1167 (Damian 01:3x, wpis 31da4fe0): kolor paska = JEDEN kolor tożsamości wskaźnika
     (mana niebieska, energia żółta, presja pomarańczowa, HP zielone) + czerwień w stanie złym, bez odcieni pośrednich;
     kod z `wskazniki.py --json` (`.kolor_paska`), oba widoki (zwięzły i --pelny)
v0.5 (03.11.2026) - ADVERTPR-1075 / 1167 (Damian 02.11: „nieczytelny, cały niebieski, za dużo tekstu, cały ekran; nikt
     przez to nie przebrnie”): DOMYŚLNIE ekran zwięzły ≤ 12 linii — nagłówek, 4 paski, pod każdym jedna linia
     „powód → co zrobić” (najcięższa składowa + jej podpowiedź), stopka; kolor tylko na pasku (kolor POZIOMU) i strzałce,
     tekst w kolorze terminala; presja > 999 % = „> 10× pojemności”. Dawny ekran z rozbiciem: `--pelny`.
     Poprawki: „↘ od None dób” przy ZDROWIU (tempo v7 → „od DD.MM HH:00, N h”), „doba 01.11” przy dobie w toku →
     „doba otwarta od 02.11 06:00” (`hp.doba_otwarta_od`, wskazniki.py 4.2)
v0.4 (21.10.2026) - ADVERTPR-1118 cd. (Damian 23:5x): strzałki ↗ → ↘ w kolorze oceny (presja ↗ przygaszona czerwień,
     ↘ zieleń; HP odwrotnie; → bez koloru); presja ponad 100 % pełną liczbą („1220 %”) zamiast „100%+”
v0.3 (21.10.2026) - ADVERTPR-1118: tendencja presji D/A — strzałka przy pasku, w rozbiciu delta 3 h i 24 h w pp
v0.2 (16.10.2026) - ADVERTPR-1089: presja manifestu v4 — opis „N z M poz. po terminie (X dnia zaległości)”,
     kubełki tolerancji w pp, linia obciążenia (informacyjnie); dane manifestu ≤ 3 rysowane jak dotąd
v0.1.1 (15.10.2026) - APro Agents / borys-sf — wydanie 0.18.0: `wskazniki.py` tylko z jawnej ścieżki, env albo nad $HOME
v0.1 (15.10.2026) - APro Agents / klaudiusz-general (ADVERTPR-1075)

SKĄD LICZBY
═══════════
Kit NICZEGO tu nie liczy. Wszystkie wartości, rozbicia i podpowiedzi „co zrobić” daje
`scripts/lib/wskazniki.py --json` (repo AProAgents), który czyta jeden manifest wskaźników
(`homes/agata/config/wskazniki.json`). Zmiana wzoru albo tekstu podpowiedzi = zmiana manifestu,
a ekran pokaże ją bez wydania Kitu. Drugi wzór tutaj byłby drugą prawdą — dokładnie tym,
czego manifest ma zapobiegać (zasada z 13.10: „liczy się w jednym miejscu”).

Ten sam ekran wołają /mood i /samopoczucie Agaty (`sf-kit status --kolor nigdy`) — jeden rysunek.
W SalesForge ten sam ekran ma być panelem konsoli (SF-289); do tego czasu działa tylko tam,
gdzie leży repo AProAgents z `wskazniki.py`.

KTO
═══
  (domyślnie) / damian — widok status line Agaty: mana i energia terminala Agaty, presja i HP Damiana,
  agata               — mana, energia, presja Agaty; HP nie dotyczy (liczone dla człowieka),
  <agent>             — dom `homes/<agent>`: mana i energia z jego plików; presji i HP brak do SF-289.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unicodedata
from datetime import datetime
from pathlib import Path

RESET, SZARY, POGRUB = "\033[0m", "\033[90m", "\033[1m"
#: Kolory pasków — manifest § 6 (`wyglad.kolory`): mana niebieska, energia żółta (0 % czerwona),
#: presja pomarańczowa, HP czerwone. Te same kody 256 kolorów co status line Agaty.
KOLOR = {"mana": "\033[38;5;39m", "energia": "\033[38;5;220m", "presja": "\033[38;5;208m",
         "hp": "\033[38;5;196m", "wyczerpana": "\033[38;5;196m"}
KOLOR_ZAPASU = {"zielony": "\033[32m", "zolty": "\033[33m", "czerwony": "\033[31m"}
#: Kolor strzałki tendencji wg `tendencja.ocena` z wskazniki.py (manifest `wyglad.kolory_strzalek`) — jak status line.
KOLOR_OCENY = {"dobrze": "\033[38;5;108m", "zle": "\033[38;5;131m"}
#: v0.6 (03.11, Damian 01:3x): każdy wskaźnik ma JEDEN kolor tożsamości + czerwień w stanie złym (bez odcieni pośrednich).
#: Kod przychodzi z `wskazniki.py --json` (`.kolor_paska.kod`, reguła i progi w manifeście); tu tylko zapas na brak pola.
TOZSAMOSC = {"mana": 39, "energia": 220, "presja": 208, "hp": 40}
CZERWIEN = 196
NAZWY_TRYBU = {"urlop": "urlop", "urlop_polowa": "urlop (połowa)", "urlop_praca": "urlop liczony jak praca",
               "robocza": "doba robocza", "wolna": "doba wolna"}
SZEROKOSC = 130                                          # linie „powód → co zrobić” ucinane do tylu kolumn
PELNE, PUSTE = "█", "░"

#: Nazwy z kluczy manifestu (bez polskich znaków w JSON-ie) — tylko do wyświetlenia.
NAZWY = {"swieza": "świeża", "rozgrzana": "rozgrzana", "zmeczona": "zmęczona", "wymaga_odpoczynku": "wymaga odpoczynku",
         "wyczerpana": "wyczerpana", "zielony": "zielony", "pomaranczowy": "pomarańczowy", "czerwony": "czerwony"}


class BrakWskaznikow(Exception):
    """Nie ma skąd wziąć liczb — ekran bez danych nie udaje, że wszystko jest w porządku."""


# ───────────────────────── źródło danych ─────────────────────────

def znajdz_wskazniki(jawna: str | None = None) -> Path | None:
    """`--wskazniki` > env SF_KIT_WSKAZNIKI > w górę od $HOME (domy agentów leżą w repo AProAgents).

    0.18.0 (borys-sf, bramka wydania): BEZ szukania od bieżącego katalogu. `pobierz()` URUCHAMIA znaleziony plik,
    a `sf-kit status` wpisany w sklonowanym cudzym repo wykonałby jego `scripts/lib/wskazniki.py` — ta sama klasa
    co hooki gita. Bieżący katalog wskazuje człowiek przypadkiem, `$HOME` i jawna ścieżka — świadomie.
    """
    for kandydat in (jawna, os.environ.get("SF_KIT_WSKAZNIKI")):
        if kandydat:
            p = Path(kandydat).expanduser()
            return p if p.is_file() else None
    d = Path.home().resolve()
    for katalog in (d, *d.parents):
        p = katalog / "scripts" / "lib" / "wskazniki.py"
        if p.is_file():
            return p
    return None


def dom_i_manifest(wskazniki: Path, kto: str | None) -> tuple[Path, Path]:
    """Repo = trzy poziomy nad scripts/lib/wskazniki.py. Manifest zawsze jeden: dom Agaty."""
    repo = wskazniki.resolve().parents[2]
    agata = repo / "homes" / "agata"
    manifest = agata / "config" / "wskazniki.json"
    if kto in (None, "", "damian", "agata"):
        return agata, manifest
    dom = repo / "homes" / kto
    if not dom.is_dir():
        raise BrakWskaznikow(f"Nie znam agenta „{kto}” — brak katalogu {dom}.")
    return dom, manifest


def pobierz(wskazniki: Path, dom: Path, manifest: Path, *, limit_s: int = 30) -> dict:
    wynik = subprocess.run([sys.executable, str(wskazniki), "--json", "--dom", str(dom), "--manifest", str(manifest)],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=limit_s)
    if wynik.returncode != 0:
        raise BrakWskaznikow(f"wskazniki.py zakończył się błędem:\n{wynik.stderr.strip()[-800:]}")
    try:
        return json.loads(wynik.stdout)
    except ValueError as blad:
        raise BrakWskaznikow(f"wskazniki.py oddał coś, co nie jest JSON-em: {blad}") from None


# ───────────────────────── presja z SF (ADVERTPR-1506) ─────────────────────────

_OPIS_KUBLA = {"po_tolerancji": "po tolerancji", "po_2x_tolerancji": "po 2× tolerancji"}


def slot_presji(kto: str | None) -> str:
    """Klucz w `dane["presja"]`: `damian` (domyślny ekran), `agent` (Agata, jak w wskazniki.py), inaczej slug."""
    if kto in (None, "", "damian"):
        return "damian"
    return "agent" if kto == "agata" else kto


def _skladowa_z_sf(s: dict) -> dict:
    """Składowa `GET /api/v1/presja` → wiersz rozbicia ekranu (te same pola co kubełki v4 z wskazniki.py)."""
    r, n = s.get("rodzaj"), s.get("n", 0)
    if r in ("decyzje", "zadania"):
        opis = f"{n} poz. {_OPIS_KUBLA.get(s.get('kubelek'), s.get('kubelek'))} ({r}, {s.get('priorytet')})"
        return {"kubel": s.get("kubelek"), "n": n, "punkty": s.get("punkty", 0), "pp": s.get("pp", 0), "opis": opis}
    if r == "bez_obsady":
        return {"kubel": r, "n": n, "punkty": s.get("punkty", 0), "pp": s.get("pp", 0),
                "opis": f"{n} spraw bez obsady ({s.get('po_terminie', 0)} ponad 24 h)"}
    opisy = {"w_tolerancji_v5": f"{n} poz. w tolerancji (× 0,3 wagi)", "low_bez_terminu": f"{n} poz. low bez terminu",
             "straznik_decyzji_v5": "strażnik decyzji (wątki i kolejka)", "doplaty_dnia_v5": "dopłaty dnia"}
    wiersz = {"kubel": r, "pp": s.get("pp", 0), "opis": opisy.get(r, str(r))}
    if "punkty" in s:
        wiersz["punkty"] = s["punkty"]
    return wiersz


def presja_z_sf(osoba: dict, stara: dict | None = None) -> dict:
    """Osoba z `GET /api/v1/presja` w kształcie presji ekranu. Kit niczego nie liczy: `dni` = punkty / pojemność
    (dzień zaległości, jak manifest v4). Tendencję (historia próbek) daje tylko wskazniki.py — zostaje z `stara`."""
    poj = float(osoba.get("pojemnosc") or 0)
    punkty = float(osoba.get("punkty") or 0)
    pr = {"procent": osoba.get("procent"), "procent_dokladny": osoba.get("procent_dokladny"),
          "kolor": osoba.get("poziom"), "punkty": punkty, "dni": round(punkty / poj, 1) if poj else 0.0,
          "pozycji": osoba.get("otwarte", 0), "przeterminowanych": osoba.get("po_terminie", 0),
          "obciazenie": osoba.get("obciazenie"), "z_sf": True,
          "wglad": {"skladowe": [_skladowa_z_sf(s) for s in osoba.get("skladowe") or []],
                    "podpowiedzi": ((stara or {}).get("wglad") or {}).get("podpowiedzi") or [],
                    "reakcja": ((stara or {}).get("wglad") or {}).get("reakcja"), "trend": None,
                    "obciazenie": {"procent": osoba.get("obciazenie"), "pozycji": osoba.get("otwarte", 0),
                                   "opis": f"obciążenie {osoba.get('obciazenie')} % — wszystkie "
                                           f"{osoba.get('otwarte', 0)} otwarte (pojemność {_l(poj)}, "
                                           f"{osoba.get('pojemnosc_zrodlo', '')})"}}}
    if stara and stara.get("tendencja"):
        pr["tendencja"] = stara["tendencja"]
    return pr


def dolacz_presje_z_sf(dane: dict, kto: str | None, klient) -> dict:
    """Presja `kto` z SF, gdy SF ją zna i wołający ją widzi; inaczej `dane` bez zmian (stare liczenie zostaje).
    Damian: dopiero po zgodzie `zespol` (P7 1506) — do tego czasu SF oddaje go jako ukrytego, więc też bez zmian.
    Błąd sieci czy uprawnień nie psuje ekranu: presja to jedna z czterech miar."""
    if klient is None:
        return dane
    osoba = {"damian": None, "agent": "agata"}.get(slot_presji(kto), kto)
    if not osoba:
        return dane
    try:
        odp = klient.presja(osoba=osoba, wymiar="osoba")
    except Exception:                                   # noqa: BLE001 — miara opcjonalna, nie bramka ekranu
        return dane
    osoby = (odp or {}).get("osoby") or []
    if not osoby:
        return dane
    pres = dict(dane.get("presja") or {})
    pres[slot_presji(kto)] = presja_z_sf(osoby[0], pres.get(slot_presji(kto)))
    pres["manifest_sf"] = odp.get("manifest")
    return {**dane, "presja": pres}


# ───────────────────────── rysunek ─────────────────────────

def _szer(s: str) -> int:
    """Szerokość w kolumnach terminala (🔥 = 2, ✦ ↯ ♥ = 1), bez kodów ANSI."""
    n, esc = 0, False
    for ch in s:
        if ch == "\033":
            esc = True
            continue
        if esc:
            esc = ch != "m"
            continue
        if unicodedata.combining(ch) or ch == "️":
            continue
        n += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return n


def _dopelnij(s: str, szer: int) -> str:
    return s + " " * max(0, szer - _szer(s))


def _l(x) -> str:
    x = round(float(x), 1)
    return str(int(x)) if x == int(x) else str(x).replace(".", ",")


def _nazwa(klucz) -> str:
    return NAZWY.get(str(klucz or ""), str(klucz or "").replace("_", " "))


def _l2(x) -> str:
    """Godziny do 2 miejsc: 1.25 → „1,25”, 1.5 → „1,5”."""
    return f"{float(x or 0):.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _znak(x) -> str:
    """+5 / −5 / 0 — typograficzny minus, jak w tekstach manifestu."""
    x = round(float(x), 1)
    return ("+" if x > 0 else "−" if x < 0 else "") + _l(abs(x))


def _wypelnienie(procent: int, n: int) -> int:
    p = round(max(0, min(100, procent)) / 100.0 * n)
    return 1 if procent > 0 and p == 0 else p              # cokolwiek > 0 = widać choć jedną kratkę


def _data(iso: str | None) -> str:
    if not iso:
        return "?"
    try:
        t = datetime.fromisoformat(str(iso))
    except ValueError:
        return str(iso)
    return t.strftime("%d.%m %H:%M") if "T" in str(iso) else t.strftime("%d.%m")


def _doba_hp(hp: dict) -> str:
    """„doba otwarta od 02.11 06:00”, gdy trwa doba niezamknięta /sleep; inaczej „doba 01.11” (ostatnia zamknięta)."""
    if hp.get("doba_otwarta_od"):
        return f"doba otwarta od {_data(hp['doba_otwarta_od'])}"
    return f"doba {_data(hp.get('data'))}"


def _utnij(s: str, n: int = SZEROKOSC) -> str:
    return s if _szer(s) <= n else s[: max(0, n - 1)].rstrip() + "…"


def _po_strzalce(p: str) -> str:
    """Z podpowiedzi „powód → działanie” zostawia działanie (powód stoi już w linii)."""
    return p.rsplit(" → ", 1)[-1] if " → " in p else p


def _dzialanie(podpowiedzi, powod_prefiks: str = "", pomin=()) -> str:
    """Podpowiedź do najcięższej składowej (zaczyna się jej opisem), inaczej pierwsza — sama część „co zrobić”."""
    podp = [p for p in podpowiedzi or [] if p and not p.startswith(tuple(pomin))] or list(podpowiedzi or [])
    if not podp:
        return "nic do zrobienia"
    trafna = next((p for p in podp if powod_prefiks and p.startswith(powod_prefiks)), None)
    return _po_strzalce(trafna or podp[0])


def _poziom_many(p) -> str:
    """Zapas bez `kolor_paska`: zły = mana ≤ 25 % (manifest mana.prog_sygnalu)."""
    return "czerwony" if p <= 25 else "zielony"


def _poziom_energii(pola) -> str:
    """Zapas bez `kolor_paska`: zły = ≤ 2 pola (manifest hp.ubytki.niska_energia.prog_pola)."""
    return "czerwony" if pola <= 2 else "zielony"


class Ekran:
    def __init__(self, dane: dict, *, kolor: bool):
        self.d = dane
        self.kolor = kolor
        w = dane.get("wyglad") or {}
        self.n = int(w.get("pola_paska", 9))
        self.ikony = {"mana": "✦", "energia": "↯", "presja": "🔥", "hp": "♥", **(w.get("ikony") or {})}
        self.glify = sorted(((float(k), v) for k, v in (w.get("glify_zapasu") or
                             {"90": "●", "65": "◕", "35": "◑", "10": "◔", "0": "○"}).items()), reverse=True)
        self.kolory_zapasu = sorted(((float(k), v) for k, v in (w.get("kolory_zapasu") or
                                    {"50": "zielony", "20": "zolty", "0": "czerwony"}).items()), reverse=True)

    def _k(self, kod: str, s: str) -> str:
        return f"{kod}{s}{RESET}" if self.kolor and kod else s

    def strzalka(self, t, po: str = "") -> str:
        """Strzałka tendencji; ↗/↘ w przygaszonym kolorze oceny, potem kolor `po` (np. szary dopisku). → bez koloru."""
        a = (t or {}).get("strzalka") or ""
        kod = KOLOR_OCENY.get((t or {}).get("ocena"))
        return f"{kod}{a}{RESET}{po}" if self.kolor and a and kod else a

    def pasek(self, procent, kolor: str) -> str:
        """Każda kratka manifestu rysowana podwójnie — ta sama skala co status line, tylko większa."""
        if procent is None:
            return self._k(SZARY, "[" + PUSTE * 2 * self.n + "]")
        p = _wypelnienie(procent, self.n)
        return self._k(kolor, "[" + PELNE * 2 * p + PUSTE * 2 * (self.n - p) + "]")

    def zapas(self, etykieta: str, procent) -> str:
        if procent is None:
            return f"{etykieta} n/d"
        glif = next(g for prog, g in self.glify if procent >= prog)
        kol = next(k for prog, k in self.kolory_zapasu if procent >= prog)
        return self._k(KOLOR_ZAPASU.get(kol, ""), f"{etykieta} {glif} {procent} %")

    # ───── wiersze ─────

    def wiersze_paskow(self, kto: str | None) -> list[tuple[str, str, object, str, str]]:
        """[(klucz, etykieta, procent, kolor, dopisek)] — cztery paski w stałej kolejności."""
        d = self.d
        mana = (d.get("mana") or {}).get("procent")
        en = d.get("energia") or {}
        dop_en = f"{en.get('pola')}/{en.get('pola_max')} · {_nazwa(en.get('poziom'))}" if en else ""

        pres_all = d.get("presja") or {}
        inny = kto not in (None, "", "damian", "agata")
        klucz_p, litera = ("agent", " A") if kto == "agata" else ("damian", "" if inny else " D")
        pr = self._pr(kto)
        if pr and "przeterminowanych" in pr:              # manifest v4: tolerancja, 100 % = dzień zaległości
            dop_p = (f"{_nazwa(pr['kolor'])} · {pr['przeterminowanych']} z {pr['pozycji']} poz. po terminie "
                     f"({_l(pr['dni'])} dnia zaległości)")
        elif pr:                                          # manifest ≤ 3 (dni wolumenu)
            dop_p = f"{_l(pr['dni'])} dni · {_nazwa(pr['kolor'])} · {pr['pozycji']} poz."
        if pr:
            if (pr.get("tendencja") or {}).get("strzalka"):   # wskazniki.py 3.5: ↗ → ↘ jak przy HP
                dop_p = f"{self.strzalka(pr['tendencja'])} {dop_p}"
            if pres_all.get("co_najmniej") and klucz_p == "damian":
                dop_p = "≥ " + dop_p
            if pr.get("z_sf"):
                dop_p += " · SF"
            elif not pres_all.get("swieze"):
                dop_p += " · dane z cache (SF nie odpowiedział)"
        else:
            dop_p = "brak danych (presja agentów — SF-289)" if kto not in (None, "", "damian", "agata") \
                else "brak danych (cache status line Agaty)"

        hp = d.get("hp") or {}
        if kto in (None, "", "damian") and hp.get("procent") is not None:
            t = hp.get("tendencja") or {}
            hp_proc = hp["procent"]
            dop_hp = f"{self.strzalka(t)} {_nazwa(hp.get('poziom'))} · {_doba_hp(hp)}".strip()
            if hp.get("alarm"):
                dop_hp += " · ALARM"
        else:
            hp_proc, dop_hp = None, "nie dotyczy (HP liczone dla człowieka)" if kto not in (None, "", "damian") \
                else "brak historii HP"
        return [("mana", "MANA", mana, self.kolor_paska("mana", kto), "" if mana is not None else "brak danych okna"),
                ("energia", "ENERGIA", en.get("procent"), self.kolor_paska("energia", kto), dop_en),
                ("presja", f"PRESJA{litera}", pr["procent"] if pr else None, self.kolor_paska("presja", kto), dop_p),
                ("hp", "ZDROWIE", hp_proc, self.kolor_paska("hp", kto), dop_hp)]

    def rysuj(self, kto: str | None, *, rozbicie: bool = True) -> str:
        d = self.d
        kim = {None: "Damian · terminal Agaty", "": "Damian · terminal Agaty", "damian": "Damian · terminal Agaty",
               "agata": "Agata"}.get(kto, kto)
        out = [self._k(POGRUB, f"STATUS · {kim}"), ""]
        wiersze = self.wiersze_paskow(kto)
        for klucz, etykieta, procent, kolor, dopisek in wiersze:
            ik = self.ikony.get(klucz, "")
            wart = "   n/d" if procent is None else f"{procent:>4} %"   # presja ponad 100 % pełną liczbą
            lewa = _dopelnij(f"  {ik} {etykieta}", 15)
            dop = (f"  {self._k(SZARY, dopisek) if procent is None else dopisek}") if dopisek else ""
            out.append(f"{lewa}{self.pasek(procent, kolor)} {self._k(kolor if procent is not None else SZARY, wart)}{dop}")
        lim = d.get("limity") or {}
        out.append("")
        out.append(f"  {self.zapas('5h', lim.get('5h'))}    {self.zapas('7d', lim.get('7d'))}"
                   + self._k(SZARY, "    (zapas limitów, nie zużycie)"))
        if rozbicie:
            for klucz, etykieta, procent, kolor, _ in wiersze:
                out += self.sekcja(klucz, etykieta, procent, kolor, kto)
        out += ["", self._k(SZARY, f"manifest v{d.get('manifest')} · wskazniki.py · {datetime.now():%d.%m %H:%M}")]
        return "\n".join(out)

    # ───── ekran zwięzły (v0.5, domyślny) ─────

    def rysuj_zwiezle(self, kto: str | None) -> str:
        """≤ 12 linii: nagłówek, 4 paski i pod każdym „powód → co zrobić”, stopka. Kolor: pasek (poziom) i strzałki."""
        d = self.d
        kim = {None: "Damian · terminal Agaty", "": "Damian · terminal Agaty", "damian": "Damian · terminal Agaty",
               "agata": "Agata"}.get(kto, kto)
        out = [f"STATUS · {kim}"]
        for klucz, etykieta, procent, _, dopisek in self.wiersze_paskow(kto):
            ik = self.ikony.get(klucz, "")
            lewa = _dopelnij(f"  {ik} {etykieta}", 15)
            if procent is None:
                wart = "  n/d"
            elif klucz == "presja" and procent > 999:            # Damian 02.11: „3218 %” nic nie mówi
                wart = "> 10× pojemności"
            else:
                wart = f"{procent:>3} %"
            pasek = self.pasek(procent, self.kolor_paska(klucz, kto))
            out.append(f"{lewa}{pasek} {wart}" + (f"  {dopisek}" if dopisek else ""))
            out.append(_utnij("      " + self._powod_i_dzialanie(klucz, kto)))
        lim = d.get("limity") or {}
        out.append(f"  {self.zapas('5h', lim.get('5h'))} · {self.zapas('7d', lim.get('7d'))} · manifest v{d.get('manifest')}"
                   f" · {datetime.now():%d.%m %H:%M} · rozbicie: sf-kit status --pelny")
        return "\n".join(out)

    def _pr(self, kto: str | None) -> dict | None:
        """Presja osoby z ekranu: Damian (`damian`), Agata (`agent`), inny agent pod własnym slugiem — ten ostatni
        tylko z SF (`GET /api/v1/presja`, 1506), bo wskazniki.py liczy presję wyłącznie Damiana i Agaty."""
        return (self.d.get("presja") or {}).get(slot_presji(kto))

    def kolor_paska(self, klucz: str, kto: str | None) -> str:
        """Kod ANSI paska: `kolor_paska.kod` z wskazniki.py; bez niego ta sama reguła na poziomie (zapas)."""
        d = self.d
        zrodlo = {"mana": d.get("mana"), "energia": d.get("energia"), "hp": d.get("hp"),
                  "presja": self._pr(kto)}.get(klucz) or {}
        kod = (zrodlo.get("kolor_paska") or {}).get("kod")
        if kod is None:
            kod = CZERWIEN if self._poziom(klucz, kto) == "czerwony" else TOZSAMOSC.get(klucz)
        return f"\033[38;5;{int(kod)}m" if kod is not None else ""

    def _poziom(self, klucz: str, kto: str | None) -> str | None:
        d = self.d
        if klucz == "mana":
            p = (d.get("mana") or {}).get("procent")
            return None if p is None else _poziom_many(p)
        if klucz == "energia":
            en = d.get("energia") or {}
            if en.get("procent") == 0:                   # wyczerpana (np. limit 7 d) = stan zły
                return "czerwony"
            return None if en.get("pola") is None else _poziom_energii(en["pola"])
        if klucz == "presja":
            return (self._pr(kto) or {}).get("kolor")
        return (d.get("hp") or {}).get("poziom") if kto in (None, "", "damian") else None

    def _powod_i_dzialanie(self, klucz: str, kto: str | None) -> str:
        """Jedna linia: najcięższa składowa → pierwsza (albo jej) podpowiedź z wskazniki.py; Kit niczego nie liczy."""
        w = self._wglad(klucz, kto)
        if not w:
            return "brak danych" + (" (SF-289)" if klucz in ("presja", "hp") and kto not in (None, "", "damian", "agata")
                                    else "")
        sk = w.get("skladowe") or []
        podp = w.get("podpowiedzi") or []
        if klucz == "energia":
            u = max((s for s in sk if s.get("ubytek")), key=lambda s: s["ubytek"], default=None)
            if not u:
                return "pełna → nic do zrobienia"
            n = u["ubytek"]
            pola = "pole" if n == 1 else "pola" if 2 <= n <= 4 else "pól"
            return f"{u['nazwa']} −{n} {pola} ({u.get('opis', '')}) → {_dzialanie(podp, u['nazwa'])}"
        if klucz == "presja":
            s = max((x for x in sk if x.get("kubel") != "w_tolerancji" and x.get("pp")), key=lambda x: x["pp"], default=None)
            if not s:                                    # manifest ≤ 3 (bez kubełków pp): najcięższa po punktach
                s = max((x for x in sk if x.get("punkty")), key=lambda x: x["punkty"], default=None)
            if not s:
                return "nic po terminie → nic do zrobienia" if not podp else f"→ {_dzialanie(podp)}"
            return f"{s.get('opis', '')} → {_dzialanie(podp, s.get('opis', '').split(' (')[0])}"
        if klucz == "hp":
            hp = self.d.get("hp") or {}
            sd = hp.get("slad_damiana") or {}
            tryb = NAZWY_TRYBU.get(w.get("tryb_doby"), w.get("tryb_doby") or "")
            if "sesje" in sd:
                powod = f"{tryb} · {_l2(sd['sesje'])} h sesji + {_l2(sd['w_drodze'])} h w drodze"
            else:
                top = max(sk, key=lambda x: abs(x.get("punkty", 0)), default=None)
                powod = f"{top['nazwa']} {_znak(top['punkty'])}" if top else tryb or "bez zmian"
            if w.get("alarm"):
                powod = "! ALARM · " + powod
            return f"{powod.strip(' ·')} → {_dzialanie(podp, pomin=('tempo teraz', 'urlop dziś'))}"
        s = sk[0] if sk else {}
        powod = f"kontekst: {s['opis']}" if klucz == "mana" and s.get("opis") else (s.get("opis") or s.get("nazwa") or "")
        return f"{powod} → {_dzialanie(podp)}".strip()

    def _wglad(self, klucz: str, kto: str | None) -> dict | None:
        d = self.d
        if klucz == "presja":
            return (self._pr(kto) or {}).get("wglad")
        if klucz == "hp" and kto not in (None, "", "damian"):
            return None
        return (d.get(klucz) or {}).get("wglad")

    def sekcja(self, klucz: str, etykieta: str, procent, kolor: str, kto: str | None) -> list[str]:
        w = self._wglad(klucz, kto)
        if not w or procent is None:
            return []
        ik = self.ikony.get(klucz, "")
        wart = f"{procent} %"
        out = ["", self._k(kolor, f"{ik} {etykieta} {wart}") + self._trend(klucz, w.get("trend"))]
        for s in w.get("skladowe") or []:
            out.append("   · " + self._skladowa(klucz, s))
        if klucz == "presja" and w.get("obciazenie"):        # v4: informacyjnie, bez koloru alarmowego (manifest § 2)
            out.append(self._k(SZARY, "   · " + w["obciazenie"].get("opis", "")))
        if klucz == "presja" and w.get("tendencja"):
            out.append("   · " + self._tendencja_presji(w["tendencja"]))
        if klucz == "hp":
            pod = w.get("podglad_dzis") or {}
            if pod.get("zmiana") is not None:
                out.append(f"   · dziś do teraz {_znak(pod['zmiana'])} ({pod.get('godzin') or 0} h z próbek;"
                           " sen, kroki i kalendarz dolicza /sleep-time)")
            if w.get("alarm"):
                out.append("   " + self._k(KOLOR["hp"], "! " + w["alarm"]))
        podp = w.get("podpowiedzi") or []
        if klucz == "presja" and w.get("reakcja"):
            podp = podp + [w["reakcja"]]
        out += [f"   → {p}" for p in podp] or [self._k(SZARY, "   → nic do zrobienia")]
        return out

    def _trend(self, klucz: str, t) -> str:
        if not t:
            return ""
        if klucz == "hp" and "pkt_h" in t:                # v7: tempo teraz (znak mnożnika) — nie średnia dób
            s = f" {t.get('opis', '')} · od {_data(t.get('od'))} ({t.get('od_godzin', 0)} h)"
            return self._k(SZARY, "  ") + self.strzalka(t) + self._k(SZARY, s.replace(t.get("strzalka") or "", "", 1))
        if klucz == "hp":
            s = f" od {t.get('od_dni')} dób, {_znak(t.get('roznica', 0))} pkt vs średnia 7 dób"
            if t.get("przyczyna"):
                s += f"; ciągnie: {t['przyczyna'].get('opis')}"
            return self._k(SZARY, "  " + self.strzalka(t, SZARY if self.kolor else "") + s)
        pref = "co najmniej " if t.get("co_najmniej") else ""
        return self._k(SZARY, f"  · tak {pref}od {_data(t.get('od'))} ({_l(t.get('dni', 0))} dnia)")

    def _tendencja_presji(self, t: dict) -> str:
        """„↗ rośnie: 3 h +16,7 pp (z 10 %) · 24 h n/d” — delty liczy wskazniki.py, tu tylko tekst."""
        kier = {"rosnie": "rośnie", "maleje": "maleje", "stabilnie": "stabilnie"}.get(t.get("kierunek"), t.get("kierunek"))
        cz = []
        for okno, p in (t.get("porownania") or {}).items():
            if p is None:
                cz.append(f"{okno} n/d")
            else:
                cz.append(f"{okno} {_znak(p['delta_pp'])} pp (z {_l(p['wtedy'])} %)")
        return f"{self.strzalka(t)} {kier}: " + " · ".join(cz)

    @staticmethod
    def _skladowa(klucz: str, s: dict) -> str:
        if klucz == "energia":
            if "ubytek" in s:
                u = s["ubytek"]
                ile = f"−{u} {'pole' if u == 1 else 'pola' if 2 <= u <= 4 else 'pól'}" if u else "0"
                return f"{_dopelnij(s['nazwa'], 20)} {_dopelnij(ile, 8)} {s.get('opis', '')}"
            proc = s.get("procent")
            return f"{_dopelnij(s['nazwa'], 20)} {_dopelnij('n/d' if proc is None else f'{proc} %', 8)} {s.get('opis', '')}"
        if klucz == "presja":
            if s.get("kubel") == "w_tolerancji":           # v4: nie liczą się do presji — sam opis
                return s.get("opis", "")
            if "pp" in s:                                  # v4: kubełki tolerancji, wkład w punktach procentowych
                ile = f"{_l(s['punkty'])} pkt" if "punkty" in s else ""
                return f"{_dopelnij(s.get('opis', ''), 52)} {_dopelnij(ile, 9)} = {_l(s['pp'])} pp"
            return f"{_dopelnij(s.get('opis', ''), 40)} {_dopelnij(_l(s['punkty']) + ' pkt', 10)} = {_l(s['dni'])} dni"
        if klucz == "hp":
            return f"{_dopelnij(s['nazwa'], 40)} {_znak(s['punkty'])}"
        return f"{s.get('nazwa', '')}: {s.get('opis', '')}"


def czy_kolor(tryb: str) -> bool:
    if tryb == "zawsze":
        return True
    if tryb == "nigdy":
        return False
    return sys.stdout.isatty() and not os.environ.get("NO_COLOR")


def ekran(*, kto: str | None, wskazniki: str | None = None, kolor: str = "auto", rozbicie: bool = True,
          pelny: bool = False, dane: dict | None = None, klient=None) -> str:
    """Cały ekran jako tekst. `dane` = gotowy wynik `wskazniki.py --json` (testy, SF-289 w przyszłości).
    v0.5: domyślnie zwięzły (≤ 12 linii); `pelny=True` = dawny ekran z rozbiciem; `rozbicie=False` = same paski."""
    if dane is None:
        sciezka = znajdz_wskazniki(wskazniki)
        if not sciezka:
            raise BrakWskaznikow(
                "Ekran statusu potrzebuje scripts/lib/wskazniki.py z repo AProAgents (jedno źródło wzorów).\n"
                "Podaj ścieżkę: `sf-kit status --wskazniki <…/scripts/lib/wskazniki.py>` albo env SF_KIT_WSKAZNIKI.\n"
                "Panel w SalesForge (bez repo) — SF-289.")
        dom, manifest = dom_i_manifest(sciezka, kto)
        dane = pobierz(sciezka, dom, manifest)
    dane = dolacz_presje_z_sf(dane, kto, klient)
    e = Ekran(dane, kolor=czy_kolor(kolor))
    if pelny or not rozbicie:
        return e.rysuj(kto, rozbicie=pelny)
    return e.rysuj_zwiezle(kto)

"""Atrapa SF dla profilu komunikacji — przykład z kontraktu API v1.0 SF-622 §9 (osoby i wartości zmyślone).

v1.3.0 (29.12.2026) - APro Agents / klaudiusz-general · SF-622 E7 r3: `GET /engagement/ticket/config` (`domyslni`) i
        `GET /tenants/biezaca/czlonek` (`czlonkowie`; spoza = 404) — mail „Nowe zgłoszenie” przy `nowa-sprawa`
v1.2.0 (29.12.2026) - APro Agents / klaudiusz-general · SF-622 E7 r2: `/sprawdz` z granicami `SprawdzIn` E5 — 422 przy
        > 20 adresatach, treści > 50 000 znaków, adresie spoza wzorca albo z `odrzuc` (adresy, które „serwer” odrzuca)
v1.1.0 (29.12.2026) - APro Agents / klaudiusz-general · SF-622 E7: `POST /sprawdz` wg kontraktu §6 (nagłówek, zakazy,
        forma; tryb z warstwy Organizacji; `wynik` ok/ostrzezenie/odmowa) i `GET /tickets/{id}/watchers`; przed E13 = 405
v1.0.0 (29.12.2026) - APro Agents / cezary-dpakula · SF-622 E6 (dowód odbioru: „wynik dla przykładu z kontraktu na atrapie”)

Podstawia `Klient._wywolaj`: trasy `/profile-komunikacji/{rozstrzygnij,organizacja,nadawcy,po-adresie}`, lista z filtrami,
POST (409 na zajęty klucz zakresu) i PATCH z `wersja` (409 przy niezgodnej). Rozstrzyganie jak w kontrakcie §4: para →
osoba → organizacja → domyślny platformy, pole po polu, zakazy sumowane z gaszeniem `aktywny: false`. To NIE jest
implementacja SF (ta jest w E5) — tylko tyle, ile potrzeba, żeby sprawdzić Kit od polecenia do wydruku.
`przed_e13=True` = SF jak dziś na PROD (sprawdzone 29.12): trasy 612; „rozstrzygnij”, „organizacja” i „nadawcy” wpadają
w `/{profil_id}` i dają 422 `uuid_parsing`, a pola 622 i `zakres` w zapisie — 422 `extra_forbidden`.
"""
from __future__ import annotations

import copy
import json
import urllib.parse
import uuid

from sf_kit import api, profil

U_AGENT = "11111111-1111-4111-8111-111111111111"
U_AGATA = "22222222-2222-4222-8222-222222222222"
NADAWCY = [{"user_id": U_AGENT, "nazwa": "Agent Przykład", "rodzaj": "agent", "slug": "agent-przyklad", "zrodlo": "czlonek"},
           {"user_id": U_AGATA, "nazwa": "Agata", "rodzaj": "agent", "slug": "agata", "zrodlo": "flota"}]
DOMYSLNY = {"forma_zwrotu": "pan_pani", "naglowek": "Dzień dobry,", "ton": "L1", "jezyk": "pl", "tryb_sprawdzania": "ostrzez"}
SKALARNE = ("forma_zwrotu", "zwrot", "naglowek", "podpis", "ton", "styl", "kto_pisze", "jezyk", "kanal_preferowany",
            "kanaly_dozwolone", "tryb_sprawdzania", "polityka_terminow")


def warstwy_przykladu() -> list[dict]:
    """Kontrakt §9: organizacja · osoba jan@ · osoba anna@ · para anna@ × agent-przyklad."""
    return [
        {"id": "p-org", "zakres": "organizacja", "email": None, "nadawca_user_id": None, "wersja": 3, "forma_zwrotu": "ty",
         "naglowek": "Cześć,", "ton": "L1", "styl": "krótko, po ludzku", "tryb_sprawdzania": "ostrzez",
         "zakazy": [{"id": "z-org-1", "fraza": "Państwo", "aktywny": True},
                    {"id": "z-org-2", "fraza": "Szanowni", "aktywny": True}], "reguly": [], "przyklady": []},
        {"id": "p-jan", "zakres": "osoba", "email": "jan@przyklad.test", "nadawca_user_id": None, "wersja": 2,
         "naglowek": "Cześć Jan,", "zwrot": "Janie", "kto_pisze": "Damian; agenci szkicują",
         "zakazy": [], "reguly": [], "przyklady": []},
        {"id": "p-anna", "zakres": "osoba", "email": "anna@przyklad.test", "nadawca_user_id": None, "wersja": 1,
         "naglowek": "Cześć Anna,", "styl": "konkretnie, z listą kroków", "zakazy": [], "reguly": [], "przyklady": []},
        {"id": "p-para", "zakres": "para", "email": "anna@przyklad.test", "nadawca_user_id": U_AGENT, "wersja": 1,
         "naglowek": "Hej Anna,", "podpis": "Agent (Przykład)",
         "zakazy": [{"id": "z-para-1", "fraza": "Dzień dobry", "aktywny": True}], "reguly": [], "przyklady": []},
    ]


#: Kontrakt §6 (kopia słowników E5 `rozstrzyganie.py`, tylko na potrzeby atrapy).
_GRZECZNOSCIOWE = ("Pan", "Pani", "Państwo", "Szanowni")
_BEZPOSREDNIE = ("Cześć", "Hej")


def _wzorzec(fraza: str):
    import re
    return re.compile(r"(?<!\w)" + re.escape(fraza.strip()) + r"(?!\w)", re.IGNORECASE)


class AtrapaSF:
    def __init__(self, *, przed_e13: bool = False, ja: str = U_AGATA, tryb: str | None = None,
                 obserwujacy: list[dict] | None = None, odrzuc: tuple = (), domyslni: list | None = None,
                 czlonkowie: tuple = ("agata@zespol.test",)):
        self.warstwy = warstwy_przykladu()
        self.przed_e13, self.ja = przed_e13, ja
        if tryb:
            self._warstwa("organizacja")["tryb_sprawdzania"] = tryb
        self.obserwujacy = obserwujacy if obserwujacy is not None else []
        self.zapisy: list[tuple[str, str, dict]] = []
        self.sprawdzenia: list[dict] = []
        self.odrzuc = {a.lower() for a in odrzuc}
        self.domyslni, self.czlonkowie = domyslni, {c.lower() for c in czlonkowie}
        self.odrzucone: list[dict] = []          # ciała `/sprawdz`, które dostały 422 (do asercji partii)

    def sprawdz(self, cialo: dict) -> dict:
        """Kontrakt §6: uwagi per odbiorca (nagłówek = pierwsza niepusta linia, zakazy całym słowem, forma), tryb z Org."""
        tresc = cialo.get("tresc") or ""
        nadawca = cialo.get("nadawca") or self.ja
        linia = next((l.strip() for l in tresc.splitlines() if l.strip()), "")
        organizacja = self.rozstrzygnij(None, None)
        odbiorcy = [a.strip().lower() for a in cialo.get("odbiorcy") or []]
        profile = [(a, self.rozstrzygnij(a, nadawca)) for a in odbiorcy] or [(None, organizacja)]
        uwagi = []
        for adres, p in profile:
            zr = p.get("zrodla") or {}
            nag = (p.get("naglowek") or "").strip()
            if nag and not linia.casefold().startswith(nag.casefold()):
                uwagi.append({"kod": "naglowek", "opis": f"Szkic zaczyna się od „{linia[:60]}”, profil: „{nag}”",
                              "podpowiedz": nag, "warstwa": zr.get("naglowek"), "odbiorca": adres})
            for z in p.get("zakazy") or []:
                if _wzorzec(z["fraza"]).search(tresc):
                    uwagi.append({"kod": "zakaz", "opis": f"Fraza „{z['fraza']}”", "podpowiedz": None,
                                  "warstwa": z.get("warstwa"), "odbiorca": adres})
            forma = p.get("forma_zwrotu")
            if forma in ("ty", "wy") and any(_wzorzec(s).search(tresc) for s in _GRZECZNOSCIOWE):
                uwagi.append({"kod": "forma", "opis": "Profil: na ty, a szkic ma zwrot grzecznościowy",
                              "podpowiedz": None, "warstwa": zr.get("forma_zwrotu"), "odbiorca": adres})
            elif forma in ("pan", "pani", "panstwo", "pan_pani") and any(_wzorzec(s).match(linia) for s in _BEZPOSREDNIE):
                uwagi.append({"kod": "forma", "opis": "Profil: per Pan/Pani, a szkic zaczyna się od „Cześć/Hej”",
                              "podpowiedz": p.get("naglowek"), "warstwa": zr.get("forma_zwrotu"), "odbiorca": adres})
        tryb = organizacja.get("tryb_sprawdzania") or "ostrzez"
        if tryb == "wylacz":
            uwagi = []
        wynik = "ok" if not uwagi else ("odmowa" if tryb == "odmow" else "ostrzezenie")
        return {"wynik": wynik, "tryb": tryb, "dostep": "pelny", "uwagi": uwagi,
                "profil": {**(profile[0][1] if odbiorcy else organizacja),
                           "odbiorcy": [p for a, p in profile if a is not None]}}

    def _granice_sprawdz(self, cialo: dict) -> None:
        """`SprawdzIn` z E5 (cf0d94f3): `odbiorcy` ≤ 20, `tresc` ≤ 50 000, adres wg `normalizuj_email` — inaczej 422."""
        import re
        odbiorcy = cialo.get("odbiorcy") or []
        zle = [a for a in odbiorcy if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", a.strip().lower())
               or len(a) > 200 or a.strip().lower() in self.odrzuc]
        if len(odbiorcy) > 20 or len(cialo.get("tresc") or "") > 50_000 or zle:
            self.odrzucone.append(copy.deepcopy(cialo))
            raise api.BladAPI("wysłałem coś w złym kształcie (POST /profile-komunikacji/sprawdz, 422)", kod=422,
                              szczegoly=json.dumps({"detail": [{"type": "value_error", "loc": ["body", "odbiorcy"]}]}))

    # — pomocnicze ——————————————————————————————————————————————————————————————————————————
    def _brak_trasy(self, sciezka):
        raise api.BladAPI(f"wysłałem coś w złym kształcie (GET /{sciezka}, 422)", kod=422, szczegoly=json.dumps(
            {"detail": [{"type": "uuid_parsing", "loc": ["path", "profil_id"], "msg": "Input should be a valid UUID"}]}))

    def _warstwa(self, zakres, email=None, nadawca=None):
        return next((w for w in self.warstwy if w["zakres"] == zakres and w.get("email") == email
                     and w.get("nadawca_user_id") == nadawca), None)

    def rozstrzygnij(self, email, nadawca):
        kolejka = [w for w in (self._warstwa("para", email, nadawca) if email else None,
                               self._warstwa("osoba", email) if email else None,
                               self._warstwa("organizacja")) if w]
        wynik = {"email": email, "nadawca_user_id": nadawca, "dostep": "pelny",
                 "warstwa": kolejka[0]["zakres"] if kolejka else "platforma"}
        zrodla = {}
        for pole in SKALARNE:
            for w in kolejka:
                if w.get(pole) not in (None, "", []):
                    wynik[pole], zrodla[pole] = w[pole], w["zakres"]
                    break
            else:
                if pole in DOMYSLNY:
                    wynik[pole], zrodla[pole] = DOMYSLNY[pole], "platforma"
        po_id = {}
        for w in reversed(kolejka):                       # od Organizacji w dół: niższa gasi wyższą
            for z in w.get("zakazy") or []:
                if z.get("fraza"):
                    po_id[z["id"]] = {**z, "warstwa": w["zakres"]}
                elif z.get("aktywny") is False:
                    po_id.pop(z["id"], None)
        wynik["zakazy"] = [z for z in po_id.values() if z.get("aktywny", True)]
        wynik["reguly"], wynik["przyklady"], wynik["zrodla"] = [], [], zrodla
        return wynik

    # — trasy ————————————————————————————————————————————————————————————————————————————————
    def __call__(self, metoda, sciezka, *, cialo=None, dodatkowe=None):
        url = urllib.parse.urlparse(sciezka)
        q = dict(urllib.parse.parse_qsl(url.query))
        sciezka_bez = url.path
        if self.przed_e13 and sciezka_bez.rsplit("/", 1)[-1] in ("rozstrzygnij", "organizacja", "nadawcy"):
            self._brak_trasy(sciezka_bez)
        if self.przed_e13 and cialo and any(k in cialo for k in (*profil.POLA_622, "zakres", "nadawca_user_id")):
            raise api.BladAPI("wysłałem coś w złym kształcie (422)", kod=422, szczegoly=json.dumps(
                {"detail": [{"type": "extra_forbidden", "loc": ["body", "naglowek"]}]}))
        if metoda == "POST" and sciezka_bez == "profile-komunikacji/sprawdz":
            if self.przed_e13:          # PROD 29.12: ścieżka pasuje do `/{profil_id}` (GET/PATCH/DELETE) → 405
                raise api.BladAPI("nie wolno (POST /profile-komunikacji/sprawdz, 405)", kod=405,
                                  szczegoly=json.dumps({"detail": "Method Not Allowed"}))
            self._granice_sprawdz(cialo)
            self.sprawdzenia.append(copy.deepcopy(cialo))
            return self.sprawdz(cialo)
        if metoda == "GET" and sciezka_bez.startswith("tickets/") and sciezka_bez.endswith("/watchers"):
            return copy.deepcopy(self.obserwujacy)
        if metoda == "GET" and sciezka_bez == "engagement/ticket/config":
            return {"entity_type": "ticket", "config": {"domyslni_obserwujacy_api": copy.deepcopy(self.domyslni)}}
        if metoda == "GET" and sciezka_bez == "tenants/biezaca/czlonek":
            if (q.get("email") or "").lower() not in self.czlonkowie:
                raise api.BladAPI("nie ma takiego obiektu (404)", kod=404)
            return {"user_id": "u-" + q["email"], "email": q["email"]}
        if metoda == "GET" and sciezka_bez == "profile-komunikacji/nadawcy":
            return {"items": copy.deepcopy(NADAWCY)}
        if metoda == "GET" and sciezka_bez == "profile-komunikacji/rozstrzygnij":
            return self.rozstrzygnij(q.get("email"), q.get("nadawca") or self.ja)
        if metoda == "GET" and sciezka_bez == "profile-komunikacji/organizacja":
            w = self._warstwa("organizacja")
            if not w:
                raise api.BladAPI("nie ma takiego obiektu (404)", kod=404)
            return copy.deepcopy(w)
        if metoda == "GET" and sciezka_bez == "profile-komunikacji/po-adresie":
            w = self._warstwa("osoba", q.get("email"))
            if not w:
                raise api.BladAPI("nie ma takiego obiektu (404)", kod=404)
            return {k: v for k, v in copy.deepcopy(w).items() if not (self.przed_e13 and k in profil.POLA_622)}
        if metoda == "GET" and sciezka_bez == "profile-komunikacji":
            items = [w for w in self.warstwy if (not q.get("zakres") or w["zakres"] == q["zakres"])
                     and (not q.get("nadawca") or w.get("nadawca_user_id") == q["nadawca"])
                     and (not q.get("q") or q["q"] in (w.get("email") or ""))]
            return {"items": copy.deepcopy(items), "total": len(items)}
        if metoda == "POST" and sciezka_bez == "profile-komunikacji":
            self.zapisy.append((metoda, sciezka_bez, copy.deepcopy(cialo)))
            cialo = {"zakres": "osoba", **cialo}                      # domyślny zakres jak w E5 (`ProfilCreate`)
            if self._warstwa(cialo["zakres"], cialo.get("email"), cialo.get("nadawca_user_id")):
                raise api.Konflikt("ktoś zmienił ten obiekt przed tobą (POST …, 409).", kod=409)
            nowy = {"id": str(uuid.uuid4()), "wersja": 1, "email": None, "nadawca_user_id": None, "zakazy": [],
                    "reguly": [], "przyklady": [], **copy.deepcopy(cialo)}
            self.warstwy.append(nowy)
            return copy.deepcopy(nowy)
        if metoda == "PATCH" and sciezka_bez.startswith("profile-komunikacji/"):
            self.zapisy.append((metoda, sciezka_bez, copy.deepcopy(cialo)))
            w = next(w for w in self.warstwy if w["id"] == sciezka_bez.rsplit("/", 1)[1])
            if cialo["wersja"] != w["wersja"]:
                raise api.Konflikt("ktoś zmienił ten obiekt przed tobą (PATCH …, 409).", kod=409)
            w.update({k: v for k, v in cialo.items() if k != "wersja"})
            w["wersja"] += 1
            return copy.deepcopy(w)
        raise AssertionError(f"atrapa nie zna {metoda} {sciezka}: {json.dumps(cialo)}")

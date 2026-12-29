"""Atrapa SF dla profilu komunikacji — przykład SECO z kontraktu API v1.0 SF-622 §9 (wartości ilustracyjne, nie dane SECO).

v1.0.0 (29.12.2026) - APro Agents / cezary-dpakula · SF-622 E6 (dowód odbioru: „wynik dla przykładu SECO na atrapie”)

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

U_KSECO = "11111111-1111-4111-8111-111111111111"
U_AGATA = "22222222-2222-4222-8222-222222222222"
NADAWCY = [{"user_id": U_KSECO, "nazwa": "Klaudiusz SECO", "rodzaj": "agent", "slug": "klaudiusz-seco", "zrodlo": "czlonek"},
           {"user_id": U_AGATA, "nazwa": "Agata", "rodzaj": "agent", "slug": "agata", "zrodlo": "flota"}]
DOMYSLNY = {"forma_zwrotu": "pan_pani", "naglowek": "Dzień dobry,", "ton": "L1", "jezyk": "pl", "tryb_sprawdzania": "ostrzez"}
SKALARNE = ("forma_zwrotu", "zwrot", "naglowek", "podpis", "ton", "styl", "kto_pisze", "jezyk", "kanal_preferowany",
            "kanaly_dozwolone", "tryb_sprawdzania", "polityka_terminow")


def warstwy_seco() -> list[dict]:
    """Kontrakt §9: organizacja · osoba emil@ · osoba maia@ · para maia@ × k-seco."""
    return [
        {"id": "p-org", "zakres": "organizacja", "email": None, "nadawca_user_id": None, "wersja": 3, "forma_zwrotu": "ty",
         "naglowek": "Cześć,", "ton": "L1", "styl": "krótko, po ludzku", "tryb_sprawdzania": "ostrzez",
         "zakazy": [{"id": "z-org-1", "fraza": "Państwo", "aktywny": True},
                    {"id": "z-org-2", "fraza": "Szanowni", "aktywny": True}], "reguly": [], "przyklady": []},
        {"id": "p-emil", "zakres": "osoba", "email": "emil@seco.test", "nadawca_user_id": None, "wersja": 2,
         "naglowek": "Cześć Emil,", "zwrot": "Emilu", "kto_pisze": "Damian; agenci szkicują",
         "zakazy": [], "reguly": [], "przyklady": []},
        {"id": "p-maia", "zakres": "osoba", "email": "maia@seco.test", "nadawca_user_id": None, "wersja": 1,
         "naglowek": "Cześć Maia,", "styl": "konkretnie, z listą kroków", "zakazy": [], "reguly": [], "przyklady": []},
        {"id": "p-para", "zakres": "para", "email": "maia@seco.test", "nadawca_user_id": U_KSECO, "wersja": 1,
         "naglowek": "Hej Maia,", "podpis": "Klaudiusz (SECO)",
         "zakazy": [{"id": "z-para-1", "fraza": "Dzień dobry", "aktywny": True}], "reguly": [], "przyklady": []},
    ]


class AtrapaSF:
    def __init__(self, *, przed_e13: bool = False, ja: str = U_AGATA):
        self.warstwy = warstwy_seco()
        self.przed_e13, self.ja = przed_e13, ja
        self.zapisy: list[tuple[str, str, dict]] = []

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

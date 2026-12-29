"""SF-622 E7 r3 — próba Kita (`forma.sprawdz`) na prawdziwym routerze `/profile-komunikacji/sprawdz` z E5.

v1.0.0 (29.12.2026) - APro Agents / klaudiusz-general

Router, schemat `SprawdzIn` i `rozstrzyganie.sprawdz` są z gałęzi `borys/sf622-e5-api` (worktree tymczasowy).
Podstawione tylko: `_ma_dostep` = False (profil domyślny platformy, bez bazy) i `_gotowe_622` = nic. Baza: brak,
zapisów: brak, wysyłki: brak. Uruchomienie: PYTHONPATH=<worktree>/backend:<kit> python proba_e5_sprawdz.py
"""
import json
import sys
import uuid
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.dependencies import get_principal
from app.modules.profile_komunikacji import router as r

from sf_kit import api, forma

r._ma_dostep = lambda principal, db: False
r._gotowe_622 = lambda db: None
app = FastAPI()
app.include_router(r.router)
app.dependency_overrides[get_db] = lambda: None
app.dependency_overrides[get_principal] = lambda: SimpleNamespace(tenant_id=uuid.uuid4(), user_id=None,
                                                                 projekty_widoczne=None)
http = TestClient(app)
wywolania = []


def wywolaj(metoda, sciezka, *, cialo=None, dodatkowe=None):
    odp = http.request(metoda, "/api/v1/" + sciezka.split("?")[0], json=cialo)
    wywolania.append((len((cialo or {}).get("odbiorcy") or []), len((cialo or {}).get("tresc") or ""), odp.status_code))
    if odp.status_code >= 400:
        raise api.BladAPI(f"SF odpowiedział {odp.status_code}", kod=odp.status_code, szczegoly=odp.text)
    return odp.json()


k = api.Klient.__new__(api.Klient)
k._wywolaj = wywolaj
ZLY = "Cześć,\n\nraport w załączeniu."            # profil domyślny platformy: „Dzień dobry,”, per Pan/Pani
wynik = {}

# 1. Surowe granice E5 (bez Kita) — dowód, skąd 422.
for nazwa, cialo in (("1 zły adres", {"odbiorcy": ["jan(at)przyklad"], "tresc": ZLY}),
                     ("21 adresatów", {"odbiorcy": [f"o{i}@x.pl" for i in range(21)], "tresc": ZLY}),
                     ("20 adresatów", {"odbiorcy": [f"o{i}@x.pl" for i in range(20)], "tresc": ZLY}),
                     ("50 001 znaków", {"odbiorcy": ["a@x.pl"], "tresc": "x" * 50_001}),
                     ("50 000 znaków", {"odbiorcy": ["a@x.pl"], "tresc": "x" * 50_000})):
    wynik[f"surowo: {nazwa}"] = http.post("/api/v1/profile-komunikacji/sprawdz", json=cialo).status_code

# 2. Kit (`forma.sprawdz`) na tym samym serwerze.
for nazwa, odbiorcy, tresc in (("zły adres + 1 dobry", ["jan(at)przyklad", "jan@przyklad.test"], ZLY),
                               ("25 adresatów", [f"o{i:02d}@przyklad.test" for i in range(25)], ZLY),
                               ("treść 60 000 znaków", ["jan@przyklad.test"], ZLY + "x" * 60_000)):
    wywolania.clear()
    w = forma.sprawdz(k, tresc, odbiorcy, kanal="email")
    wynik[f"Kit: {nazwa}"] = {"wynik": w.wynik, "powod": w.powod, "pominiete": w.pominiete, "wolno": w.wolno,
                             "wywolania (odbiorcy, znaki, HTTP)": list(wywolania),
                             "uwag": len((w.odpowiedz or {}).get("uwagi") or [])}
json.dump(wynik, sys.stdout, ensure_ascii=False, indent=1)
print()

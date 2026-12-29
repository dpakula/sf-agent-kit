"""SF-751 — `sf-kit pojazdy <serwis>`: stok aut z CRM dealera (0.25.11).

v1.1.0 (29.12.2026) - APro Agents / arek-sf · G4 czas polski w „stan na”, G7 statusy agregatów po ludzku, pomoc G2/G6/H5/H6
v1.0.0 (24.12.2026) - APro Agents / arek-sf

CZEGO PILNUJĘ
═════════════
1. Klient woła `pojazdy/<serwis>?…` (slug zakodowany w ścieżce), parametry tylko podane.
2. Zły status / limit poza 1–500 / strona < 1 / ujemna cena → kod 2, ZERO żądań.
3. Wynik czytelny: nagłówek ze stanem i ostrzeżeniem o nieaktualnych danych, agregaty, auta, „Dalej”, braki źródła.
4. 404 → kod 1 i podpowiedź o `--org` (stok udostępniony innej Organizacji); `--json` = poprawny JSON.
5. Polecenie jest w przeglądzie (`pomoc`) i w AGENT.md (`pomoc pojazdy`, `pomoc logowanie`).
"""
import contextlib
import io
import json
import pathlib
import unittest
from types import SimpleNamespace

from sf_kit import cli, przeglad
from sf_kit.api import BladAPI, Klient

AUTO = {"id": "0fd7a9ac-9947-49a9-94ba-c5ffafc7a735", "model": "BAIC 3", "wersja": "3 Luxury_PY26", "paliwo": "Benzynowy",
        "kolor": "Perłowy biały", "status": "od_reki", "salon": "LUBLIN - FIX FORUM LIDER", "cena_katalogowa": 84900.0,
        "cena_oferta": 74900.0, "rabat": 10000, "cena_aktualna": 74900.0, "rok_modelowy": 2025}
ODP = {"serwis": "baic-fixforum", "stan_na": "2026-12-24T00:53:00+00:00", "zmiana_stoku_at": None, "nieaktualne": False,
       "razem": 301, "strona": 1, "limit": 1, "agregaty": None, "pojazdy": [AUTO], "brak_w_zrodle": ["VIN (…)"]}
AGG = {"model_status": [{"model": "BAIC 3", "razem": 163, "od_reki": 7, "w_drodze": 156, "rezerwacja": 0, "inne": 0,
                         "cena_od": 74900.0, "cena_do": 84900.0}],
       "status": [{"klucz": "w_drodze", "ile": 241}], "rocznik": [{"klucz": 2025, "ile": 241}], "paliwo": [],
       "salon_status": [{"klucz": "LUBLIN · w_drodze", "salon": "LUBLIN", "status": "w_drodze", "ile": 61}],
       "z_cena_oferta": 57}


class AtrapaKlienta:
    def __init__(self, odp=None, pada=None):
        self.odp, self.pada, self.wolania = odp or ODP, pada, []

    def pojazdy(self, serwis, parametry):
        self.wolania.append((serwis, parametry))
        if self.pada:
            raise self.pada
        return self.odp


def _args(**kw):
    baza = {"serwis": "baic-fixforum", "status": None, "model": None, "salon": None, "rocznik": None, "paliwo": None,
            "cena_do": None, "limit": 100, "strona": 1, "agregaty": False, "json": False, "org": "autera"}
    baza.update(kw)
    return SimpleNamespace(**baza)


class TestKlientTrasy(unittest.TestCase):
    def test_trasa_i_parametry(self):
        k = Klient.__new__(Klient)
        wolane = []
        k._wywolaj = lambda metoda, sciezka, **kw: wolane.append((metoda, sciezka)) or {"razem": 0}
        k.pojazdy("baic-fixforum", {"limit": 5, "strona": 2, "agregaty": "tak", "model": "BAIC 5"})
        k.pojazdy("zly/../slug", {"limit": 1})
        self.assertEqual(wolane[0], ("GET", "pojazdy/baic-fixforum?limit=5&strona=2&agregaty=tak&model=BAIC+5"))
        self.assertEqual(wolane[1], ("GET", "pojazdy/zly%2F..%2Fslug?limit=1"))
        k._wywolaj = lambda *a, **kw: None
        self.assertEqual(k.pojazdy("x", {}), {})


class ZAtrapa(unittest.TestCase):
    def setUp(self):
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_i_organizacja)
        cli.konfiguracja.wczytaj = lambda: SimpleNamespace(adres="https://sales-forge.pl")
        self.klient = AtrapaKlienta()
        cli._klient_i_organizacja = lambda konf, args: (self.klient, SimpleNamespace(slug="autera"))

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient_i_organizacja = self._stare

    def wolaj(self, **kw):
        wyj, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(wyj), contextlib.redirect_stderr(err):
            kod = cli.polecenie_pojazdy(_args(**kw))
        return kod, wyj.getvalue(), err.getvalue()


class TestWejscie(ZAtrapa):
    def test_zle_argumenty_bez_zadania(self):
        for kw in ({"status": ["zamowiony"]}, {"limit": 501}, {"limit": 0}, {"strona": 0}, {"cena_do": -1.0}):
            kod, _, err = self.wolaj(**kw)
            self.assertEqual(kod, 2, kw)
            self.assertTrue(err)
        self.assertEqual(self.klient.wolania, [])

    def test_parametry_tylko_podane(self):
        self.wolaj(status=["od_reki,rezerwacja"], salon="lublin", cena_do=110000.0, agregaty=True)
        serwis, par = self.klient.wolania[0]
        self.assertEqual(serwis, "baic-fixforum")
        self.assertEqual(par, {"limit": 100, "strona": 1, "agregaty": "tak", "status": "od_reki,rezerwacja",
                               "salon": "lublin", "cena_do": 110000.0})


class TestWynik(ZAtrapa):
    def test_lista_dalej_i_braki(self):
        kod, wyj, _ = self.wolaj()
        self.assertEqual(kod, 0)
        self.assertIn("Stok baic-fixforum: 301 aut", wyj)
        self.assertIn("BAIC 3 3 Luxury_PY26 · Perłowy biały · Benzynowy · 2025 · od ręki · LUBLIN - FIX FORUM LIDER", wyj)
        self.assertIn("74 900 zł (katalog 84 900 zł)", wyj)
        self.assertIn("Dalej: dopisz --strona 2", wyj)
        self.assertIn("Źródło nie podaje: VIN", wyj)
        self.assertNotIn("NIEAKTUALNE", wyj)

    def test_agregaty_i_nieaktualne(self):
        self.klient.odp = {**ODP, "agregaty": AGG, "nieaktualne": True, "razem": 1}
        kod, wyj, _ = self.wolaj(agregaty=True)
        self.assertIn("DANE NIEAKTUALNE", wyj)
        self.assertIn("BAIC 3: 163 · 7 · 156 · 0 · 74 900 zł–84 900 zł", wyj)
        self.assertIn("LUBLIN · W drodze do salonu: 61", wyj)
        self.assertNotIn("Dalej", wyj)

    def test_agregaty_statusy_po_ludzku_G7(self):
        """Etykiety jak SF `pojazdy.ETYKIETY_STATUSU` (po kluczach API `stok.STATUSY`); surowy klucz nie wychodzi."""
        agg = {**AGG, "status": [{"klucz": "w_drodze", "ile": 241}, {"klucz": "od_reki", "ile": 60},
                                 {"klucz": "rezerwacja", "ile": 1}],
               "salon_status": [{"klucz": "LUBLIN · od_reki", "salon": "LUBLIN", "status": "od_reki", "ile": 7}]}
        self.klient.odp = {**ODP, "agregaty": agg}
        _, wyj, _ = self.wolaj(agregaty=True)
        self.assertIn("Status: W drodze do salonu 241, Dostępny od ręki 60, Zarezerwowany 1", wyj)
        self.assertIn("LUBLIN · Dostępny od ręki: 7", wyj)
        self.assertNotIn("od_reki", wyj)
        self.assertNotIn("w_drodze", wyj)

    def test_agregaty_status_nieznany_zostaje(self):
        self.klient.odp = {**ODP, "agregaty": {**AGG, "status": [{"klucz": "nowy_status", "ile": 2}],
                                               "salon_status": [{"klucz": "LUBLIN · x", "ile": 3}]}}
        _, wyj, _ = self.wolaj(agregaty=True)
        self.assertIn("Status: nowy_status 2", wyj)
        self.assertIn("LUBLIN · x: 3", wyj)

    def test_stan_na_w_czasie_polskim_G4(self):
        """Zima +1 h, lato +2 h, bez sekund i mikrosekund; JSON zostaje w UTC (bez zmian)."""
        self.klient.odp = {**ODP, "stan_na": "2026-12-29T17:05:42.123456+00:00"}
        _, wyj, _ = self.wolaj()
        self.assertIn("stan na 29.12.2026 18:05", wyj)
        self.assertNotIn("17:05", wyj)
        self.klient.odp = {**ODP, "stan_na": "2026-07-01T22:30:00+00:00"}
        _, wyj, _ = self.wolaj()
        self.assertIn("stan na 02.07.2026 00:30", wyj)
        self.klient.odp = {**ODP, "stan_na": "2026-12-29T17:05:42.123456+00:00"}
        _, wyj, _ = self.wolaj(json=True)
        self.assertEqual(json.loads(wyj)["stan_na"], "2026-12-29T17:05:42.123456+00:00")

    def test_stan_na_bez_strefy_to_utc_i_brak_odczytu(self):
        from sf_kit import pojazdy_stok
        self.assertEqual(pojazdy_stok.czas_polski("2026-12-29T17:05:00"), "29.12.2026 18:05")
        self.assertEqual(pojazdy_stok.czas_polski("2026-12-29T17:05:00Z"), "29.12.2026 18:05")
        self.assertEqual(pojazdy_stok.czas_polski("bzdura"), "bzdura")
        self.klient.odp = {**ODP, "stan_na": None, "nieaktualne": True}
        _, wyj, _ = self.wolaj()
        self.assertIn("stan na brak udanego odczytu", wyj)

    def test_json(self):
        kod, wyj, _ = self.wolaj(json=True)
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(wyj)["razem"], 301)

    def test_404_podpowiada_org(self):
        self.klient.pada = BladAPI("nie ma", kod=404)
        kod, _, err = self.wolaj()
        self.assertEqual(kod, 1)
        self.assertIn("--org", err)
        self.assertIn("autera", err)


class TestPomoc(unittest.TestCase):
    def test_przeglad_i_tematy(self):
        agent_md = przeglad.czytaj_agent_md(pathlib.Path(cli.__file__).resolve().parents[1] / "AGENT.md")
        self.assertTrue(przeglad.temat(agent_md, "pojazdy"))
        self.assertTrue(przeglad.temat(agent_md, "logowanie"))
        parser = cli.zbuduj_parser()
        wyj = io.StringIO()
        with contextlib.redirect_stdout(wyj), contextlib.suppress(SystemExit):
            parser.parse_args(["pojazdy", "--help"])
        self.assertIn("--agregaty", wyj.getvalue())


if __name__ == "__main__":
    unittest.main()


class TestPomocLogowanie0251(unittest.TestCase):
    """0.25.11 (ireneusz, 24.12): temat „logowanie” — sekcja 10h z uzupełnieniem 2FA, kody zapasowe, step-up, 423."""

    def test_temat_logowanie_ma_uzupelnienie(self):
        from pathlib import Path
        from sf_kit import przeglad
        agent_md = przeglad.czytaj_agent_md(Path(__file__).resolve().parent.parent / "AGENT.md")
        trafione = przeglad.temat(agent_md, "logowanie")
        self.assertTrue(any(t.startswith("10h. Logowanie") for t, _ in trafione), [t for t, _ in trafione])
        tekst = "\n".join(tresc for _, tresc in trafione)
        for fraza in ("TOTP", "Kody zapasowe", "/auth/2fa/step-up {code}", "423 to nie 401",
                      "Klucz API (Kit, agenci) blokady nie dotyczy", "/.well-known/webauthn",
                      "nie przyjmuje, nie przechowuje i nie przekazuje"):
            self.assertIn(fraza, tekst, fraza)

    def test_temat_logowanie_0_25_19_zgodny_z_sf(self):
        """0.25.19 (SF-752, Agata 24.12): trasy jak w SF PROD c5860555 / apro-auth cc477b70, nie z pamięci.
        Pilnuje poprawek względem 0.25.11: step-up to jedno `POST /auth/2fa/step-up` (TOTP), nie
        `step-up-challenge`/`step-up-verify` (404 na PROD); włączenie 2FA to `setup/totp` | `setup/email` + `verify-setup`."""
        from pathlib import Path
        from sf_kit import przeglad
        agent_md = przeglad.czytaj_agent_md(Path(__file__).resolve().parent.parent / "AGENT.md")
        tekst = "\n".join(tresc for _, tresc in przeglad.temat(agent_md, "logowanie"))
        for zle in ("step-up-challenge", "step-up-verify", "POST /api/v1/auth/2fa/setup`", "`/2fa/setup`, potem"):
            self.assertNotIn(zle, tekst, zle)
        for fraza in ("GET /auth/2fa/setup/totp", "POST /auth/2fa/setup/email", "verify-setup {method: \"totp\"",
                      "POST /auth/2fa/disable {code}", "/auth/2fa/verify-backup-code", "X-Step-Up-Token",
                      "Dwa rodzaje kodów zapasowych", "POST /me/kody-zapasowe", "Użyj kodu zapasowego",
                      "POST /auth/recovery/verify {email, code}", "wyłącza 2FA", "POST /auth/devices/trust",
                      "Najwyżej 10 urządzeń", "POST /auth/logout-all", "Co powiedzieć użytkownikowi",
                      "Nie pamiętam hasła", "Zgubiłem telefon", "Znane luki", "require_2fa",
                      "Świeże uwierzytelnienie", "apro-auth v0.7.2", "cc477b70"):
            self.assertIn(fraza, tekst, fraza)

    def test_temat_2fa_0_25_20_stan_poprawek(self):
        """0.25.20 (Agata 24.12, SF-752): `pomoc 2fa` trafia w § 10h; drogi logowania, wyzwanie, 429, kody raz,
        ostrzeżenie „2FA nie włączać do wgrania hotfiksu i poprawki ekranu” i stan poprawek (hotfix/ekran/wymóg)."""
        from pathlib import Path
        from sf_kit import przeglad
        agent_md = przeglad.czytaj_agent_md(Path(__file__).resolve().parent.parent / "AGENT.md")
        trafione = przeglad.temat(agent_md, "2fa")
        self.assertTrue(any(t.startswith("10h. Logowanie") for t, _ in trafione), [t for t, _ in trafione])
        tekst = " ".join("\n".join(tresc for _, tresc in trafione).split())
        for fraza in ("2FA nie włączać do wgrania hotfiksu i poprawki ekranu", "/auth/login", "/auth/verify-code",
                      "/auth/haslo", "/auth/kod/zweryfikuj", "requires_2fa", "temp_token", "/auth/2fa/verify", "429",
                      "działać **raz**", "931b927b", "sf752-panel-2fa", "sf752-require-2fa",
                      "`recovery/verify` kończy się błędem 500", "Znane luki i stan poprawek"):
            self.assertIn(fraza, tekst, fraza)
        self.assertNotIn("Panel nie ma dziś tego ekranu: to droga przez API", tekst)
        self.assertIn("`POST /auth/login` (e-mail + hasło) i `POST /auth/verify-code` (starszy kod e-mailem) — wyzwanie "
                      "zwrócą po wgraniu hotfiksu SF-752", tekst)

    def test_temat_2fa_zdania_bezpieczenstwa(self):
        """Bramka 0.25.20 seweryna (accb15d6): T1, T2, T4, T6, T7 przeżyły — zdania, od których zależy, co agent powie."""
        from pathlib import Path
        from sf_kit import przeglad
        agent_md = przeglad.czytaj_agent_md(Path(__file__).resolve().parent.parent / "AGENT.md")
        tekst = " ".join("\n".join(tr for _, tr in przeglad.temat(agent_md, "2fa")).replace("\n>", "\n").split())
        for fraza in ("(borys, `931b927b`, bramka zielona, czeka na wgranie)",           # T1: hotfix NIE wgrany
                      "Bramka czerwona: kod zapasowy 2FA działa więcej niż raz",          # T2
                      "(arek, gałąź `sf752-panel-2fa`, `5146b3e7`)",                      # SHA ekranu (zad. 58bed586)
                      "Kto już ma 2FA, nie wyłącza go.",                                  # T4
                      "Limit: 5 prób na 5 minut, potem 429",                              # T6
                      "(borys, gałąź `sf752-require-2fa`, za flagą)"):                    # T7
            self.assertIn(fraza, tekst, fraza)
        for zle in ("hotfix wgrany", "niech go wyłączy", "domyślnie włączon"):
            self.assertNotIn(zle, tekst.lower(), zle)

    def test_strony_pliki_w_wydaniu_szkielet(self):
        """0.25.20 szkielet → 0.25.22: odpowiedź borysa z kodu (c3725da7): wydanie bierze całą bibliotekę, usunięcie bez
        kosza, przywrócenie z bieżącej biblioteki, wycofanie z kosza (3), luka PDF pod `/assets/dok/`."""
        from pathlib import Path
        from sf_kit import przeglad
        agent_md = przeglad.czytaj_agent_md(Path(__file__).resolve().parent.parent / "AGENT.md")
        trafione = przeglad.temat(agent_md, "pliki w wydaniu")
        self.assertEqual(len(trafione), 1, [t for t, _ in trafione])
        tekst = " ".join(trafione[0][1].split())
        for fraza in ("ADVERTPR-1762", "Wydanie zabiera całą bibliotekę plików serwisu",
                      "Usunięcie pliku z biblioteki jest natychmiastowe i bez kosza",
                      "pliki z **bieżącej** biblioteki", "3 ostatnie wydania", "**zostaje** w wydaniach",
                      "`/assets/dok/<id>.pdf`", "otwórz link w przeglądarce", "pokaże puste miejsce",
                      "Nieużywany plik nic nie psuje", "nie obiecuj klientowi działających linków do PDF"):
            self.assertIn(fraza, tekst, fraza)
        for zle in ("Odpowiedź w przygotowaniu", "(szkielet", "nie obiecuj klientowi ani usunięcia"):
            self.assertNotIn(zle, tekst, zle)
        # Bramka 0.25.22 (d319fff7): P1 i P6 przeżyły — sedno odpowiedzi dla Michała przypięte całym zdaniem.
        for zdanie in ("Nieużywany obraz albo PDF jest w każdym kolejnym wydaniu, dopóki leży w bibliotece.",   # P1
                       "pliku, do którego można jeszcze wrócić, nie usuwaj. Nieużywany plik nic nie psuje."):    # P6
            self.assertIn(zdanie, tekst, zdanie)
        for zle in ("wypada z kolejnego wydania", "nieużywane pliki usuwaj", "usuwaj nieużywane"):
            self.assertNotIn(zle, tekst.lower(), zle)
        strony = "\n".join(tr for _, tr in przeglad.temat(agent_md, "10i. Strony"))
        self.assertIn("Pliki w wydaniu", strony, "szkielet siedzi w § 10i (pomoc strony)")

    def test_pomoc_zgodna_z_danymi_sf_G2_G6_H5_H6(self):
        """Wpis 42b7e5bf (SF-751): cena, statusy, rocznik, odczyt co 30 min, PIN, metody odblokowania, progi 423."""
        agent_md = przeglad.czytaj_agent_md(pathlib.Path(cli.__file__).resolve().parents[1] / "AGENT.md")
        pojazdy = " ".join(" ".join(t for _, t in przeglad.temat(agent_md, "stok aut")).split())
        for fraza in ("`--cena-do` filtruje po **cenie aktualnej**", "**„Z ceną ofertową: N”**", "w czasie polskim",
                      "„Dostępny od ręki”, „W drodze do salonu”, „Zarezerwowany”", "„3 Luxury_PY26” ma rocznik 2025",
                      "domyślnie co 30 minut", "od 10 do 1440 minut", "minęło ponad 30 minut"):
            self.assertIn(fraza, pojazdy, fraza)
        logowanie = " ".join(" ".join(t for _, t in przeglad.temat(agent_md, "logowanie")).split())
        for fraza in ("domyślnie 7 dni", "zawsze po 5 minutach", "`effective_idle_ms`", "Bezpieczeństwo → „Ustaw PIN”",
                      "`kod` i `kod_sms`", "Organizacja pozwala na kody SMS-em"):
            self.assertIn(fraza, logowanie, fraza)

    def test_numery_sekcji_10_bez_dubli(self):
        from pathlib import Path
        import re
        naglowki = re.findall(r"^### (10[a-z])\. ", (Path(__file__).resolve().parent.parent / "AGENT.md")
                              .read_text(encoding="utf-8"), re.M)
        self.assertEqual(len(naglowki), len(set(naglowki)), naglowki)

    def test_uwagi_A_radoslawa_w_pomocy(self):
        """Przegląd radosława 5b18d862 (24.12): pomoc nie obiecuje rezerwacji, mówi o UTC i o roczniku z CRM;
        w § 10h „klucz” zawsze z dopowiedzeniem (API / dostępu)."""
        from pathlib import Path
        import re
        from sf_kit import przeglad
        agent_md = przeglad.czytaj_agent_md(Path(__file__).resolve().parent.parent / "AGENT.md")
        pojazdy = " ".join(" ".join(t for _, t in przeglad.temat(agent_md, "stok aut")).split())
        for fraza in ("Rezerwacji dziś w stoku nie ma", "brak danych o rezerwacjach", "w czasie UTC",
                      "nie przeliczaj go", "nie dla klienta"):
            self.assertIn(fraza, pojazdy, fraza)
        self.assertNotIn("od ręki, w drodze i rezerwacje", pojazdy)
        logowanie = " ".join(" ".join(t for _, t in przeglad.temat(agent_md, "logowanie")).split())
        # każde „klucz/klucza/klucze/kluczy/kluczem” musi mieć zaraz po sobie „API” albo „dostępu” (H1)
        gole = [logowanie[m.start():m.start() + 30] for m in re.finditer(r"\b[Kk]lucz\w*", logowanie)
                if not re.match(r"[Kk]lucz\w* (API|dostępu)", logowanie[m.start():])
                and logowanie[m.start() - 1:m.start()] != "„"]        # cytat w zdaniu objaśniającym słowo
        self.assertEqual(gole, [], "samo „klucz” bez dopowiedzenia")

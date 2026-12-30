"""SF-669: `whoami` mówi o nadaniach zwykłym językiem, `init` ustawia Organizację domyślną (`--org`, numer z listy).

v0.1 (15.12.2026) - APro Agents / ireneusz-localhost · kolejka toru floty (Agata 15.12 20:11)

CZEGO TU PILNUJEMY
1. `po_ludzku`: każde nadanie z `/me` jest w „możesz” (znane czasownikiem, obce nazwą z SF albo kluczem — nigdy nie
   znika); znaczniki `…:off` się nie liczą; „nie możesz” = tylko ważne braki; `plans:write` obejmuje `tasks:own`.
2. `linie`: zdania z kluczem w nawiasie, braki z zaprzeczeniem i jedną linią „kto nadaje”; zero nadań = wprost.
3. `init` (dodawanie): `--org` z nadaniami = domyślna bez pytania; `--org` spoza listy albo bez nadań = zwykły wybór;
   kilka Organizacji = numerowana lista, odpowiedź numerem albo slugiem; Enter = bez domyślnej + podpowiedź
   `sf-kit ustawienia organizacja`.
4. `init` (edycja): `--org` ustawia domyślną bez pytania; numer z listy działa.

Uruchomienie: `python3 -m unittest discover -s testy`
"""
from __future__ import annotations
import builtins
import contextlib
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sf_kit import klucz, nadania, onboarding  # noqa: E402
from test_onboarding_960 import _AtrapaKlienta  # noqa: E402
from test_slug_z_sf_32 import MaszynaTestowa, _me, _org  # noqa: E402


def _init(odpowiedzi, me, *, org=None, agent=None, przygotuj_katalog=None):
    wejscia = iter(odpowiedzi)

    class Argumenty:
        pass

    Argumenty.agent, Argumenty.org = agent, org
    stare = (builtins.input, onboarding.Klient, klucz.zapytaj)
    builtins.input = lambda _p="": next(wejscia)
    onboarding.Klient = lambda **_k: _AtrapaKlienta(me)
    klucz.zapytaj = lambda **_k: "" if agent else "sk_live_NOWY"
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = onboarding.polecenie(Argumenty(), ochrona=lambda: None, jak_wolac=lambda: "./sf-kit",
                                       przygotuj_katalog=przygotuj_katalog)
    finally:
        (builtins.input, onboarding.Klient, klucz.zapytaj) = stare
    return kod, out.getvalue() + err.getvalue()


PRAWA = ("tickets:read", "tickets:comment", "tasks:own")


class TestPoLudzku(unittest.TestCase):
    def test_kazde_nadanie_w_mozesz_i_braki(self):
        o = nadania.po_ludzku(["tickets:read", "tasks:own", "shop:wydawanie", "tickets:assign:off"],
                              {"shop:wydawanie": "Sklep: wydawanie"})
        klucze = [k for k, _ in o.mozesz]
        self.assertEqual(klucze, ["tickets:read", "tasks:own", "shop:wydawanie"])
        self.assertIn("Sklep: wydawanie", dict(o.mozesz)["shop:wydawanie"])
        self.assertNotIn("tickets:assign:off", klucze)
        braki = [k for k, _ in o.nie_mozesz]
        self.assertIn("tickets:write", braki)
        self.assertNotIn("tickets:read", braki)
        self.assertNotIn("shop:wydawanie", braki, "braki to tylko ważne, nie cały katalog SF")

    def test_obce_bez_nazwy_z_sf_zostaje_kluczem(self):
        o = nadania.po_ludzku(["nowe:cos"])
        self.assertIn("nowe:cos", dict(o.mozesz)["nowe:cos"])

    def test_plans_write_obejmuje_tasks_own(self):
        braki = [k for k, _ in nadania.po_ludzku(["plans:write"]).nie_mozesz]
        self.assertNotIn("tasks:own", braki)
        self.assertNotIn("plans:write", braki)
        self.assertIn("tasks:own", [k for k, _ in nadania.po_ludzku(["tickets:read"]).nie_mozesz])

    def test_linie(self):
        tekst = "\n".join(nadania.linie(nadania.po_ludzku(["tickets:read"])))
        self.assertIn("✓ czytać sprawy, które widzisz  (tickets:read)", tekst)
        self.assertIn("✗ zakładać nowych spraw  (tickets:write)", tekst)
        self.assertEqual(tekst.count("właściciel Organizacji"), 1, "kto nadaje — raz, nie w każdym wierszu")
        self.assertIn("nic", nadania.linie(nadania.po_ludzku([]))[0])


class TestInitDodawanie(unittest.TestCase):
    ME = _me(_org("alfa", "claude-jose", PRAWA), _org("beta", "claude-jose", PRAWA),
             _org("gamma", "claude-jose", ()))

    def test_org_z_argumentu_bez_pytania(self):
        with MaszynaTestowa() as m:
            kod, wy = _init(["", "t"], self.ME, org="beta")
            self.assertEqual(kod, 0, wy)
            self.assertEqual(m.ustawienia("claude-jose")["organizacja"], "uuid-beta")
        self.assertIn("z --org", wy)
        self.assertNotIn("numer albo slug", wy)

    def test_org_bez_nadan_wraca_do_listy(self):
        with MaszynaTestowa() as m:
            kod, wy = _init(["", "1", "t"], self.ME, org="gamma")
            self.assertEqual(kod, 0, wy)
            self.assertEqual(m.ustawienia("claude-jose")["organizacja"], "uuid-alfa")
        self.assertIn("nie masz tam nadań", wy)

    def test_org_spoza_listy_wraca_do_listy(self):
        with MaszynaTestowa() as m:
            kod, wy = _init(["", "beta", "t"], self.ME, org="nie-ma")
            self.assertEqual(m.ustawienia("claude-jose")["organizacja"], "uuid-beta")
        self.assertIn("nie ma jej na Twojej liście", wy)

    def test_numer_z_listy(self):
        with MaszynaTestowa() as m:
            kod, wy = _init(["", "2", "t"], self.ME)
            self.assertEqual(kod, 0, wy)
            self.assertEqual(m.ustawienia("claude-jose")["organizacja"], "uuid-beta")
        self.assertIn(" 1. alfa", wy)
        self.assertIn(" 2. beta", wy)
        self.assertNotIn("gamma", wy.split("Domyślna Organizacja")[0].split("Masz nadania")[1],
                         "lista wyboru = tylko z nadaniami")

    def test_enter_bez_domyslnej_z_podpowiedzia(self):
        with MaszynaTestowa() as m:
            kod, wy = _init(["", "", "t"], self.ME)
            self.assertEqual(kod, 0, wy)
            self.assertFalse(m.ustawienia("claude-jose").get("organizacja"))
        self.assertIn("sf-kit ustawienia organizacja", wy)

    def test_bez_org_flaga_nie_przecieka_z_poprzedniego_wywolania(self):
        with MaszynaTestowa():
            _init(["", "t"], self.ME, org="beta")
        with MaszynaTestowa() as m:
            kod, wy = _init(["", "1", "t"], self.ME)
            self.assertEqual(m.ustawienia("claude-jose")["organizacja"], "uuid-alfa")


class TestInitEdycja(unittest.TestCase):
    ME = TestInitDodawanie.ME

    def _edycja(self, odpowiedzi, org=None):
        with MaszynaTestowa(agent="claude-jose", slug="claude-jose", klucz_agenta="sk_live_TESTOWYSTARY0") as m:
            kod, wy = _init(odpowiedzi, self.ME, org=org, agent="claude-jose")
            return kod, wy, m.ustawienia("claude-jose")

    def test_org_z_argumentu_ustawia_domyslna(self):
        kod, wy, ust = self._edycja([""] * 10, org="beta")
        self.assertEqual(ust["organizacja"], "uuid-beta", wy)
        self.assertIn("z --org", wy)

    def test_numer_w_edycji(self):
        kod, wy, ust = self._edycja(["2"] + [""] * 10)
        self.assertEqual(ust["organizacja"], "uuid-beta", wy)


class TestInitPrzygotowujeKatalog(unittest.TestCase):
    """Bramka 0.25.6 (M15): `init` przez `polecenie` (nie przez zmienną modułu) przygotowuje katalog pracy SF-678."""

    def test_po_zapisie_wola_przygotowanie_i_nie_przecieka(self):
        wolania = []
        me = _me(_org("alfa", "claude-jose", PRAWA))
        with MaszynaTestowa() as m:
            kod, wy = _init(["", "t"], me, przygotuj_katalog=lambda: wolania.append(1))
            self.assertEqual(kod, 0, wy)
            self.assertTrue(m.ustawienia("claude-jose"))
        self.assertEqual(wolania, [1], wy)
        self.assertIsNone(onboarding._przygotuj_katalog, "callback tylko na czas jednego wywołania")

    def test_bez_callbacku_podpowiedz_start(self):
        with MaszynaTestowa():
            kod, wy = _init(["", "t"], _me(_org("alfa", "claude-jose", PRAWA)))
        self.assertIn("start", wy)


class TestInstalatoryZWersji(unittest.TestCase):
    """Bramka 0.25.6: domyślny tag instalatorów z WERSJA (`pakiet.instalatory`), `--sprawdz` łapie rozjazd."""

    def test_tag_z_wersji_i_brak_wzorca_to_blad(self):
        import tempfile
        from sf_kit import pakiet
        with tempfile.TemporaryDirectory() as t:
            k = Path(t)
            (k / "install.sh").write_text('#!/bin/sh\nREF="${SF_KIT_REF:-v0.1.0}"\necho $REF\n')
            (k / "install.ps1").write_text("    $ref = if ($env:SF_KIT_REF) { $env:SF_KIT_REF } else { 'v0.1.0' }\n")
            w = pakiet.instalatory("9.8.7", k)
            self.assertIn('REF="${SF_KIT_REF:-v9.8.7}"', w[Path("install.sh")])
            self.assertIn("'v9.8.7' }", w[Path("install.ps1")])
            self.assertIn("echo $REF", w[Path("install.sh")])
            (k / "install.ps1").write_text("bez wzorca\n")
            with self.assertRaises(ValueError):
                pakiet.instalatory("9.8.7", k)

    def test_sprawdz_i_zapisz_na_kopii_drzewa(self):
        """Żółte M16/M17 bramki 0.25.6: kontrola w `roznice()` i podbijanie w `zapisz()` na kopii drzewa."""
        import os
        import shutil
        import stat
        import tempfile
        from sf_kit import WERSJA, pakiet
        with tempfile.TemporaryDirectory() as t:
            k = Path(t) / "kit"
            shutil.copytree(pakiet.KORZEN, k, ignore=shutil.ignore_patterns(".git", "testy", "__pycache__"))
            sh = k / "install.sh"
            sh.write_text(sh.read_text(encoding="utf-8").replace(f"v{WERSJA}", "v0.0.1"), encoding="utf-8")
            os.chmod(sh, 0o755)
            self.assertIn(f"różni się install.sh: domyślny tag instalatora ≠ v{WERSJA} (popraw: --zapisz)",
                          pakiet.roznice(k))
            pakiet.zapisz(k)
            self.assertIn(f'REF="${{SF_KIT_REF:-v{WERSJA}}}"', sh.read_text(encoding="utf-8"))
            self.assertEqual(stat.S_IMODE(sh.stat().st_mode), 0o755, "zapis nie zmienia praw instalatora")
            self.assertEqual(pakiet.roznice(k), [])

    def test_repo_zgodne(self):
        from sf_kit import WERSJA, pakiet
        for sciezka, tresc in pakiet.instalatory(WERSJA).items():
            self.assertEqual((pakiet.KORZEN / sciezka).read_text(encoding="utf-8"), tresc, sciezka)


if __name__ == "__main__":
    unittest.main()

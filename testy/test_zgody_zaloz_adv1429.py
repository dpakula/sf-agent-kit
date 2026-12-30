"""Kit: `sf-kit zgody-zaloz` — pierwsza konfiguracja zgód serwisu przez API (ADVERTPR-1429).

v1.0.0 (01.12.2026) - APro Agents / arek-sf

CZEGO PILNUJĄ
· bez `--z` = POST z pustym ciałem; `--z` = `{z_serwisu, z_narzedziami: false}`; `--z-narzedziami` = true;
· serwis i wzór wskazywane jak w `pomiar-stron` (domena, adres, slug, nazwa, id); brak albo kilka trafień = kod 1 bez zapisu;
· wzór = ten sam serwis = kod 2 bez zapisu; `--z-narzedziami` bez `--z` = kod 2 bez zapytania;
· 409 = kod 3 („już ma konfigurację”), 403 = kod 1 ze zdaniem o administratorze stron;
· ZAPIS — polecenie NIE jest narzędziem MCP z `readOnlyHint` (pakiet/komendy.json);
· jedyny zapis to POST na `sites/{id}/zgody/konfiguracja`.

Uruchomienie: `python3 -m unittest testy.test_zgody_zaloz_adv1429`
"""
from __future__ import annotations
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli  # noqa: E402
from sf_kit.api import BladAPI, Klient  # noqa: E402

MG = "aaaaaaaa-1111-4222-8333-444444444444"
WAW = "bbbbbbbb-1111-4222-8333-444444444444"
LDZ = "cccccccc-1111-4222-8333-444444444444"
STRONY = [{"id": MG, "slug": "plaza", "nazwa": "Salon Plaza", "domena": "salon-plaza.test"},
          {"id": WAW, "slug": "plazawarszawa", "nazwa": "Salon Plaza Warszawa", "domena": "https://www.salon-plaza-warszawa.test"},
          {"id": LDZ, "slug": "plazalodz", "nazwa": "Salon Plaza", "domena": None}]


def klient_z(wywolania: list, *, blad: BladAPI | None = None, kompletna: bool = True) -> Klient:
    k = Klient(baza="https://sf.test", klucz="x", organizacja="org-uuid")

    def _wywolaj(metoda, sciezka, *, cialo=None):
        wywolania.append((metoda, sciezka, cialo))
        if sciezka == "sites":
            return STRONY
        # 0.25.26 (przegląd tras 25.12): pusta konfiguracja idzie na trasę z PROD `POST /sites/{id}/zgody`.
        if (sciezka.endswith("/zgody/konfiguracja") or sciezka.endswith("/zgody")) and metoda == "POST":
            if blad:
                raise blad
            return {"skonfigurowany": True, "kompletna": kompletna}
        raise BladAPI("brak", kod=404)

    k._wywolaj = _wywolaj
    return k


def uruchom(argv, klient):
    args = cli.zbuduj_parser().parse_args(["--org", "moja-org", *argv])
    org = SimpleNamespace(slug="moja-org", uuid="org-uuid", nazwa="Salon Plaza")
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
            mock.patch.object(cli, "_klient_i_organizacja", return_value=(klient, org)), \
            redirect_stdout(out), redirect_stderr(err):
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


def zapisy(wywolania):
    return [w for w in wywolania if w[0] != "GET"]


class TestZgodyZaloz(unittest.TestCase):
    def test_pusta(self):
        w = []
        kod, out, _ = uruchom(["zgody-zaloz", "salon-plaza-warszawa.test", "--tak"], klient_z(w, kompletna=False))
        self.assertEqual(kod, 0)
        self.assertEqual(zapisy(w), [("POST", f"sites/{WAW}/zgody", None)])
        self.assertIn("(domyślna SF", out)
        self.assertIn("po zapisie kategorii", out)

    def test_kopia_domyslnie_bez_narzedzi(self):
        w = []
        kod, out, _ = uruchom(["zgody-zaloz", "https://salon-plaza-warszawa.test/kontakt", "--z", "salon-plaza.test", "--tak"], klient_z(w))
        self.assertEqual(kod, 0)
        self.assertEqual(zapisy(w), [("POST", f"sites/{WAW}/zgody/konfiguracja",
                                      {"z_serwisu": MG, "z_narzedziami": False})])
        self.assertIn("kopia z Salon Plaza bez narzędzi", out)
        self.assertIn("nie skopiowaliśmy ich ze wzoru", out)

    def test_kopia_z_narzedziami(self):
        w = []
        kod, _, _ = uruchom(["zgody-zaloz", WAW, "--z", "plaza", "--z-narzedziami", "--tak"], klient_z(w))
        self.assertEqual(kod, 0)
        self.assertEqual(zapisy(w)[0][2], {"z_serwisu": MG, "z_narzedziami": True})

    def test_zle_wskazania_bez_zapisu(self):
        for argv, oczekiwany in ((["zgody-zaloz", "nie-ma.pl"], 1),
                                 (["zgody-zaloz", "Salon Plaza"], 1),            # dwie strony o tej nazwie
                                 (["zgody-zaloz", WAW, "--z", "nie-ma.pl"], 1),
                                 (["zgody-zaloz", WAW, "--z", "plazawarszawa"], 2)):
            w = []
            kod, _, err = uruchom(argv, klient_z(w))
            self.assertEqual(kod, oczekiwany, argv)
            self.assertEqual(zapisy(w), [], argv)
            self.assertTrue(err.strip(), argv)

    def test_narzedzia_bez_wzoru_przed_siecia(self):
        w = []
        kod, _, err = uruchom(["zgody-zaloz", WAW, "--z-narzedziami", "--tak"], klient_z(w))
        self.assertEqual((kod, w), (2, []))
        self.assertIn("tylko razem z --z", err)

    def test_kody_serwera(self):
        kod, _, err = uruchom(["zgody-zaloz", WAW, "--tak"], klient_z([], blad=BladAPI("juz", kod=409)))
        self.assertEqual(kod, 3)
        self.assertIn("ma już konfigurację", err)
        kod, _, err = uruchom(["zgody-zaloz", WAW, "--tak"], klient_z([], blad=BladAPI("nie", kod=403)))
        self.assertEqual(kod, 1)
        self.assertIn("administrator stron", err)

    def test_json(self):
        kod, out, _ = uruchom(["zgody-zaloz", WAW, "--json", "--tak"], klient_z([]))
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(out), {"skonfigurowany": True, "kompletna": True})

    def test_bez_tak_tylko_plan_zero_zapisu(self):
        """Decyzja koordynatora 25.12 (bramka 0.25.26): zmiana na żywej stronie klienta wymaga akceptu Damiana."""
        w = []
        kod, out, _ = uruchom(["zgody-zaloz", "salon-plaza-warszawa.test"], klient_z(w))
        self.assertEqual(kod, 0)
        self.assertEqual(zapisy(w), [])
        for fraza in ("PLAN (nic nie zmieniłem)", "Salon Plaza Warszawa", "moja-org", "domyślna SF",
                      "wymaga akceptu Damiana", "--tak"):
            self.assertIn(fraza, out)

    def test_bez_tak_json_plan(self):
        w = []
        kod, out, _ = uruchom(["zgody-zaloz", WAW, "--z", "salon-plaza.test", "--json"], klient_z(w))
        self.assertEqual((kod, zapisy(w)), (0, []))
        plan = json.loads(out)
        self.assertEqual((plan["wykonano"], plan["serwis_id"], plan["trasa"]),
                         (False, WAW, "POST /sites/{id}/zgody/konfiguracja"))

    def test_zapis_nie_jest_narzedziem_mcp_tylko_odczyt(self):
        manifest = json.loads((Path(__file__).resolve().parents[1] / "pakiet" / "komendy.json").read_text(encoding="utf-8"))
        pozycje = manifest if isinstance(manifest, list) else manifest.get("komendy", list(manifest.values()))
        cli_nazwy = {str(p.get("cli", "")).split()[0] for p in pozycje if isinstance(p, dict) and p.get("cli")}
        self.assertNotIn("zgody-zaloz", cli_nazwy)


if __name__ == "__main__":
    unittest.main()

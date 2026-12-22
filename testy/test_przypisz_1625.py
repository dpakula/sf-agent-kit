"""`sf-kit przypisz` i `sf-kit czlonek` — przypisani sprawy i id członka po slugu (ADVERTPR-1625).

v1.0 (14.12.2026) - APro Agents / ireneusz · zgłoszenie Agaty (czujka „bez przypisania”, ADVERTPR-1622)

Sprawy z czujki „bez przypisania” nie dało się przypisać wykonawcy Kitem (czujka przypominała co 30 min), a koordynator
nie miał prostego odczytu id członka po slugu. Przy okazji: `zlec --agent-slug radoslaw` (slug to `radoslaw-localhost`)
dawał całą listę floty bez podpowiedzi.

CZEGO PILNUJEMY
1. `id_czlonka`: slug → `GET /agents`; e-mail → `czlonek` (404 = „nie jest członkiem”); uuid → jak jest;
   nieznany slug = odmowa z „Może: …?”.
2. `przypisz <sprawa>` bez kogo = sam odczyt (zero zapisów).
3. `przypisz <sprawa> a b` = POST dla każdego; `--glowny` = PUT: wskazani pierwsi, reszta obecnych za nimi, bez dubli;
   `--zdejmij` = DELETE.
4. Literówka w którymkolwiek wskazaniu = kod 2 i ZERO zapisów (rozwiązujemy przed pierwszym zapisem).
5. 403 = zdanie o `tickets:assign`, kod 1.
6. `czlonek` — wiersz `id  slug  nazwa  email`, `--json`; `zlec` z bliskim slugiem podpowiada.
"""
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, koordynator  # noqa: E402
from sf_kit.api import BladAPI, BrakUprawnienia  # noqa: E402

RADZ = "4ce4e05a-8081-4a11-b5c3-18ad6c1c1a4d"
AGATA = "11111111-1111-4111-8111-111111111111"
HUMAN = "22222222-2222-4222-8222-222222222222"
AGENCI = [{"user_id": RADZ, "agent_slug": "klaudiusz-radziborz", "full_name": "Klaudiusz Radziborz", "email": "kr@x.pl"},
          {"user_id": AGATA, "agent_slug": "agata", "full_name": "Agata", "email": "agata@x.pl"},
          {"user_id": "33333333-3333-4333-8333-333333333333", "agent_slug": "radoslaw-localhost",
           "full_name": "Radosław", "email": "r@x.pl"}]


class SF:
    def __init__(self, przypisani=None, blad_zapisu=None):
        self.stan = list(przypisani or [])
        self.zapisy: list[tuple] = []
        self.blad_zapisu = blad_zapisu
        self.organizacja = "org"

    def agenci(self):
        return AGENCI

    def czlonek(self, email):
        if email == "damian@x.pl":
            return {"user_id": HUMAN, "email": email, "nazwa": "Damian"}
        raise BladAPI("404", kod=404)

    def _osoby(self):
        return [{"user_id": u, "nazwa": u[:4], "glowny": i == 0} for i, u in enumerate(self.stan)]

    def przypisani(self, sid):
        return self._osoby()

    def _zapis(self, *z):
        if self.blad_zapisu:
            raise self.blad_zapisu
        self.zapisy.append(z)

    def dopnij_przypisanego(self, sid, uid):
        self._zapis("POST", uid)
        if uid not in self.stan:
            self.stan.append(uid)
        return self._osoby()

    def odepnij_przypisanego(self, sid, uid):
        self._zapis("DELETE", uid)
        self.stan = [u for u in self.stan if u != uid]
        return self._osoby()

    def ustaw_przypisanych(self, sid, uids):
        self._zapis("PUT", tuple(uids))
        self.stan = list(uids)
        return self._osoby()


def _przypisz(argv, k):
    out, err = io.StringIO(), io.StringIO()
    sprawa = {"id": "t-1622", "ticket_prefix": "ADVERTPR", "ticket_number": 1622}
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="agata")), \
            mock.patch.object(cli, "_klient_dla_zapisu", return_value=(k, None)), \
            mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=(sprawa, None)), \
            redirect_stdout(out), redirect_stderr(err):
        args = cli.zbuduj_parser().parse_args(["--org", "advertpro-co", "przypisz", *argv])
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


class TestIdCzlonka(unittest.TestCase):
    def test_slug_email_uuid(self):
        k = SF()
        self.assertEqual(koordynator.id_czlonka(k, "klaudiusz-radziborz")["user_id"], RADZ)
        self.assertEqual(koordynator.id_czlonka(k, "damian@x.pl")["user_id"], HUMAN)
        self.assertEqual(koordynator.id_czlonka(k, AGATA)["slug"], "agata")
        self.assertEqual(koordynator.id_czlonka(k, HUMAN)["user_id"], HUMAN)        # człowiek bez sluga

    def test_nieznany_slug_podpowiada(self):
        with self.assertRaises(koordynator.Odmowa) as o:
            koordynator.id_czlonka(SF(), "radoslaw")
        self.assertIn("Może: radoslaw-localhost?", str(o.exception))

    def test_email_spoza(self):
        with self.assertRaises(koordynator.Odmowa) as o:
            koordynator.id_czlonka(SF(), "obcy@x.pl")
        self.assertIn("nie jest członkiem", str(o.exception))


class TestPrzypisz(unittest.TestCase):
    def test_bez_kogo_sam_odczyt(self):
        k = SF()
        kod, out, _ = _przypisz(["ADVERTPR-1622"], k)
        self.assertEqual((kod, k.zapisy), (0, []))
        self.assertIn("ADVERTPR-1622 — przypisani: (bez przypisania)", out)

    def test_dopnij_kilku(self):
        k = SF()
        kod, out, _ = _przypisz(["ADVERTPR-1622", "klaudiusz-radziborz", "damian@x.pl"], k)
        self.assertEqual(kod, 0)
        self.assertEqual(k.zapisy, [("POST", RADZ), ("POST", HUMAN)])
        self.assertIn("✓ ADVERTPR-1622", out)

    def test_glowny_put_bez_dubli(self):
        k = SF(przypisani=[AGATA, RADZ])
        kod, _, _ = _przypisz(["ADVERTPR-1622", "klaudiusz-radziborz", "--glowny"], k)
        self.assertEqual(kod, 0)
        self.assertEqual(k.zapisy, [("PUT", (RADZ, AGATA))])

    def test_zdejmij(self):
        k = SF(przypisani=[AGATA, RADZ])
        _przypisz(["ADVERTPR-1622", "--zdejmij", "agata"], k)
        self.assertEqual(k.zapisy, [("DELETE", AGATA)])
        self.assertEqual(k.stan, [RADZ])

    def test_literowka_zero_zapisow(self):
        k = SF()
        kod, _, err = _przypisz(["ADVERTPR-1622", "klaudiusz-radziborz", "radoslaw"], k)
        self.assertEqual((kod, k.zapisy), (2, []))
        self.assertIn("Nic nie zmieniłem", err)
        self.assertIn("radoslaw-localhost", err)

    def test_glowny_bez_kogo(self):
        k = SF()
        self.assertEqual(_przypisz(["ADVERTPR-1622", "--glowny"], k)[0], 2)

    def test_403_tickets_assign(self):
        k = SF(blad_zapisu=BrakUprawnienia("403", kod=403))
        kod, _, err = _przypisz(["ADVERTPR-1622", "agata"], k)
        self.assertEqual(kod, 1)
        self.assertIn("`tickets:assign`", err)

    def test_json(self):
        kod, out, _ = _przypisz(["ADVERTPR-1622", "agata", "--json"], SF())
        d = json.loads(out)
        self.assertEqual((d["numer"], [p["user_id"] for p in d["przypisani"]]), ("ADVERTPR-1622", [AGATA]))


class TestCzlonekIZlec(unittest.TestCase):
    def test_czlonek_wiersz_i_json(self):
        org = SimpleNamespace(slug="advertpro-co")
        for argv, sprawdz in ((["czlonek", "klaudiusz-radziborz"], lambda o: o.startswith(f"{RADZ}\tklaudiusz-radziborz\t")),
                              (["czlonek", "agata", "--json"], lambda o: json.loads(o)["user_id"] == AGATA)):
            out = io.StringIO()
            with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                    mock.patch.object(cli, "_klient_i_organizacja", return_value=(SF(), org)), \
                    redirect_stdout(out), redirect_stderr(io.StringIO()):
                args = cli.zbuduj_parser().parse_args(argv)
                self.assertEqual(args.funkcja(args), 0)
            self.assertTrue(sprawdz(out.getvalue()), out.getvalue())

    def test_zlec_podpowiada_slug(self):
        agenci = koordynator.flota(SF())
        with self.assertRaises(koordynator.Odmowa) as o:
            koordynator.znajdz_agenta(agenci, "radoslaw")
        self.assertIn("Może: radoslaw-localhost?", str(o.exception))


if __name__ == "__main__":
    unittest.main()

"""`sf-kit rozliczenia` — P6 wariant A (SF-765/766, decyzja Agaty 26.12). Tylko atrapy: żadnej sieci, żadnej płatności.

v1.0.0 (26.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJEMY
1. Polecenia wołają trasy `/billing/*` z PROD w kształcie schematów SF (CustomerCreate, StatementGenerate, Tpay*).
2. 403 „superadmin only” = jedno zdanie po ludzku, kod 1 — bez obchodzenia.
3. Sekrety Tpay: tylko z pliku chmod 600, nie trafiają na ekran (także przy 422 z powtórzonym `input`).
4. `prod` (prawdziwe płatności) tylko z `--tak`.
"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, rozliczenia  # noqa: E402
from sf_kit.api import BladAPI, Klient  # noqa: E402

SEKRET = "SEKRET-tpay-NIE-POKAZYWAC-123"


def _args(**kw):
    baza = dict(json=False, dodaj=False, rodzaj=None, ref=None, nazwa=None, prepaid=False, platnik_email=None,
                okres=None, generuj=False, projekt=None, status=None, zestawienie=None, akcja="stan", wartosc=None,
                env=None, z_pliku=None, tak=False)
    baza.update(kw)
    return SimpleNamespace(**baza)


def _wolaj(fn, kl, **kw):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        kod = fn(kl, _args(**kw))
    return kod, out.getvalue(), err.getvalue()


class _Siec:
    def __init__(self, odpowiedzi=None, blad=None):
        self.odp, self.blad, self.wolania = odpowiedzi or {}, blad, []

    def __call__(self, metoda, sciezka, **kw):
        self.wolania.append((metoda, sciezka, kw.get("cialo")))
        if self.blad:
            raise self.blad
        for prefiks, odp in self.odp.items():
            if sciezka.startswith(prefiks):
                return odp
        return {}


def _klient(**kw):
    k = Klient(baza="https://sf.test", klucz="x" * 20, organizacja="org-1")
    k._wywolaj = _Siec(**kw)
    return k


class TestTrasy(unittest.TestCase):
    def test_klient_dodaj_ksztalt_customer_create(self):
        k = _klient(odpowiedzi={"billing/customers": {"id": "c1", "name": "Cukiernia", "kind": "project",
                                                      "payment_mode": "postpaid"}})
        kod, out, _ = _wolaj(rozliczenia.klient, k, dodaj=True, rodzaj="project", ref="p-1", nazwa="Cukiernia",
                             platnik_email="ksiegowosc@firma.pl")
        self.assertEqual(kod, 0)
        self.assertEqual(k._wywolaj.wolania[0], ("POST", "billing/customers", {
            "kind": "project", "ref_id": "p-1", "name": "Cukiernia", "payment_mode": "postpaid",
            "payer_ref": {"email": "ksiegowosc@firma.pl"}}))
        self.assertIn("klient rozliczany: Cukiernia", out)

    def test_dodaj_bez_pol_kod_2_bez_zapytania(self):
        k = _klient()
        self.assertEqual(_wolaj(rozliczenia.klient, k, dodaj=True, rodzaj="project")[0], 2)
        self.assertEqual(k._wywolaj.wolania, [])

    def test_pozycje_okres_i_suma(self):
        k = _klient(odpowiedzi={"billing/items": [{"id": "i1", "period": "2026-12", "amount": "1200.50", "status": "pending",
                                                   "source_type": "quote", "description": "Makieta"},
                                                  {"id": "i2", "period": "2026-12", "amount": "99.50", "status": "pending",
                                                   "source_type": "retainer"}]})
        kod, out, _ = _wolaj(rozliczenia.pozycje, k, okres="2026-12")
        self.assertEqual(kod, 0)
        self.assertEqual(k._wywolaj.wolania[0][1], "billing/items?period=2026-12")
        self.assertIn("razem 1 300,00 zł", out)

    def test_zly_okres_kod_2(self):
        k = _klient()
        self.assertEqual(_wolaj(rozliczenia.pozycje, k, okres="12-2026")[0], 2)
        self.assertEqual(k._wywolaj.wolania, [])

    def test_generuj_wymaga_okresu_i_wysyla_projekt(self):
        k = _klient(odpowiedzi={"billing/statements/generate": {"id": "s1", "period": "2026-12", "status": "draft",
                                                                "total": "10"}})
        self.assertEqual(_wolaj(rozliczenia.zestawienie, k, generuj=True)[0], 2)
        kod, out, _ = _wolaj(rozliczenia.zestawienie, k, generuj=True, okres="2026-12", projekt="p-1")
        self.assertEqual(kod, 0)
        self.assertEqual(k._wywolaj.wolania[-1], ("POST", "billing/statements/generate",
                                                  {"period": "2026-12", "project_id": "p-1"}))
        self.assertIn("sf-kit rozliczenia wystaw s1", out)

    def test_wystaw(self):
        k = _klient(odpowiedzi={"billing/statements/": {"id": "s1", "period": "2026-12", "status": "issued", "total": "5"}})
        kod, out, _ = _wolaj(rozliczenia.wystaw, k, zestawienie="s1")
        self.assertEqual((kod, k._wywolaj.wolania[0][:2]), (0, ("POST", "billing/statements/s1/issue")))
        self.assertIn("status issued", out)

    def test_status_obligacje_403_to_uwaga_nie_blad(self):
        k = _klient(odpowiedzi={"billing/statements": [{"status": "issued", "total": "100"},
                                                       {"status": "paid", "total": "50"}]})
        stary = k._wywolaj

        def siec(metoda, sciezka, **kw):
            if sciezka.startswith("billing/invoice-obligations"):
                raise BladAPI("403", kod=403, szczegoly='{"detail":"superadmin only"}')
            return stary(metoda, sciezka, **kw)
        k._wywolaj = siec
        kod, out, err = _wolaj(rozliczenia.status, k, okres="2026-12")
        self.assertEqual(kod, 0)
        self.assertIn("issued", out)
        self.assertIn("obligacji FV nie widzę", err)


class TestUprawnienia(unittest.TestCase):
    def test_superadmin_only_po_ludzku(self):
        k = _klient(blad=BladAPI("403", kod=403, szczegoly='{"detail":"superadmin only"}'))
        kod, _, err = _wolaj(rozliczenia.klient, k)
        self.assertEqual(kod, 1)
        self.assertIn("wymaga superadmina", err)
        self.assertIn("billing:admin", err)


    def test_inne_403_dostaje_podpowiedz_czlonkostwa(self):
        k = _klient(blad=BladAPI("403", kod=403, szczegoly='{"detail":"Not a member"}'))
        _, _, err = _wolaj(rozliczenia.pozycje, k)
        self.assertIn("sprawdź też członkostwo", err)
        k2 = _klient(blad=BladAPI("403", kod=403, szczegoly='{"detail":"superadmin only"}'))
        self.assertNotIn("członkostwo", _wolaj(rozliczenia.pozycje, k2)[2])


class TestTpay(unittest.TestCase):
    def setUp(self):
        self.kat = tempfile.TemporaryDirectory()
        self.plik = Path(self.kat.name) / "tpay.json"
        self.plik.write_text(json.dumps({"merchant_id": "m1", "client_id": "c1", "client_secret": SEKRET,
                                         "security_code": SEKRET + "-kod"}))
        os.chmod(self.plik, 0o600)

    def tearDown(self):
        self.kat.cleanup()

    def test_klucze_z_pliku_cialo_creds(self):
        k = _klient(odpowiedzi={"billing/tpay/config/creds": {"mode": "sandbox", "is_configured": True,
                                                              "configured_envs": ["sandbox"]}})
        kod, out, err = _wolaj(rozliczenia.tpay, k, akcja="klucze", env="sandbox", z_pliku=str(self.plik))
        self.assertEqual(kod, 0, err)
        metoda, sciezka, cialo = k._wywolaj.wolania[0]
        self.assertEqual((metoda, sciezka), ("PUT", "billing/tpay/config/creds"))
        self.assertNotIn(SEKRET, out + err)
        self.assertEqual(cialo, {}, "ciało z sekretem czyszczone po wysłaniu")

    def test_422_nie_pokazuje_sekretu(self):
        blad = BladAPI(f"422 input {SEKRET}", kod=422, szczegoly=f'{{"detail":[{{"input":"{SEKRET}"}}]}}')
        k = _klient(blad=blad)
        kod, out, err = _wolaj(rozliczenia.tpay, k, akcja="klucze", env="sandbox", z_pliku=str(self.plik))
        self.assertEqual(kod, 1)
        self.assertNotIn(SEKRET, out + err)
        self.assertIn("Treści odpowiedzi nie pokazuję", err)

    @unittest.skipIf(os.name != "posix", "uprawnienia plików POSIX")
    def test_plik_czytelny_dla_innych_odmowa(self):
        os.chmod(self.plik, 0o644)
        k = _klient()
        kod, _, err = _wolaj(rozliczenia.tpay, k, akcja="klucze", env="sandbox", z_pliku=str(self.plik))
        self.assertEqual(kod, 2)
        self.assertIn("chmod 600", err)
        self.assertEqual(k._wywolaj.wolania, [])

    def test_brak_pol_bez_wartosci(self):
        self.plik.write_text(json.dumps({"merchant_id": "m1", "client_secret": SEKRET}))
        os.chmod(self.plik, 0o600)
        k = _klient()
        kod, out, err = _wolaj(rozliczenia.tpay, k, akcja="klucze", env="sandbox", z_pliku=str(self.plik))
        self.assertEqual(kod, 2)
        self.assertIn("client_id, security_code", err)
        self.assertNotIn(SEKRET, out + err)

    def test_prod_tylko_z_tak(self):
        k = _klient(odpowiedzi={"billing/tpay/config/mode": {"mode": "prod", "is_configured": True,
                                                             "configured_envs": ["prod"]}})
        self.assertEqual(_wolaj(rozliczenia.tpay, k, akcja="tryb", wartosc="prod")[0], 2)
        self.assertEqual(_wolaj(rozliczenia.tpay, k, akcja="klucze", env="prod", z_pliku=str(self.plik))[0], 2)
        self.assertEqual(k._wywolaj.wolania, [])
        self.assertEqual(_wolaj(rozliczenia.tpay, k, akcja="tryb", wartosc="prod", tak=True)[0], 0)
        self.assertEqual(k._wywolaj.wolania[0], ("PUT", "billing/tpay/config/mode", {"mode": "prod"}))

    def test_sandbox_bez_tak_i_test(self):
        k = _klient(odpowiedzi={"billing/tpay/config/mode": {"mode": "sandbox", "configured_envs": []},
                                "billing/tpay/config/test": {"ok": False, "error": "brak danych"}})
        self.assertEqual(_wolaj(rozliczenia.tpay, k, akcja="tryb", wartosc="sandbox")[0], 0)
        kod, out, _ = _wolaj(rozliczenia.tpay, k, akcja="test", env="sandbox")
        self.assertEqual(kod, 1)
        self.assertIn("brak danych", out)
        self.assertEqual(k._wywolaj.wolania[-1], ("POST", "billing/tpay/config/test", {"env": "sandbox"}))


class TestParser(unittest.TestCase):
    def test_przyklady_parsuja(self):
        p = cli.zbuduj_parser()
        for argv in (["rozliczenia", "klient", "--dodaj", "--rodzaj", "tenant_portal", "--ref", "u", "--nazwa", "X"],
                     ["rozliczenia", "zestawienie", "--generuj", "--okres", "2026-12"],
                     ["rozliczenia", "wystaw", "s1"], ["rozliczenia", "status", "--okres", "2026-12", "--json"],
                     ["rozliczenia", "tpay", "klucze", "--env", "sandbox", "--z-pliku", "t.json"],
                     ["rozliczenia", "tpay", "tryb", "prod", "--tak"]):
            a = p.parse_args(argv)
            self.assertIs(a.funkcja, cli.polecenie_rozliczenia, argv)

    def test_bez_podpolecenia_kod_2(self):
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(cli.polecenie_rozliczenia(SimpleNamespace(rozl_polecenie=None)), 2)


if __name__ == "__main__":
    unittest.main()

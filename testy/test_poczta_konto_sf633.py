"""Kit: `sf-kit poczta konto ADRES --dla` — skrzynka dla członka Organizacji (SF-633).

v1.0.0 (10.12.2026) - APro Agents / borys-sf

CZEGO PILNUJĄ
· `--dla` e-mailem → `czlonek` tej Organizacji → `owner_user_id`; `--dla` UUID → wprost, bez zapytania;
· hasło: pierwsza linia pliku (spacje zostają), `-` = stdin; bez pliku i bez terminala = kod 1 bez wywołania API;
  hasło NIE pojawia się na stdout/stderr — ani w sukcesie, ani w błędzie;
· `--super-admin` bez `--organizacja-id` albo z `--dla` e-mailem = kod 2; z nimi → trasa `/super-admin/poczta/konta`
  z `organizacja_id` w ciele; bez flagi `organizacja_id` nie idzie;
· `--wlasciciel organizacja` niedozwolone (skrzynka Organizacji nie ma osoby).

Uruchomienie: `python3 -m unittest testy.test_poczta_konto_sf633` (stdin z /dev/null).
"""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, poczta  # noqa: E402
from sf_kit.api import BladAPI, Klient  # noqa: E402

HASLO = "  Tajne haslo 633 "
OSOBA = "44444444-4444-4444-8444-444444444444"
ORG = "55555555-5555-4555-8555-555555555555"


class _Klient:
    def __init__(self, blad=None):
        self.wywolania, self.czlonkowie, self.blad = [], [], blad

    def czlonek(self, email):
        self.czlonkowie.append(email)
        return {"user_id": OSOBA, "email": email}

    def podepnij_konto_poczty(self, cialo, *, super_admin=False):
        self.wywolania.append((cialo, super_admin))
        if self.blad:
            raise self.blad
        return {"id": "k-1", "adres": cialo["adres"], "stan": "sprawdzone", "powiadomiono_wlasciciela": True}


class TestLogika(unittest.TestCase):
    def test_haslo_pierwsza_linia_spacje_zostaja(self):
        self.assertEqual(poczta.haslo_z_pliku(HASLO + "\r\ndruga"), HASLO)
        with self.assertRaises(ValueError):
            poczta.haslo_z_pliku("\nx")

    def test_cialo_bez_pustych_pol_i_bez_skrzynki_organizacji(self):
        c = poczta.cialo_konta("Jan <JAN@Firma.pl>", "h", OSOBA)
        self.assertEqual(c, {"adres": "jan@firma.pl", "haslo": "h", "owner_user_id": OSOBA, "wlasciciel": "osoba"})
        with self.assertRaises(ValueError):
            poczta.cialo_konta("jan@firma.pl", "h", OSOBA, wlasciciel="organizacja")
        with self.assertRaises(ValueError):
            poczta.cialo_konta("nie-adres", "h", OSOBA)


class TestPolecenie(unittest.TestCase):
    def setUp(self):
        self.plik = Path(tempfile.mkdtemp()) / "haslo.txt"
        self.plik.write_text(HASLO + "\n", encoding="utf-8")

    def _uruchom(self, klient, **flagi):
        args = SimpleNamespace(adres="jan@firma.pl", dla="jan@firma.pl", haslo_z_pliku=str(self.plik),
                               wlasciciel="osoba", nazwa=None, login=None, imap_host=None, smtp_host=None,
                               super_admin=False, organizacja_id=None, json=False, org="sf")
        for k, v in flagi.items():
            setattr(args, k, v)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "_klient", return_value=klient), \
                mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_poczta_konto(args)
        return kod, out.getvalue(), err.getvalue()

    def test_dla_emailem_rozwiazuje_czlonka_i_wysyla_haslo_z_pliku(self):
        k = _Klient()
        kod, out, err = self._uruchom(k)
        self.assertEqual(kod, 0, err)
        [(cialo, sa)] = k.wywolania
        self.assertEqual((cialo["owner_user_id"], cialo["haslo"], sa), (OSOBA, HASLO, False))
        self.assertNotIn("organizacja_id", cialo)
        self.assertEqual(k.czlonkowie, ["jan@firma.pl"])
        self.assertNotIn(HASLO.strip(), out + err)

    def test_dla_uuid_bez_zapytania_o_czlonka(self):
        k = _Klient()
        kod, _, _ = self._uruchom(k, dla=OSOBA, json=True)
        self.assertEqual((kod, k.czlonkowie, k.wywolania[0][0]["owner_user_id"]), (0, [], OSOBA))

    def test_brak_hasla_bez_terminala_nic_nie_wysyla(self):
        k = _Klient()
        with mock.patch.object(sys, "stdin", io.StringIO("")):
            kod, _, err = self._uruchom(k, haslo_z_pliku=None)
        self.assertEqual((kod, k.wywolania), (1, []))
        self.assertIn("--haslo-z-pliku", err)

    def test_blad_serwera_bez_hasla_w_komunikacie(self):
        k = _Klient(blad=BladAPI("Skrzynkę dla innej osoby podpina owner albo admin Organizacji.", kod=403))
        kod, out, err = self._uruchom(k)
        self.assertEqual(kod, 1)
        self.assertIn("owner albo admin", err)
        self.assertNotIn(HASLO.strip(), out + err)

    def test_super_admin_wymaga_organizacji_i_uuid(self):
        k = _Klient()
        self.assertEqual(self._uruchom(k, super_admin=True)[0], 2)
        self.assertEqual(self._uruchom(k, super_admin=True, organizacja_id=ORG)[0], 2)      # --dla e-mailem
        kod, _, _ = self._uruchom(k, super_admin=True, organizacja_id=ORG, dla=OSOBA)
        self.assertEqual(kod, 0)
        [(cialo, sa)] = k.wywolania
        self.assertEqual((cialo["organizacja_id"], cialo["owner_user_id"], sa), (ORG, OSOBA, True))


class TestKlient(unittest.TestCase):
    def test_trasa_zwykla_i_super_admin(self):
        k = Klient.__new__(Klient)
        with mock.patch.object(k, "_wywolaj", return_value={"id": "x"}) as w:
            k.podepnij_konto_poczty({"a": 1})
            k.podepnij_konto_poczty({"a": 1}, super_admin=True)
        self.assertEqual([c.args[:2] for c in w.call_args_list],
                         [("POST", "poczta/konta"), ("POST", "super-admin/poczta/konta")])


if __name__ == "__main__":
    unittest.main()

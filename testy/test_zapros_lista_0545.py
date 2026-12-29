"""`zapros --lista/--ponow`, ślad `--sprawa` i `--sucho` przy `czlonek --dodaj`/`zapros` (Kit 0.25.45, ADVERTPR-1601).

v1.0.0 (26.12.2026) - APro Agents / ireneusz-localhost · polecenie Agaty (luka 23.12, nadanie stron dariuszowi 26.12)

CZEGO PILNUJĘ
1. `--lista` / `--ponow` wołają `/tenants/{id}/invitations…` KLUCZEM OSOBISTYM (X-Tenant-Id = uuid Org, id LICZBOWE z
   `GET /super-admin/tenants`); super-klient tych tras nie ma (atrapa bez metod) — super-klucz tylko `/super-admin`.
2. `zapros`: dokładnie jedno z EMAIL / --lista / --ponow, inaczej kod 2 bez żądania; tylko profil koordynator.
3. `--sucho` (dodaj, zapros, ponow): zero zapisów, opis tego, co poszłoby.
4. `--sprawa`: rozwiązana PRZED zmianą (zła sprawa = kod 2, zero zapisów); po zmianie wpis internal z operacją,
   e-mailem, Organizacją, rolą; wpis nieudany = kod 3 (zmiana JEST).
5. 403 na liście/ponowieniu = zdanie o roli admin/owner i o tym, że super-kluczem Kit tego nie zrobi.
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

from sf_kit import cli, czlonkostwo  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402
from sf_kit.tozsamosc import BrakWyboru  # noqa: E402

UUID_R = "58a67774-c077-4d2a-9fbd-e7a05da569e4"
ORGI = [{"id": 17, "uuid": UUID_R, "slug": "radziborz", "name": "Radzibórz"}]
WLASC = {"user_email": "w@x.pl", "role": "owner", "is_active": True}


class Super:
    """Super-klient: TYLKO trasy /super-admin (brak metod listy/ponowienia = test złapie użycie super-klucza)."""

    def __init__(self):
        self.wolania = []

    def organizacje_superadmina(self):
        return ORGI

    def czlonkowie_superadmina(self, uuid):
        return [WLASC]

    def dodaj_czlonka(self, uuid, email, rola):
        self.wolania.append(("dodaj", email, rola))
        return {"tenant_slug": "radziborz", "user_email": email, "role": rola, "is_active": True, "created": True}

    def zapros_do_organizacji(self, uuid, email, rola):
        self.wolania.append(("zapros", email, rola))
        return {"id": 5, "email": email, "role": rola, "expires_at": "2027-01-02"}


class Osobisty:
    def __init__(self, blad=None, blad_wpisu=None, wolania=None):
        self.organizacja, self.blad, self.blad_wpisu = "", blad, blad_wpisu
        self.wolania = [] if wolania is None else wolania

    def nowy(self):
        """Każde `_klient_bez_organizacji` = OSOBNY klient (jak w Kicie), wspólny dziennik wołań."""
        return Osobisty(self.blad, self.blad_wpisu, self.wolania)

    def zaproszenia_organizacji(self, ident, *, wygasle=False):
        self.wolania.append(("lista", ident, wygasle, self.organizacja))
        if self.blad:
            raise self.blad
        return [{"id": 9, "email": "nowa@firma.pl", "role": "user", "expires_at": "2027-01-01",
                 "zaproszenie": {"status": "wyslane"}}]

    def ponow_zaproszenie(self, ident, inv):
        self.wolania.append(("ponow", ident, inv, self.organizacja))
        if self.blad:
            raise self.blad
        return {"ok": True}

    def wpis(self, sid, tresc, **kw):
        self.wolania.append(("wpis", sid, tresc, self.organizacja))
        if self.blad_wpisu:
            raise self.blad_wpisu
        return {"id": "w-1"}


def _uruchom(argv, *, osobisty=None, sup=None, profil="koordynator", sprawa_blad=None):
    osobisty = osobisty or Osobisty()
    sup = sup or Super()
    out, err = io.StringIO(), io.StringIO()
    konf = SimpleNamespace(profil=profil, adres="https://sf.example", slug="agata")

    def _sprawa(kl, wskazanie):
        if sprawa_blad:
            raise sprawa_blad
        return {"id": "s-1601"}, ""
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=konf), \
            mock.patch.object(cli, "_klient_super", return_value=sup), \
            mock.patch.object(cli, "_klient_bez_organizacji", side_effect=lambda konf: osobisty.nowy()), \
            mock.patch.object(cli, "_tozsamosc", return_value=SimpleNamespace()), \
            mock.patch.object(cli.tozsamosc, "wybierz_dla_zapisu",
                              return_value=SimpleNamespace(uuid="u-advertpro", slug="advertpro-co")), \
            mock.patch.object(cli, "_sprawa_dla_zapisu", side_effect=_sprawa), \
            redirect_stdout(out), redirect_stderr(err):
        args = cli.zbuduj_parser().parse_args(argv)
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue(), osobisty, sup


class TestListaIPonow(unittest.TestCase):
    def test_lista_kluczem_osobistym_z_id_liczbowym(self):
        kod, out, err, os_, sup = _uruchom(["--org", "radziborz", "zapros", "--lista", "--wygasle"])
        self.assertEqual(kod, 0, err)
        self.assertEqual(os_.wolania, [("lista", 17, True, UUID_R)])
        self.assertIn("9\tnowa@firma.pl\tuser\twyslane", out)

    def test_ponow_z_sladem(self):
        link = "https://sales-forge.pl/tickets/s-1601?org=advertpro-co"
        kod, out, err, os_, _ = _uruchom(["--org", "radziborz", "zapros", "--ponow", "9", "--sprawa", link])
        self.assertEqual(kod, 0, err)
        self.assertEqual(os_.wolania[0], ("ponow", 17, 9, UUID_R), "ponowienie: klient osobisty w Org DOCELOWEJ")
        wpisy = [w for w in os_.wolania if w[0] == "wpis"]
        self.assertEqual(len(wpisy), 1)
        self.assertIn("ponowienie zaproszenia", wpisy[0][2])
        self.assertEqual(wpisy[0][3], "u-advertpro", "ślad: klient osobisty w Org SPRAWY")
        self.assertIn("✓ zaproszenie 9 w radziborz wysłane ponownie", out)

    def test_ponow_sucho(self):
        kod, out, _, os_, _ = _uruchom(["--org", "radziborz", "zapros", "--ponow", "9", "--sucho"])
        self.assertEqual((kod, os_.wolania), (0, []))
        self.assertIn("Na sucho — ponowiłbym zaproszenie 9", out)

    def test_403_mowi_o_roli_i_super_kluczu(self):
        kod, _, err, _, _ = _uruchom(["--org", "radziborz", "zapros", "--lista"],
                                     osobisty=Osobisty(blad=BladAPI("403", kod=403)))
        self.assertEqual(kod, 1)
        self.assertIn("nie ma roli admin/owner", err)
        self.assertIn("Super-kluczem tych tras Kit nie woła", err)

    def test_wykluczanie_trybow_i_profil(self):
        for argv in (["zapros"], ["zapros", "a@b.pl", "--lista"], ["zapros", "--lista", "--ponow", "3"]):
            kod, _, err, os_, sup = _uruchom(["--org", "radziborz", *argv])
            self.assertEqual((kod, os_.wolania, sup.wolania), (2, [], []), argv)
        kod, _, err, os_, _ = _uruchom(["--org", "radziborz", "zapros", "--lista"], profil="worker")
        self.assertEqual((kod, os_.wolania), (2, []))


class TestSladISucho(unittest.TestCase):
    def test_dodaj_sucho_zero_zapisow(self):
        kod, out, _, os_, sup = _uruchom(["--org", "radziborz", "czlonek", "a@x.pl", "--dodaj", "--sucho"])
        self.assertEqual((kod, sup.wolania, os_.wolania), (0, [], []))
        self.assertIn("Na sucho — dodanie członka: a@x.pl → radziborz (rola user)", out)

    def test_0_25_46_sucho_mowi_o_obecnej_roli(self):
        sup = Super()
        sup.czlonkowie_superadmina = lambda uuid: [WLASC, {"user_email": "adm@x.pl", "role": "admin", "is_active": True}]
        kod, out, _, _, _ = _uruchom(["--org", "radziborz", "czlonek", "adm@x.pl", "--dodaj", "--rola", "user", "--sucho"],
                                     sup=sup)
        self.assertEqual((kod, sup.wolania), (0, []))
        self.assertIn("ZMIANA ROLI członka (dziś: admin)", out)

    def test_zapros_sucho_zero_zapisow(self):
        kod, out, _, _, sup = _uruchom(["--org", "radziborz", "zapros", "n@x.pl", "--rola", "admin", "--sucho"])
        self.assertEqual((kod, sup.wolania), (0, []))
        self.assertIn("/super-admin/tenants/" + UUID_R + "/invitations", out)

    def test_dodaj_ze_sladem(self):
        kod, _, err, os_, sup = _uruchom(["--org", "radziborz", "czlonek", "a@x.pl", "--dodaj", "--sprawa", "ADVERTPR-1601"])
        self.assertEqual(kod, 0, err)
        self.assertEqual(sup.wolania, [("dodaj", "a@x.pl", "user")])
        (_, sid, tresc, org), = [w for w in os_.wolania if w[0] == "wpis"]
        self.assertEqual(org, "u-advertpro")
        self.assertEqual(sid, "s-1601")
        for fraza in ("dodanie członka", "`radziborz`", "a@x.pl", "rola: user"):
            self.assertIn(fraza, tresc)

    def test_zla_sprawa_zero_zapisow(self):
        for blad in (ValueError("nie ma"), BladAPI("404", kod=404)):
            kod, _, err, os_, sup = _uruchom(["--org", "radziborz", "zapros", "n@x.pl", "--sprawa", "ADVERTPR-9"],
                                             sprawa_blad=blad)
            self.assertEqual((kod, sup.wolania, os_.wolania), (2, [], []))
            self.assertIn("nie znalazłem sprawy ADVERTPR-9", err)

    def test_brak_wyboru_org_sprawy_zero_zapisow(self):
        sup = Super()
        out, err = io.StringIO(), io.StringIO()
        konf = SimpleNamespace(profil="koordynator", adres="https://sf.example", slug="agata")
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=konf), \
                mock.patch.object(cli, "_klient_super", return_value=sup), \
                mock.patch.object(cli, "_klient_bez_organizacji", return_value=Osobisty()), \
                mock.patch.object(cli, "_tozsamosc", return_value=SimpleNamespace()), \
                mock.patch.object(cli.tozsamosc, "wybierz_dla_zapisu", side_effect=BrakWyboru("nie jesteś członkiem")), \
                redirect_stdout(out), redirect_stderr(err):
            args = cli.zbuduj_parser().parse_args(["--org", "radziborz", "zapros", "n@x.pl", "--sprawa", "ADVERTPR-9"])
            self.assertEqual(args.funkcja(args), 2)
        self.assertEqual(sup.wolania, [])
        self.assertIn("sprawy do śladu nie wybiorę", err.getvalue())

    def test_slad_nieudany_kod_3_zmiana_jest(self):
        kod, out, err, _, sup = _uruchom(["--org", "radziborz", "zapros", "n@x.pl", "--sprawa", "ADVERTPR-1601"],
                                         osobisty=Osobisty(blad_wpisu=BladAPI("500", kod=500)))
        self.assertEqual(kod, 3)
        self.assertEqual(sup.wolania, [("zapros", "n@x.pl", "user")])
        self.assertIn("zmiana JEST, ale śladu na sprawie nie zapisałem", err)

    def test_json_mowi_o_sladzie(self):
        kod, out, _, _, _ = _uruchom(["--org", "radziborz", "zapros", "n@x.pl", "--sprawa", "ADVERTPR-1601", "--json"])
        self.assertEqual((kod, json.loads(out)["slad"]), (0, True))


class TestModul(unittest.TestCase):
    def test_organizacja_z_id(self):
        sup = Super()
        self.assertEqual(czlonkostwo.organizacja(sup, "radziborz"), (UUID_R, "radziborz", 17))
        self.assertEqual(czlonkostwo.uuid_organizacji(sup, UUID_R), (UUID_R, "radziborz"))

    def test_api_trasy(self):
        from sf_kit.api import Klient
        k = Klient(baza="https://sf.example", klucz="K")
        with mock.patch.object(k, "_wywolaj", return_value=[]) as w:
            k.zaproszenia_organizacji(17, wygasle=True)
            k.ponow_zaproszenie(17, 9)
        self.assertEqual(w.call_args_list, [mock.call("GET", "tenants/17/invitations?wygasle=true"),
                                            mock.call("POST", "tenants/17/invitations/9/resend")])


if __name__ == "__main__":
    unittest.main()

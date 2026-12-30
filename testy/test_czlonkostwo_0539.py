"""`sf-kit czlonek --dodaj` i `sf-kit zapros` — członkostwo przez koordynatora (luka z 23.12, ADVERTPR-1601, Kit 0.25.39).

v1.0 (26.12.2026) - APro Agents / ireneusz · polecenie Agaty (klaudiusz-advertpro → przystan biblioteką `sf_add_member`)

CZEGO PILNUJEMY
1. Trasy i ciała: `--dodaj` → POST /super-admin/tenants/{uuid}/members {email, role}; `zapros` → POST …/invitations;
   rola zawsze jawna (SF domyślnie daje `admin` na members), domyślnie `user`.
2. Organizacja: slug → uuid z GET /super-admin/tenants; uuid przyjęty; nieznana = odmowa z podpowiedzią, ZERO zapisów.
3. Tylko profil koordynator; zły e-mail, `owner`, brak super-klucza, brak --org = kod 2 i ZERO zapisów.
4. Super-klucz: zmienna SF_KIT_SUPER_KEY > SF_SUPER_KEY > pęk (usługa sf-agent-kit/<agent>-super, potem
   <agent>-sf-api-key/<agent>); klient zapisu niesie SUPER-klucz, nie klucz agenta; klucz nie trafia na wyjście.
5. Błędy SF po polsku: members 404 → podpowiedź `zapros`; invitations 409 → podpowiedź `czlonek --dodaj`; 429; 403.
6. `czlonek` bez --dodaj działa jak dotąd; `--rola` bez `--dodaj` = kod 2.
7. (0.25.40, watcher a71ca818) `--dodaj` czyta skład PRZED zapisem: aktywny członek bez `--rola` = ZERO zapisów (admin
   nie spada do user); ta sama rola = zero; inna `--rola` = zmiana; wyłączony bez `--rola` = przywrócenie z dawną
   rolą; właściciel = kod 2, zero zapisów; nieudany odczyt składu = zero zapisów; 409 na members = zdanie o właścicielu.
8. (0.25.41, watcher 3ffc9b00) pusty skład albo wiersze bez `user_email`/`role` = nieudany odczyt, kod 1, zero zapisów.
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

from sf_kit import cli, czlonkostwo  # noqa: E402
from sf_kit.api import BladAPI, Klient  # noqa: E402

RADZ_UUID = "58a67774-c077-4d2a-9fbd-e7a05da569e4"
ORGI = [{"uuid": "289cef06-b8b9-4a0c-967f-2533b08e82c4", "slug": "advertpro-co", "name": "ADVERTpro.co"},
        {"uuid": RADZ_UUID, "slug": "przystan", "name": "Przystań"}]


def _czl(email, rola, aktywny=True):
    return {"user_email": email, "role": rola, "is_active": aktywny, "user_seq_id": 1, "kind": "human"}


class SF:
    """Atrapa klienta super-klucza: zapisuje wołania, odpowiada jak SF."""

    def __init__(self, blad_zapisu: BladAPI | None = None, blad_listy: BladAPI | None = None, created=True,
                 sklad=None, blad_skladu: BladAPI | None = None):
        self.wolania: list[tuple] = []
        self.blad_zapisu, self.blad_listy, self.created = blad_zapisu, blad_listy, created
        self.sklad = list(sklad) if sklad is not None else [_czl("wlasciciel@x.pl", "owner")]
        self.blad_skladu = blad_skladu

    def czlonkowie_superadmina(self, uuid):
        self.wolania.append(("lista", "sklad", uuid))
        if self.blad_skladu:
            raise self.blad_skladu
        return self.sklad

    def organizacje_superadmina(self):
        self.wolania.append(("lista",))
        if self.blad_listy:
            raise self.blad_listy
        return ORGI

    def dodaj_czlonka(self, uuid, email, rola):
        self.wolania.append(("dodaj", uuid, email, rola))
        if self.blad_zapisu:
            raise self.blad_zapisu
        return {"tenant_uuid": uuid, "tenant_slug": "przystan", "user_email": email, "user_seq_id": 7,
                "role": rola, "is_active": True, "created": self.created}

    def zapros_do_organizacji(self, uuid, email, rola):
        self.wolania.append(("zapros", uuid, email, rola))
        if self.blad_zapisu:
            raise self.blad_zapisu
        return {"id": 41, "email": email, "role": rola, "expires_at": "2027-01-02T10:00:00Z",
                "created_at": "2026-12-26T10:00:00Z"}

    def zapisy(self):
        return [w for w in self.wolania if w[0] != "lista"]


def _uruchom(argv, sf=None, profil="koordynator"):
    sf = sf if sf is not None else SF()
    out, err = io.StringIO(), io.StringIO()
    konf = SimpleNamespace(profil=profil, adres="https://sf.example", slug="agata")
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=konf), \
            mock.patch.object(cli, "_klient_super", return_value=sf), \
            redirect_stdout(out), redirect_stderr(err):
        args = cli.zbuduj_parser().parse_args(argv)
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue(), sf


class TestTrasy(unittest.TestCase):
    def test_dodaj_slug_na_uuid_i_rola_domyslna(self):
        kod, out, _, sf = _uruchom(["--org", "przystan", "czlonek", "--dodaj", "k-adv@dpakula.pl"])
        self.assertEqual(kod, 0)
        self.assertEqual(sf.zapisy(), [("dodaj", RADZ_UUID, "k-adv@dpakula.pl", "user")])
        self.assertIn("k-adv@dpakula.pl → przystan: dodany (rola user", out)

    def test_dodaj_idempotentne_i_json(self):
        kod, out, _, sf = _uruchom(["--org", RADZ_UUID, "czlonek", "--dodaj", "a@b.pl", "--rola", "coordinator",
                                    "--json"], SF(created=False))
        self.assertEqual(kod, 0)
        d = json.loads(out)
        self.assertEqual((d["operacja"], d["org"], d["role"], d["created"]), ("dodaj", "przystan", "coordinator", False))

    def test_zapros(self):
        kod, out, _, sf = _uruchom(["--org", "przystan", "zapros", "nowa@firma.pl", "--rola", "admin"])
        self.assertEqual(kod, 0)
        self.assertEqual(sf.zapisy(), [("zapros", RADZ_UUID, "nowa@firma.pl", "admin")])
        self.assertIn("zaproszenie 41 → nowa@firma.pl do przystan (rola admin", out)

    def test_uuid_spoza_listy_przyjety(self):
        inny = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
        kod, _, _, sf = _uruchom(["--org", inny, "zapros", "x@y.pl"])
        self.assertEqual((kod, sf.zapisy()[0][1]), (0, inny))

    def test_klient_api_sciezki_i_ciala(self):
        k = Klient(baza="https://sf.example", klucz="K")
        with mock.patch.object(k, "_wywolaj", return_value={}) as w:
            k.dodaj_czlonka(RADZ_UUID, "a@b.pl", "user")
            k.zapros_do_organizacji(RADZ_UUID, "c@d.pl", "admin")
            k.organizacje_superadmina()
        self.assertEqual(w.call_args_list[0], mock.call("POST", f"super-admin/tenants/{RADZ_UUID}/members",
                                                        cialo={"email": "a@b.pl", "role": "user"}))
        self.assertEqual(w.call_args_list[1], mock.call("POST", f"super-admin/tenants/{RADZ_UUID}/invitations",
                                                        cialo={"email": "c@d.pl", "role": "admin"}))
        self.assertEqual(w.call_args_list[2], mock.call("GET", "super-admin/tenants"))


class TestOdmowyBezZapisu(unittest.TestCase):
    def test_profil_nie_koordynator(self):
        for profil in ("worker", "asystent"):
            kod, _, err, sf = _uruchom(["--org", "przystan", "zapros", "x@y.pl"], profil=profil)
            self.assertEqual((kod, sf.wolania), (2, []))
            self.assertIn("tylko dla koordynatora", err)

    def test_zly_email_nieznana_org_brak_org(self):
        for argv, fraza in ((["--org", "przystan", "czlonek", "--dodaj", "bez-malpy"], "nie wygląda na adres"),
                            (["--org", "przys", "zapros", "x@y.pl"], "Może: przystan?"),
                            (["zapros", "x@y.pl"], "podaj Organizację jawnie")):
            kod, _, err, sf = _uruchom(argv)
            self.assertEqual((kod, sf.zapisy()), (2, []), argv)
            self.assertIn(fraza, err)

    def test_owner_odrzucony(self):
        with self.assertRaises(czlonkostwo.Odmowa):
            czlonkostwo.sprawdz_role("owner")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.zbuduj_parser().parse_args(["--org", "przystan", "zapros", "x@y.pl", "--rola", "owner"])

    def test_brak_super_klucza(self):
        konf = SimpleNamespace(profil="koordynator", adres="https://sf.example", slug="agata")
        err = io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=konf), \
                mock.patch.object(czlonkostwo, "super_klucz", side_effect=czlonkostwo.Odmowa("brak super-klucza")), \
                mock.patch.object(Klient, "_wywolaj") as w, redirect_stderr(err), redirect_stdout(io.StringIO()):
            args = cli.zbuduj_parser().parse_args(["--org", "przystan", "czlonek", "--dodaj", "a@b.pl"])
            self.assertEqual(args.funkcja(args), 2)
        w.assert_not_called()
        self.assertIn("Nic nie wysłałem: brak super-klucza", err.getvalue())

    def test_lista_403_to_nie_super(self):
        kod, _, err, sf = _uruchom(["--org", "przystan", "zapros", "x@y.pl"], SF(blad_listy=BladAPI("403", kod=403)))
        self.assertEqual((kod, sf.zapisy()), (1, []))
        self.assertIn("nie ma praw superadmina", err)

    def test_rola_bez_dodaj(self):
        kod, _, err, sf = _uruchom(["czlonek", "a@b.pl", "--rola", "admin"])
        self.assertEqual((kod, sf.wolania), (2, []))
        self.assertIn("--rola działa tylko z --dodaj", err)


class TestBledySF(unittest.TestCase):
    def test_members_404_podpowiada_zapros(self):
        kod, _, err, _ = _uruchom(["--org", "przystan", "czlonek", "--dodaj", "a@b.pl"],
                                  SF(blad_zapisu=BladAPI("404", kod=404)))
        self.assertEqual(kod, 1)
        self.assertIn("sf-kit --org przystan zapros a@b.pl --rola user", err)

    def test_invitations_409_429_403(self):
        for kod_sf, fraza in ((409, "czlonek --dodaj a@b.pl"), (429, "dzienny limit"), (403, "SF odmówił (403)")):
            kod, _, err, _ = _uruchom(["--org", "przystan", "zapros", "a@b.pl"],
                                      SF(blad_zapisu=BladAPI(str(kod_sf), kod=kod_sf)))
            self.assertEqual(kod, 1)
            self.assertIn(fraza, err)


class TestSkladPrzedDodaniem(unittest.TestCase):
    """Watcher a71ca818: „dodaj dla pewności” bez --rola zdegradowałby admina do user."""

    def test_aktywny_admin_bez_roli_zero_zapisow(self):
        kod, out, _, sf = _uruchom(["--org", "przystan", "czlonek", "Admin@X.pl", "--dodaj"],
                                   SF(sklad=[_czl("w@x.pl", "owner"), _czl("admin@x.pl", "admin")]))
        self.assertEqual((kod, sf.zapisy()), (0, []))
        self.assertIn("już jest aktywnym członkiem (rola admin) — nic nie zmieniłem", out)

    def test_ta_sama_rola_zero_zapisow(self):
        kod, out, _, sf = _uruchom(["--org", "przystan", "czlonek", "a@x.pl", "--dodaj", "--rola", "admin"],
                                   SF(sklad=[_czl("w@x.pl", "owner"), _czl("a@x.pl", "admin")]))
        self.assertEqual((kod, sf.zapisy()), (0, []))
        self.assertIn("nic do zmiany", out)

    def test_inna_rola_jawna_zmienia(self):
        kod, _, _, sf = _uruchom(["--org", "przystan", "czlonek", "a@x.pl", "--dodaj", "--rola", "user"],
                                 SF(sklad=[_czl("w@x.pl", "owner"), _czl("a@x.pl", "admin")], created=False))
        self.assertEqual((kod, sf.zapisy()), (0, [("dodaj", RADZ_UUID, "a@x.pl", "user")]))

    def test_wylaczony_bez_roli_wraca_z_dawna_rola(self):
        kod, _, _, sf = _uruchom(["--org", "przystan", "czlonek", "a@x.pl", "--dodaj"],
                                 SF(sklad=[_czl("w@x.pl", "owner"), _czl("a@x.pl", "coordinator", aktywny=False)], created=False))
        self.assertEqual((kod, sf.zapisy()), (0, [("dodaj", RADZ_UUID, "a@x.pl", "coordinator")]))

    def test_wlasciciel_odmowa_zawsze(self):
        for argv in (["czlonek", "o@x.pl", "--dodaj"], ["czlonek", "o@x.pl", "--dodaj", "--rola", "admin"]):
            kod, _, err, sf = _uruchom(["--org", "przystan", *argv], SF(sklad=[_czl("o@x.pl", "owner")]))
            self.assertEqual((kod, sf.zapisy()), (2, []), argv)
            self.assertIn("WŁAŚCICIELEM", err)

    def test_json_bez_zmiany(self):
        kod, out, _, sf = _uruchom(["--org", "przystan", "czlonek", "a@x.pl", "--dodaj", "--json"],
                                   SF(sklad=[_czl("w@x.pl", "owner"), _czl("a@x.pl", "admin")]))
        d = json.loads(out)
        self.assertEqual((kod, d["ok"], d["zmiana"], sf.zapisy()), (0, True, False, []))

    def test_blad_odczytu_skladu_zero_zapisow(self):
        kod, _, err, sf = _uruchom(["--org", "przystan", "czlonek", "a@x.pl", "--dodaj", "--rola", "admin"],
                                   SF(blad_skladu=BladAPI("500", kod=500)))
        self.assertEqual((kod, sf.zapisy()), (1, []))
        self.assertIn("nie odczytałem składu", err)

    def test_409_na_members_to_wlasciciel(self):
        kod, _, err, _ = _uruchom(["--org", "przystan", "czlonek", "a@x.pl", "--dodaj", "--rola", "user"],
                                  SF(blad_zapisu=BladAPI("409", kod=409)))
        self.assertEqual(kod, 1)
        self.assertIn("przekazanie własności", err)

    def test_pusty_albo_niepelny_sklad_zero_zapisow(self):
        for sklad in ([], [{"email": "a@x.pl", "rola": "admin"}], [_czl("o@x.pl", "owner"), {"user_email": "b@x.pl"}]):
            kod, _, err, sf = _uruchom(["--org", "przystan", "czlonek", "a@x.pl", "--dodaj"], SF(sklad=sklad))
            self.assertEqual((kod, sf.zapisy()), (1, []), sklad)
            self.assertIn("pusty albo niepełny skład", err)

    def test_0_25_42_konto_tylko_z_telefonem_nie_blokuje(self):
        telefon = {"user_email": None, "telefon_maska": "+48 *** *** 123", "role": "user", "is_active": True}
        kod, _, _, sf = _uruchom(["--org", "przystan", "czlonek", "a@x.pl", "--dodaj"],
                                 SF(sklad=[_czl("w@x.pl", "owner"), telefon]))
        self.assertEqual((kod, sf.zapisy()), (0, [("dodaj", RADZ_UUID, "a@x.pl", "user")]))

    def test_0_25_43_wlasciciel_tylko_z_telefonem(self):
        wlasciciel = {"user_email": None, "telefon_maska": "+48 *** *** 9", "role": "owner", "is_active": True}
        kod, _, _, sf = _uruchom(["--org", "przystan", "czlonek", "a@x.pl", "--dodaj"],
                                 SF(sklad=[wlasciciel, _czl("b@x.pl", "admin")]))
        self.assertEqual((kod, sf.zapisy()), (0, [("dodaj", RADZ_UUID, "a@x.pl", "user")]))

    def test_0_25_42_sklad_bez_wlasciciela_to_blad_odczytu(self):
        kod, _, err, sf = _uruchom(["--org", "przystan", "czlonek", "a@x.pl", "--dodaj"],
                                   SF(sklad=[_czl("b@x.pl", "admin")]))
        self.assertEqual((kod, sf.zapisy()), (1, []))
        self.assertIn("albo właściciela", err)

    def test_api_sklad(self):
        k = Klient(baza="https://sf.example", klucz="K")
        with mock.patch.object(k, "_wywolaj", return_value={"czlonkowie": [_czl("a@x.pl", "user")]}) as w:
            self.assertEqual(k.czlonkowie_superadmina(RADZ_UUID)[0]["role"], "user")
        w.assert_called_once_with("GET", f"super-admin/tenants/{RADZ_UUID}/members")


class TestSuperKlucz(unittest.TestCase):
    def test_kolejnosc_zmiennych(self):
        self.assertEqual(czlonkostwo.super_klucz(srodowisko={"SF_SUPER_KEY": "B", "SF_KIT_SUPER_KEY": "A"})[0], "A")
        kl, skad = czlonkostwo.super_klucz(srodowisko={"SF_SUPER_KEY": "B"})
        self.assertEqual((kl, skad), ("B", "zmienna SF_SUPER_KEY"))

    def test_pek_kandydaci_w_kolejnosci(self):
        proby = []

        def czytaj(usluga, konto):
            proby.append((usluga, konto))
            return "SEKRET" if usluga == "agata-sf-api-key" else None
        with mock.patch.object(czlonkostwo.magazyn_klucza, "konto_w_peku", return_value="agata"):
            kl, skad = czlonkostwo.super_klucz(srodowisko={}, czytaj_pek=czytaj)
        self.assertEqual(proby, [("sf-agent-kit", "agata-super"), ("agata-sf-api-key", "agata")])
        self.assertEqual(kl, "SEKRET")
        self.assertNotIn("SEKRET", skad)

    def test_brak_wszedzie(self):
        with mock.patch.object(czlonkostwo.magazyn_klucza, "konto_w_peku", return_value="agata"), \
                self.assertRaises(czlonkostwo.Odmowa) as o:
            czlonkostwo.super_klucz(srodowisko={}, czytaj_pek=lambda u, k: None)
        self.assertIn("agata-sf-api-key", str(o.exception))

    def test_bez_peku_w_testach(self):
        with mock.patch.object(czlonkostwo.subprocess, "run") as run, self.assertRaises(czlonkostwo.Odmowa):
            czlonkostwo.super_klucz(srodowisko={"SF_KIT_BEZ_PEKU": "1"})
        run.assert_not_called()

    def test_klient_zapisu_niesie_super_klucz(self):
        konf = SimpleNamespace(profil="koordynator", adres="https://sf.example", slug="agata")
        with mock.patch.object(czlonkostwo, "super_klucz", return_value=("SUPER-K", "zmienna SF_KIT_SUPER_KEY")), \
                mock.patch.object(cli.magazyn_klucza, "wczytaj", return_value="AGENT-K"), \
                mock.patch.object(cli.audyt, "z_ustawien", return_value=None):
            k = cli._klient_super(konf)
        self.assertEqual(k._naglowki()["Authorization"], "Bearer SUPER-K")
        self.assertNotIn("X-Tenant-Id", k._naglowki())


class TestOdczytBezZmian(unittest.TestCase):
    def test_czlonek_bez_dodaj_nie_woła_super(self):
        org = SimpleNamespace(slug="advertpro-co")
        out = io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                mock.patch.object(cli, "_klient_i_organizacja", return_value=(object(), org)), \
                mock.patch.object(cli.koordynator, "id_czlonka", return_value={"user_id": "U", "slug": "s"}), \
                mock.patch.object(cli, "_klient_super") as sup, redirect_stdout(out):
            args = cli.zbuduj_parser().parse_args(["czlonek", "s"])
            self.assertEqual(args.funkcja(args), 0)
        sup.assert_not_called()
        self.assertTrue(out.getvalue().startswith("U\ts\t"))


if __name__ == "__main__":
    unittest.main()

"""`sprawa <nr>` bez `--org` szuka w pozostałych Organizacjach klucza (po 0.25.77; przegląd floty 30.12: 13× 404).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. `_sprawa_w_innych_org`: pyta tylko POZOSTAŁE Organizacje z nadaniami; uuid sprawdza kartą (`znajdz_sprawe` go nie
   sprawdza); błąd w jednej Organizacji = jej pominięcie; brak listy Organizacji = pusto.
2. Odczyt (`_klient_z_innej_org`): tylko bez `--org` i bez linku, tylko przy „nie ma sprawy” (ValueError z
   `znajdz_sprawe` albo 404); jedno trafienie → klient tamtej Organizacji + podpowiedź `--org X`; kilka → lista, kod 2.
3. `polecenie_sprawa` czyta w znalezionej Organizacji; niejednoznaczny numer = kod 2.
4. Zapis (`sprawa --status/--tytul/…`): sprawa w innej Organizacji → kod 2 z gotowym `--org X sprawa NR <opcje>`,
   NIC nie zapisane; bez trafień zostaje dotychczasowy błąd.
"""
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import asystent, cli, tozsamosc  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402

UUID = "5a1c9c2e-0000-4000-8000-000000000001"
ORG_A = tozsamosc.Organizacja(uuid="org-a", slug="moja-org", nazwa="A", uprawnienia=["tickets:read"])
ORG_B = tozsamosc.Organizacja(uuid="org-b", slug="druga-org", nazwa="B", uprawnienia=["tickets:read"])
ORG_C = tozsamosc.Organizacja(uuid="org-c", slug="trzecia-org", nazwa="C", uprawnienia=["tickets:read"])
NIE_MA = ValueError("nie znalazłem sprawy „ABC-12” w tej Organizacji. Sprawdź `sf-kit sprawy`; być może należy do innej.")


def _klient(org="org-a"):
    k = mock.Mock()
    k.organizacja = org
    k.w_organizacji.side_effect = lambda uuid: _klient(uuid)
    return k


def _toz(*orgi):
    return SimpleNamespace(z_nadaniami=list(orgi))


def _args(**kw):
    baza = dict(sprawa="ABC-12", org=None, wpis=None, status=None, kind=None, tytul=None, priorytet=None, sucho=False,
                json=False, mimo_to=False, tylko_id=False, wszystkie=False, ostatnie=None)
    baza.update(kw)
    return SimpleNamespace(**baza)


class TestSzukanie(unittest.TestCase):
    def test_tylko_pozostale_organizacje_i_trafienie(self):
        pytane = []

        def znajdz(kl, w):
            pytane.append(kl.organizacja)
            if kl.organizacja == "org-b":
                return {"id": "s-b"}
            raise ValueError("nie znalazłem sprawy")

        with mock.patch.object(cli, "_tozsamosc", return_value=_toz(ORG_A, ORG_B, ORG_C)), \
                mock.patch.object(asystent, "znajdz_sprawe", side_effect=znajdz):
            wynik = cli._sprawa_w_innych_org(_klient("org-a"), "ABC-12")
        self.assertEqual([o.slug for o, _ in wynik], ["druga-org"])
        self.assertEqual(wynik[0][1].organizacja, "org-b")
        self.assertNotIn("org-a", pytane)

    def test_uuid_sprawdzany_karta(self):
        def karta(kl, sid):
            if kl.organizacja != "org-c":
                raise BladAPI("404", kod=404)
            return {"id": sid}
        with mock.patch.object(cli, "_tozsamosc", return_value=_toz(ORG_A, ORG_B, ORG_C)), \
                mock.patch.object(cli, "_karta_bez_wpisow", side_effect=karta):
            wynik = cli._sprawa_w_innych_org(_klient("org-a"), UUID)
        self.assertEqual([o.slug for o, _ in wynik], ["trzecia-org"])

    def test_blad_jednej_org_i_brak_listy(self):
        def znajdz(kl, w):
            if kl.organizacja == "org-b":
                raise RuntimeError("sieć")
            return {"id": "s"}
        with mock.patch.object(cli, "_tozsamosc", return_value=_toz(ORG_A, ORG_B, ORG_C)), \
                mock.patch.object(asystent, "znajdz_sprawe", side_effect=znajdz):
            self.assertEqual([o.slug for o, _ in cli._sprawa_w_innych_org(_klient(), "ABC-12")], ["trzecia-org"])
        with mock.patch.object(cli, "_tozsamosc", side_effect=SystemExit("brak /me")):
            self.assertEqual(cli._sprawa_w_innych_org(_klient(), "ABC-12"), [])

    def test_czym_jest_nie_ma_sprawy(self):
        self.assertTrue(cli._nie_znaleziono_sprawy(NIE_MA))
        self.assertTrue(cli._nie_znaleziono_sprawy(BladAPI("404", kod=404)))
        self.assertFalse(cli._nie_znaleziono_sprawy(BladAPI("403", kod=403)))
        self.assertFalse(cli._nie_znaleziono_sprawy(ValueError("„12” pasuje do kilku spraw (A-12, B-12)")))


class TestOdczyt(unittest.TestCase):
    def test_jedno_trafienie_podpowiedz(self):
        kl_b = _klient("org-b")
        bl = io.StringIO()
        with mock.patch.object(cli, "_sprawa_w_innych_org", return_value=[(ORG_B, kl_b)]), contextlib.redirect_stderr(bl):
            self.assertIs(cli._klient_z_innej_org(_klient(), _args(), NIE_MA), kl_b)
        self.assertIn("sprawa jest w Organizacji druga-org", bl.getvalue())
        self.assertIn("--org druga-org", bl.getvalue())

    def test_bez_szukania_przy_org_linku_i_innym_bledzie(self):
        with mock.patch.object(cli, "_sprawa_w_innych_org") as sz:
            self.assertIsNone(cli._klient_z_innej_org(_klient(), _args(org="moja-org"), NIE_MA))
            self.assertIsNone(cli._klient_z_innej_org(
                _klient(), _args(sprawa=f"https://sf.example/tickets/{UUID}?org=x"), NIE_MA))
            self.assertIsNone(cli._klient_z_innej_org(_klient(), _args(), BladAPI("403", kod=403)))
        sz.assert_not_called()

    def test_kilka_trafien_lista_kod_2(self):
        with mock.patch.object(cli, "_sprawa_w_innych_org", return_value=[(ORG_B, _klient("org-b")),
                                                                          (ORG_C, _klient("org-c"))]):
            with self.assertRaises(cli._SprawaWKilkuOrg) as cm:
                cli._klient_z_innej_org(_klient(), _args(), NIE_MA)
        self.assertEqual(cm.exception.kod, 2)
        self.assertIn("sf-kit --org druga-org sprawa ABC-12", str(cm.exception))
        self.assertIn("sf-kit --org trzecia-org sprawa ABC-12", str(cm.exception))

    def test_polecenie_sprawa_czyta_w_znalezionej(self):
        kl_a, kl_b = _klient("org-a"), _klient("org-b")

        def dla_zapisu(kl, w):
            if kl is kl_a:
                raise NIE_MA
            return {"id": "s-b"}, ""
        wy, bl = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                mock.patch.object(cli, "_klient", return_value=kl_a), \
                mock.patch.object(cli, "_sprawa_dla_zapisu", side_effect=dla_zapisu), \
                mock.patch.object(cli, "_sprawa_w_innych_org", return_value=[(ORG_B, kl_b)]), \
                mock.patch("sf_kit.kontekst.karta", return_value={"id": "s-b", "ticket_prefix": "ABC",
                                                                   "ticket_number": 12, "status": "open"}), \
                contextlib.redirect_stdout(wy), contextlib.redirect_stderr(bl):
            kod = cli.polecenie_sprawa(_args(tylko_id=True, json=True))
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(wy.getvalue())["org"], "org-b")
        self.assertIn("druga-org", bl.getvalue())

    def test_polecenie_sprawa_niejednoznaczne_kod_2(self):
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                mock.patch.object(cli, "_klient", return_value=_klient()), \
                mock.patch.object(cli, "_sprawa_dla_zapisu", side_effect=NIE_MA), \
                mock.patch.object(cli, "_sprawa_w_innych_org", return_value=[(ORG_B, _klient("org-b")),
                                                                              (ORG_C, _klient("org-c"))]), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.polecenie_sprawa(_args()), 2)


class TestPomoc(unittest.TestCase):
    def test_temat(self):
        import re
        import shlex
        from sf_kit import przeglad
        md = (Path(__file__).resolve().parents[1] / "AGENT.md").read_text(encoding="utf-8")
        trafienia = przeglad.temat(md, "Sprawa w innej Organizacji")
        self.assertEqual(len(trafienia), 1)
        tresc = trafienia[0][1]
        self.assertIn("kod 2", tresc)
        self.assertIn("Zapis nigdy nie idzie do znalezionej Organizacji", tresc)
        for l in [l.split("#")[0] for b in re.findall(r"```bash\n(.*?)```", tresc, re.S) for l in b.splitlines()
                  if l.startswith("sf-kit ")]:
            self.assertEqual(cli.zbuduj_parser().parse_args(shlex.split(l)[1:]).sprawa, "ABC-12")


class TestZapis(unittest.TestCase):
    def _zmien(self, args, trafienia):
        k = mock.Mock()
        bl = io.StringIO()
        with mock.patch.object(cli, "_klient_dla_zapisu", return_value=(k, ORG_A)), \
                mock.patch.object(cli, "_sprawa_dla_zapisu", side_effect=NIE_MA), \
                mock.patch.object(cli, "_sprawa_w_innych_org", return_value=trafienia), \
                mock.patch.object(cli.koordynacja, "zmien_status") as zs, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(bl):
            kod = cli._sprawa_zmien(SimpleNamespace(), args)
        return kod, k, zs, bl.getvalue()

    def test_sprawa_w_innej_org_nic_nie_zapisuje(self):
        kod, k, zs, bl = self._zmien(_args(org="moja-org", status="resolved", tytul="Nowy tytuł"),
                                     [(ORG_B, _klient("org-b"))])
        self.assertEqual(kod, 2)
        zs.assert_not_called()
        k.zmien_sprawe.assert_not_called()
        self.assertIn("nie ma w Organizacji moja-org, jest w: druga-org", bl)
        self.assertIn("sf-kit --org druga-org sprawa ABC-12 --status resolved --tytul 'Nowy tytuł'", bl)

    def test_bez_trafien_dotychczasowy_blad(self):
        kod, k, zs, bl = self._zmien(_args(org="moja-org", status="resolved"), [])
        self.assertEqual(kod, 2)                       # „sprawa bez zmian: …” jak przed zmianą (ValueError → 2)
        self.assertIn("sprawa bez zmian", bl)
        self.assertNotIn("jest w:", bl)

    def test_opcje_w_poleceniu(self):
        self.assertEqual(cli._opcje_zmiany_sprawy(_args(priorytet="high", sucho=True)), " --priorytet high --sucho")
        self.assertEqual(cli._opcje_zmiany_sprawy(_args()), "")


if __name__ == "__main__":
    unittest.main()

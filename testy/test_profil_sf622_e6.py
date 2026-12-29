"""SF-622 E6 (tor SF-4) — `sf-kit profil <adres|org> [--jako]` pokaż / ustaw; przykład z kontraktu §9 (osoby zmyślone) na atrapie.

v1.0.0 (29.12.2026) - APro Agents / cezary-dpakula · przeniesienie `kontakt` (612, borys-sf) do modelu warstwowego

Czego te testy pilnują:
  · pokaż = profil ROZSTRZYGNIĘTY z warstwą przy każdym polu: agent-przyklad → Anna = „Hej Anna,” [para], forma ty
    [organizacja], zakazy Państwo/Szanowni [organizacja] + „Dzień dobry” [para]; Agata → Jan = „Cześć Jan,” [osoba];
    nowa osoba = warstwa Organizacji + podpowiedź „zapytaj koordynatora”; `org` = warstwa Organizacji;
  · ustaw = zmiana WARSTWY celu tylko podanymi polami, PATCH z `wersja`; nowa warstwa = POST z `zakres`/`email`/
    `nadawca_user_id`; `--sucho` nic nie zapisuje; 409 = nic nie nadpisane + podpowiedź; `--wylacz-zakaz` gasi zakaz
    Organizacji w parze; pola tylko-Organizacji poza `org` = odmowa przed siecią; `--jako` nieznany = lista znanych;
  · SF przed E13 (jak dziś PROD): osoba z `/po-adresie` (612) z jawną uwagą; org/para = jasna odmowa, kod 1.

Uruchomienie: `python3 -m unittest discover -s testy </dev/null`
"""
import argparse
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sf_kit import api, cli, profil  # noqa: E402
from atrapa_profili import U_AGENT, AtrapaSF  # noqa: E402

PUSTE = {o: None for o in cli._OPCJE_USTAW_PROFIL}
PUSTE.update(zastap_reguly=False, zastap_zakazy=False, zastap_przyklady=False)


def _wolaj(atrapa: AtrapaSF, cel: str, **opcje):
    k = api.Klient.__new__(api.Klient)
    k._wywolaj = atrapa
    args = argparse.Namespace(**{**PUSTE, "cel": cel, "jako": None, "json": False, "warstwa": False, "sucho": False,
                                 "org": "przyklad", **opcje})
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="agata")), \
            mock.patch.object(cli, "_klient", return_value=k), redirect_stdout(out), redirect_stderr(err):
        kod = cli.polecenie_profil(args)
    return kod, out.getvalue(), err.getvalue()


class TestPokazPrzyklad(unittest.TestCase):

    def test_agent_do_anny_para(self):
        kod, out, _ = _wolaj(AtrapaSF(), "anna@przyklad.test", jako="agent-przyklad")
        self.assertEqual(kod, 0)
        self.assertIn("pisze: Agent Przykład · najbardziej szczegółowa warstwa: para", out)
        self.assertIn("- Nagłówek: Hej Anna, [para]", out)
        self.assertIn("- Podpis: Agent (Przykład) [para]", out)
        self.assertIn("- Forma: ty [organizacja]", out)
        self.assertIn("- Styl: konkretnie, z listą kroków [osoba]", out)    # trzy warstwy naraz (model §2.4)
        self.assertIn("- Zakazy: „Państwo” [organizacja]; „Szanowni” [organizacja]; „Dzień dobry” [para]", out)
        self.assertNotIn("zapytaj koordynatora", out)

    def test_agata_do_jana_osoba(self):
        kod, out, _ = _wolaj(AtrapaSF(), "Jan@PRZYKLAD.test")
        self.assertEqual(kod, 0)
        self.assertIn("- Nagłówek: Cześć Jan, [osoba]", out)
        self.assertIn("- Zwrot (wołacz): Janie [osoba]", out)
        self.assertIn("- Kto pisze: Damian; agenci szkicują [osoba]", out)
        self.assertNotIn("Dzień dobry", out)

    def test_agata_do_anny_osoba_styl_z_osoby(self):
        kod, out, _ = _wolaj(AtrapaSF(), "anna@przyklad.test")
        self.assertEqual(kod, 0)
        self.assertIn("- Nagłówek: Cześć Anna, [osoba]", out)
        self.assertIn("- Styl: konkretnie, z listą kroków [osoba]", out)
        self.assertIn("- Forma: ty [organizacja]", out)

    def test_brak_dostepu_bez_podpowiedzi_ze_nie_ma_profilu(self):
        a = AtrapaSF()
        prawdziwe = a.__call__

        def bez_dostepu(metoda, sciezka, **kw):
            if "rozstrzygnij" in sciezka:
                return {"email": "anna@przyklad.test", "dostep": "brak", "warstwa": "platforma", "forma_zwrotu": "pan_pani",
                        "naglowek": "Dzień dobry,", "zrodla": {"forma_zwrotu": "platforma", "naglowek": "platforma"}}
            return prawdziwe(metoda, sciezka, **kw)
        kod, out, _ = _wolaj(mock.Mock(side_effect=bez_dostepu), "anna@przyklad.test")
        self.assertEqual(kod, 0)
        self.assertIn("UWAGA: brak dostępu", out)
        self.assertNotIn("nie ma własnego profilu", out)
        self.assertNotIn("zapytaj koordynatora", out)

    def test_nowa_osoba_organizacja_i_pytanie(self):
        kod, out, _ = _wolaj(AtrapaSF(), "nowy@przyklad.test", jako="agent-przyklad")
        self.assertIn("- Nagłówek: Cześć, [organizacja]", out)
        self.assertIn("zapytaj koordynatora", out)

    def test_org_i_json(self):
        kod, out, _ = _wolaj(AtrapaSF(), "org")
        self.assertIn("Profil komunikacji: Organizacja (bez adresu)", out)
        self.assertIn("- Sprawdzanie szkicu: ostrzez [organizacja]", out)
        kod, out, _ = _wolaj(AtrapaSF(), "anna@przyklad.test", jako=U_AGENT, json=True)
        self.assertIn('"warstwa": "para"', out)

    def test_warstwa_surowa_z_numeracja(self):
        kod, out, _ = _wolaj(AtrapaSF(), "org", warstwa=True)
        self.assertIn("Warstwa organizacja: Organizacja · wersja 3 · id p-org", out)
        self.assertIn("zakaz 1: „Państwo” (id z-org-1)", out)


class TestUstaw(unittest.TestCase):

    def test_sucho_nic_nie_zapisuje(self):
        a = AtrapaSF()
        kod, out, _ = _wolaj(a, "anna@przyklad.test", jako="agent-przyklad", naglowek="Cześć Anna,", sucho=True)
        self.assertEqual((kod, a.zapisy), (0, []))
        self.assertIn("naglowek: Hej Anna, → Cześć Anna,", out)

    def test_patch_tylko_zmienione_z_wersja(self):
        a = AtrapaSF()
        kod, out, _ = _wolaj(a, "anna@przyklad.test", jako="agent-przyklad", naglowek="Cześć Anna,",
                              podpis="Agent (Przykład)", zakaz=["Pozdrawiam serdecznie :: za oficjalnie"])
        self.assertEqual(kod, 0)
        self.assertEqual(a.zapisy[0][0:2], ("PATCH", "profile-komunikacji/p-para"))
        cialo = a.zapisy[0][2]
        self.assertEqual(cialo["wersja"], 1)
        self.assertNotIn("podpis", cialo, "pole bez zmiany nie idzie")
        self.assertEqual([z.get("fraza") for z in cialo["zakazy"]], ["Dzień dobry", "Pozdrawiam serdecznie"])
        self.assertIn("✓ zapisane (wersja 2)", out)

    def test_nowa_warstwa_osoby_post(self):
        a = AtrapaSF()
        kod, out, _ = _wolaj(a, "nowy@przyklad.test", naglowek="Cześć Jan,", forma="ty")
        self.assertEqual(kod, 0)
        self.assertEqual(a.zapisy, [("POST", "profile-komunikacji", {"naglowek": "Cześć Jan,", "forma_zwrotu": "ty",
                                                                       "email": "nowy@przyklad.test"})])

    def test_nowa_para_post_z_nadawca(self):
        a = AtrapaSF()
        _wolaj(a, "jan@przyklad.test", jako="agent-przyklad", naglowek="Hej Jan,")
        self.assertEqual(a.zapisy[0][2]["zakres"], "para")
        self.assertEqual(a.zapisy[0][2]["nadawca_user_id"], U_AGENT)

    def test_wylacz_zakaz_organizacji_w_parze(self):
        a = AtrapaSF()
        kod, _, _ = _wolaj(a, "anna@przyklad.test", jako="agent-przyklad", wylacz_zakaz=["z-org-1"])
        self.assertEqual(kod, 0)
        kod, out, _ = _wolaj(a, "anna@przyklad.test", jako="agent-przyklad")
        self.assertIn("- Zakazy: „Szanowni” [organizacja]; „Dzień dobry” [para]", out)

    def test_ponowny_zakaz_wlacza_przez_patch(self):
        a = AtrapaSF()
        a._warstwa("para", "anna@przyklad.test", U_AGENT)["zakazy"][0]["aktywny"] = False
        kod, out, _ = _wolaj(a, "anna@przyklad.test", jako="agent-przyklad", zakaz=["Dzień dobry :: Anna nie lubi"])
        self.assertEqual(kod, 0)
        self.assertNotIn("nic do zmiany", out)
        self.assertIn("zakaz włączony: „Dzień dobry” — Anna nie lubi", out)
        metoda, sciezka, cialo = a.zapisy[-1]
        self.assertEqual((metoda, sciezka), ("PATCH", "profile-komunikacji/p-para"))
        self.assertEqual(cialo["zakazy"], [{"id": "z-para-1", "fraza": "Dzień dobry", "aktywny": True, "powod": "Anna nie lubi"}])

    def test_409_nic_nie_nadpisane(self):
        a = AtrapaSF()
        prawdziwe = a.__call__

        def zmieniony_w_miedzyczasie(metoda, sciezka, **kw):
            if metoda == "PATCH":
                a.warstwy[0]["wersja"] = 99
            return prawdziwe(metoda, sciezka, **kw)
        a2 = mock.Mock(side_effect=zmieniony_w_miedzyczasie)
        a2.zapisy = a.zapisy
        kod, _, err = _wolaj(a2, "org", tryb="odmow")
        self.assertEqual(kod, 1)
        self.assertIn("nic nie nadpisałem", err)
        self.assertEqual(a.warstwy[0]["tryb_sprawdzania"], "ostrzez")

    def test_odmowy_przed_siecia(self):
        for cel, opcje, fraza in (("anna@przyklad.test", {"tryb": "odmow"}, "tylko w profilu Organizacji"),
                                  ("org", {"wylacz_zakaz": ["z-org-1"]}, "tylko w profilu osoby albo pary"),
                                  ("anna@przyklad.test", {"forma": "per ty"}, "forma_zwrotu: dozwolone"),
                                  ("org", {"jako": "agent-przyklad", "naglowek": "x"}, "nie ma nadawcy"),
                                  ("to-nie-adres", {}, "to nie jest adres e-mail"),
                                  ("anna@przyklad.test", {"jako": "ktos-obcy"}, "znani: agata, agent-przyklad")):
            with self.subTest(opcje=opcje):
                a = AtrapaSF()
                kod, _, err = _wolaj(a, cel, **opcje)
                self.assertEqual((kod, a.zapisy), (2, []))
                self.assertIn(fraza, err)


class TestPrzedE13(unittest.TestCase):

    def test_osoba_z_612_z_uwaga(self):
        kod, out, err = _wolaj(AtrapaSF(przed_e13=True), "jan@przyklad.test")
        self.assertEqual(kod, 0)
        self.assertIn("Warstwa osoba: jan@przyklad.test", out)
        self.assertIn("zwrot: Janie", out)
        self.assertIn("etap E13", err)

    def test_zapis_osoby_pola_612_dziala_a_622_jasna_odmowa(self):
        a = AtrapaSF(przed_e13=True)
        kod, out, _ = _wolaj(a, "nowy@przyklad.test", zwrot="Janie", ton="L2")
        self.assertEqual(kod, 0)
        self.assertEqual(a.zapisy, [("POST", "profile-komunikacji", {"zwrot": "Janie", "ton": "L2", "email": "nowy@przyklad.test"})])
        kod, _, err = _wolaj(a, "nowy@przyklad.test", naglowek="Cześć Jan,")
        self.assertEqual(kod, 1)
        self.assertIn("nie zna jeszcze pól: naglowek", err)
        self.assertIn("E13", err)

    def test_kod_e5_bez_rewizji_503_tez_osoba_z_612(self):
        a = AtrapaSF()
        prawdziwe = a.__call__

        def bez_rewizji(metoda, sciezka, **kw):
            if "rozstrzygnij" in sciezka:
                raise api.BladAPI("serwer (503)", kod=503, szczegoly='{"detail":"… (rewizja profile_komunikacji_622)."}')
            return prawdziwe(metoda, sciezka, **kw)
        kod, out, err = _wolaj(mock.Mock(side_effect=bez_rewizji), "jan@przyklad.test")
        self.assertEqual(kod, 0)
        self.assertIn("Warstwa osoba: jan@przyklad.test", out)
        self.assertIn("etap E13", err)

    def test_org_i_para_jasna_odmowa(self):
        for cel, opcje in (("org", {}), ("anna@przyklad.test", {"jako": "agent-przyklad"}), ("org", {"tryb": "odmow"})):
            with self.subTest(cel=cel, opcje=opcje):
                kod, _, err = _wolaj(AtrapaSF(przed_e13=True), cel, **opcje)
                self.assertEqual(kod, 1)
                self.assertIn("E13", err)

    def test_brak_profilu_osoby_neutralnie(self):
        kod, out, _ = _wolaj(AtrapaSF(przed_e13=True), "nikt@przyklad.test")
        self.assertIn("per Pan/Pani, „Dzień dobry,”, ton L1", out)


class TestCzysteFunkcje(unittest.TestCase):

    def test_zakaz_i_przyklady(self):
        self.assertEqual(profil.zakaz_z_napisu("Szanowni :: korpo"), {"fraza": "Szanowni", "aktywny": True, "powod": "korpo"})
        with self.assertRaises(profil.BladProfilu):
            profil.zakaz_z_napisu(" :: sam powód")
        args = SimpleNamespace(**{**PUSTE, "przyklad": ["a", "b", "c", "d"]})
        with self.assertRaises(profil.BladProfilu):
            profil.zmiany_z_polecenia(args, None, "osoba")

    def test_zakaz_ponownie_wlacza_wylaczony(self):
        obecny = {"zakazy": [{"id": "z1", "fraza": "Szanowni", "aktywny": False, "powod": "korpo"}]}
        args = SimpleNamespace(**{**PUSTE, "zakaz": ["szanowni"]})
        zmiany = profil.zmiany_z_polecenia(args, obecny, "osoba")
        self.assertEqual(zmiany["zakazy"], [{"id": "z1", "fraza": "Szanowni", "aktywny": True, "powod": "korpo"}])
        self.assertFalse(obecny["zakazy"][0]["aktywny"])          # surowa warstwa z serwera nietknięta

    def test_zakaz_z_nowym_powodem_bierze_powod(self):
        obecny = {"zakazy": [{"id": "z1", "fraza": "Szanowni", "aktywny": True, "powod": "korpo"}]}
        args = SimpleNamespace(**{**PUSTE, "zakaz": ["Szanowni :: klient prosił 12.12"]})
        zmiany = profil.zmiany_z_polecenia(args, obecny, "osoba")
        self.assertEqual(zmiany["zakazy"], [{"id": "z1", "fraza": "Szanowni", "aktywny": True,
                                             "powod": "klient prosił 12.12"}])
        args = SimpleNamespace(**{**PUSTE, "zakaz": ["Szanowni", "szanowni :: dubel"]})
        zmiany = profil.zmiany_z_polecenia(args, None, "osoba")
        self.assertEqual(zmiany["zakazy"], [{"fraza": "Szanowni", "aktywny": True, "powod": "dubel"}])

    def test_zakaz_wlaczony_i_nowy_powod_to_zmiana_nie_nic(self):
        stary = {"id": "z1", "fraza": "Szanowni", "aktywny": False, "powod": "korpo"}
        obecny = {"zakazy": [stary]}
        wl = profil.zmiany_z_polecenia(SimpleNamespace(**{**PUSTE, "zakaz": ["Szanowni"]}), obecny, "osoba")
        self.assertEqual(profil.tylko_zmienione(obecny, wl), wl)
        self.assertEqual(profil.roznice(obecny, wl), ["zakaz włączony: „Szanowni” — korpo"])
        obecny = {"zakazy": [{**stary, "aktywny": True}]}
        pw = profil.zmiany_z_polecenia(SimpleNamespace(**{**PUSTE, "zakaz": ["Szanowni :: nowy"]}), obecny, "osoba")
        self.assertEqual(profil.tylko_zmienione(obecny, pw), pw)
        self.assertEqual(profil.roznice(obecny, pw), ["zakaz „Szanowni”, powód: korpo → nowy"])
        tak_samo = profil.zmiany_z_polecenia(SimpleNamespace(**{**PUSTE, "zakaz": ["Szanowni"]}), obecny, "osoba")
        self.assertEqual(profil.tylko_zmienione(obecny, tak_samo), {})   # bez powodu = stary zostaje, nic do zmiany

    def test_slowniki_jak_e5(self):
        self.assertEqual(profil.FORMY_ZWROTU, ("ty", "wy", "pan", "pani", "panstwo", "pan_pani"))
        self.assertEqual(profil.TRYBY_SPRAWDZANIA, ("ostrzez", "odmow", "wylacz"))


if __name__ == "__main__":
    unittest.main()

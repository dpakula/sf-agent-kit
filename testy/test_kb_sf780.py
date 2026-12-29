"""SF-780 — `sf-kit kb dodaj | edytuj`: zapis dokumentów Bazy wiedzy z kontrolą dubla, kopią przed i odczytem po.

v1.0.1 (29.12.2026) - APro Agents / klaudiusz-general · kandydat 2912 r2: kopia KB z prawami 600 (mutant 644 przeżywał)
v1.0.0 (29.12.2026) - APro Agents / cezary-dpakula

CZEGO PILNUJĘ
═════════════
1. Dubel tytułu (bez wielkości liter i nadmiarowych spacji) = kod 2, BEZ POST, z id istniejącego i podpowiedzią
   `kb edytuj` — przypadek z życia: dokument opublikowany wcześniej ręcznie (zgłoszenie 29.12).
2. `kb dodaj`: domyślnie szkic, `--opublikuj` = published; po POST odczyt i porównanie; rozjazd = kod 1.
3. `kb edytuj`: kopia całego dokumentu PRZED PATCH (plik JSON w katalogu Kita); PATCH tylko ze zmienionymi polami;
   brak zmian = bez PATCH i bez kopii; `--sucho` = bez kopii i bez PATCH.
4. `--dopisz-na-poczatku`: jedna linia + pusta linia nad treścią; drugi raz ta sama = bez zmian; wielolinijkowa = kod 2.
5. `--sprawa`: schemat KB nie ma pola sprawy → link z `?org=` na końcu treści, raz.
6. Wskazanie: pełny UUID wprost (bez listy), początek ≥ 8 znaków po liście stronami, dokładny tytuł; kilka = kod 2.
7. Nowy tytuł zajęty przez INNY dokument = kod 2 bez PATCH; 403 = zdanie o `knowledge:write`; brak odpowiedzi
   przy POST = „nie wiem, czy powstał”, nie „sukces”.
"""
import contextlib
import copy
import io
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from sf_kit import baza_wiedzy as bw, cli
from sf_kit.api import BladAPI, BrakOdpowiedzi, BrakUprawnienia

ORG = "eeeeeeee-0000-4000-8000-000000000001"
SLOWNIK = {"id": "bbbbbbbb-0000-4000-8000-000000000001", "title": "Słownik pojęć: Alfa · Beta · Gamma",
           "kind": "brochure", "status": "published", "body": "# Słownik\n\nAlfa to…\n", "blocks": []}
INNY = {"id": "cccccccc-0000-4000-8000-000000000001", "title": "Notatki zespołu — wydanie 1",
        "kind": "tech_spec", "status": "published", "body": "# Notatki\n\nTreść.\n", "blocks": []}
SPRAWA = {"id": "dddddddd-0000-4000-8000-000000000780", "ticket_prefix": "SF", "ticket_number": 780}


class Atrapa:
    def __init__(self):
        self.organizacja = ORG
        self.dok = {d["id"]: copy.deepcopy(d) for d in (SLOWNIK, INNY)}
        self.wolania: list = []
        self.pada: dict = {}
        self.psuj_zapis = False

    def _pad(self, co):
        if co in self.pada:
            raise self.pada[co]

    def dokumenty_kb(self, *, q=None, limit=200, offset=0):
        self.wolania.append(("lista", q, offset))
        self._pad("lista")
        docs = list(self.dok.values())
        if q:
            slowa = q.casefold().split()
            docs = [d for d in docs if all(s in (d["title"] + " " + (d["body"] or "")).casefold() for s in slowa)]
        return copy.deepcopy(docs[offset:offset + limit])

    def dokument_kb(self, did):
        self.wolania.append(("get", did))
        self._pad("get")
        if did not in self.dok:
            raise BladAPI("Knowledge document not found", kod=404)
        return copy.deepcopy(self.dok[did])

    def dodaj_dokument_kb(self, cialo):
        self.wolania.append(("post", copy.deepcopy(cialo)))
        self._pad("post")
        did = "aaaaaaaa-0000-4000-8000-000000000780"
        self.dok[did] = {"id": did, "blocks": [], **cialo}
        if self.psuj_zapis:
            self.dok[did]["body"] = "ucięte"
        return copy.deepcopy(self.dok[did])

    def popraw_dokument_kb(self, did, cialo):
        self.wolania.append(("patch", did, copy.deepcopy(cialo)))
        self._pad("patch")
        self.dok[did].update(cialo)
        return copy.deepcopy(self.dok[did])

    def sprawa_po_numerze(self, numer):
        self.wolania.append(("sprawa", numer))
        return dict(SPRAWA)

    def metody(self, nazwa):
        return [w for w in self.wolania if w[0] == nazwa]


class ZAtrapa(unittest.TestCase):
    def setUp(self):
        self._stare = (cli.konfiguracja.wczytaj, cli._klient, cli.magazyn_klucza.sciezka_konfiguracji)
        self.tmp = tempfile.TemporaryDirectory()
        self.katalog = Path(self.tmp.name)
        cli.konfiguracja.wczytaj = lambda: SimpleNamespace(adres="https://sales-forge.pl")
        cli.magazyn_klucza.sciezka_konfiguracji = lambda: self.katalog
        self.kl = Atrapa()
        cli._klient = lambda konf, args: self.kl

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient, cli.magazyn_klucza.sciezka_konfiguracji = self._stare
        self.tmp.cleanup()

    def plik(self, tresc, nazwa="dok.md"):
        p = self.katalog / nazwa
        p.write_text(tresc, encoding="utf-8")
        return str(p)

    def _wolaj(self, funkcja, **pola):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = funkcja(SimpleNamespace(**pola))
        return kod, out.getvalue(), err.getvalue()

    def dodaj(self, tytul, plik, **kw):
        pola = dict(tytul=tytul, plik=plik, rodzaj=bw.RODZAJ_DOMYSLNY, sprawa=None, opublikuj=False, sucho=False,
                    json=False)
        pola.update(kw)
        return self._wolaj(cli.polecenie_kb_dodaj, **pola)

    def edytuj(self, dokument, **kw):
        pola = dict(dokument=dokument, plik=None, dopisz_na_poczatku=None, tytul=None, rodzaj=None, sprawa=None,
                    opublikuj=False, sucho=False, json=False)
        pola.update(kw)
        return self._wolaj(cli.polecenie_kb_edytuj, **pola)

    def kopie(self):
        k = self.katalog / "kopie-kb"
        return sorted(k.glob("*.json")) if k.exists() else []


class TestDodaj(ZAtrapa):
    def test_dubel_tytulu_bez_post(self):
        for tytul in (SLOWNIK["title"], "słownik pojęć:  alfa · beta · GAMMA ", "  Słownik pojęć: Alfa · Beta · Gamma"):
            with self.subTest(tytul=tytul):
                kod, _, err = self.dodaj(tytul, self.plik("# nowy\n"))
                self.assertEqual(kod, 2)
                self.assertIn("bbbbbbbb", err)
                self.assertIn("sf-kit kb edytuj bbbbbbbb", err)
        self.assertEqual(self.kl.metody("post"), [], "dubel = żadnego POST")

    def test_podobny_tytul_to_nie_dubel(self):
        kod, out, _ = self.dodaj("Słownik pojęć: Alfa · Beta", self.plik("# inny\n"))
        self.assertEqual(kod, 0)
        self.assertEqual(len(self.kl.metody("post")), 1)

    def test_szkic_domyslnie_odczyt_po_zapisie(self):
        kod, out, _ = self.dodaj("Nowa wiedza SF-780", self.plik("# Nowa\n\ntreść\n"))
        self.assertEqual(kod, 0)
        (_, cialo), = self.kl.metody("post")
        self.assertEqual(cialo, {"title": "Nowa wiedza SF-780", "kind": "tech_spec", "status": "draft",
                                 "body": "# Nowa\n\ntreść\n"})
        self.assertEqual(self.kl.wolania[-1][0], "get", "po POST odczyt kontrolny")
        self.assertIn("zgodny z wysłanym", out)
        self.assertIn("szkic", out)

    def test_opublikuj_i_rodzaj(self):
        kod, _, _ = self.dodaj("FAQ SF-780", self.plik("treść"), opublikuj=True, rodzaj="faq")
        self.assertEqual(kod, 0)
        self.assertEqual(self.kl.metody("post")[0][1]["status"], "published")
        self.assertEqual(self.kl.metody("post")[0][1]["kind"], "faq")

    def test_rozjazd_po_zapisie_kod_1(self):
        self.kl.psuj_zapis = True
        kod, out, err = self.dodaj("Nowa wiedza", self.plik("pełna treść"))
        self.assertEqual(kod, 1)
        self.assertIn("RÓŻNI SIĘ w polach: body", out)
        self.assertIn("SF zapisał co innego", err)

    def test_sprawa_link_na_koncu_tresci(self):
        kod, _, _ = self.dodaj("Wiedza ze sprawy", self.plik("treść\n"), sprawa="SF-780")
        self.assertEqual(kod, 0)
        body = self.kl.metody("post")[0][1]["body"]
        self.assertTrue(body.endswith(f"Sprawa: [SF-780](https://sales-forge.pl/tickets/{SPRAWA['id']}?org={ORG})\n"))

    def test_sucho_bez_zapisu(self):
        kod, out, _ = self.dodaj("Nowa wiedza", self.plik("treść"), sucho=True)
        self.assertEqual(kod, 0)
        self.assertIn("--sucho", out)
        self.assertEqual(self.kl.metody("post"), [])

    def test_pusty_plik_i_zly_tytul_bez_sieci(self):
        for tytul, tresc in (("Tytuł", "  \n"), ("   ", "treść"), ("x" * 301, "treść")):
            with self.subTest(tytul=tytul[:10]):
                kod, _, _ = self.dodaj(tytul, self.plik(tresc))
                self.assertEqual(kod, 2)
        self.assertEqual(self.kl.wolania, [])

    def test_403_brak_odpowiedzi(self):
        self.kl.pada["post"] = BrakUprawnienia("forbidden", kod=403)
        kod, _, err = self.dodaj("Nowa", self.plik("t"))
        self.assertEqual(kod, 1)
        self.assertIn("knowledge:write", err)
        self.kl.pada["post"] = BrakOdpowiedzi("timeout")
        kod, _, err = self.dodaj("Nowa 2", self.plik("t"))
        self.assertEqual(kod, 1)
        self.assertIn("NIE WIEM, czy zapis się wykonał", err)

    def test_json(self):
        kod, out, _ = self.dodaj("Nowa", self.plik("t"), json=True)
        d = json.loads(out)
        self.assertEqual((kod, d["zgodny"], d["status"], d["rozne_pola"]), (0, True, "draft", []))


class TestEdytuj(ZAtrapa):
    def test_odsylacz_kopia_przed_patch_tylko_zmienione(self):
        linia = "> **Słownik pojęć:** jedna definicja dla całego SF."
        kod, out, _ = self.edytuj("bbbbbbbb", dopisz_na_poczatku=linia)
        self.assertEqual(kod, 0)
        (_, did, cialo), = self.kl.metody("patch")
        self.assertEqual((did, list(cialo)), (SLOWNIK["id"], ["body"]), "PATCH tylko z treścią")
        self.assertEqual(cialo["body"], f"{linia}\n\n{SLOWNIK['body']}")
        kopie = self.kopie()
        self.assertEqual(len(kopie), 1)
        self.assertEqual(json.loads(kopie[0].read_text(encoding="utf-8"))["body"], SLOWNIK["body"], "kopia = stan PRZED")
        self.assertEqual(stat.S_IMODE(os.stat(kopie[0]).st_mode), 0o600, "kopia dokumentu tylko dla właściciela (600)")
        self.assertIn(str(kopie[0]), out)
        i_patch = self.kl.wolania.index(("patch", did, cialo))
        self.assertEqual(self.kl.wolania[i_patch + 1], ("get", did), "po PATCH odczyt kontrolny")

    def test_drugi_raz_ten_sam_odsylacz_bez_patch(self):
        linia = "> odsyłacz"
        self.assertEqual(self.edytuj(SLOWNIK["id"], dopisz_na_poczatku=linia)[0], 0)
        kod, out, _ = self.edytuj(SLOWNIK["id"], dopisz_na_poczatku=linia)
        self.assertEqual(kod, 0)
        self.assertIn("bez zmian", out)
        self.assertEqual(len(self.kl.metody("patch")), 1)
        self.assertEqual(len(self.kopie()), 1, "bez zmian = bez kopii")

    def test_odsylacz_wielolinijkowy_kod_2(self):
        kod, _, err = self.edytuj(SLOWNIK["id"], dopisz_na_poczatku="a\nb")
        self.assertEqual(kod, 2)
        self.assertIn("JEDNĄ linię", err)
        self.assertEqual(self.kl.wolania, [])

    def test_uuid_wprost_bez_listy(self):
        self.edytuj(SLOWNIK["id"], opublikuj=True)
        self.assertEqual(self.kl.metody("lista"), [])

    def test_po_tytule_i_plik_z_publikacja(self):
        kl = self.kl
        kl.dok[INNY["id"]]["status"] = "draft"
        kod, out, _ = self.edytuj(INNY["title"].upper(), plik=self.plik("# Notatki v2\n"), opublikuj=True)
        self.assertEqual(kod, 0)
        (_, did, cialo), = kl.metody("patch")
        self.assertEqual((did, cialo), (INNY["id"], {"body": "# Notatki v2\n", "status": "published"}))

    def test_sucho_bez_kopii_i_patch(self):
        kod, out, _ = self.edytuj("bbbbbbbb", plik=self.plik("nowa"), sucho=True)
        self.assertEqual(kod, 0)
        self.assertIn("treść:", out)
        self.assertEqual((self.kl.metody("patch"), self.kopie()), ([], []))

    def test_nowy_tytul_zajety_kod_2(self):
        kod, _, err = self.edytuj(INNY["id"], tytul="słownik pojęć: alfa · beta · gamma")
        self.assertEqual(kod, 2)
        self.assertIn("bbbbbbbb", err)
        self.assertEqual(self.kl.metody("patch"), [])
        kod, _, _ = self.edytuj(SLOWNIK["id"], tytul="Słownik pojęć: Alfa · Beta · Gamma (v2)")
        self.assertEqual(kod, 0, "własny dokument nie jest dla siebie dublem")

    def test_sprawa_link_raz(self):
        self.edytuj(SLOWNIK["id"], sprawa="SF-780")
        self.edytuj(SLOWNIK["id"], sprawa="SF-780")
        self.assertEqual(len(self.kl.metody("patch")), 1)
        self.assertEqual(self.kl.dok[SLOWNIK["id"]]["body"].count(f"/tickets/{SPRAWA['id']}"), 1)

    def test_niejednoznaczny_i_brak(self):
        self.kl.dok["bbbbbbbb-0000-4000-8000-000000000002"] = dict(SLOWNIK, id="bbbbbbbb-0000-4000-8000-000000000002")
        kod, _, err = self.edytuj("bbbbbbbb", opublikuj=True)
        self.assertEqual(kod, 2)
        self.assertIn("Jest 2 dokumentów", err)
        kod, _, err = self.edytuj("Nie ma takiego tytułu", opublikuj=True)
        self.assertEqual(kod, 1)
        self.assertEqual(self.kl.metody("patch"), [])

    def test_nic_do_zmiany_kod_2(self):
        kod, _, _ = self.edytuj(SLOWNIK["id"])
        self.assertEqual(kod, 2)
        self.assertEqual(self.kl.wolania, [])

    def test_403_przy_patch(self):
        self.kl.pada["patch"] = BrakUprawnienia("forbidden", kod=403)
        kod, _, err = self.edytuj(SLOWNIK["id"], plik=self.plik("nowa"))
        self.assertEqual(kod, 1)
        self.assertIn("knowledge:write", err)
        self.assertEqual(len(self.kopie()), 1, "kopia powstaje przed PATCH")


class TestBramka(ZAtrapa):
    """Znaleziska bramki seweryn-watchera (29.12)."""

    def test_edytuj_json_to_sam_json(self):
        p = self.plik("nowa")
        for kw, klucz in ((dict(plik=p, sucho=True), "sucho"), (dict(plik=p), "zgodny"), (dict(plik=p), "bez_zmian")):
            with self.subTest(klucz=klucz):
                kod, out, _ = self.edytuj(SLOWNIK["id"], json=True, **kw)
                self.assertEqual((kod, json.loads(out)[klucz]), (0, True))
        kod, out, _ = self.dodaj("Nowy", p, json=True, sucho=True)
        self.assertEqual((kod, json.loads(out)["sucho"]), (0, True))

    def test_bez_zmiany_tresci_nie_ma_body_w_patch(self):
        for bloki in ([], [{"type": "markdown"}]):
            self.kl.dok[INNY["id"]].update(body=None, status="draft", blocks=bloki, title="Pusty")
            self.kl.wolania.clear()
            self.assertEqual(self.edytuj(INNY["id"], tytul="Inny tytuł", opublikuj=True)[0], 0)
            self.assertEqual(self.kl.metody("patch")[0][2], {"title": "Inny tytuł", "status": "published"})

    def test_dwie_poprawki_w_jednej_sekundzie_to_dwie_kopie(self):
        self.edytuj(SLOWNIK["id"], plik=self.plik("v2"))
        self.edytuj(SLOWNIK["id"], plik=self.plik("v3"))
        tresci = [json.loads(k.read_text(encoding="utf-8"))["body"] for k in self.kopie()]
        self.assertEqual(sorted(tresci), sorted([SLOWNIK["body"], "v2"]))

    def test_odsylacz_bedacy_poczatkiem_innego(self):
        self.edytuj(SLOWNIK["id"], dopisz_na_poczatku="> Zob. SF-780")
        self.edytuj(SLOWNIK["id"], dopisz_na_poczatku="> Zob. SF-78")
        self.assertEqual(len(self.kl.metody("patch")), 2)

    def test_dubel_za_dwusetnym_trafieniem(self):
        self.kl.dok = {str(i): dict(INNY, id=str(i), title=f"Raport {i}") for i in range(200)}
        self.kl.dok["x"] = dict(INNY, id="x", title=" Raport ")
        self.assertEqual(self.dodaj("raport", self.plik("t"))[0], 2)
        self.assertEqual(self.kl.metody("post"), [])

    def test_kopia_niemozliwa_bez_patch(self):
        (self.katalog / "kopie-kb").write_text("to plik, nie katalog", encoding="utf-8")
        self.assertEqual(self.edytuj(SLOWNIK["id"], plik=self.plik("v2"))[0], 1)
        self.assertEqual(self.kl.metody("patch"), [])

    def test_brak_odpowiedzi_przy_odczycie_to_nie_zapis(self):
        self.kl.pada["lista"] = BrakOdpowiedzi("timeout")
        kod, _, err = self.dodaj("Nowy", self.plik("t"))
        self.assertEqual(kod, 1)
        self.assertIn("Nic nie zapisałem", err)

    def test_lista_prosi_o_dokumenty_po_waznosci(self):
        from sf_kit.api import Klient
        kl, adresy = Klient(baza="https://x", klucz="k"), []
        kl._wywolaj = lambda metoda, sciezka, **_: adresy.append(sciezka) or []
        kl.dokumenty_kb(q="a")
        self.assertIn("include_expired=true", adresy[0])


class TestModul(unittest.TestCase):
    def test_zapytanie_o_tytul_do_200(self):
        q = bw.zapytanie_o_tytul(" ".join(["słowo"] * 80))
        self.assertLessEqual(len(q), 200)
        self.assertTrue(q.startswith("słowo słowo"))

    def test_rodzaj_wskazania(self):
        self.assertEqual(bw.rodzaj_wskazania(SLOWNIK["id"]), "uuid")
        self.assertEqual(bw.rodzaj_wskazania("bbbbbbbb"), "poczatek")
        self.assertEqual(bw.rodzaj_wskazania("bbbbbbb"), "tytul", "krócej niż 8 znaków to nie id")
        self.assertEqual(bw.rodzaj_wskazania("Słownik"), "tytul")

    def test_kontrakt_wiedza_wskazuje_kb(self):
        from sf_kit import kontrakt
        powod = kontrakt.podpowiedz_nie_ma("wiedza")
        self.assertIn("sf-kit kb dodaj", powod)
        self.assertIn("sf-kit szukaj", powod)
        self.assertNotIn("jeszcze nie obsługuje", powod)

    def test_rodzaje_jak_prod(self):
        self.assertEqual(bw.RODZAJE, ("brochure", "bulletin", "price_list", "faq", "objection_script", "tech_spec",
                                      "competitor_intel"))


if __name__ == "__main__":
    unittest.main()

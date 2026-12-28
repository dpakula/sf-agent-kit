"""`sf-kit dokument nowy | wersja | pokaz` — sprawa rodzaju Dokument (SF-555; trasy SF-492).

v1.0.0 (28.12.2026) - APro Agents / klaudiusz-general

CZEGO TU PILNUJEMY
1. `nowy` zakłada sprawę z `kind=document` + `tresc` (wersja 1) — treść z pliku, nie w opisie sprawy.
2. `wersja` wysyła `PUT …/dokument` z treścią i `powod`; ta sama treść = komunikat „bez zmian”, kod 0.
3. `pokaz` pokazuje bieżącą treść, `--wersja N` pobiera wskazaną, `--lista` historię, `--do` zapisuje do pliku;
   wersja spoza zakresu = kod 2 bez zapytania o treść.
4. 404 z tras Dokumentu = zdanie „ta sprawa nie jest Dokumentem”, kod 1.
5. Bez treści / pusta treść = kod 2, nic nie wysłane. Zapis wymaga jawnej Organizacji (wspólny `_klient_dla_zapisu`).

Uruchomienie: `python3 -m unittest discover -s testy`
"""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, tozsamosc  # noqa: E402
from sf_kit import config as konfiguracja  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402

TICKET = "f372127f-8d12-4fbb-81ba-7297a9dba875"
LINK = f"https://sf.dpakula.pl/tickets/{TICKET}?org=sf"
ORG = tozsamosc.Organizacja(uuid="92dcb88e-a66b-4c21-81c1-c1a5c0984768", slug="sf", nazwa="SF",
                            uprawnienia=["tickets:read", "tickets:comment", "tickets:write"])
WERSJE = [{"nr": 2, "autor": "Ola", "utworzono_at": "2026-12-28T10:00:00Z", "powod": "poprawki", "biezaca": True},
          {"nr": 1, "autor": "Jan", "utworzono_at": "2026-12-27T09:00:00Z", "powod": None, "biezaca": False}]


class _Klient:
    def __init__(self, *, blad=None, zmieniono=True):
        self.blad, self.zmieniono = blad, zmieniono
        self.zalozone, self.wersje_put, self.odczyty_wersji = [], [], []

    def zaloz_sprawe(self, **kw):
        self.zalozone.append(kw)
        return {"ticket_id": TICKET, "ticket_number": 12, "ticket_prefix": "SF", "kind": "document"}

    def dokument(self, ticket_id):
        if self.blad:
            raise self.blad
        return {"ticket_id": ticket_id, "kind": "document", "wersja": 2, "tresc": "# Treść v2\n", "wersje": WERSJE}

    def dokument_wersja(self, ticket_id, nr):
        self.odczyty_wersji.append(nr)
        return {"nr": nr, "tresc": f"# Treść v{nr}\n"}

    def nowa_wersja_dokumentu(self, ticket_id, tresc, *, powod=None):
        if self.blad:
            raise self.blad
        self.wersje_put.append((ticket_id, tresc, powod))
        return {"wersja": 3 if self.zmieniono else 2, "zmieniono": self.zmieniono}

    def sprawa(self, ticket_id):
        return {"id": ticket_id}


class TestDokument(unittest.TestCase):
    def setUp(self):
        self._stare = (konfiguracja.wczytaj, cli._klient_dla_zapisu)
        konfiguracja.wczytaj = lambda: konfiguracja.Konfiguracja(adres="https://sf.dpakula.pl")
        self.k = _Klient()
        cli._klient_dla_zapisu = lambda konf, args, org_z_linku="": (self.k, ORG)
        self.addCleanup(lambda: setattr(konfiguracja, "wczytaj", self._stare[0]) or setattr(cli, "_klient_dla_zapisu", self._stare[1]))
        self.kat = Path(tempfile.mkdtemp())
        self.plik = self.kat / "dok.md"
        self.plik.write_text("# Wersja robocza\n\nTreść.\n", encoding="utf-8")

    def _uruchom(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                kod = cli.main(argv)
            except SystemExit as e:
                kod = e.code
        return kod, out.getvalue(), err.getvalue()

    def test_nowy_zaklada_dokument_z_tresci_pliku(self):
        kod, out, _ = self._uruchom(["--org", "sf", "dokument", "nowy", "--tytul", "Regulamin", "--tresc", str(self.plik)])
        self.assertEqual(kod, 0)
        kw = self.k.zalozone[0]
        self.assertEqual(kw["tytul"], "Regulamin")
        self.assertEqual(kw["dokument"], "# Wersja robocza\n\nTreść.\n")
        self.assertEqual(kw["opis"], "", "treść idzie jako dokument, nie w opisie sprawy")
        self.assertIn("dokument wersja", out)

    def test_nowy_pusta_tresc_nic_nie_wysyla(self):
        pusty = self.kat / "pusty.md"
        pusty.write_text("  \n", encoding="utf-8")
        kod, _, _ = self._uruchom(["--org", "sf", "dokument", "nowy", "--tytul", "X", "--tresc", str(pusty)])
        self.assertEqual(kod, 2)
        self.assertEqual(self.k.zalozone, [])

    def test_wersja_wysyla_tresc_i_powod(self):
        kod, out, _ = self._uruchom(["dokument", "wersja", LINK, "--tresc", str(self.plik), "--powod", "poprawki prawnika"])
        self.assertEqual(kod, 0)
        self.assertEqual(self.k.wersje_put, [(TICKET, "# Wersja robocza\n\nTreść.\n", "poprawki prawnika")])
        self.assertIn("wersja 3 zapisana", out)

    def test_wersja_ta_sama_tresc_bez_zmian(self):
        self.k.zmieniono = False
        kod, out, _ = self._uruchom(["dokument", "wersja", LINK, "--tresc", str(self.plik)])
        self.assertEqual(kod, 0)
        self.assertIn("Bez zmian", out)

    def test_pokaz_biezaca_na_stdout(self):
        kod, out, err = self._uruchom(["dokument", "pokaz", LINK])
        self.assertEqual(kod, 0)
        self.assertEqual(out, "# Treść v2\n")
        self.assertIn("wersja 2 z 2", err)
        self.assertEqual(self.k.odczyty_wersji, [], "bieżąca wersja bez drugiego zapytania")

    def test_pokaz_starsza_wersja_do_pliku(self):
        cel = self.kat / "v1.md"
        kod, out, _ = self._uruchom(["dokument", "pokaz", LINK, "--wersja", "1", "--do", str(cel)])
        self.assertEqual(kod, 0)
        self.assertEqual(cel.read_text(encoding="utf-8"), "# Treść v1\n")
        self.assertEqual(self.k.odczyty_wersji, [1])

    def test_pokaz_wersja_spoza_zakresu(self):
        kod, _, err = self._uruchom(["dokument", "pokaz", LINK, "--wersja", "7"])
        self.assertEqual(kod, 2)
        self.assertIn("1–2", err)
        self.assertEqual(self.k.odczyty_wersji, [])

    def test_pokaz_lista_wersji(self):
        kod, out, _ = self._uruchom(["dokument", "pokaz", LINK, "--lista"])
        self.assertEqual(kod, 0)
        self.assertIn("v2 (bieżąca)", out)
        self.assertIn("poprawki", out)
        self.assertIn("v1 ·", out)

    def test_404_to_nie_dokument(self):
        self.k.blad = BladAPI("Ta sprawa nie jest Dokumentem", kod=404)
        kod, _, err = self._uruchom(["dokument", "pokaz", LINK])
        self.assertEqual(kod, 1)
        self.assertIn("nie jest Dokumentem", err)



class TestApiDokument(unittest.TestCase):
    def _klient(self):
        from sf_kit.api import Klient
        k = Klient.__new__(Klient)
        k.wywolania = []
        k._wywolaj = lambda metoda, sciezka, cialo=None, **kw: k.wywolania.append((metoda, sciezka, cialo)) or {}
        return k

    def test_cialo_i_trasy(self):
        k = self._klient()
        k.zaloz_sprawe(tytul="T", opis="", dokument="# x")
        k.zaloz_sprawe(tytul="T2", opis="o")
        k.dokument(TICKET)
        k.dokument_wersja(TICKET, 1)
        k.nowa_wersja_dokumentu(TICKET, "y", powod="bo")
        k.nowa_wersja_dokumentu(TICKET, "z")
        (m1, s1, c1), (_, _, c2), d, dw, p1, p2 = k.wywolania
        self.assertEqual((m1, s1, c1["kind"], c1["tresc"]), ("POST", "tickets", "document", "# x"))
        self.assertNotIn("kind", c2, "zwykła sprawa bez zmian kontraktu")
        self.assertEqual(d[:2], ("GET", f"tickets/{TICKET}/dokument"))
        self.assertEqual(dw[:2], ("GET", f"tickets/{TICKET}/dokument/wersje/1"))
        self.assertEqual(p1, ("PUT", f"tickets/{TICKET}/dokument", {"tresc": "y", "powod": "bo"}))
        self.assertEqual(p2[2], {"tresc": "z"})


if __name__ == "__main__":
    unittest.main()

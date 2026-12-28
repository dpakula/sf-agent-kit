"""`sf-kit kb lista | pokaz` — Baza wiedzy, tylko odczyt (SF-557).

v1.0.0 (28.12.2026) - APro Agents / klaudiusz-general

CZEGO TU PILNUJEMY
1. `kb lista` przekazuje filtry (q, kind, status, limit, offset) i drukuje id, rodzaj, status, tytuł, slug.
2. `kb pokaz <uuid>` czyta po id; `kb pokaz <slug>` najpierw szuka po slugu (`?slug=`), potem czyta po id.
3. Treść: `body`, a bez niego tekst bloków; `--do` zapisuje do pliku. Brak slugu / 404 = zdanie, kod 1.
4. Klient: `GET knowledge/documents?…` i `GET knowledge/documents/{id}`.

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

DOC = "2a01cd45-9ab5-4daa-a774-c70f21153f44"
ORG = tozsamosc.Organizacja(uuid="92dcb88e-a66b-4c21-81c1-c1a5c0984768", slug="sf", nazwa="SF", uprawnienia=["tickets:read"])


class _Klient:
    def __init__(self):
        self.listy, self.odczyty, self.blad = [], [], None

    def kb_lista(self, **kw):
        self.listy.append(kw)
        if kw.get("slug") == "nie-ma":
            return []
        return [{"id": DOC, "kind": "faq", "status": "published", "title": "Kalendarz", "slug": "kalendarz"}]

    def kb_dokument(self, doc_id):
        if self.blad:
            raise self.blad
        self.odczyty.append(doc_id)
        if doc_id == DOC:
            return {"id": DOC, "title": "Kalendarz", "kind": "faq", "status": "published", "body": "# Treść\n", "blocks": []}
        return {"id": doc_id, "title": "Bloki", "body": None, "blocks": [{"type": "p", "text": "akapit"}, {"type": "img"},
                                                                         {"type": "md", "markdown": "**ważne**"}]}


class TestKb(unittest.TestCase):
    def setUp(self):
        self._stare = (konfiguracja.wczytaj, cli._klient_dla_zapisu)
        konfiguracja.wczytaj = lambda: konfiguracja.Konfiguracja(adres="https://sf.dpakula.pl")
        self.k = _Klient()
        cli._klient_dla_zapisu = lambda konf, args, org_z_linku="": (self.k, ORG)
        self.addCleanup(lambda: setattr(konfiguracja, "wczytaj", self._stare[0]) or setattr(cli, "_klient_dla_zapisu", self._stare[1]))

    def _uruchom(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            kod = cli.main(["--org", "sf"] + argv)
        return kod, out.getvalue(), err.getvalue()

    def test_lista_filtry_i_wiersz(self):
        kod, out, _ = self._uruchom(["kb", "lista", "--szukaj", "kalendarz apple", "--rodzaj", "faq", "--status", "published",
                                     "--limit", "10", "--od", "20"])
        self.assertEqual(kod, 0)
        self.assertEqual(self.k.listy[0], {"q": "kalendarz apple", "rodzaj": "faq", "status": "published", "limit": 10, "offset": 20})
        self.assertIn(f"{DOC}  [faq · published]  Kalendarz  · kalendarz", out)

    def test_pokaz_po_id(self):
        kod, out, err = self._uruchom(["kb", "pokaz", DOC])
        self.assertEqual((kod, out), (0, "# Treść\n"))
        self.assertEqual(self.k.listy, [], "uuid = bez szukania po slugu")
        self.assertIn("# Kalendarz", err)

    def test_pokaz_po_slugu(self):
        kod, out, _ = self._uruchom(["kb", "pokaz", "kalendarz"])
        self.assertEqual(kod, 0)
        self.assertEqual(self.k.listy[0]["slug"], "kalendarz")
        self.assertEqual(self.k.odczyty, [DOC])

    def test_pokaz_bez_body_tekst_blokow_do_pliku(self):
        inny = "11111111-2222-4333-8444-555555555555"
        with tempfile.TemporaryDirectory() as kat:
            cel = Path(kat) / "d.md"
            kod, out, _ = self._uruchom(["kb", "pokaz", inny, "--do", str(cel)])
            self.assertEqual(kod, 0)
            self.assertEqual(cel.read_text(encoding="utf-8"), "akapit\n\n**ważne**")

    def test_brak_slugu_i_404(self):
        kod, _, err = self._uruchom(["kb", "pokaz", "nie-ma"])
        self.assertEqual(kod, 1)
        self.assertIn("Nie ma dokumentu o slugu", err)
        self.k.blad = BladAPI("Knowledge document not found", kod=404)
        kod, _, err = self._uruchom(["kb", "pokaz", DOC])
        self.assertEqual(kod, 1)
        self.assertIn("nie jest dla Ciebie widoczny", err)


class TestApiKb(unittest.TestCase):
    def test_trasy(self):
        from sf_kit.api import Klient
        k = Klient.__new__(Klient)
        wyw = []
        k._wywolaj = lambda metoda, sciezka, cialo=None, **kw: wyw.append((metoda, sciezka)) or []
        k.kb_lista(q="a b", status="published", limit=5)
        k.kb_dokument(DOC)
        self.assertEqual(wyw[0], ("GET", "knowledge/documents?limit=5&offset=0&q=a+b&status=published"))
        self.assertEqual(wyw[1], ("GET", f"knowledge/documents/{DOC}"))


if __name__ == "__main__":
    unittest.main()

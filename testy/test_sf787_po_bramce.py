"""Bramka 30.12 (SF-787): usunięty wpis nie wraca z dziennika; nazwa pliku z cudzysłowem nie daje fałszywego „SF nie potwierdził”."""
import io
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli  # noqa: E402
from sf_kit.api import BladAPI, Klient  # noqa: E402

UID = "aaaaaaaa-0000-4000-8000-000000000001"


class Atrapa:
    def __init__(self, pozycja):
        self.pozycja = pozycja

    def wpis_sprawy(self, _sprawa, _wpis):
        raise BladAPI("Nie ma takiego wpisu w tej sprawie", kod=404)

    def wpisy_sprawy(self, _sprawa, limit=0, offset=0):
        return {"pozycje": [self.pozycja]}


class Test(unittest.TestCase):
    def test_usuniety_wpis_nie_wraca(self):
        for znak in ({"is_deleted": True}, {"deleted_at": "2026-12-30T00:00:00Z"}):
            with self.assertRaises(BladAPI), redirect_stderr(io.StringIO()):
                cli._wpis_lub_z_dziennika(Atrapa({"id": UID, "content": "usunięte", **znak}), "s", UID, None)
        with redirect_stderr(io.StringIO()):
            self.assertEqual(cli._wpis_lub_z_dziennika(Atrapa({"id": UID, "content": "jest"}), "s", UID, None)["content"], "jest")

    def test_swieza_wiadomosc_przy_pelnej_skrzynce(self):
        """SF oddaje 200 najstarszych z okna: przy 7 dniach dzisiejszej wiadomości w odpowiedzi nie ma."""
        tresc = "Werdykt bramki: zielone, łatka w załączniku tego wpisu."
        k = Atrapa({"id": UID, "content": tresc, "author_email": "jan@example.com"})
        nowa = {"id": "m-1", "message_id": "bbbbbbbb-1", "body": tresc, "nadawca": "jan@example.com"}
        stare = [{"id": f"s-{i}", "message_id": f"c{i}", "body": "x", "nadawca": "y"} for i in range(200)]
        k.skrzynka = lambda dni, limit: {"wiadomosci": [nowa] if dni == 1 else stare}
        with redirect_stderr(io.StringIO()):
            trafienie = cli._wpis_z_wiadomosci(k, "s", "bbbbbbbb")
        self.assertEqual(trafienie[0], UID)

    def test_nazwa_oczyszczona_przy_wysylce(self):
        _linia, brak = Klient.potwierdzenie_plikow({"dolaczone": ["plik cytat.txt"]}, ['/t/plik "cytat".txt'])
        self.assertEqual(brak, [])
        self.assertEqual(Klient.potwierdzenie_plikow({"dolaczone": ["a.txt"]}, ["/t/a.txt", "/t/b.txt"])[1], ["b.txt"])


if __name__ == "__main__":
    unittest.main()

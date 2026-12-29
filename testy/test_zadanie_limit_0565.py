"""0.25.65 (ADVERTPR-1775): `sf-kit zadanie <id> --status` wisiało minutami — limit całego szukania, strażnik, ślad czasów.

Pojedynczy `timeout` urllib dotyczy jednej operacji gniazda; szukanie po skrócie (strony, Organizacje) albo wolne SF
składało się na minuty bez komunikatu. Teraz: `Klient.termin_konca` (każde żądanie dostaje tyle, ile zostało, po terminie
`PrzekroczonyCzas`), czytelny komunikat z podpowiedzią, strażnik przed zapisami, `SF_KIT_SLAD_CZASU` do diagnozy.
"""
import argparse
import io
import os
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import api, cli  # noqa: E402

UUID = "ff3905d5-dbff-485a-96cf-be956434cff1"


class Odp:
    status = 200
    headers = {}

    def __init__(self, tresc=b"{}"):
        self._t = tresc

    def read(self, *a):
        return self._t

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestKlient(unittest.TestCase):
    def kl(self):
        return api.Klient(baza="https://sf.example.com", klucz="sk_test_x", organizacja="org-1")

    def test_po_terminie_bez_zadania_i_czytelny_blad(self):
        k = self.kl()
        k.termin_konca = time.monotonic() - 1
        with mock.patch.object(api.urllib.request, "urlopen") as u:
            with self.assertRaises(api.PrzekroczonyCzas):
                k._wywolaj("GET", "tasks")
        u.assert_not_called()

    def test_zadanie_dostaje_tylko_pozostaly_czas(self):
        k = self.kl()
        k.termin_konca = time.monotonic() + 5
        with mock.patch.object(api.urllib.request, "urlopen", return_value=Odp()) as u:
            k._wywolaj("GET", "tasks")
        self.assertLessEqual(u.call_args.kwargs["timeout"], 5)
        k.termin_konca = None
        with mock.patch.object(api.urllib.request, "urlopen", return_value=Odp()) as u:
            k._wywolaj("GET", "tasks")
        self.assertEqual(u.call_args.kwargs["timeout"], api.LIMIT_CZASU_S)

    def test_kopia_w_innej_organizacji_dziedziczy_limit_i_slad(self):
        k = self.kl()
        k.termin_konca, k.slad_czasu = 123.0, "/tmp/x"
        kopia = k.w_organizacji("org-2")
        self.assertEqual((kopia.termin_konca, kopia.slad_czasu), (123.0, "/tmp/x"))

    def test_slad_czasu_bez_tresci(self):
        with tempfile.TemporaryDirectory() as d:
            plik = Path(d) / "czasy.txt"
            with mock.patch.dict(os.environ, {"SF_KIT_SLAD_CZASU": str(plik)}):
                k = self.kl()
            with mock.patch.object(api.urllib.request, "urlopen", return_value=Odp()):
                k._wywolaj("PATCH", "tasks/abc?x=tajne", cialo={"status": "on_hold", "notka": "tajne"})
            linia = plik.read_text(encoding="utf-8")
        self.assertIn("PATCH tasks/abc 200", linia)
        self.assertNotIn("tajne", linia)


class TestPolecenie(unittest.TestCase):
    def _uruchom(self, wskazanie, zadanie):
        ustaw = mock.Mock()
        klient = SimpleNamespace(zadanie=zadanie, ustaw_status=ustaw, organizacja="org-1",
                                 szukaj_zadan=lambda **kw: (_ for _ in ()).throw(api.PrzekroczonyCzas("limit")))
        args = argparse.Namespace(zadanie=wskazanie, status="on_hold", notka="powód", org="advertpro-co")
        err = io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="agata")), \
                mock.patch.object(cli, "_klient", return_value=klient), redirect_stdout(io.StringIO()), redirect_stderr(err):
            kod = cli.polecenie_zadanie(args)
        return kod, err.getvalue(), ustaw, klient

    def test_limit_przy_pelnym_uuid(self):
        def wolne(_id):
            raise api.PrzekroczonyCzas("limit")
        kod, err, ustaw, _ = self._uruchom(UUID, wolne)
        self.assertEqual(kod, 1)
        self.assertIn("Nic nie zmieniłem", err)
        self.assertIn("--org", err)
        ustaw.assert_not_called()

    def test_limit_przy_skrocie_podpowiada_pelny_id(self):
        kod, err, ustaw, _ = self._uruchom("ff3905d5", lambda _id: None)
        self.assertEqual(kod, 1)
        self.assertIn("pełny identyfikator", err)
        ustaw.assert_not_called()

    def test_zapisy_bez_limitu_szukania_i_straznik_wylaczony(self):
        widziane = {}

        def jest(_id):
            return {"id": UUID, "status": "in_progress", "version": 3}
        ustaw = mock.Mock(side_effect=lambda *a, **kw: widziane.setdefault("termin", klient_ref[0].termin_konca) or {})
        klient = SimpleNamespace(zadanie=jest, ustaw_status=ustaw, organizacja="org-1", dodaj_komentarz=mock.Mock(),
                                 komentarz_zadania=mock.Mock())
        klient_ref = [klient]
        args = argparse.Namespace(zadanie=UUID, status="on_hold", notka=None, org="advertpro-co")
        przed = threading.active_count()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="agata")), \
                mock.patch.object(cli, "_klient", return_value=klient), redirect_stdout(io.StringIO()), \
                redirect_stderr(io.StringIO()):
            try:
                cli.polecenie_zadanie(args)
            except Exception:                                   # noqa: BLE001 — dalsze kroki atrapy nie są tematem
                pass
        self.assertIn("termin", widziane, "status zapisany")
        self.assertIsNone(widziane["termin"], "zapis bez limitu szukania")
        time.sleep(0.05)
        self.assertLessEqual(threading.active_count(), przed, "strażnik zatrzymany przed zapisem")

    def test_nieprzewidziany_blad_zatrzymuje_straznika(self):
        def zle(_id):
            raise RuntimeError("niespodzianka")
        przed = threading.active_count()
        with self.assertRaises(RuntimeError):
            self._uruchom(UUID, zle)
        time.sleep(0.05)
        self.assertLessEqual(threading.active_count(), przed)

    def test_straznik_konczy_proces(self):
        """Gniazdo sączy bajty mimo limitu: strażnik wypisuje komunikat i kończy proces kodem 1."""
        import subprocess
        kod = ("import sys, time; sys.path.insert(0, %r); from sf_kit import cli; "
               "cli._straznik_szukania('ff3905d5', 0.3); time.sleep(5); print('nie powinno')") % str(Path(cli.__file__).parents[1])
        r = subprocess.run([sys.executable, "-c", kod], capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 1)
        self.assertIn("pełny identyfikator", r.stderr)
        self.assertNotIn("nie powinno", r.stdout)


class TestLimitWInnychOrganizacjach(unittest.TestCase):
    """0.25.66 (watcher c6113b36): limit minął przy liście innych Organizacji — komunikat o czasie, nie „nie znalazłem”
    ani „sprawdź klucz” (`_tozsamosc` zamienia błąd SF na SystemExit)."""

    def _uruchom(self, blad_tozsamosci):
        klient = SimpleNamespace(zadanie=lambda _id: (_ for _ in ()).throw(api.BladAPI("404", kod=404)),
                                 ustaw_status=mock.Mock(), organizacja="org-1")
        args = argparse.Namespace(zadanie=UUID, status="on_hold", notka="powód", org=None)
        err = io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="agata")), \
                mock.patch.object(cli, "_klient", return_value=klient), \
                mock.patch.object(cli, "_tozsamosc", side_effect=blad_tozsamosci), \
                redirect_stdout(io.StringIO()), redirect_stderr(err):
            kod = cli.polecenie_zadanie(args)
        return kod, err.getvalue(), klient.ustaw_status

    def test_przekroczony_czas_wprost(self):
        kod, err, ustaw = self._uruchom(api.PrzekroczonyCzas("limit"))
        self.assertEqual(kod, 1)
        self.assertIn("dłużej niż", err)
        self.assertNotIn("Nie znalazłem", err)
        ustaw.assert_not_called()

    def test_przekroczony_czas_owiniety_w_systemexit(self):
        def tozsamosc(_kl):
            try:
                raise api.PrzekroczonyCzas("limit")
            except api.BladAPI as b:
                raise SystemExit(f"Nie udało się odczytać, kim jesteś ({b}).") from None
        kod, err, ustaw = self._uruchom(tozsamosc)
        self.assertEqual(kod, 1)
        self.assertIn("dłużej niż", err)
        self.assertNotIn("kim jesteś", err)

    def test_inny_blad_tozsamosci_to_nadal_nie_znalazlem(self):
        kod, err, _ = self._uruchom(RuntimeError("cokolwiek"))
        self.assertEqual(kod, 1)
        self.assertIn("Nie znalazłem", err)


if __name__ == "__main__":
    unittest.main()

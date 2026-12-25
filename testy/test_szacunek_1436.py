"""Szacunek przy `zlec` i czas pracy przy zamknięciu (ADVERTPR-1436, kandydat 0.24.2).

v1.0 (14.12.2026) - APro Agents / ireneusz

Agata 24.11: 277 zadań toru Nowy sklep bez szacunku, bo `zlec` go nie przyjmował. Zasada Damiana: system szczelny,
wyjątek tylko jako świadoma decyzja z powodem.

CZEGO PILNUJEMY
1. `zlec` bez `--szacunek-h` i bez `--bez-szacunku` = odmowa (kod 2), NIC nie założone.
2. `--szacunek-h` idzie jako `estimated_hours`; `--bez-szacunku "powód"` = komentarz „BEZ SZACUNKU: …”.
3. Zamknięcie (`zadanie --status completed`, `odbierz`) bez czasu i bez wyjątku = odmowa, status NIE zmieniony.
4. `--godziny` = wpis czasu PRZED zmianą statusu (SF liczy actual_hours); błąd wpisu = zadanie niezamknięte.
5. Czas już w SF (actual_hours > 0) = zamknięcie bez flagi, bez drugiego wpisu.
6. Walidacja: oba naraz, zła liczba, zakres, za krótki powód.

Uruchomienie: `python3 -m unittest discover -s testy`
"""
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, koordynator, szacunek as sz  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402

UUID = "89ba7750-8566-45f1-a517-395b0460bb3e"


class TestReguly(unittest.TestCase):
    def test_zlecenie(self):
        self.assertEqual(sz.przy_zleceniu("2,5", None).godziny, 2.5)
        self.assertEqual(sz.przy_zleceniu(None, "plan bez rozbicia na etapy").komentarz,
                         "BEZ SZACUNKU: plan bez rozbicia na etapy")
        for h, bez in ((None, None), ("2", "powód dość długi"), ("abc", None), ("0", None), ("500", None),
                       (None, "krótko")):
            with self.assertRaises(sz.BrakDecyzji, msg=(h, bez)):
                sz.przy_zleceniu(h, bez)

    def test_zamkniecie_z_czasem_juz_w_sf(self):
        self.assertIsNone(sz.przy_zamknieciu(None, None, juz_zapisane=1.25))
        with self.assertRaises(sz.BrakDecyzji):
            sz.przy_zamknieciu(None, None, juz_zapisane=0)

    def test_wpis_czasu(self):
        w = sz.wpis_czasu(1.5, teraz=datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc))
        self.assertEqual((w["started_at"], w["ended_at"], w["source"]),
                         ("2026-12-14T10:30:00+00:00", "2026-12-14T12:00:00+00:00", "sf-kit"))


def _uruchom(argv, klient, *, konf=None):
    out, err = io.StringIO(), io.StringIO()
    konf = konf or SimpleNamespace(adres="https://sf.test", slug="dariusz")
    with mock.patch.object(cli, "_klient", return_value=klient), \
            mock.patch.object(cli, "_koordynator", return_value=(klient, SimpleNamespace(slug="advertpro-co"))), \
            mock.patch.object(cli.konfiguracja, "wczytaj", return_value=konf), \
            redirect_stdout(out), redirect_stderr(err):
        args = cli.zbuduj_parser().parse_args(argv)
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue()


class TestPodpowiedzCzasu(unittest.TestCase):
    TERAZ = datetime(2026, 12, 25, 3, 30, tzinfo=timezone.utc)

    def test_zaokraglenie_i_brzegi(self):
        self.assertIn("minęło 2.5 h", sz.podpowiedz_czasu({"board_started_at": "2026-12-25T01:00:00Z"}, teraz=self.TERAZ))
        self.assertIn("minęło 0.05 h", sz.podpowiedz_czasu({"board_started_at": "2026-12-25T03:29:30Z"}, teraz=self.TERAZ))
        self.assertIn("minęło 1.5 h", sz.podpowiedz_czasu({"board_started_at": "2026-12-25T02:00:00"}, teraz=self.TERAZ),
                      "bez strefy = UTC")
        for start in (None, "", "zly", "2026-12-26T00:00:00Z", "2026-01-01T00:00:00Z"):
            with self.subTest(start=start):
                self.assertIsNone(sz.podpowiedz_czasu({"board_started_at": start}, teraz=self.TERAZ))

    def test_podpowiedz_nie_omija_reguly(self):
        with self.assertRaises(sz.BrakDecyzji):
            sz.przy_zamknieciu(None, None, juz_zapisane=None, podpowiedz="minęło 2 h")
        self.assertIsNone(sz.przy_zamknieciu(None, None, juz_zapisane=1.0, podpowiedz="x"))


class TestZlec(unittest.TestCase):
    def _zlec(self, *extra):
        k = mock.Mock()
        k.zaloz_zadanie.return_value = {"id": "z1", "external_id": "SF-T-1", "status": "queued"}
        k.sprawa.return_value = {"ticket_prefix": "AUT", "ticket_number": 12}
        with mock.patch.object(koordynator, "flota", return_value=[]), \
                mock.patch.object(koordynator, "znajdz_agenta", return_value=SimpleNamespace(slug="kodeks", user_id="u")), \
                mock.patch.object(koordynator, "sprawdz_sprawe_dla_wykonawcy"), \
                mock.patch.object(cli.asystent, "znajdz_sprawe", return_value={"id": "s1", "ticket_number": 12}):
            kod, out, err = _uruchom(["zlec", "--tytul", "T", "--agent-slug", "kodeks", "--sprawa", "AUT-12",
                                      "--tresc", "x", *extra], k)
        return kod, out, err, k

    def test_bez_decyzji_odmowa_nic_nie_zalozone(self):
        kod, _, err, k = self._zlec()
        self.assertEqual(kod, 2)
        self.assertIn("--szacunek-h", err)
        k.zaloz_zadanie.assert_not_called()

    def test_szacunek_idzie_do_sf(self):
        kod, out, _, k = self._zlec("--szacunek-h", "3")
        self.assertEqual(kod, 0)
        self.assertEqual(k.zaloz_zadanie.call_args.kwargs["szacunek_h"], 3.0)
        self.assertIn("szacunek: 3 h", out)

    def test_bez_szacunku_z_powodem_w_komentarzu(self):
        kod, _, _, k = self._zlec("--bez-szacunku", "zadanie rozpoznawcze, zakres nieznany")
        self.assertEqual(kod, 0)
        self.assertIsNone(k.zaloz_zadanie.call_args.kwargs["szacunek_h"])
        k.komentarz_zadania.assert_called_once_with("z1", "BEZ SZACUNKU: zadanie rozpoznawcze, zakres nieznany")


class TestZamkniecie(unittest.TestCase):
    def _klient(self, actual=None):
        k = mock.Mock()
        k.zadanie.return_value = {"id": UUID, "external_id": "e1", "status": "in_progress", "version": 3,
                                  "actual_hours": actual}
        return k

    def test_bez_czasu_odmowa_status_bez_zmian(self):
        k = self._klient()
        kod, _, err = _uruchom(["zadanie", UUID, "--status", "completed"], k)
        self.assertEqual(kod, 2)
        self.assertIn("--godziny", err)
        k.ustaw_status.assert_not_called()

    def test_sf757_komunikat_mowi_co_gdy_czas_nieznany(self):
        """SF-757 (dariusz 25.12): bez flag komunikat podpowiada --bez-godzin dla raportu z „actual_hours: N/A”."""
        k = self._klient()
        kod, _, err = _uruchom(["zadanie", UUID, "--status", "completed"], k)
        self.assertEqual(kod, 2)
        for fraza in ("Brak czasu pracy", "--godziny H", "actual_hours: N/A", '--bez-godzin "czas nieznany:',
                      "ADVERTPR-1436"):
            self.assertIn(fraza, err)
        k.ustaw_status.assert_not_called()
        k.dodaj_czas.assert_not_called()

    def test_sf757_podpowiedz_z_osi_bez_zapisu(self):
        k = self._klient()
        k.zadanie.return_value["board_started_at"] = "2026-12-25T01:00:00Z"
        with mock.patch.object(sz, "datetime", wraps=datetime) as dt:
            dt.now.return_value = datetime(2026, 12, 25, 3, 30, tzinfo=timezone.utc)
            kod, _, err = _uruchom(["zadanie", UUID, "--status", "completed"], k)
        self.assertEqual(kod, 2)
        self.assertIn("minęło 2.5 h na zegarze", err)
        self.assertIn("--godziny 2.5", err)
        k.dodaj_czas.assert_not_called()
        k.ustaw_status.assert_not_called()

    def test_godziny_wpis_przed_statusem(self):
        k = self._klient()
        kolejnosc = []
        k.dodaj_czas.side_effect = lambda *a, **kw: kolejnosc.append("czas")
        k.ustaw_status.side_effect = lambda *a, **kw: kolejnosc.append("status")
        kod, out, _ = _uruchom(["zadanie", UUID, "--status", "completed", "--godziny", "2.5"], k)
        self.assertEqual(kod, 0)
        self.assertEqual(kolejnosc, ["czas", "status"])
        cialo = k.dodaj_czas.call_args.args[1]
        self.assertEqual(cialo["source"], "sf-kit")
        self.assertIn("czas pracy: 2.5 h", out)

    def test_blad_wpisu_czasu_zadanie_niezamkniete(self):
        k = self._klient()
        k.dodaj_czas.side_effect = BladAPI("403")
        kod, _, err = _uruchom(["zadanie", UUID, "--status", "completed", "--godziny", "1"], k)
        self.assertEqual(kod, 1)
        k.ustaw_status.assert_not_called()
        self.assertIn("--bez-godzin", err)

    def test_bez_godzin_z_powodem(self):
        k = self._klient()
        kod, _, _ = _uruchom(["zadanie", UUID, "--status", "completed", "--bez-godzin", "praca w ramach innego zadania"], k)
        self.assertEqual(kod, 0)
        k.komentarz_zadania.assert_any_call(UUID, "BEZ GODZIN: praca w ramach innego zadania")
        k.dodaj_czas.assert_not_called()

    def test_czas_juz_w_sf_bez_flagi(self):
        k = self._klient(actual="1.25")
        kod, out, _ = _uruchom(["zadanie", UUID, "--status", "completed"], k)
        self.assertEqual(kod, 0)
        k.dodaj_czas.assert_not_called()
        self.assertIn("czas już w SF: 1.25 h", out)

    def test_inne_statusy_bez_wymogu(self):
        k = self._klient()
        kod, _, _ = _uruchom(["zadanie", UUID, "--status", "on_hold", "--notka", "czekam na klienta"], k)
        self.assertEqual(kod, 0)
        k.dodaj_czas.assert_not_called()

    def test_odbierz_wymaga_czasu(self):
        k = mock.Mock()
        zad = {"id": UUID, "external_id": "e1", "ticket_id": "t1", "status": "in_progress"}
        with mock.patch.object(koordynator, "znajdz_zadanie",
                               return_value=SimpleNamespace(zadanie=zad, powod_braku=lambda w: "")), \
                mock.patch.object(koordynator, "wynik_jest_na_sprawie", return_value=(True, "wpis bez załączników")), \
                mock.patch.object(cli.koordynacja, "przeszkody_rozwiazania", return_value=[]):
            kod, _, err = _uruchom(["odbierz", "e1"], k)
            self.assertEqual(kod, 2)
            k.ustaw_status.assert_not_called()
            kod, out, _ = _uruchom(["odbierz", "e1", "--godziny", "4"], k)
        self.assertEqual(kod, 0)
        k.ustaw_status.assert_called_once_with(UUID, "completed")
        self.assertIn("czas pracy: 4 h", out)


if __name__ == "__main__":
    unittest.main()

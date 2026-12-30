"""SF-787: wykonawca pobiera łatkę z werdyktu bramki jednym poleceniem.

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. Karta sprawy (`sf-kit sprawa`) pokazuje przy pliku jego uuid i podpowiedź `sf-kit zalacznik <id>`; plik bez id — sama nazwa.
2. `sprawa --wpis` / `wpis-edytuj`: gdy SF odmówi odczytu jednego wpisu (404/403), a dziennik sprawy go pokazuje — wpis
   z dziennika (pełna treść, załączniki z uuid), z notką na stderr. Inny błąd (500) i wpis spoza dziennika — jak dotąd błąd.
3. Id wiadomości ze skrzynki („werdykt 6458bd90”) prowadzi do wpisu tego samego autora o tym samym początku treści;
   kilka pasujących albo inny autor — zwykły komunikat „nie ma wpisu”. Brak skrzynki u klienta nic nie psuje.
4. Komunikat `zalacznik` o złym id mówi, gdzie uuid naprawdę stoi.
"""
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, kontekst, wpisy  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402

SPRAWA = "e4dfb4a0-d4e9-450c-95a7-f355f9b8c5eb"
WPIS = "e1a6312e-265a-449e-b303-da3a94dc61ad"
INNY = "b61663e1-0000-4000-8000-000000000001"
ZAL = "09705bf0-e003-4ffb-b228-dbfad58d246a"
TRESC = "**1420, kontrola przewijania w bok `3b7ff8c`: DO POPRAWKI, łatka gotowa; z nią ZIELONE** · @franek"
POZYCJA = {"id": WPIS, "content": TRESC, "author_name": "api:seweryn-watcher@dpakula.pl", "author_email": None,
           "entry_type": "note", "visibility": "team", "created_at": "2026-12-30T01:08:00Z",
           "attachments": [{"id": ZAL, "original_filename": "kontrola-po-bramce.patch.txt"}]}


def _klient(kod=404, pozycje=None, wiadomosci=None):
    k = mock.Mock()
    k.wpisy_sprawy.return_value = {"pozycje": pozycje if pozycje is not None else [POZYCJA, {"id": INNY, "content": "x"}]}
    k.wpis_sprawy.side_effect = BladAPI("Nie ma takiego wpisu w tej sprawie", kod=kod)
    k.os_obiektu.return_value = {"entries": [], "next_cursor": None}
    k.skrzynka.return_value = {"wiadomosci": wiadomosci or []}
    return k


class TestKarta(unittest.TestCase):
    def test_uuid_przy_pliku_i_podpowiedz(self):
        tekst = kontekst._wpis_tekstem(POZYCJA)
        self.assertIn(f"kontrola-po-bramce.patch.txt [{ZAL}]", tekst)
        self.assertIn("sf-kit zalacznik <id>", tekst)

    def test_plik_bez_id_sama_nazwa(self):
        tekst = kontekst._wpis_tekstem({**POZYCJA, "attachments": [{"original_filename": "a.txt"}]})
        self.assertIn("(załączniki: a.txt)", tekst)
        self.assertNotIn("sf-kit zalacznik", tekst)


class TestWpisZDziennika(unittest.TestCase):
    def test_404_i_403_biora_wpis_z_dziennika(self):
        for kod in (404, 403):
            err = io.StringIO()
            with redirect_stderr(err):
                wpis_id, wpis = cli._wpis_albo_blok(_klient(kod), SPRAWA, "e1a6312e")
            self.assertEqual(wpis_id, WPIS, kod)
            self.assertEqual(wpis["attachments"][0]["id"], ZAL, kod)
            self.assertIn("z dziennika sprawy", err.getvalue(), kod)

    def test_pelny_id_tez(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(cli._wpis_albo_blok(_klient(), SPRAWA, WPIS)[1]["content"], TRESC)

    def test_inny_blad_bez_zapasu(self):
        with self.assertRaises(BladAPI):
            cli._wpis_albo_blok(_klient(500), SPRAWA, "e1a6312e")

    def test_wpis_spoza_dziennika_zostaje_bledem(self):
        with self.assertRaises((BladAPI, wpisy.ZlyWpis)):
            cli._wpis_albo_blok(_klient(pozycje=[{"id": INNY}]), SPRAWA, WPIS)

    def test_odczyt_dziala_bez_zapasu(self):
        k = _klient()
        k.wpis_sprawy.side_effect = None
        k.wpis_sprawy.return_value = {"id": WPIS, "content": "z serwera"}
        self.assertEqual(cli._wpis_albo_blok(k, SPRAWA, "e1a6312e")[1]["content"], "z serwera")

    def test_sprawa_wpis_drukuje_uuid_zalacznika(self):
        out = io.StringIO()
        args = SimpleNamespace(sprawa="ADVERTPR-1420", wpis="e1a6312e", json=False)
        with mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=({"id": SPRAWA}, SPRAWA)), \
                redirect_stdout(out), redirect_stderr(io.StringIO()):
            self.assertEqual(cli._sprawa_jeden_wpis(_klient(), args), 0)
        self.assertIn(f"{ZAL}  kontrola-po-bramce.patch.txt", out.getvalue())
        self.assertIn(TRESC, out.getvalue())

    def test_wpis_edytuj_czyta_z_dziennika(self):
        k = _klient()
        k.edytuj_wpis.return_value = {"id": WPIS, "content": "nowa"}
        args = SimpleNamespace(sprawa="ADVERTPR-1420", wpis="e1a6312e", tresc="nowa treść", plik=None, powod=None, json=False)
        with mock.patch.object(cli, "_klient", return_value=k), mock.patch.object(cli.konfiguracja, "wczytaj", return_value={}), \
                mock.patch.object(cli, "_sprawa_i_wpis", return_value=({"id": SPRAWA}, WPIS)), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            cli.polecenie_wpis_edytuj(args)
        k.edytuj_wpis.assert_called_once()


class TestIdWiadomosci(unittest.TestCase):
    WIAD = {"id": "6458bd90-1111-4000-8000-000000000000", "message_id": "aaaa0000-1111-4000-8000-000000000000",
            "body": TRESC + " (pełna treść w wpisie)", "nadawca": "seweryn-watcher@dpakula.pl"}

    def test_wiadomosc_prowadzi_do_wpisu(self):
        err = io.StringIO()
        with redirect_stderr(err):
            wpis_id, wpis = cli._wpis_albo_blok(_klient(wiadomosci=[self.WIAD]), SPRAWA, "6458bd90")
        self.assertEqual(wpis_id, WPIS)
        self.assertEqual(wpis["attachments"][0]["id"], ZAL)
        self.assertIn("to wiadomość ze skrzynki", err.getvalue())

    def test_po_message_id_tez(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(cli._wpis_albo_blok(_klient(wiadomosci=[self.WIAD]), SPRAWA, "aaaa0000")[0], WPIS)

    def test_inny_autor_albo_dwa_wpisy_to_zwykly_komunikat(self):
        for wiad, pozycje in (({**self.WIAD, "nadawca": "ktos@dpakula.pl"}, None),
                              (self.WIAD, [POZYCJA, {**POZYCJA, "id": INNY}])):
            with self.assertRaises(wpisy.BrakWpisu):
                cli._wpis_albo_blok(_klient(wiadomosci=[wiad], pozycje=pozycje), SPRAWA, "6458bd90")

    def test_bez_skrzynki_i_przy_bledzie_skrzynki_zwykly_komunikat(self):
        k = _klient(wiadomosci=[self.WIAD])
        k.skrzynka.side_effect = BladAPI("limit", kod=422)
        with self.assertRaises(wpisy.BrakWpisu):
            cli._wpis_albo_blok(k, SPRAWA, "6458bd90")
        k = _klient()
        del k.skrzynka
        with self.assertRaises(wpisy.BrakWpisu):
            cli._wpis_albo_blok(k, SPRAWA, "6458bd90")

    def test_limit_skrzynki_w_granicy_sf(self):
        k = _klient(wiadomosci=[self.WIAD])
        with redirect_stderr(io.StringIO()):
            cli._wpis_albo_blok(k, SPRAWA, "6458bd90")
        self.assertLessEqual(k.skrzynka.call_args.kwargs["limit"], 200)


class TestKomunikatZalacznika(unittest.TestCase):
    def test_zle_id_mowi_gdzie_uuid(self):
        err = io.StringIO()
        with redirect_stderr(err):
            kod = cli.polecenie_zalacznik(SimpleNamespace(id="kontrola-po-bramce.patch.txt", nazwa=None, do=None))
        self.assertEqual(kod, 1)
        self.assertIn("nawiasie kwadratowym", err.getvalue())
        self.assertIn("--wpis", err.getvalue())


if __name__ == "__main__":
    unittest.main()

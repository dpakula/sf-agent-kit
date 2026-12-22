"""Odmowa dostępu przy zapisie (`uwaga`, `wpis`) zostawia ślad: plik + wiadomość do koordynatora (ADVERTPR-1602).

v1.0 (14.12.2026) - APro Agents / ireneusz · zlecenie Agaty 14.12 06:2x

14.12 05:16: `sf-kit uwaga` ireneusza dostała 403 (brak `tickets:write` w Organizacji uwag) — treść wylądowała
w `uwagi-niewyslane/`, ale nikt o tym nie wiedział, dopóki agent nie napisał tego w raporcie. Teraz Kit SAM pisze
do skrzynki koordynatora (`koordynator_skrzynka`, domyślnie `agata`) z treścią i ścieżką pliku.

CZEGO PILNUJEMY
1. `uwaga`: 403 / brak członkostwa = plik + wiadomość (adresat, ścieżka, treść); sieć, 422 = sam plik (jak dotąd).
2. `wpis`: 403 = plik `wpis-*.md` (treść + ścieżki załączników) + wiadomość; inny błąd = bez śladu (jak dotąd).
3. Wiadomość nieudana = kod się nie zmienia, plik zostaje, stderr mówi „NIE powiadomiłem”.
4. Pusty `koordynator_skrzynka` albo agent = koordynator → sam plik, bez wiadomości do siebie.
5. Długa treść: wiadomość ucięta z dopiskiem, plik pełny; dwa zapisy w tej samej sekundzie się nie nadpisują.
"""
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, tozsamosc, uwagi  # noqa: E402
from sf_kit.api import BladAPI, BrakUprawnienia  # noqa: E402

ODMOWA = BrakUprawnienia("nie wolno (POST /tickets, 403): brak `tickets:write`", kod=403)


class Klient:
    def __init__(self, blad_zapisu=None, blad_wiadomosci=None, organizacja="uuid-org"):
        self.organizacja = organizacja
        self.blad_zapisu, self.blad_wiadomosci = blad_zapisu, blad_wiadomosci
        self.wiadomosci: list[tuple[str, str, str]] = []

    def w_organizacji(self, uuid):
        k = Klient(self.blad_zapisu, self.blad_wiadomosci, organizacja=uuid)
        k.wiadomosci = self.wiadomosci
        return k

    def zaloz_sprawe(self, **kw):
        raise self.blad_zapisu

    def wpis(self, *a, **kw):
        raise self.blad_zapisu

    def wpis_z_plikami(self, *a, **kw):
        raise self.blad_zapisu

    def wiadomosc_do(self, slug, tresc, **kw):
        if self.blad_wiadomosci:
            raise self.blad_wiadomosci
        self.wiadomosci.append((self.organizacja, slug, tresc))
        return {"id": "m1"}


class Baza(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kat = Path(self.tmp.name)
        self.konf = SimpleNamespace(profil="worker", slug="ireneusz-localhost", organizacja="uuid-dom",
                                    adres="https://sf.test", obserwatorzy_domyslni=[], koordynator_skrzynka="agata")
        self.p = [mock.patch.object(cli, "_katalog_agenta", return_value=self.kat),
                  mock.patch.object(cli.konfiguracja, "wczytaj", return_value=self.konf),
                  mock.patch.object(cli.magazyn_klucza, "wczytaj", return_value=None)]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()
        self.tmp.cleanup()

    def pliki(self, wzorzec="*.md"):
        return sorted((self.kat / uwagi.KATALOG_NIEWYSLANYCH).glob(wzorzec))


class TestUwaga(Baza):
    def _uruchom(self, klient, *, wybor=None, tekst="propozycja: CAST(id AS text) LIKE"):
        args = SimpleNamespace(tekst=tekst, plik=[], kontekst=None, bez_bledu=True, sucho=False, json=False, org=None)
        org = SimpleNamespace(uuid="uuid-uwag", slug="advertpro-co")
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "_klient_bez_organizacji", return_value=klient), \
                mock.patch.object(cli, "_tozsamosc", return_value=None), \
                mock.patch.object(cli.tozsamosc, "wybierz_dla_zapisu", **(wybor or {"return_value": org})), \
                redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_uwaga(args)
        return kod, err.getvalue()

    def test_403_plik_i_wiadomosc(self):
        k = Klient(blad_zapisu=ODMOWA)
        kod, err = self._uruchom(k)
        self.assertEqual(kod, 1)
        [plik] = self.pliki("uwaga-*.md")
        self.assertIn("CAST(id AS text) LIKE", plik.read_text(encoding="utf-8"))
        [(org, adresat, tresc)] = k.wiadomosci
        self.assertEqual((org, adresat), ("uuid-uwag", "agata"))
        for fraza in ("Uwaga do Kita NIE doszła", "ireneusz-localhost", str(plik), "tickets:write", "CAST(id AS text)"):
            self.assertIn(fraza, tresc)
        self.assertIn("Powiadomiłem koordynatora „agata”", err)
        self.assertIn(str(plik), err)

    def test_brak_czlonkostwa_wiadomosc_w_organizacji_domowej(self):
        k = Klient(organizacja="")
        kod, err = self._uruchom(k, wybor={"side_effect": tozsamosc.BrakWyboru("x")})
        self.assertEqual(kod, 1)
        self.assertEqual(len(self.pliki()), 1)
        self.assertEqual([(o, a) for o, a, _ in k.wiadomosci], [("uuid-dom", "agata")])

    def test_siec_i_422_sam_plik(self):
        for blad in (BladAPI("nie mogę połączyć się"), BladAPI("zły kształt", kod=422)):
            with self.subTest(kod=blad.kod):
                k = Klient(blad_zapisu=blad)
                kod, err = self._uruchom(k)
                self.assertEqual(kod, 1)
                self.assertEqual(k.wiadomosci, [])
                self.assertNotIn("koordynator", err)
        self.assertEqual(len(self.pliki()), 2)

    def test_wiadomosc_nieudana_plik_zostaje(self):
        k = Klient(blad_zapisu=ODMOWA, blad_wiadomosci=BrakUprawnienia("brak console:write", kod=403))
        kod, err = self._uruchom(k)
        self.assertEqual(kod, 1)
        self.assertEqual(len(self.pliki()), 1)
        self.assertIn("NIE powiadomiłem", err)
        self.assertIn("przekaż mu plik", err)

    def test_bez_koordynatora_albo_do_siebie(self):
        for skrzynka, slug in (("", "ireneusz-localhost"), ("agata", "agata")):
            with self.subTest(skrzynka=skrzynka, slug=slug):
                self.konf.koordynator_skrzynka, self.konf.slug = skrzynka, slug
                k = Klient(blad_zapisu=ODMOWA)
                kod, err = self._uruchom(k)
                self.assertEqual((kod, k.wiadomosci), (1, []))
                self.assertIn("nic nie przepadło", err)

    def test_dluga_tresc_ucieta_w_wiadomosci_pelna_w_pliku(self):
        dlugi = "x" * (cli.TRESC_DLA_KOORDYNATORA + 500)
        k = Klient(blad_zapisu=ODMOWA)
        self._uruchom(k, tekst=dlugi)
        tresc = k.wiadomosci[0][2]
        self.assertIn("ucięte; całość w pliku", tresc)
        self.assertLess(len(tresc), cli.TRESC_DLA_KOORDYNATORA + 1500)
        self.assertIn(dlugi, self.pliki()[0].read_text(encoding="utf-8"))


class TestWpis(Baza):
    def _uruchom(self, klient, *, zalacz=None, tresc="GOTOWE DO BRAMKI — wynik"):
        args = SimpleNamespace(sprawa="ADVERTPR-1602", do=None, opis=None, tresc=tresc, zalacz=zalacz or [],
                               json=False, widocznosc="team", w_odpowiedzi=None, org="advertpro-co")
        sprawa = {"id": "t-1602", "ticket_prefix": "ADVERTPR", "ticket_number": 1602}
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "_klient_dla_zapisu", return_value=(klient, None)), \
                mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=(sprawa, None)), \
                mock.patch.object(cli, "_ostrzez_o_szkicu"), \
                mock.patch.object(cli, "_rodzic_wpisu"), \
                mock.patch.object(cli, "_watek_kw", return_value={}), \
                redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_wpis(args)
        return kod, err.getvalue()

    def test_403_plik_i_wiadomosc(self):
        k = Klient(blad_zapisu=BrakUprawnienia("brak tickets:comment", kod=403))
        kod, err = self._uruchom(k)
        self.assertEqual(kod, 1)
        [plik] = self.pliki("wpis-*.md")
        tekst = plik.read_text(encoding="utf-8")
        self.assertIn("GOTOWE DO BRAMKI — wynik", tekst)
        self.assertIn("Wpis na ADVERTPR-1602 (widoczność team)", tekst)
        [(_, adresat, tresc)] = k.wiadomosci
        self.assertEqual(adresat, "agata")
        self.assertIn(str(plik), tresc)
        self.assertIn("nie udało się dopisać", err)
        self.assertLess(err.index("nie udało się dopisać"), err.index("Powiadomiłem"))

    def test_403_z_zalacznikami_sciezki_w_tresci(self):
        k = Klient(blad_zapisu=BrakUprawnienia("x", kod=403))
        self._uruchom(k, zalacz=["/tmp/k1602.zip"])
        self.assertIn("/tmp/k1602.zip", self.pliki("wpis-*.md")[0].read_text(encoding="utf-8"))
        self.assertIn("/tmp/k1602.zip", k.wiadomosci[0][2])

    def test_inny_blad_bez_sladu(self):
        k = Klient(blad_zapisu=BladAPI("500", kod=500))
        kod, err = self._uruchom(k)
        self.assertEqual((kod, k.wiadomosci, self.pliki()), (1, [], []))


class TestZapisNiewyslanej(unittest.TestCase):
    def test_ta_sama_sekunda_nie_nadpisuje(self):
        with tempfile.TemporaryDirectory() as t:
            with mock.patch.object(uwagi.time, "strftime", return_value="wpis-20261214-062000"):
                a = uwagi.zapisz_niewyslana(Path(t), "A", "pierwsza", "403", rodzaj="wpis")
                b = uwagi.zapisz_niewyslana(Path(t), "B", "druga", "403", rodzaj="wpis")
            self.assertNotEqual(a, b)
            self.assertIn("pierwsza", a.read_text(encoding="utf-8"))
            self.assertIn("druga", b.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()

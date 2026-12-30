"""ADVERTPR-1815: `wpis --widocznosc external --zalacz` zapisywał wpis wewnętrzny; skrót id w `wpis-widocznosc` (30.12.2026).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost · zgłoszenie agenta klienta (Kit 0.25.31, ABC-348, wpis 15deb91b)

PRZYCZYNA (kod SF af3d63eb)
═══════════════════════════
`POST …/entries/with-attachments` przyjmuje `is_internal` i kłódkę `widocznosc` (publiczna/wewnetrzna, SF-231 r4,
pierwszeństwo). Kit wysyłał samo `is_internal=false` z `entry_type=note`, a `add_entry` trzyma notatkę przy `internal`
„niezależnie od wartości” — u klienta wpis konta floty dostaje `konsola`. Kit drukował „Wpis dodany”.
`wpis-widocznosc … 15deb91b`: `_wiersz_osi` porównywał tylko pełne id (równością) na 5 stronach osi.

CZEGO PILNUJĘ
═════════════
1. Formularz: `external` → pole `widocznosc=publiczna` (+ `is_internal=false`); `internal` → bez kłódki, `is_internal=true`.
2. `wpis` (z plikami i bez): SF zapisał inaczej, niż klient ma widzieć — prośba external, zapis niepubliczny, albo
   prośba wewnętrzna, zapis publiczny — = kod 3, „✗ …”, bez „Wpis dodany”; `--json` niesie `niezgodnosc`.
   `internal` → `konsola` (reguła floty SF-449 cz. 5) zostaje ostrzeżeniem z kodem 0. Zgodny zapis = kod 0.
3. `wpis` podaje pełne id; `wpis-widocznosc` przyjmuje skrót 8 znaków: dziennik → pełne id → wiersz osi (także daleko
   za 5. stroną osi) → PATCH. Nieznany skrót = kod 1, nic nie zmienione.
Tylko atrapy — bez prawdziwego klienta sieciowego i bez pęku kluczy.
"""
from __future__ import annotations

import io
import json
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli  # noqa: E402
from sf_kit.api import Klient  # noqa: E402

WPIS = "15deb91b-1111-4000-8000-000000000015"


class TestFormularz(unittest.TestCase):
    def _pola(self, widocznosc, rodzaj="note"):
        zlapane = {}

        class Atrapa(Klient):
            def _wywolaj_surowo(self, metoda, sciezka, *, dane, typ_tresci):
                zlapane.update(sciezka=sciezka, dane=dane)
                return {}

        k = Atrapa(baza="https://x", klucz="sk_live_x", organizacja="org")
        with tempfile.TemporaryDirectory() as kat:
            plik = Path(kat) / "lista.csv"
            plik.write_text("a;b\n", encoding="utf-8")
            k.wpis_z_plikami("s", "Lista dla klientki", [plik], widocznosc=widocznosc, rodzaj=rodzaj)
        return dict(re.findall(rb'name="([a-z_]+)"\r\n\r\n([^\r]*)\r\n', zlapane["dane"]))

    def test_external_niesie_klodke_publiczna(self):
        pola = self._pola("external")
        self.assertEqual(pola[b"widocznosc"], b"publiczna")
        self.assertEqual(pola[b"is_internal"], b"false")
        self.assertEqual(pola[b"entry_type"], b"note")

    def test_internal_bez_klodki(self):
        pola = self._pola("internal")
        self.assertNotIn(b"widocznosc", pola)
        self.assertEqual(pola[b"is_internal"], b"true")

    def test_wiadomosc_external_tez_z_klodka(self):
        self.assertEqual(self._pola("external", rodzaj="message")[b"widocznosc"], b"publiczna")


class AtrapaWpisu:
    def __init__(self, poziom):
        self.poziom = poziom
        self.wolania = []

    def wpis_z_plikami(self, sprawa, tresc, pliki, *, widocznosc="internal", rodzaj="note"):
        self.wolania.append(("pliki", widocznosc))
        return {"id": WPIS, "visibility": self.poziom, "entry_type": rodzaj,
                "dolaczone": [Path(p).name for p in pliki], "attachments": [{"id": "z1"}]}

    def wpis(self, sprawa, tresc, *, widocznosc="internal", **_):
        self.wolania.append(("wpis", widocznosc))
        return {"id": WPIS, "visibility": self.poziom, "entry_type": "note"}


class TestPolecenieWpis(unittest.TestCase):
    def _uruchom(self, poziom, *, widocznosc="external", zalacz=True, json_=False):
        k = self.k = AtrapaWpisu(poziom)
        kat = tempfile.TemporaryDirectory()
        self.addCleanup(kat.cleanup)
        plik = Path(kat.name) / "lista.csv"
        plik.write_text("a;b\n", encoding="utf-8")
        args = SimpleNamespace(sprawa="ABC-348", do=None, opis=None, tresc="Lista dla klientki",
                               zalacz=[str(plik)] if zalacz else [], json=json_, widocznosc=widocznosc,
                               w_odpowiedzi=None, org="klient-a", sucho=False, decyzja=False)
        sprawa = {"id": "t-348", "ticket_prefix": "ABC", "ticket_number": 348}
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(adres="https://sf.test")), \
                mock.patch.object(cli, "_klient_dla_zapisu", return_value=(k, None)), \
                mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=(sprawa, None)), \
                mock.patch.object(cli, "_ostrzez_o_szkicu"), mock.patch.object(cli, "_rodzic_wpisu"), \
                mock.patch.object(cli, "_watek_kw", return_value={}), \
                mock.patch.object(cli, "_forma_przed_wysylka", return_value=SimpleNamespace(wolno=True)), \
                redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_wpis(args)
        return kod, out.getvalue(), err.getvalue()

    def test_external_z_plikami_zapisany_jako_konsola_to_blad(self):
        kod, out, err = self._uruchom("konsola")
        self.assertEqual(kod, 3)
        self.assertIn("✗ SF zapisał wpis", err)
        self.assertIn("KLIENT GO NIE WIDZI", err)
        self.assertIn(f"wpis-widocznosc <sprawa> {WPIS} public", err)
        self.assertNotIn("Wpis dodany", out + err)
        self.assertIn(f"id wpisu: {WPIS}", err)                 # pełne id do dalszego użycia

    def test_external_bez_plikow_tez_blad(self):
        kod, out, err = self._uruchom("internal", zalacz=False)
        self.assertEqual(kod, 3)
        self.assertNotIn("Wpis dodany", out + err)

    def test_external_zgodny_kod_0(self):
        for zalacz in (True, False):
            with self.subTest(zalacz=zalacz):
                kod, out, err = self._uruchom("public", zalacz=zalacz)
                self.assertEqual(kod, 0, err)
                self.assertIn("Wpis dodany", out + err)
                self.assertNotIn("✗", err)

    def test_wewnetrzny_zapisany_publicznie_to_blad(self):
        kod, _, err = self._uruchom("public", widocznosc="internal")
        self.assertEqual(kod, 3)
        self.assertIn("PUBLICZNY", err)
        self.assertIn("wpis-widocznosc <sprawa>", err)

    def test_internal_na_konsola_floty_ostrzezenie_kod_0(self):
        for zalacz in (True, False):
            with self.subTest(zalacz=zalacz):
                kod, out, err = self._uruchom("konsola", widocznosc="internal", zalacz=zalacz)
                self.assertEqual(kod, 0)
                self.assertIn("UWAGA: SF zapisał poziom „konsola”", err)
                self.assertIn("Wpis dodany", out + err)

    def _odpowiedz_wewn(self, poziom, zalacz):
        k = AtrapaWpisu(poziom)
        with tempfile.TemporaryDirectory() as kat:
            plik = Path(kat) / "lista.csv"
            plik.write_text("a;b\n", encoding="utf-8")
            args = SimpleNamespace(sprawa="ABC-348", opis="x.md", wewn=True, org="klient-a", sucho=False, blok=None,
                                   opcja=None, zalacz=[str(plik)] if zalacz else [], json=False)
            sprawa = {"id": "t-348", "ticket_prefix": "ABC", "ticket_number": 348}
            out, err = io.StringIO(), io.StringIO()
            with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(adres="https://sf.test")), \
                    mock.patch.object(cli, "_klient_dla_zapisu", return_value=(k, None)), \
                    mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=(sprawa, None)), \
                    mock.patch.object(cli, "_opis_z_wejscia", return_value="Notatka dla zespołu"), \
                    mock.patch.object(cli, "_ostrzez_o_szkicu"), mock.patch.object(cli, "_watek_kw", return_value={}), \
                    redirect_stdout(out), redirect_stderr(err):
                kod = cli.polecenie_odpowiedz(args)
        return kod, out.getvalue() + err.getvalue()

    def test_odpowiedz_wewn_zapisana_publicznie_to_blad(self):
        """Bramka 9c198e35: `odpowiedz --wewn` nie sprawdzało poziomu — wyciek kończył się „Notatka wewnętrzna dodana”."""
        for zalacz in (True, False):
            with self.subTest(zalacz=zalacz):
                kod, tekst = self._odpowiedz_wewn("public", zalacz)
                self.assertEqual(kod, 3, tekst)
                self.assertIn("PUBLICZNY", tekst)
                self.assertNotIn("Notatka wewnętrzna dodana", tekst)
                for poziom in ("internal", "konsola", "team"):
                    kod, tekst = self._odpowiedz_wewn(poziom, zalacz)
                    self.assertEqual(kod, 0, tekst)
                    self.assertIn("Notatka wewnętrzna dodana", tekst)

    def test_json_niesie_niezgodnosc(self):
        kod, out, _ = self._uruchom("konsola", json_=True)
        self.assertEqual(kod, 3)
        dane = json.loads(out)
        self.assertEqual(dane["wpis_id"], WPIS)
        self.assertEqual(dane["widocznosc"], "konsola")
        self.assertIn("KLIENT GO NIE WIDZI", dane["niezgodnosc"])

    def test_external_wysylany_do_trasy_z_plikami_jako_external(self):
        self._uruchom("public")
        self.assertEqual(self.k.wolania, [("pliki", "external")])
        self._uruchom("public", zalacz=False)
        self.assertEqual(self.k.wolania, [("wpis", "external")])


class AtrapaOsi:
    """Dziennik 600 wpisów (strony po 200) i oś 1200 wierszy (strony po 100) — cel daleko za 5. stroną osi."""

    def __init__(self):
        self.dziennik = [{"id": f"{i:08x}-2222-4000-8000-{i:012x}"} for i in range(600)]
        self.dziennik[555]["id"] = WPIS
        self.os = [{"id": f"os-{i}", "native_entry_id": f"{i:08x}-2222-4000-8000-{i:012x}", "visibility": "konsola"}
                   for i in range(1200)]
        self.os[900]["native_entry_id"] = WPIS
        self.patch = []

    def wpisy_sprawy(self, _sprawa, *, limit=100, offset=0):
        return {"pozycje": self.dziennik[offset:offset + limit]}

    def os_obiektu(self, _typ, _sprawa, *, pelna=True, limit=100, kursor="", **_):
        start = int(kursor or 0)
        nastepny = start + limit
        return {"entries": self.os[start:nastepny], "next_cursor": str(nastepny) if nastepny < len(self.os) else ""}

    def zmien_widocznosc(self, tid, poziom, **_):
        self.patch.append((tid, poziom))
        return {"visibility": poziom}


class TestWpisWidocznoscSkrot(unittest.TestCase):
    def _uruchom(self, k, wskazanie, poziom="internal"):
        args = SimpleNamespace(sprawa="ABC-348", wpis=wskazanie, poziom=poziom, powod=None, org="klient-a", json=False)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(adres="https://sf.test")), \
                mock.patch.object(cli, "_klient_dla_zapisu", return_value=(k, None)), \
                mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=({"id": "t-348"}, None)), \
                redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_wpis_widocznosc(args)
        return kod, out.getvalue(), err.getvalue()

    def test_skrot_8_znakow_daleko_na_osi(self):
        k = AtrapaOsi()
        kod, out, err = self._uruchom(k, WPIS[:8])
        self.assertEqual(kod, 0, err)
        self.assertEqual(k.patch, [("os-900", "internal")])
        self.assertIn("konsola → internal", out)

    def test_pelne_id_bez_zmian(self):
        k = AtrapaOsi()
        self.assertEqual(self._uruchom(k, WPIS)[0], 0)
        self.assertEqual(k.patch, [("os-900", "internal")])

    def test_nieznany_skrot_kod_1_bez_zmian(self):
        k = AtrapaOsi()
        kod, _, err = self._uruchom(k, "ffffffff")
        self.assertEqual(kod, 1)
        self.assertIn("nie ma na osi", err)
        self.assertEqual(k.patch, [])

    def test_wiersz_osi_bezposrednio_daleko(self):
        """`_wiersz_osi` woła też sprawdzenie formy przy odsłanianiu wpisu — domyślny zasięg ma sięgać za 5. stronę."""
        self.assertEqual(cli._wiersz_osi(AtrapaOsi(), "t", WPIS[:8])["id"], "os-900")

    def test_pelne_id_wpisu_pomocnik(self):
        k = AtrapaOsi()
        self.assertEqual(cli._pelne_id_wpisu(k, "t", WPIS[:8]), WPIS)
        self.assertEqual(cli._pelne_id_wpisu(k, "t", WPIS), WPIS)            # pełne: bez dziennika
        self.assertEqual(cli._pelne_id_wpisu(k, "t", "os-9"), "os-9")         # za krótkie: bez zmian
        self.assertEqual(cli._pelne_id_wpisu(k, "t", "ffffffff"), "ffffffff")  # dziennik nie zna: zostaje


if __name__ == "__main__":
    unittest.main()

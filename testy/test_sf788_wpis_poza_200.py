"""SF-788: `sprawa N --wpis <skrót>` na sprawie z setkami wpisów + zamknięty potok (30.12.2026).

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost · zgłoszenie k-general 30.12 15:48 (Kit 0.25.31, ADVERTPR-1601)

ZDARZENIE
═════════
Na ADVERTPR-1601 (2923 wpisy) `sprawa 1601 --wpis 96e3ad57` → „Nie ma takiego wpisu w tej sprawie” (404 SF: trasa
jednego wpisu szuka w dzienniku z sufitem odczytu), choć `--wszystkie` go pokazywał — bez id załącznika. 0.25.31 nie
miał drogi zapasowej; od SF-787 Kit bierze wtedy pozycję z dziennika czytanego STRONAMI (po 200). `sprawa 1601 --json
| head` kończyło się śladem stosu `BrokenPipeError` (sprawdzone na żywo na 0.25.31: kod 1 + traceback).

CZEGO PILNUJĘ
═════════════
1. Atrapa sprawy z 450 wpisami (strony po 200): wpis z trzeciej strony, na który SF odpowiada 404 na trasie jednego
   wpisu, `--wpis <skrót>` i `--wpis <pełne id>` pokazuje w całości razem z załącznikami i ich id (tekst i `--json`).
   Strony czytane kolejno (offset 0, 200, 400), dziennik najwyżej raz na polecenie.
2. Wpis z pierwszej strony idzie zwykłą trasą (`GET …/entries/{id}`), bez notki o dzienniku.
3. Brak wpisu w żadnej stronie = kod 1 i zdanie „nie ma wpisu zaczynającego się od …” — bez zgadywania.
4. Zamknięty potok: polecenie skończone, a nie doszło tylko wyjście (także wynik `--json`) → kod polecenia (0), zero
   śladu stosu, bez `ostatni-blad.json`; potok zamknięty W TRAKCIE polecenia → 141 (`KOD_ZAMKNIETEGO_POTOKU`).
Tylko atrapy: żaden prawdziwy klient, żaden pęk kluczy.
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402

SPRAWA = {"id": "5e000000-0000-4000-8000-000000000000", "ticket_prefix": "ABC", "ticket_number": 1601}
SUFIT = 200          # stand-in sufitu odczytu SF na trasie jednego wpisu (na PROD 2000)


def _uid(i: int) -> str:
    return f"{i:08x}-1111-4000-8000-{i:012x}"


WPISY = [{"id": _uid(i), "content": f"wpis {i}", "author_name": "Ktoś", "created_at": "2026-12-30T14:43:00Z",
          "entry_type": "note", "visibility": "team", "attachments": []} for i in range(450)]
CEL = 420
WPISY[CEL]["content"] = "Czujka szarży 1.8.0: ZIELONA dopiero z łatką"
WPISY[CEL]["attachments"] = [{"id": "a7a7a7a7-0000-4000-8000-000000000001", "original_filename": "latka.patch"}]


class Atrapa:
    def __init__(self):
        self.strony: list[int] = []
        self.pojedyncze: list[str] = []

    def wpisy_sprawy(self, _sprawa, *, limit=100, offset=0):
        self.strony.append(offset)
        return {"pozycje": json.loads(json.dumps(WPISY[offset:offset + limit]))}

    def os_obiektu(self, *_a, **_k):                               # oś (id bloków) — tu bez bloków
        return {"entries": []}

    def wpis_sprawy(self, _sprawa, wpis_id):
        self.pojedyncze.append(wpis_id)
        for i, w in enumerate(WPISY[:SUFIT]):
            if w["id"] == wpis_id:
                return json.loads(json.dumps(w))
        raise BladAPI("Nie ma takiego wpisu w tej sprawie", kod=404)


def _wpis(klient, wskazanie, *, json_=False):
    args = SimpleNamespace(sprawa="ABC-1601", wpis=wskazanie, json=json_, org=None)
    wyj, bl = io.StringIO(), io.StringIO()
    with mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=(SPRAWA, "")), \
            contextlib.redirect_stdout(wyj), contextlib.redirect_stderr(bl):
        kod = cli._sprawa_jeden_wpis(klient, args)
    return kod, wyj.getvalue(), bl.getvalue()


class WpisPoza200(unittest.TestCase):
    def test_skrot_z_trzeciej_strony_z_zalacznikiem(self):
        k = Atrapa()
        kod, wyj, bl = _wpis(k, _uid(CEL)[:8])
        self.assertEqual(kod, 0, bl)
        self.assertIn("Czujka szarży 1.8.0: ZIELONA dopiero z łatką", wyj)
        self.assertIn("a7a7a7a7-0000-4000-8000-000000000001  latka.patch", wyj)
        self.assertIn("sf-kit zalacznik <id>", wyj)
        self.assertIn("biorę go z dziennika", bl)
        self.assertEqual(k.strony, [0, 200, 400])                 # kolejne strony, każda raz
        self.assertEqual(k.pojedyncze, [_uid(CEL)])

    def test_pelne_id_i_json(self):
        k = Atrapa()
        kod, wyj, _ = _wpis(k, _uid(CEL), json_=True)
        self.assertEqual(kod, 0)
        dane = json.loads(wyj)
        self.assertEqual(dane["id"], _uid(CEL))
        self.assertEqual(dane["attachments"][0]["id"], "a7a7a7a7-0000-4000-8000-000000000001")

    def test_pierwsza_strona_zwykla_trasa(self):
        k = Atrapa()
        kod, wyj, bl = _wpis(k, _uid(7))
        self.assertEqual(kod, 0)
        self.assertIn("wpis 7", wyj)
        self.assertNotIn("z dziennika", bl)
        self.assertEqual(k.strony, [])                            # pełne id + trasa odpowiada = bez dziennika

    def test_brak_w_zadnej_stronie(self):
        k = Atrapa()
        kod, wyj, bl = _wpis(k, "ffffffff")
        self.assertEqual(kod, 1)
        self.assertIn("nie ma wpisu zaczynającego się od „ffffffff”", bl)
        self.assertEqual(wyj, "")


class _ZamknietyPotok(io.StringIO):
    """stdout, który od pierwszego zapisu (albo opróżnienia) zachowuje się jak potok zamknięty przez `head`."""
    def __init__(self, *, od_flush=False):
        super().__init__()
        self.od_flush = od_flush

    def write(self, s):
        if not self.od_flush:
            raise BrokenPipeError(32, "Broken pipe")
        return super().write(s)

    def flush(self):
        self.oproznien = getattr(self, "oproznien", 0) + 1
        if self.od_flush:
            raise BrokenPipeError(32, "Broken pipe")


class ZamknietyPotok(unittest.TestCase):
    def _main(self, argv, stdout, funkcja):
        bl = io.StringIO()
        parser = cli.zbuduj_parser()
        sub = next(a for a in parser._actions if hasattr(a, "choices") and isinstance(a.choices, dict))
        sub.choices["whoami"].set_defaults(funkcja=funkcja)
        # katalog agenta JEST — więc błąd Kita zostałby zapisany; zamknięty potok nie może go zapisać
        with mock.patch.object(cli, "zbuduj_parser", return_value=parser), \
                mock.patch.object(cli, "_katalog_agenta", return_value=Path("/nieistniejacy/agent")), \
                mock.patch.object(cli.uwagi, "zapisz_blad") as zapis, \
                mock.patch.object(cli, "_wycisz_zamkniety_stdout") as wycisz, \
                mock.patch.object(sys, "stdout", stdout), contextlib.redirect_stderr(bl):
            kod = cli.main(argv)
            self.assertIs(sys.stderr, bl)                       # stderr przywrócony (lustro Kita zdjęte)
        self.wycisz = wycisz
        return kod, bl.getvalue(), zapis

    def test_w_trakcie_polecenia_141(self):
        def pisze(_args):
            print("x" * 100)
            return 0
        kod, bl, zapis = self._main(["whoami"], _ZamknietyPotok(), pisze)
        self.assertEqual(kod, cli.KOD_ZAMKNIETEGO_POTOKU)
        self.assertEqual(kod, 141)
        self.assertNotIn("Traceback", bl)
        self.assertNotIn("BrokenPipeError", bl)
        zapis.assert_not_called()
        self.wycisz.assert_called_once()

    def test_skonczone_tylko_oproznienie_kod_polecenia(self):
        for wlasny in (0, 3):
            with self.subTest(kod=wlasny):
                def pisze(_args, k=wlasny):
                    print("wynik")
                    return k
                wyj = _ZamknietyPotok(od_flush=True)
                kod, bl, _ = self._main(["whoami"], wyj, pisze)
                self.assertEqual(kod, wlasny)
                self.assertNotIn("BrokenPipeError", bl)
                self.assertGreaterEqual(getattr(wyj, "oproznien", 0), 1)   # `main` opróżnia sam, nie zostawia tego
                self.wycisz.assert_called_once()                            # na wyjście interpretera (kod 120)

    def test_json_po_poleceniu_kod_polecenia(self):
        """`--json`: wynik wychodzi po poleceniu (bufor Kita) — polecenie skończone, więc jego kod, nie 141."""
        def pisze(_args):
            print(json.dumps({"ok": True, "duzo": "y" * 5000}))
            return 0
        kod, bl, zapis = self._main(["whoami", "--json"], _ZamknietyPotok(), pisze)
        self.assertEqual(kod, 0)
        self.assertNotIn("Traceback", bl)
        zapis.assert_not_called()

    def test_wyciszenie_bez_deskryptora(self):
        with mock.patch.object(sys, "stdout", io.StringIO()):
            cli._wycisz_zamkniety_stdout()                        # StringIO bez fileno — bez wyjątku


if __name__ == "__main__":
    unittest.main()

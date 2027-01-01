"""ADVERTPR-1831: `sprawa <X> --wszystkie` na sprawie powyżej sufitu odczytu SF — luka nazwana, `--wpis` z osi.

v1.0.0 (01.01.2027) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
═════════════
Atrapa sprawy: 3000 wpisów (jeden na minutę od 10.12), SF oddaje odczytem okno = 20 najstarszych + 2000 najnowszych
(`razem` 3000, `w_oknie` 2020, `obcieto`, `okno_od`) — środek (980 wpisów) poza odczytem, jak ADVERTPR-1601 01.01.2027.
1. `uzupelnij_dziennik`: `dziennik_okno` z liczbą brakujących (980), `okno_od`; wpisy karty spoza okna nie przepadają;
   bez `obcieto` — zachowanie jak dotąd (pełny dziennik, brak `dziennik_okno`).
2. `zdanie_o_luce`: liczby, `okno_od` i odesłanie do `os … --wszystkie`; brak luki = `None`.
3. `polecenie_sprawa --wszystkie`: na stderr zdanie o luce zamiast „resztę Kit dociągnął”; w `--json` pole `dziennik_okno`.
4. `--wpis <prefiks>` wpisu ze środka: SF 404 pojedynczo i brak w dzienniku → pozycja z osi po `native_entry_id`,
   `tresc_z_osi: true` i uwaga o ucięciu na stderr; id bloku też działa; wpis usunięty na osi — nadal „nie ma wpisu”;
   500 przy odczycie pojedynczym nie jest chowane.
"""
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, kontekst, wpisy  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402

SPRAWA = "23bc100f-0000-4000-8000-000000001831"
ILE, STARSZE, NAJNOWSZE = 3000, 20, 2000
START = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def _id(i: int) -> str:
    return f"{i:08x}-aaaa-4bbb-8ccc-{i:012x}"


def _blok(i: int) -> str:
    return f"b{i:07x}-dddd-4eee-8fff-{i:012x}"


WPISY = [{"id": _id(i), "content": f"wpis {i} " + "x" * 600, "author_name": "api:watcher@example.com",
          "entry_type": "note", "visibility": "team",
          "created_at": (START + timedelta(minutes=i)).isoformat().replace("+00:00", "Z")} for i in range(ILE)]
OKNO = WPISY[:STARSZE] + WPISY[-NAJNOWSZE:]
OKNO_OD = WPISY[-NAJNOWSZE]["created_at"]
SRODEK = 500                                    # poza oknem (okno: 0–19 i 1000–2999)


def _klient(*, obcieto=True, karta_wpisy=None, kod_pojedynczy=404, usuniety=False):
    k = mock.Mock()
    zrodlo = OKNO if obcieto else WPISY

    def wpisy_sprawy(ticket_id, *, limit=100, offset=0):
        odp = {"pozycje": zrodlo[offset:offset + limit], "razem": ILE, "limit": limit, "offset": offset}
        if obcieto:
            odp.update(w_oknie=len(OKNO), obcieto=True, okno_od=OKNO_OD)
        return odp

    k.wpisy_sprawy.side_effect = wpisy_sprawy
    znane = {w["id"]: w for w in zrodlo}

    def wpis_sprawy(ticket_id, wpis_id):
        if wpis_id in znane:
            return znane[wpis_id]
        raise BladAPI("nie ma takiego obiektu", kod=kod_pojedynczy)

    k.wpis_sprawy.side_effect = wpis_sprawy
    os_ = [{"typ": "blok", "id": _blok(i), "native_entry_id": w["id"], "kind": "note", "content": w["content"][:400],
            "author_label": w["author_name"], "occurred_at": w["created_at"], "visibility": "team",
            "zalaczniki": [], "is_deleted": usuniety and i == SRODEK} for i, w in enumerate(WPISY)]
    k.os_obiektu.return_value = {"entries": os_, "next_cursor": None}
    k.skrzynka.return_value = {"wiadomosci": []}
    k.karta_wpisy = karta_wpisy
    return k


def _karta(wpisy_karty=None):
    return {"id": SPRAWA, "ticket_prefix": "ADVERTPR", "ticket_number": 1831, "title": "atrapa",
            "entries": list(wpisy_karty if wpisy_karty is not None else OKNO[:200])}


class TestUzupelnijDziennik(unittest.TestCase):
    def test_luka_policzona(self):
        karta = _karta()
        razem = kontekst.uzupelnij_dziennik(_klient(), karta)
        self.assertEqual(razem, ILE)
        okno = karta["dziennik_okno"]
        self.assertEqual((okno["razem"], okno["oddane"], okno["brakuje"]), (ILE, len(OKNO), ILE - len(OKNO)))
        self.assertEqual(okno["okno_od"], OKNO_OD)
        self.assertEqual(len(karta["entries"]), len(OKNO))

    def test_wpisy_karty_spoza_okna_zostaja(self):
        karta = _karta(WPISY[:200])               # karta z 200 najstarszymi (180 spoza okna)
        kontekst.uzupelnij_dziennik(_klient(), karta)
        ids = [w["id"] for w in karta["entries"]]
        self.assertEqual(len(ids), len(set(ids)), "bez dubli")
        self.assertEqual(len(ids), len(OKNO) + 180)
        self.assertEqual(karta["dziennik_okno"]["brakuje"], ILE - len(OKNO) - 180)
        self.assertEqual(ids, sorted(ids, key=lambda i: int(i[:8], 16)), "chronologicznie")

    def test_bez_obciecia_jak_dotad(self):
        karta = _karta(WPISY[:200])
        self.assertEqual(kontekst.uzupelnij_dziennik(_klient(obcieto=False), karta), ILE)
        self.assertEqual(len(karta["entries"]), ILE)
        self.assertNotIn("dziennik_okno", karta)
        self.assertIsNone(kontekst.zdanie_o_luce(karta, "ADVERTPR-1831"))

    def test_zdanie(self):
        karta = _karta()
        kontekst.uzupelnij_dziennik(_klient(), karta)
        zdanie = kontekst.zdanie_o_luce(karta, "ADVERTPR-1831")
        self.assertIn(f"brakuje {ILE - len(OKNO)} wpisów", zdanie)
        self.assertIn(f"sprawa ma {ILE} wpisów", zdanie)
        self.assertIn("sf-kit os ADVERTPR-1831 --wszystkie", zdanie)
        self.assertIn(OKNO_OD[:10], zdanie)


class TestPolecenieSprawa(unittest.TestCase):
    def _wolaj(self, json_=False):
        k = _klient()
        args = cli.zbuduj_parser().parse_args(["sprawa", "ADVERTPR-1831", "--wszystkie"] + (["--json"] if json_ else []))
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "_klient", return_value=k), \
                mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                mock.patch.object(cli, "_sprawa_dla_zapisu", return_value=({"id": SPRAWA}, None)), \
                mock.patch.object(kontekst, "karta", return_value=_karta()), \
                redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_sprawa(args)
        return kod, out.getvalue(), err.getvalue()

    def test_json_i_zdanie_na_stderr(self):
        kod, out, err = self._wolaj(json_=True)
        self.assertEqual(kod, 0, err)
        self.assertIn("brakuje", err)
        self.assertNotIn("resztę Kit dociągnął", err)
        self.assertEqual(json.loads(out)["dziennik_okno"]["brakuje"], ILE - len(OKNO))


class TestWpisZOsi(unittest.TestCase):
    def _wpis(self, k, wskazanie):
        err = io.StringIO()
        with redirect_stderr(err):
            wynik = cli._wpis_albo_blok(k, SPRAWA, wskazanie)
        return wynik, err.getvalue()

    def test_wpis_ze_srodka_po_prefiksie(self):
        (wid, wpis), err = self._wpis(_klient(), _id(SRODEK)[:8])
        self.assertEqual(wid, _id(SRODEK))
        self.assertTrue(wpis["tresc_z_osi"])
        self.assertEqual(wpis["content"], WPISY[SRODEK]["content"][:400])
        self.assertEqual(wpis["created_at"], WPISY[SRODEK]["created_at"])
        self.assertIn("400 znaków", err)

    def test_id_bloku_tez(self):
        (wid, wpis), _ = self._wpis(_klient(), _blok(SRODEK)[:8])
        self.assertEqual(wid, _id(SRODEK))

    def test_wpis_z_okna_pelny(self):
        (wid, wpis), err = self._wpis(_klient(), _id(ILE - 5)[:8])
        self.assertNotIn("tresc_z_osi", wpis)
        self.assertEqual(len(wpis["content"]), len(WPISY[ILE - 5]["content"]))

    def test_usuniety_na_osi_nadal_brak(self):
        with self.assertRaises((wpisy.BrakWpisu, BladAPI)):
            self._wpis(_klient(usuniety=True), _id(SRODEK)[:8])

    def test_500_nie_chowane(self):
        with self.assertRaises(BladAPI) as c:
            self._wpis(_klient(kod_pojedynczy=500), _id(SRODEK)[:8])
        self.assertEqual(c.exception.kod, 500)


if __name__ == "__main__":
    unittest.main()

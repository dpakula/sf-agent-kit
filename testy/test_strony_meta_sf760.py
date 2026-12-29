"""SF-760 cz. 2 (uwaga dariusza): `sf-kit strony <serwis> meta <podstrona> --tytul … --opis …`.

v1.0.0 (26.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. `PATCH /sites/{s}/pages/{p}` z `If-Match` = etag z odczytu; SF ZASTĘPUJE `meta` w całości (`service.zmien_page`
   → `setattr`), więc Kit wysyła PEŁNY słownik z odczytu z podmienionym `meta.opis` — inne klucze (`noindex`,
   `og_title`, pola typu) zostają.
2. `--opis ""` usuwa klucz; tytuł pusty / > 300 = odmowa bez żądania; nic do zmiany = zero zapisów.
3. Bez `--tytul` i `--opis` albo bez podstrony = kod 2 bez żądania; `--sucho` = zero zapisów.
4. 409 = „ktoś zmienił w międzyczasie”, zero nadpisania; po zapisie odczyt skutku (rozjazd = kod 3).
5. Bez `--sprawa` (strona w sieci zmienia się dopiero przy wydaniu — jak `tresc`).
"""
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, strony_modul as sm  # noqa: E402
from sf_kit.api import BladAPI, Klient  # noqa: E402

SERWIS = {"id": "s-1", "slug": "przykladsalonik", "domena": "przykladsalonik.pl", "nazwa": "Przykład"}
STRONA = {"id": "p-1", "sciezka": "/oferta/", "slug": "oferta", "tytul": "Oferta", "etag": "W/\"e1\"",
          "meta": {"opis": "Stary opis", "noindex": False, "og_title": "OG Oferta"}}


class SF:
    def __init__(self, blad=None, po=None):
        self.zapisy, self.blad, self.po, self.zapisane = [], blad, po, None

    def strony(self):
        return [SERWIS]

    def odczyt_serwisu(self, sid, pod=None):
        if pod and pod.startswith("pages?"):
            return [STRONA]
        if pod == "pages/p-1":
            if self.zapisane is not None:
                return self.po if self.po is not None else self.zapisane
            return dict(STRONA, meta=dict(STRONA["meta"]))
        return {}

    def zmien_meta_strony(self, sid, pid, cialo, *, etag=None):
        self.zapisy.append((sid, pid, cialo, etag))
        if self.blad:
            raise self.blad
        nowa = dict(STRONA, meta=dict(STRONA["meta"]))
        nowa.update(cialo)
        self.zapisane = nowa
        return nowa


def _uruchom(argv, sf=None):
    sf = sf or SF()
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
            mock.patch.object(cli, "_klient_i_organizacja", return_value=(sf, SimpleNamespace(slug="moja-org"))), \
            redirect_stdout(out), redirect_stderr(err):
        args = cli.zbuduj_parser().parse_args(["--org", "moja-org", "strony", "przykladsalonik", "meta", *argv])
        kod = args.funkcja(args)
    return kod, out.getvalue(), err.getvalue(), sf


class TestCialo(unittest.TestCase):
    def test_opis_scala_meta_i_zostawia_inne_klucze(self):
        cialo, linie = sm.cialo_meta(STRONA, tytul=None, opis="Nowy opis")
        self.assertEqual(cialo, {"meta": {"opis": "Nowy opis", "noindex": False, "og_title": "OG Oferta"}})
        self.assertIn("„Stary opis” → „Nowy opis”", linie[0])

    def test_pusty_opis_usuwa_klucz(self):
        cialo, _ = sm.cialo_meta(STRONA, tytul=None, opis="")
        self.assertEqual(cialo["meta"], {"noindex": False, "og_title": "OG Oferta"})

    def test_bez_zmian_puste_cialo(self):
        self.assertEqual(sm.cialo_meta(STRONA, tytul="Oferta", opis="Stary opis")[0], {})

    def test_tytul_pusty_i_za_dlugi(self):
        for t in ("  ", "x" * 301):
            with self.assertRaises(sm.ZleWejscie):
                sm.cialo_meta(STRONA, tytul=t, opis=None)

    def test_dlugi_opis_ostrzega(self):
        _, linie = sm.cialo_meta(STRONA, tytul=None, opis="o" * 170)
        self.assertTrue(any("170 znaków" in l for l in linie))

    def test_0_25_43_brak_pola_meta_odmowa(self):
        bez_meta = {k: v for k, v in STRONA.items() if k != "meta"}
        with self.assertRaises(sm.ZleWejscie) as ctx:
            sm.cialo_meta(bez_meta, tytul=None, opis="X")
        self.assertIn("nie oddał pola `meta`", str(ctx.exception))
        self.assertEqual(sm.cialo_meta(bez_meta, tytul="Nowy", opis=None)[0], {"tytul": "Nowy"})

    def test_api_patch_z_if_match(self):
        k = Klient(baza="https://sf.example", klucz="K")
        with mock.patch.object(k, "_wywolaj", return_value={}) as w:
            k.zmien_meta_strony("s-1", "p-1", {"tytul": "T"}, etag="W/\"e1\"")
        w.assert_called_once_with("PATCH", "sites/s-1/pages/p-1", cialo={"tytul": "T"},
                                  dodatkowe={"If-Match": "W/\"e1\""})


class TestPolecenie(unittest.TestCase):
    def test_zapis_tytul_i_opis_z_etagiem(self):
        kod, out, err, sf = _uruchom(["/oferta/", "--tytul", "Oferta Przykład", "--opis", "Nowe auta w Przykładowie"])
        self.assertEqual(kod, 0, err)
        (sid, pid, cialo, etag), = sf.zapisy
        self.assertEqual((sid, pid, etag), ("s-1", "p-1", "W/\"e1\""))
        self.assertEqual(cialo["tytul"], "Oferta Przykład")
        self.assertEqual(cialo["meta"], {"opis": "Nowe auta w Przykładowie", "noindex": False, "og_title": "OG Oferta"})
        self.assertIn("W sieci po najbliższym wydaniu", out)

    def test_sucho_i_bez_zmian_zero_zapisow(self):
        for argv, fraza in ((["/oferta/", "--opis", "X", "--sucho"], "Na sucho"),
                            (["/oferta/", "--tytul", "Oferta"], "Bez zmian")):
            kod, out, _, sf = _uruchom(argv)
            self.assertEqual((kod, sf.zapisy), (0, []), argv)
            self.assertIn(fraza, out)

    def test_zle_wejscie_bez_zadania(self):
        for argv, fraza in ((["/oferta/"], "podaj --tytul"), (["--opis", "X"], "potrzebuje podstrony")):
            sf = SF()
            with mock.patch.object(sf, "strony", side_effect=AssertionError("żądanie przy złym wejściu")):
                kod, _, err, _ = _uruchom(argv, sf)
            self.assertEqual(kod, 2, argv)
            self.assertIn(fraza, err)

    def test_409_bez_nadpisania(self):
        kod, _, err, _ = _uruchom(["/oferta/", "--opis", "X"], SF(blad=BladAPI("409", kod=409)))
        self.assertEqual(kod, 1)
        self.assertIn("Ktoś zmienił tę stronę w międzyczasie (409)", err)

    def test_rozjazd_po_zapisie_kod_3(self):
        kod, _, err, _ = _uruchom(["/oferta/", "--opis", "X"], SF(po=dict(STRONA)))
        self.assertEqual(kod, 3)
        self.assertIn("nie pokazuje nowej wartości: opis", err)


if __name__ == "__main__":
    unittest.main()

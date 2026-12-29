"""`sf-kit zadania-org` — zadania całej Organizacji bez wymuszonego `assignee_kind=agent` (zadanie kit-sf-kit-zadania-org).

v1.0.0 (26.12.2026) - APro Agents / ireneusz-localhost · PROD 26.12: decide/human/queued+in_progress = 15 z 15; bez --kto
249 (agent 219, human 15, bez wykonawcy 15).
"""
import io
import json
import sys
import unittest
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli  # noqa: E402
from sf_kit.api import BladAPI, Klient  # noqa: E402


def _q(sciezka):
    return urllib.parse.parse_qs(sciezka.split("?", 1)[1])


class TestZapytanie(unittest.TestCase):
    def _klient(self, odp):
        k = Klient(baza="https://sf.test", klucz="x" * 20, organizacja="o")
        k.sciezki = []
        k._wywolaj = lambda m, s, **kw: (k.sciezki.append(s), odp)[1]
        return k

    def test_bez_kto_brak_assignee_kind(self):
        k = self._klient({"items": [], "total": 0})
        k.zadania_org(statusy=["queued", "in_progress"])
        q = _q(k.sciezki[0])
        self.assertNotIn("assignee_kind", q)
        self.assertEqual(q["status"], ["queued", "in_progress"])

    def test_wszystkie_filtry(self):
        k = self._klient({"items": [], "total": 0})
        k.zadania_org(kind="decide", assignee_kind="human", statusy=["queued"], ticket_id="t1", q="GO")
        q = _q(k.sciezki[0])
        self.assertEqual((q["kind"], q["assignee_kind"], q["ticket_id"], q["q"]), (["decide"], ["human"], ["t1"], ["GO"]))

    def test_regresja_kolejka_wykonawcy_nadal_agent(self):
        k = self._klient({"items": [], "total": 0})
        k.zadania(status="queued", slug="x")
        k.szukaj_zadan(statusy=["queued"], agent_slug="x")
        self.assertTrue(all(_q(s)["assignee_kind"] == ["agent"] for s in k.sciezki))


class TestPolecenie(unittest.TestCase):
    def _uruchom(self, strony, **flagi):
        kl = mock.Mock()
        kl.zadania_org.side_effect = strony if isinstance(strony, list) else None
        if isinstance(strony, Exception):
            kl.zadania_org.side_effect = strony
        args = SimpleNamespace(**{"kind": None, "kto": None, "status": None, "sprawa": None, "q": None, "json": False,
                                  "org": None, **flagi})
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace()), \
                mock.patch.object(cli, "_klient_i_organizacja", return_value=(kl, SimpleNamespace(slug="advertpro-co"))), \
                redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_zadania_org(args)
        return kod, out.getvalue(), err.getvalue(), kl

    DEC = {"id": "1", "kind": "decide", "status": "queued", "assignee_name": "Damian Pakuła", "assignee_kind": "human",
           "title": "Decyzja #3254: GO", "ticket_ref": "ADVERTPR-1601", "decyzja": {"numer": 3254, "status": "open"}}
    DO = {"id": "2", "kind": "do", "status": "queued", "assignee_name": "ireneusz", "assignee_kind": "agent", "title": "Praca"}

    def test_wiersze_decide_i_do(self):
        kod, out, _, kl = self._uruchom([{"items": [self.DEC, self.DO, {**self.DEC, "id": "3", "decyzja": None}],
                                          "total": 3, "counts": {"queued": 3}}], kind=None, status="queued")
        self.assertEqual(kod, 0)
        self.assertIn("blok #3254  open", out)
        self.assertIn("(bez bloku)", out)
        self.assertIn("liczniki serwera: queued 3", out)
        self.assertIsNone(kl.zadania_org.call_args.kwargs["assignee_kind"])

    def test_stronicowanie_i_zmiana_total_kod_3(self):
        s1 = {"items": [{"id": str(i)} for i in range(200)], "total": 250, "counts": {}}
        s2 = {"items": [{"id": str(i)} for i in range(200, 251)], "total": 251, "counts": {}}
        kod, _, err, kl = self._uruchom([s1, s2])
        self.assertEqual(kod, 3)
        self.assertIn("lista zmieniła się", err)
        self.assertEqual(kl.zadania_org.call_args_list[1].kwargs["offset"], 200)

    def test_zmiana_samego_total_tez_kod_3(self):
        s1 = {"items": [{"id": str(i)} for i in range(200)], "total": 250, "counts": {}}
        s2 = {"items": [{"id": str(i)} for i in range(200, 250)], "total": 251, "counts": {}}
        self.assertEqual(self._uruchom([s1, s2])[0], 3)

    def test_dwie_strony_komplet(self):
        s1 = {"items": [{"id": str(i)} for i in range(200)], "total": 230, "counts": {}}
        s2 = {"items": [{"id": str(i)} for i in range(200, 230)], "total": 230, "counts": {}}
        kod, out, _, _ = self._uruchom([s1, s2], json=True)
        d = json.loads(out)
        self.assertEqual((kod, d["razem"], d["kompletne"], len(d["zadania"])), (0, 230, True, 230))

    def test_pusto_kod_0(self):
        self.assertEqual(self._uruchom([{"items": [], "total": 0, "counts": {}}])[0], 0)

    def test_zle_argumenty_kod_2_bez_zapytania(self):
        for flagi in ({"kind": "decyzja"}, {"kto": "ludzie"}, {"status": "queued,otwarte"}):
            with self.subTest(flagi=flagi):
                kod, _, err, kl = self._uruchom([], **flagi)
                self.assertEqual(kod, 2)
                self.assertIn("dozwolone", err)
                kl.zadania_org.assert_not_called()

    def test_blad_sf_kod_1(self):
        self.assertEqual(self._uruchom(BladAPI("500", kod=500))[0], 1)


if __name__ == "__main__":
    unittest.main()

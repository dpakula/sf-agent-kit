"""`--json` = zawsze JSON na stdout (po 0.25.77): błąd też ma kształt, notki nie psują wyniku.

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

CZEGO PILNUJĘ
1. Błąd przy `--json` (argparse, polecenie kończące się kodem ≠ 0 bez wyjścia, BladAPI, którego polecenie nie obsłużyło)
   → na stdout DOKŁADNIE jeden obiekt `{"ok": false, "kod", "blad", "http"}`; kod wyjścia bez zmian; komunikat na stderr.
   Bez `--json` nic się nie zmienia (brak JSON-u, BladAPI dalej leci jako wyjątek).
2. Polecenie, które samo wypisało JSON błędu (`nawyki.blad`), nie dostaje drugiego obiektu; `nawyki.blad` ma `http`.
3. Tekst wypisany na stdout obok JSON-u (przed albo za) trafia na stderr — na stdout zostaje sam JSON.
4. `--json` w `tasks`, `zadanie`, `whoami`, `kolejka`: tekst dla człowieka na stderr, na stdout `{"ok": true, …}`.
"""
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import api, cli, nawyki  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402


def _main(argv, funkcja=None, nazwa="_tasks_tekst"):
    """`cli.main(argv)` bez prawdziwej konfiguracji i SF; `funkcja` podmienia treść polecenia. → (kod, stdout, stderr)."""
    wy, bl = io.StringIO(), io.StringIO()
    latki = [mock.patch.object(cli.konfiguracja, "wczytaj_jesli_jest", return_value=None),
             mock.patch.object(cli, "_katalog_agenta", return_value=None),
             mock.patch.object(cli, "_klucz_po_cichu", return_value=None)]
    if funkcja is not None:
        latki.append(mock.patch.object(cli, nazwa, funkcja))
    with contextlib.ExitStack() as st:
        for l in latki:
            st.enter_context(l)
        st.enter_context(contextlib.redirect_stdout(wy))
        st.enter_context(contextlib.redirect_stderr(bl))
        try:
            kod = cli.main(argv)
        except SystemExit as e:
            kod = e.code
    return kod, wy.getvalue(), bl.getvalue()


def _jeden_json(tekst: str) -> dict:
    obiekty = [l for l in tekst.splitlines() if l.strip()]
    dane = json.loads(tekst)            # całość musi być JSON-em (jeden obiekt)
    assert isinstance(dane, dict), dane
    return dane


class TestBladJakoJson(unittest.TestCase):
    def test_argparse_z_json(self):
        kod, wy, bl = _main(["sprawa", "--json"])
        self.assertEqual(kod, 2)
        d = _jeden_json(wy)
        self.assertEqual((d["ok"], d["kod"], d["http"]), (False, 2, None))
        self.assertIn("required: sprawa", d["blad"])
        self.assertIn("required: sprawa", bl)

    def test_argparse_bez_json_bez_zmian(self):
        kod, wy, _bl = _main(["sprawa"])
        self.assertEqual((kod, wy), (2, ""))

    def test_kod_niezerowy_bez_wyjscia_daje_json_z_ostatnim_komunikatem(self):
        def tasks(args, zbior):
            print("pierwsza linia", file=sys.stderr)
            print("Nie udało się pobrać zadań: serwer odmówił", file=sys.stderr)
            return 3
        kod, wy, bl = _main(["tasks", "--json"], tasks)
        self.assertEqual(kod, 3)
        d = _jeden_json(wy)
        self.assertEqual((d["ok"], d["kod"]), (False, 3))
        self.assertIn("Nie udało się pobrać zadań", d["blad"])
        self.assertIn("serwer odmówił", bl)

    def test_http_z_ostatniej_odmowy_sf(self):
        def tasks(args, zbior):
            blad = api.Klient._na_wyjatek(403, "GET", "tasks", '{"detail":"API key lacks permission: tasks:read"}')
            print(f"Nie udało się pobrać zadań: {blad}", file=sys.stderr)
            return 1
        kod, wy, _ = _main(["tasks", "--json"], tasks)
        self.assertEqual(_jeden_json(wy)["http"], 403)

    def test_blad_api_bez_obslugi(self):
        def tasks(args, zbior):
            raise api.Klient._na_wyjatek(404, "GET", "tasks/x", '{"detail":"Nie ma"}')
        kod, wy, bl = _main(["tasks", "--json"], tasks)
        d = _jeden_json(wy)
        self.assertEqual((kod, d["kod"], d["http"]), (1, 1, 404))
        with self.assertRaises(BladAPI):              # bez --json: jak dotąd wyjątek
            with mock.patch.object(cli.konfiguracja, "wczytaj_jesli_jest", return_value=None), \
                    mock.patch.object(cli, "_katalog_agenta", return_value=None), \
                    mock.patch.object(cli, "_tasks_tekst", tasks), contextlib.redirect_stderr(io.StringIO()):
                cli.main(["tasks"])

    def test_wlasny_json_bledu_bez_drugiego_obiektu(self):
        def tasks(args, zbior):
            return nawyki.blad(args, "coś nie tak", 2)
        kod, wy, _ = _main(["tasks", "--json"], tasks)
        d = _jeden_json(wy)                             # jeden obiekt, nie dwa
        self.assertEqual((kod, d["kod"], d["blad"]), (2, 2, "coś nie tak"))
        self.assertIn("http", d)

    def test_sukces_bez_zmian_a_bez_json_cisza(self):
        def tasks(args, zbior):
            return 3
        kod, wy, _ = _main(["tasks"], tasks)
        self.assertEqual((kod, wy), (3, ""))


class TestTylkoJsonNaStdout(unittest.TestCase):
    def test_notka_przed_i_za_wynikiem_idzie_na_stderr(self):
        def tasks(args, zbior):
            print("(sprawa ma 900 wpisów — dociągam z dziennika)")
            print(json.dumps({"ok": True, "x": 1}, indent=2))
            print("koniec")
            return 0
        with mock.patch.object(cli, "_tekst_albo_json", lambda a, f, u: f(a, {})):
            kod, wy, bl = _main(["tasks", "--json"], tasks)
        self.assertEqual(kod, 0)
        self.assertEqual(_jeden_json(wy), {"ok": True, "x": 1})
        self.assertIn("dociągam z dziennika", bl)
        self.assertIn("koniec", bl)

    def test_rozdziel(self):
        r = cli._rozdziel_json
        self.assertEqual(r('{"a": 1}\n'), ('{"a": 1}\n', ""))
        self.assertEqual(r('{"a": 1}\n{"b": 2}\n'), ('{"a": 1}\n{"b": 2}\n', ""))   # linie JSON bez zmian
        self.assertEqual(r('notka\n[1, 2]\n'), ("[1, 2]\n", "notka"))
        self.assertEqual(r('{"a": 1}\nogon'), ('{"a": 1}\n', "ogon"))
        self.assertEqual(r("sam tekst\n"), ("sam tekst\n", ""))                   # nic nie ginie


class TestDziuryZBramki(unittest.TestCase):
    """Bramka 30.12: miejsca, w których przy `--json` na stdout nie było JSON-u albo był nie ten."""

    def test_notka_z_nawiasem_nie_wypiera_wyniku(self):
        for notka in ("[1] pierwszy krok gotowy", "[12.30] start", "{} puste", '["a"] i dalej'):
            with self.subTest(notka=notka):
                wynik, reszta = cli._rozdziel_json(notka + '\n{"ok": true, "wpis_id": "abc"}\n')
                self.assertEqual(json.loads(wynik), {"ok": True, "wpis_id": "abc"})
                self.assertIn(notka, reszta)

    def test_tekst_na_stdout_przy_bledzie_to_dalej_json(self):
        def polecenie(args):
            print("nie znalazłem sprawy")
            return 4
        with mock.patch.object(cli, "_uruchom", polecenie):
            kod, wy, bl = _main(["tasks", "--json"])
        d = _jeden_json(wy)
        self.assertEqual((kod, d["ok"], d["kod"]), (4, False, 4))
        self.assertIn("nie znalazłem sprawy", d["blad"])
        self.assertIn("nie znalazłem sprawy", bl)

    def test_wlasny_json_przy_kodzie_niezerowym_zostaje(self):
        def polecenie(args):
            print('{"gotowe": false, "powody": ["x"]}')
            return 3
        with mock.patch.object(cli, "_uruchom", polecenie):
            kod, wy, _ = _main(["tasks", "--json"])
        self.assertEqual((kod, _jeden_json(wy)), (3, {"gotowe": False, "powody": ["x"]}))

    def test_odmowa_przed_startem(self):
        argv = ["wpis", "ABC-1", "--tresc", "x", "--obietnica-do", "jutro", "--bez-obietnicy"]
        kod, wy, _ = _main(argv + ["--json"])
        self.assertEqual((kod, _jeden_json(wy)["kod"]), (2, 2))
        self.assertEqual(_main(argv)[1], "")

    def test_limit_czasu_oddaje_json_i_to_co_juz_wypisano(self):
        import subprocess
        skrypt = ("import sys, time; sys.path.insert(0, sys.argv[1]); from unittest import mock; from sf_kit import cli\n"
                  "def f(args):\n    print('{\"ok\": true, \"wpis_id\": \"abc123\"}'); time.sleep(30)\n"
                  "with mock.patch.object(cli, '_uruchom', f), mock.patch.object(cli, 'limit_polecenia', return_value=0.5), "
                  "mock.patch.object(cli.konfiguracja, 'wczytaj_jesli_jest', return_value=None), "
                  "mock.patch.object(cli, '_klucz_po_cichu', return_value=None):\n    cli.main(['tasks', '--json'])\n")
        r = subprocess.run([sys.executable, "-B", "-c", skrypt, str(Path(__file__).resolve().parents[1])],
                           capture_output=True, text=True, timeout=25, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 124, r.stderr)
        d = _jeden_json(r.stdout)
        self.assertEqual((d["ok"], d["kod"]), (False, 124))
        self.assertIn("abc123", r.stderr)


class TestNoweJson(unittest.TestCase):
    def test_cztery_polecenia_maja_json(self):
        for argv in (["tasks", "--json"], ["zadanie", "X", "--json"], ["whoami", "--json"], ["kolejka", "--json"]):
            with self.subTest(argv=argv):
                self.assertTrue(cli.zbuduj_parser().parse_args(argv).json)

    def test_tekst_albo_json(self):
        def f(args, zbior):
            print("dla człowieka")
            zbior["x"] = 7
            return 0
        wy, bl = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(wy), contextlib.redirect_stderr(bl):
            kod = cli._tekst_albo_json(SimpleNamespace(json=True), f, lambda zb: {"x": zb["x"]})
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(wy.getvalue()), {"ok": True, "x": 7})
        self.assertIn("dla człowieka", bl.getvalue())
        wy = io.StringIO()
        with contextlib.redirect_stdout(wy), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli._tekst_albo_json(SimpleNamespace(json=True), lambda a, z: 1, lambda z: {}), 1)
        self.assertEqual(wy.getvalue(), "")            # kod ≠ 0: JSON błędu dopisze _wykonaj_z_limitem
        # funkcja sama wypisała JSON (np. przez `nawyki`) i zwróciła 0 → jeden obiekt, bez drugiego od opakowania
        wy = io.StringIO()
        with contextlib.redirect_stdout(wy), contextlib.redirect_stderr(io.StringIO()):
            cli._tekst_albo_json(SimpleNamespace(json=True), lambda a, z: print('{"ok": true, "wlasny": 1}') or 0,
                                 lambda z: {"x": 1})
        self.assertEqual(json.loads(wy.getvalue()), {"ok": True, "wlasny": 1})

    def test_tasks_ksztalt(self):
        zad = [{"id": "z1", "external_id": "E1", "title": "T", "status": "queued", "ticket_ref": "ABC-1",
                "ticket_id": "t1", "body_md": "treść"}]
        k = mock.Mock()
        k.moje_zadania.side_effect = lambda **kw: zad if "status" not in kw else []
        wy = io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=SimpleNamespace(slug="ag")), \
                mock.patch.object(cli, "_klient", return_value=k), \
                contextlib.redirect_stdout(wy), contextlib.redirect_stderr(io.StringIO()):
            kod = cli.polecenie_tasks(SimpleNamespace(json=True, status=None, pelne=True))
        d = json.loads(wy.getvalue())
        self.assertEqual(kod, 0)
        self.assertEqual(d["agent"], "ag")
        self.assertEqual(d["zadania"][0]["external_id"], "E1")
        self.assertEqual(d["zadania"][0]["sprawa"], "ABC-1")
        self.assertEqual(d["zadania"][0]["tresc"], "treść")


if __name__ == "__main__":
    unittest.main()

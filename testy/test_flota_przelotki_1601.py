"""Kit: `sf-kit flota stan | wstan` — przelotki do skryptów floty (ADVERTPR-1601, zad. 432d76a2).

v1.0.0 (02.01.2027) - APro Agents / ireneusz-localhost

CZEGO PILNUJĄ
· bez zmiennej korzenia floty (`skrypty_floty.ZMIENNA_KORZENIA`, albo pustej) = komunikat „tylko na maszynie floty”, kod 2, NIC nie uruchomione;
· korzeń bez skryptu = kod 2, nic nie uruchomione;
· `stan` woła `python3 <korzeń>/scripts/flota/flota-stan.py` z tymi samymi opcjami (`--maszyna`, `--json`);
· `wstan` woła `bash <korzeń>/scripts/flota/flota-wstan-zdalnie.sh --maszyna M [--sucho] [agent…]`;
  `--maszyna` obowiązkowa (błąd użycia, nic nie uruchomione);
· kody wyjścia skryptu 1:1 (0, 3 = brak usługi, 4 = nieosiągalna, dowolny inny); stdout i stderr skryptu docierają;
· przy `--json` na stdout jest dokładnie jeden JSON: wynik skryptu, a gdy skrypt nic nie wypisał i skończył kodem ≠ 0 —
  JSON błędu Kita z komunikatem ze stderr skryptu.
Skrypty docelowe to ATRAPY w katalogu tymczasowym.

Uruchomienie: `python3 -m unittest testy.test_flota_przelotki_1601`
"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import cli, skrypty_floty  # noqa: E402

ZMIENNA = skrypty_floty.ZMIENNA_KORZENIA

ATRAPA_STAN = """import json, os, sys
open(os.environ["ATRAPA_SLAD"], "w").write(json.dumps(sys.argv[1:]))
if os.environ.get("ATRAPA_CICHO"):
    print("stan: brak rejestru", file=sys.stderr)
    sys.exit(int(os.environ.get("ATRAPA_KOD", "0")))
print(json.dumps({"maszyny": []}) if "--json" in sys.argv else "M1: 3/3 sesje")
sys.exit(int(os.environ.get("ATRAPA_KOD", "0")))
"""
ATRAPA_WSTAN = """printf '%s\\n' "$@" > "$ATRAPA_SLAD"
echo "wstan: $*"
[ "${ATRAPA_KOD:-0}" = 3 ] && echo "linia dla człowieka: bash flota-wstan.sh" >&2
exit "${ATRAPA_KOD:-0}"
"""


class PrzelotkiFloty(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.korzen = Path(self._tmp.name) / "repo"
        (self.korzen / "scripts" / "flota").mkdir(parents=True)
        (self.korzen / "scripts" / "flota" / "flota-stan.py").write_text(ATRAPA_STAN, encoding="utf-8")
        (self.korzen / "scripts" / "flota" / "flota-wstan-zdalnie.sh").write_text(ATRAPA_WSTAN, encoding="utf-8")
        self.slad = Path(self._tmp.name) / "slad"
        self.env = {ZMIENNA: str(self.korzen), "ATRAPA_SLAD": str(self.slad)}

    def tearDown(self):
        self._tmp.cleanup()

    def _uruchom(self, argv, **env):
        wyjscie, bledy = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {**self.env, **env}), redirect_stdout(wyjscie), redirect_stderr(bledy):
            try:
                kod = cli.main(argv)
            except SystemExit as koniec:
                kod = koniec.code
        return kod, wyjscie.getvalue(), bledy.getvalue()

    def _bez_korzenia(self, argv, wartosc):
        with mock.patch.object(skrypty_floty.subprocess, "run") as run:
            kod, out, err = self._uruchom(argv, **{ZMIENNA: wartosc})
        run.assert_not_called()
        return kod, out, err

    # ── poza flotą ──────────────────────────────────────────────────────────────────────────────────────────────
    def test_bez_korzenia_kod_2_i_nic_nie_uruchamia(self):
        for argv in (["flota", "stan"], ["flota", "wstan", "--maszyna", "M5"]):
            for wartosc in ("", "   "):
                kod, out, err = self._bez_korzenia(argv, wartosc)
                self.assertEqual(kod, 2, argv)
                self.assertIn("tylko na maszynie floty", err)
                self.assertFalse(self.slad.exists())

    def test_zmienna_nieustawiona(self):
        env = {k: v for k, v in os.environ.items() if k != ZMIENNA}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(skrypty_floty.subprocess, "run") as run, redirect_stderr(io.StringIO()) as err:
            kod = skrypty_floty.uruchom("stan", [])
        self.assertEqual(kod, 2)
        run.assert_not_called()
        self.assertIn(ZMIENNA, err.getvalue())

    def test_bez_korzenia_json_jeden_blad(self):
        kod, out, _ = self._bez_korzenia(["flota", "stan", "--json"], "")
        self.assertEqual(kod, 2)
        self.assertEqual(json.loads(out)["kod"], 2)

    def test_brak_skryptu_kod_2(self):
        (self.korzen / "scripts" / "flota" / "flota-stan.py").unlink()
        kod, _, err = self._uruchom(["flota", "stan"])
        self.assertEqual(kod, 2)
        self.assertIn("nie ma skryptu", err)
        self.assertFalse(self.slad.exists())

    # ── stan ────────────────────────────────────────────────────────────────────────────────────────────────────
    def test_stan_przekazuje_opcje_i_wyjscie(self):
        kod, out, _ = self._uruchom(["flota", "stan"])
        self.assertEqual((kod, out.strip()), (0, "M1: 3/3 sesje"))
        self.assertEqual(json.loads(self.slad.read_text()), [])
        kod, out, _ = self._uruchom(["flota", "stan", "--maszyna", "M5", "--json"])
        self.assertEqual(kod, 0)
        self.assertEqual(json.loads(out), {"maszyny": []})
        self.assertEqual(json.loads(self.slad.read_text()), ["--maszyna", "M5", "--json"])

    def test_stan_kod_1_do_1(self):
        for k in ("1", "4", "7"):
            kod, _, _ = self._uruchom(["flota", "stan"], ATRAPA_KOD=k)
            self.assertEqual(kod, int(k))

    def test_stan_json_cichy_blad_daje_jeden_json_kita(self):
        kod, out, err = self._uruchom(["flota", "stan", "--json"], ATRAPA_KOD="4", ATRAPA_CICHO="1")
        self.assertEqual(kod, 4)
        blad = json.loads(out)                            # dokładnie jeden dokument JSON
        self.assertEqual(blad["kod"], 4)
        self.assertIn("brak rejestru", blad["blad"])

    # ── wstan ───────────────────────────────────────────────────────────────────────────────────────────────────
    def test_wstan_argumenty_i_kody(self):
        kod, out, _ = self._uruchom(["flota", "wstan", "--maszyna", "M5", "agent-a", "agent-b"])
        self.assertEqual(kod, 0)
        self.assertEqual(self.slad.read_text().split(), ["--maszyna", "M5", "agent-a", "agent-b"])
        self.assertIn("wstan: --maszyna M5 agent-a agent-b", out)
        kod, _, _ = self._uruchom(["flota", "wstan", "--maszyna", "M5", "--sucho"])
        self.assertEqual(self.slad.read_text().split(), ["--maszyna", "M5", "--sucho"])
        kod, _, err = self._uruchom(["flota", "wstan", "--maszyna", "M5"], ATRAPA_KOD="3")
        self.assertEqual(kod, 3)
        self.assertIn("linia dla człowieka", err)
        kod, _, _ = self._uruchom(["flota", "wstan", "--maszyna", "M5"], ATRAPA_KOD="4")
        self.assertEqual(kod, 4)

    def test_wstan_bez_maszyny_blad_uzycia(self):
        with mock.patch.object(skrypty_floty.subprocess, "run") as run:
            kod, _, _ = self._uruchom(["flota", "wstan", "agent-a"])
        self.assertEqual(kod, 2)
        run.assert_not_called()

    def test_sygnal_jak_w_powloce(self):
        wynik = mock.Mock(returncode=-15, stdout=b"", stderr=b"")
        with mock.patch.object(skrypty_floty.subprocess, "run", return_value=wynik), \
                mock.patch.dict(os.environ, self.env):
            self.assertEqual(skrypty_floty.uruchom("stan", []), 143)


class PomocFloty(unittest.TestCase):
    def test_temat_w_agent_md(self):
        tekst = (Path(__file__).resolve().parents[1] / "AGENT.md").read_text(encoding="utf-8")
        from sf_kit import przeglad
        trafione = przeglad.temat(tekst, "Flota: stan i podnoszenie sesji")
        self.assertEqual(len(trafione), 1)
        tresc = trafione[0][1]
        for fraza in ("sf-kit flota stan", "sf-kit flota wstan", "tmux", "repozytorium floty", "kod 2"):
            self.assertIn(fraza, tresc)


if __name__ == "__main__":
    unittest.main()

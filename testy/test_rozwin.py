"""`uruchamianie/rozwin.sh` — instalacja wydanego Kita na maszynach, na atrapach ssh/scp/systemctl/pgrep (31.12.2026).

v1.0.0 (31.12.2026) - APro Agents / ireneusz-localhost

Atrapy w PATH: `ssh HOST bash -s` wykonuje skrypt lokalnie (HOST ignorowany), `scp PLIK HOST:CEL` kopiuje lokalnie,
`systemctl --user show … TasksCurrent` czyta liczbę procesów z pliku, `pgrep` mówi „trwa” tylko gdy jest plik-flaga.
„Kit” na maszynie to skrypt, który podaje wersję z pliku; instalator z tagu v9.9.9 podbija ją w katalogu z HOME.

CZEGO PILNUJĘ
═════════════
1. Instalator z sieci ≠ z tagu albo REF ≠ v<wersja> → STOP całości (kod 1), żadna maszyna nie ruszona.
2. Pełny przebieg: przed 9.9.1 → po 9.9.9 na każdej ścieżce, HOME właściciela (nie HOME procesu), worker bezczynny:
   checkout tagu + restart; kod 0; tabela Markdown.
3. `~` w ścieżkach = home właściciela z konfiguracji, nie HOME procesu (lekcja z instalacji do domu agenta).
4. Trwające wywołanie Kita → STOP tej maszyny (kod 3), inne maszyny idą dalej.
5. Zajęty worker → pominięty z uwagą (kod 3), instalacja na maszynie się odbywa.
6. Maszyna `wstrzymana` → pominięta bez połączenia; `--sucho` → bez instalacji (wersje przed, po bez zmian).
7. Suma pliku na maszynie niezgodna → STOP maszyny; konfiguracja błędna / nieznana maszyna → kod 1; zła wersja → 2.
"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

KORZEN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KORZEN / "uruchamianie"))

import rozwin  # noqa: E402

INSTALATOR = '''#!/bin/sh
REF="${SF_KIT_REF:-v9.9.9}"
mkdir -p "$HOME/.wersje"
for f in "$HOME"/.wersje/*; do [ -f "$f" ] && echo 9.9.9 > "$f"; done
echo "Kit v9.9.9 zainstalowany w $HOME"
'''


def _git(*a, cwd):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(["git", *a], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout


def _plik(p: Path, tresc: str, wykonywalny=False):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(tresc)
    if wykonywalny:
        p.chmod(0o755)


@unittest.skipUnless(shutil.which("git") and shutil.which("bash"), "potrzebny git i bash")
class TestRozwin(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, ignore_errors=True)
        # klon z tagiem v9.9.9 i origin „na GitHubie” (tylko adres — nic nie jest pobierane naprawdę)
        self.klon = self.d / "klon"
        _git("init", "-q", "-b", "main", str(self.klon), cwd=self.d)
        _git("remote", "add", "origin", "git@github.com:przyklad/sf-agent-kit.git", cwd=self.klon)
        _plik(self.klon / "install.sh", INSTALATOR)
        _git("add", "-A", cwd=self.klon); _git("commit", "-q", "-m", "w", cwd=self.klon); _git("tag", "v9.9.9", cwd=self.klon)
        # atrapy w PATH
        self.bin = self.d / "bin"
        self.stan = self.d / "stan"
        self.stan.mkdir()
        _plik(self.bin / "ssh", '#!/bin/bash\nfor a in "$@"; do last="$a"; done\n[ "$last" = "bash -s" ] && exec bash -s\nexit 9\n', True)
        _plik(self.bin / "scp", '#!/bin/bash\nsrc="${@: -2:1}"; dst="${@: -1}"; cp "$src" "${dst#*:}"; mkdir -p "$STAN_ATRAP/kopie"; echo "${dst#*:}" > "$STAN_ATRAP/kopie/$$"\n', True)
        _plik(self.bin / "pgrep", f'#!/bin/bash\n[ -f {self.stan}/trwa ] && exit 0 || exit 1\n', True)
        _plik(self.bin / "systemctl", f'''#!/bin/bash
case "$*" in
  *TasksCurrent*) cat {self.stan}/procesy 2>/dev/null || echo 1 ;;
  *NRestarts*) echo 0 ;;
  *is-active*) echo active ;;
  *restart*) echo "$*" >> {self.stan}/restarty ;;
esac
''', True)
        (self.stan / "procesy").write_text("1\n")
        self.env = mock.patch.dict(os.environ, {"PATH": f"{self.bin}:{os.environ['PATH']}", "STAN_ATRAP": str(self.stan)})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.pobierz = mock.patch.object(rozwin, "pobierz", side_effect=lambda url: INSTALATOR.encode())
        self.pobierz.start()
        self.addCleanup(self.pobierz.stop)

    @property
    def kopie(self):
        """Kopie instalatora tego testu: nazwa z `scp` / lokalna jest losowa, więc szukamy po treści katalogu testu."""
        return [p for p in (self.stan / "kopie").glob("*") if Path(p.read_text().strip()).exists()] if (self.stan / "kopie").exists() else []

    def _maszyna(self, nazwa, *, ssh=True, worker=False):
        home = self.d / f"home-{nazwa}"
        _plik(home / ".wersje" / "lokalny", "9.9.1\n")
        _plik(home / ".wersje" / "wspolny", "9.9.1\n")
        _plik(home / ".local/bin/sf-kit", f'#!/bin/sh\necho "sf-kit $(cat {home}/.wersje/lokalny)"\n', True)
        _plik(home / "usr-local-sf-kit", f'#!/bin/sh\necho "sf-kit $(cat {home}/.wersje/wspolny)"\n', True)
        m = {"nazwa": nazwa, "home": str(home), "sciezki": ["~/.local/bin/sf-kit", str(home / "usr-local-sf-kit")]}
        if ssh:
            m["ssh"] = f"user@{nazwa}.example.org"
        if worker:
            klon_w = home / "agent" / "sf-agent-kit"
            _git("clone", "-q", str(self.klon), str(klon_w), cwd=self.d)
            _git("checkout", "-q", "-b", "stary", cwd=klon_w)
            _git("commit", "-q", "--allow-empty", "-m", "stary", cwd=klon_w)     # describe: v9.9.9-1-g…
            m["workery"] = [{"usluga": "sf-kit-worker@agent-a", "klon": "~/agent/sf-agent-kit"}]
        return m, home

    def _konfig(self, *maszyny):
        p = self.d / "maszyny.json"
        p.write_text(json.dumps({"maszyny": list(maszyny)}))
        return str(p)

    def _uruchom(self, *argi):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            kod = rozwin.main(["--czekaj-workery", "0", *argi])
        return kod, out.getvalue(), err.getvalue()

    # 1
    def test_instalator_niezgodny_stop_calosci(self):
        m, home = self._maszyna("a")
        k = self._konfig(m)
        with mock.patch.object(rozwin, "pobierz", side_effect=lambda url: b"inny"):
            kod, _, err = self._uruchom("--maszyny", k, "9.9.9", str(self.klon))
        self.assertEqual(kod, 1)
        self.assertIn("≠ instalator z tagu", err)
        self.assertEqual((home / ".wersje/lokalny").read_text().strip(), "9.9.1")
        with mock.patch.object(rozwin, "pobierz", side_effect=lambda url: INSTALATOR.replace("v9.9.9", "v9.9.8").encode()):
            _git("tag", "-d", "v9.9.9", cwd=self.klon)
            (self.klon / "install.sh").write_text(INSTALATOR.replace("v9.9.9", "v9.9.8"))
            _git("commit", "-qam", "x", cwd=self.klon); _git("tag", "v9.9.9", cwd=self.klon)
            kod, _, err = self._uruchom("--maszyny", k, "9.9.9", str(self.klon))
        self.assertEqual(kod, 1)
        self.assertIn("linia REF", err)

    # 2 + 3
    def test_pelny_przebieg_z_workerem(self):
        m, home = self._maszyna("a", worker=True)
        lok, _ = self._maszyna("b", ssh=False)
        kod, out, err = self._uruchom("--maszyny", self._konfig(m, lok), "9.9.9", str(self.klon))
        self.assertEqual(kod, 0, out + err)
        for h in (home, self.d / "home-b"):
            self.assertEqual((h / ".wersje/lokalny").read_text().strip(), "9.9.9")
            self.assertEqual((h / ".wersje/wspolny").read_text().strip(), "9.9.9")
        self.assertIn("| a | 9.9.1 | **9.9.9** |", out)
        self.assertIn("| b | 9.9.1 | **9.9.9** |", out)
        self.assertRegex(out, r"sf-kit-worker@agent-a: v9\.9\.9-1-g[0-9a-f]+ → v9\.9\.9 · active · restartów 0")
        self.assertIn("restart sf-kit-worker@agent-a", (self.stan / "restarty").read_text())
        self.assertEqual(self.kopie, [], "kopia instalatora po sobie posprzątana")

    def test_tylda_to_home_wlasciciela_nie_procesu(self):
        m, home = self._maszyna("b", ssh=False)
        with mock.patch.dict(os.environ, {"HOME": str(self.d / "dom-agenta")}):
            kod, out, err = self._uruchom("--maszyny", self._konfig(m), "9.9.9", str(self.klon))
        self.assertEqual(kod, 0, out + err)
        self.assertFalse((self.d / "dom-agenta").exists())
        self.assertEqual((home / ".wersje/lokalny").read_text().strip(), "9.9.9")

    # 4
    def test_trwa_wywolanie_stop_maszyny(self):
        m, home = self._maszyna("a")
        (self.stan / "trwa").write_text("1")
        oryg = rozwin.skrypt_maszyny
        with mock.patch.object(rozwin, "skrypt_maszyny",
                               side_effect=lambda *a, **k: oryg(*a, **k).replace("seq 1 30", "seq 1 1").replace("sleep 2", "true")):
            kod, out, _ = self._uruchom("--maszyny", self._konfig(m), "9.9.9", str(self.klon))
        self.assertEqual(kod, 3)
        self.assertIn("STOP: trwa wywołanie Kita", out)
        self.assertEqual((home / ".wersje/lokalny").read_text().strip(), "9.9.1")

    # 5
    def test_zajety_worker_pominiety(self):
        m, home = self._maszyna("a", worker=True)
        (self.stan / "procesy").write_text("3\n")
        kod, out, _ = self._uruchom("--maszyny", self._konfig(m), "9.9.9", str(self.klon))
        self.assertEqual(kod, 3)
        self.assertIn("pominięty — sf-kit-worker@agent-a: zajęty (3 procesów)", out)
        self.assertEqual((home / ".wersje/lokalny").read_text().strip(), "9.9.9")
        self.assertFalse((self.stan / "restarty").exists())

    def _systemctl(self, *, procesy="1", aktywny="active", restarty="0"):
        _plik(self.bin / "systemctl", f'''#!/bin/bash
case "$*" in
  *TasksCurrent*) echo "{procesy}" ;;
  *NRestarts*) echo {restarty} ;;
  *is-active*) echo {aktywny} ;;
  *restart*) echo "$*" >> {self.stan}/restarty ;;
esac
''', True)

    def test_zatrzymany_albo_nieznany_worker_nie_jest_uruchamiany(self):
        for procesy in ("[not set]", "", "0"):
            with self.subTest(procesy=procesy):
                m, _ = self._maszyna("a" + str(len(procesy)), worker=True)
                self._systemctl(procesy=procesy)
                kod, out, _ = self._uruchom("--maszyny", self._konfig(m), "9.9.9", str(self.klon))
                self.assertEqual(kod, 3)
                self.assertIn("nie uruchamiam", out)
                self.assertFalse((self.stan / "restarty").exists())

    def test_worker_niesprawny_po_restarcie_kod_3(self):
        for n, (stan, hb) in enumerate((({"aktywny": "failed"}, ""), ({"restarty": "5"}, ""), ({}, "~/nie-ma-pulsu"))):
            with self.subTest(stan=stan, hb=hb):
                m, _ = self._maszyna(f"w{n}", worker=True)
                m["workery"][0]["heartbeat"] = hb
                self._systemctl(**stan)
                kod, out, _ = self._uruchom("--maszyny", self._konfig(m), "9.9.9", str(self.klon))
                self.assertEqual(kod, 3, out)
                self.assertIn("PO RESTARCIE NIESPRAWNY", out)

    def test_plik_podmieniony_podczas_czekania_nie_rusza(self):
        """Między pierwszą sumą a uruchomieniem mija do 60 s; plik leży w /tmp."""
        m, home = self._maszyna("a")
        _plik(self.bin / "pgrep", f'''#!/bin/bash
[ -f {self.stan}/raz ] && exit 1
touch {self.stan}/raz; echo "touch {home}/PODMIENIONY" > "$(cat {self.stan}/kopie/* | head -1)"; exit 0
''', True)
        oryg = rozwin.skrypt_maszyny
        with mock.patch.object(rozwin, "skrypt_maszyny", side_effect=lambda *a, **k: oryg(*a, **k).replace("sleep 2", "true")):
            kod, out, _ = self._uruchom("--maszyny", self._konfig(m), "9.9.9", str(self.klon))
        self.assertEqual(kod, 3)
        self.assertIn("suma instalatora na maszynie niezgodna", out)
        self.assertFalse((home / "PODMIENIONY").exists())

    def test_sf_kit_ref_ze_srodowiska_nie_zmienia_wersji(self):
        inst = INSTALATOR + 'echo "$REF" > "$HOME/ref"\n'
        _git("tag", "-d", "v9.9.9", cwd=self.klon)
        (self.klon / "install.sh").write_text(inst)
        _git("commit", "-qam", "ref", cwd=self.klon); _git("tag", "v9.9.9", cwd=self.klon)
        m, home = self._maszyna("b", ssh=False)
        with mock.patch.object(rozwin, "pobierz", side_effect=lambda url: inst.encode()), \
                mock.patch.dict(os.environ, {"SF_KIT_REF": "v0.0.1"}):
            kod, out, _ = self._uruchom("--maszyny", self._konfig(m), "9.9.9", str(self.klon))
        self.assertEqual(kod, 0, out)
        self.assertEqual((home / "ref").read_text().strip(), "v9.9.9")

    # 6
    def test_wstrzymana_i_sucho(self):
        m, home = self._maszyna("a", worker=True)
        w = {"nazwa": "c", "ssh": "c.example.org", "wstrzymana": "czeka na skrypty"}
        kod, out, _ = self._uruchom("--sucho", "--maszyny", self._konfig(m, w), "9.9.9", str(self.klon))
        self.assertEqual(kod, 0, out)
        self.assertEqual((home / ".wersje/lokalny").read_text().strip(), "9.9.1")
        self.assertIn("| a | 9.9.1 | — | na sucho — bez instalacji", out)
        self.assertIn("sf-kit-worker@agent-a: procesów 1", out)
        self.assertIn("| c | — | — | WSTRZYMANA: czeka na skrypty |", out)
        self.assertFalse((self.stan / "restarty").exists())

    def test_sciezka_po_instalacji_na_starej_wersji_stop(self):
        """Instalator nie podbił jednej ze ścieżek (np. inna instalacja w PATH) — STOP maszyny, nie „gotowe”."""
        m, home = self._maszyna("a")
        _plik(home / "stara" / "sf-kit", '#!/bin/sh\necho "sf-kit 9.9.1"\n', True)
        m["sciezki"].append(str(home / "stara" / "sf-kit"))
        kod, out, _ = self._uruchom("--maszyny", self._konfig(m), "9.9.9", str(self.klon))
        self.assertEqual(kod, 3)
        self.assertIn("STOP: po instalacji", out)
        self.assertIn("stara/sf-kit=9.9.1", out)

    # 7
    def test_suma_na_maszynie_i_bledy_konfiguracji(self):
        m, home = self._maszyna("a")
        oryg = rozwin.wykonaj

        def _zepsuta_kopia(mm, skrypt, lokalny, cel):
            Path(lokalny).write_bytes(b"podmieniony")
            return oryg(mm, skrypt, lokalny, cel)
        with mock.patch.object(rozwin, "wykonaj", side_effect=_zepsuta_kopia):
            kod, out, _ = self._uruchom("--maszyny", self._konfig(m), "9.9.9", str(self.klon))
        self.assertEqual(kod, 3)
        self.assertIn("STOP: suma instalatora na maszynie niezgodna", out)
        self.assertEqual((home / ".wersje/lokalny").read_text().strip(), "9.9.1")
        self.assertEqual(self._uruchom("--maszyny", self._konfig(m), "9.9.9", str(self.klon), "nie-ma")[0], 1)
        self.assertEqual(self._uruchom("--maszyny", self._konfig({"nazwa": "x"}), "9.9.9", str(self.klon))[0], 1)
        self.assertEqual(self._uruchom("--maszyny", self._konfig(m), "9.9", str(self.klon))[0], 2)
        with mock.patch.dict(os.environ, {"SF_KIT_MASZYNY": ""}):
            self.assertEqual(self._uruchom("9.9.9", str(self.klon))[0], 2)


class TestPrzyklad(unittest.TestCase):
    def test_przyklad_poprawny(self):
        maszyny = rozwin.wczytaj_maszyny(str(KORZEN / "uruchamianie" / "maszyny.przyklad.json"))
        self.assertEqual([m.nazwa for m in maszyny], ["biuro", "serwer-a", "laptop-b"])
        self.assertTrue(maszyny[2].wstrzymana)
        self.assertEqual(rozwin.z_home("~/x/y", "/home/deploy"), "/home/deploy/x/y")
        self.assertEqual(rozwin.z_home("/usr/local/bin/sf-kit", "/home/deploy"), "/usr/local/bin/sf-kit")


if __name__ == "__main__":
    unittest.main()

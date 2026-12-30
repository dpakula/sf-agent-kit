"""`sf-kit start --katalog` nie nadpisuje CUDZEJ tożsamości (Kit 0.25.15, specyfikacja dariusza na ADVERTPR-1601).

v1.0.0 (24.12.2026) - APro Agents / ireneusz-localhost

Incydent źródłowy (23.12 07:01): `start --katalog` w pętli po 8 cudzych domach wpisał im tożsamość wołającego.

CZEGO PILNUJĘ (przypadki ze specyfikacji)
═════════════════════════════════════════
a. katalog pusty / bez sekcji Kita i bez `.claude/agent-id` → zapis jak dotąd;
b. katalog z tożsamością TEGO SAMEGO konta (e-mail w sekcji, agent-id = lokalna część e-maila ± `-localhost`) → zapis;
c. katalog z tożsamością INNEGO konta (e-mail w sekcji albo agent-id) → odmowa, kod 1, plik nietknięty;
   `--wymuszam` → zapis z UWAGĄ;
d. `--odswiez` po N katalogach z różnymi tożsamościami → zmienia się tylko własny, reszta pominięta z komunikatem per
   katalog, pętla idzie do końca (kod 0 — odświeżenie nie może wywrócić `update`).
Testy bez pęku: tożsamość z atrapy `_klient_organizacja_tozsamosc`, nie z klucza (SF-696, test_000); nazwa agenta
z atrapy `magazyn_klucza.wybrany_agent`, a `SF_KIT_BEZ_PEKU=1` na czas wywołania zamyka `_wykonaj` → `klucz.wczytaj()`;
plik puszczony SAM też nie sięga do pęku (bramka seweryna 0.25.15: 8 wywołań `find-generic-password`).
"""
from __future__ import annotations
import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from sf_kit import cli, start, tozsamosc

ORG = tozsamosc.Organizacja(uuid="u-1", slug="advertpro-co", nazwa="ADVERTpro.co")


def _toz(email: str):
    return tozsamosc.Tozsamosc(konto_nazwa=email.split("@")[0], konto_kind="agent", klucz_prefiks="sk_live_x",
                               klucz_scope="member", klucz_zawezony=False, organizacje=[], konto_email=email)


def _sekcja_dla(email: str) -> str:
    return (f"# notatki właściciela\n\n{start.ZNACZNIK_START}\n# Praca w SalesForge\n"
            f"- **Podpis:** Piszesz jako {email} · agent X. Reguła.\n{start.ZNACZNIK_KONIEC}\n")


class ZKatalogami(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.baza = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def dom(self, nazwa: str, *, email: str | None = None, agent_id: str | None = None) -> Path:
        k = self.baza / nazwa
        k.mkdir()
        if email:
            (k / "CLAUDE.md").write_text(_sekcja_dla(email), encoding="utf-8")
        if agent_id:
            (k / ".claude").mkdir()
            (k / ".claude" / "agent-id").write_text(agent_id + "\n", encoding="utf-8")
        return k

    def wolaj(self, argv: list[str], email: str):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli.konfiguracja, "wczytaj", return_value=mock.Mock(profil="worker")), \
                mock.patch.object(cli, "_klient_organizacja_tozsamosc", return_value=(None, ORG, _toz(email))), \
                mock.patch.object(cli.aktualizacje, "ostrzezenie_przed_poleceniem", return_value=None), \
                mock.patch.object(cli, "_plik_startowy", return_value=""), \
                mock.patch.object(cli.magazyn_klucza, "wybrany_agent", return_value=None), \
                mock.patch.dict(os.environ, {"SF_KIT_BEZ_PEKU": "1"}), \
                redirect_stdout(out), redirect_stderr(err):
            kod = cli.main(argv)
        return kod, out.getvalue(), err.getvalue()


class TestRozpoznanie(ZKatalogami):
    def test_wlasciciel_z_sekcji_i_agent_id(self):
        k = self.dom("arek", email="arek@dpakula.pl", agent_id="arek")
        self.assertEqual(start.wlasciciel_katalogu(k), {"emaile": ["arek@dpakula.pl"], "agent_id": "arek"})
        self.assertEqual(start.wlasciciel_katalogu(self.dom("pusty")), {})

    def test_email_poza_sekcja_kita_nie_liczy_sie(self):
        k = self.dom("notatki")
        (k / "CLAUDE.md").write_text("Piszesz jako ktos@obcy.pl — to notatka człowieka, nie sekcja Kita.\n")
        self.assertEqual(start.wlasciciel_katalogu(k), {})

    def test_localhost_i_lokalna_czesc_emaila(self):
        k = self.dom("ireneusz", agent_id="ireneusz-localhost")
        self.assertIsNone(start.kolizja_tozsamosci(k, email="ireneusz@dpakula.pl", agent=None))
        self.assertIsNone(start.kolizja_tozsamosci(k, email=None, agent="ireneusz-localhost"))
        self.assertIsNotNone(start.kolizja_tozsamosci(k, email="seweryn@dpakula.pl", agent=None))
        self.assertIsNotNone(start.kolizja_tozsamosci(k, email=None, agent=None), "nieznany wołający = odmowa")


class TestStart(ZKatalogami):
    def test_a_pusty_katalog_zapis(self):
        k = self.dom("nowy")
        kod, _, _ = self.wolaj(["start", "--katalog", str(k)], "anna@example.pl")
        self.assertEqual(kod, 0)
        self.assertIn("Piszesz jako anna@example.pl", (k / "CLAUDE.md").read_text())

    def test_b_ten_sam_wlasciciel_odswiezenie(self):
        k = self.dom("arek", email="arek@dpakula.pl", agent_id="arek-localhost")
        kod, _, _ = self.wolaj(["start", "--katalog", str(k)], "arek@dpakula.pl")
        self.assertEqual(kod, 0)
        self.assertIn("# notatki właściciela", (k / "CLAUDE.md").read_text(), "treść człowieka zostaje")

    def test_b_email_wielkimi_literami_w_sekcji(self):
        """Mutant K9 seweryna: e-mail w sekcji porównywany bez `.lower()` dałby fałszywą odmowę we WŁASNYM katalogu."""
        k = self.dom("arek", email="Arek@Dpakula.pl")
        self.assertEqual(start.wlasciciel_katalogu(k)["emaile"], ["arek@dpakula.pl"])
        kod, out, _ = self.wolaj(["start", "--katalog", str(k)], "arek@dpakula.pl")
        self.assertEqual(kod, 0, out)
        self.assertIn("Piszesz jako arek@dpakula.pl", (k / "CLAUDE.md").read_text())

    def test_c_cudzy_katalog_odmowa_i_plik_nietkniety(self):
        k = self.dom("arek", email="arek@dpakula.pl", agent_id="arek")
        przed = (k / "CLAUDE.md").read_text()
        kod, _, err = self.wolaj(["start", "--katalog", str(k)], "seweryn@dpakula.pl")
        self.assertEqual(kod, 1)
        self.assertIn("ma już tożsamość arek@dpakula.pl", err)
        self.assertIn("seweryn@dpakula.pl", err)
        self.assertIn("--wymuszam", err)
        self.assertEqual((k / "CLAUDE.md").read_text(), przed)
        self.assertFalse((k / "AGENTS.md").exists())

    def test_c_cudzy_po_samym_agent_id(self):
        k = self.dom("dariusz", agent_id="dariusz")
        kod, _, err = self.wolaj(["start", "--katalog", str(k)], "seweryn@dpakula.pl")
        self.assertEqual(kod, 1)
        self.assertIn("agent-id dariusz", err)
        self.assertFalse((k / "CLAUDE.md").exists())

    def test_c_wymuszam(self):
        k = self.dom("arek", email="arek@dpakula.pl")
        kod, _, err = self.wolaj(["start", "--katalog", str(k), "--wymuszam"], "seweryn@dpakula.pl")
        self.assertEqual(kod, 0)
        self.assertIn("UWAGA (--wymuszam)", err)
        self.assertIn("Piszesz jako seweryn@dpakula.pl", (k / "CLAUDE.md").read_text())


class TestOdswiez(ZKatalogami):
    def test_d_petla_po_cudzych_katalogach(self):
        wlasny = self.dom("seweryn", email="seweryn@dpakula.pl", agent_id="seweryn")
        cudze = [self.dom(n, email=f"{n}@dpakula.pl", agent_id=n) for n in ("arek", "dariusz", "waldemar")]
        przed = {k: (k / "CLAUDE.md").read_text() for k in cudze}
        lista = [str(wlasny)] + [str(k) for k in cudze]
        with mock.patch.object(start, "zapamietane_katalogi", return_value=lista), \
                mock.patch.object(cli, "_katalog_agenta", return_value=self.baza):
            kod, out, _ = self.wolaj(["start", "--odswiez"], "seweryn@dpakula.pl")
        self.assertEqual(kod, 0)
        self.assertEqual(out.count("Przegląd Kita NIE odświeżony"), 3, out)
        for k in cudze:
            self.assertEqual((k / "CLAUDE.md").read_text(), przed[k], f"{k.name} nadpisany")
            self.assertIn(str(k), out)
        self.assertIn(f"odświeżony: {wlasny}", out)
        self.assertIn("Piszesz jako seweryn@dpakula.pl", (wlasny / "CLAUDE.md").read_text())


if __name__ == "__main__":
    unittest.main()

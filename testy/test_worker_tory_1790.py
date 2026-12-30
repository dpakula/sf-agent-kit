"""ADVERTPR-1790 (tymczasowo): demon zadań (`worker`) bierze najpierw zadania z toru agenta — jak `nastepne`.

v1.0.0 (30.12.2026) - APro Agents / ireneusz-localhost

Do dziś `tory` czytało tylko `nastepne`; demon brał pierwsze gotowe zadanie z całej kolejki, więc ten sam agent
dostawał co innego zależnie od drogi (dwie definicje). Teraz obie drogi wołają `kolejka.najpierw_tory`.

CZEGO PILNUJĘ
1. `worker.przebieg` z `tory` bierze zadanie toru, choć przed nim w kolejce jest zadanie spoza toru o wyższym priorytecie.
2. Bez ustawienia (brak atrybutu albo pusty napis) — pierwsze gotowe jak dotąd.
Tylko atrapy — bez sieci i bez pęku kluczy.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import worker  # noqa: E402
from sf_kit.api import WynikSzukania  # noqa: E402


def _z(i, ref, prio="medium"):
    return {"id": f"t-{i}", "external_id": f"zad-{i}", "title": f"Zadanie {i}", "status": "queued", "priority": prio,
            "ticket_id": f"s-{ref}", "ticket_ref": ref, "version": 1, "created_at": "2026-12-30T10:00:00+00:00"}


class TestWorkerTory(unittest.TestCase):
    def _przebieg(self, tory):
        worker._KOMENTARZE.clear()
        kl = mock.Mock(spec=["moje_zadania", "zadanie", "zadania_sprawy_stronami", "relacje_bytu", "sprawa"])
        kl.moje_zadania.return_value = WynikSzukania(zadania=[_z(1, "ABC-9", "high"), _z(2, "ABC-1601")],
                                                     przejrzano=2, wszystkich=2)
        kl.sprawa.side_effect = lambda tid, ostatnie=None: {"id": tid, "status": "in_progress", "entries": [],
                                                            "updated_at": "2026-12-30T10:00:00+00:00"}
        kl.zadanie.side_effect = lambda tid: {"comments": []}
        kl.relacje_bytu.return_value = []
        kl.zadania_sprawy_stronami.return_value = []
        wziete = []
        konf = SimpleNamespace(slug="ag", runtime="shell", **({"tory": tory} if tory is not None else {}))
        with tempfile.TemporaryDirectory() as kat, \
                mock.patch.object(worker, "obsluz_zadanie",
                                  side_effect=lambda k, konf_, z, **kw: wziete.append(z["id"]) or "ok"), \
                mock.patch.object(worker, "_log"), mock.patch.object(worker, "_przyjmij_skrzynke"), \
                mock.patch.object(worker, "_puls_dla", return_value=mock.Mock()), \
                mock.patch.object(worker.kolejka, "martwe_klientem", return_value=lambda z: None):
            worker.przebieg(kl, konf, plik_stanu=Path(kat) / "s.json")
        return wziete

    def test_tor_przed_reszta(self):
        self.assertEqual(self._przebieg("adv-x, abc-1601"), ["t-2"])

    def test_bez_toru_jak_dotad(self):
        self.assertEqual(self._przebieg(None), ["t-1"])
        self.assertEqual(self._przebieg(""), ["t-1"])


if __name__ == "__main__":
    unittest.main()

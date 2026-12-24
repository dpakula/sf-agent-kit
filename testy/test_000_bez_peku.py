"""Strażnik zestawu testów: ŻADEN test nie dotyka prawdziwego pęku macOS (0.25.11, polecenie Agaty 24.12).

v1.0.0 (24.12.2026) - APro Agents / ireneusz-localhost

`unittest discover` importuje moduły alfabetycznie PRZED uruchomieniem testów — ten plik jest pierwszy, więc zmienna
obowiązuje cały bieg. Do 0.25.10 pełny zestaw na M1 zapisywał klucze-atrapy (`claude-jkowalski`…) w pęku logowania
człowieka. Testy logiki pęku podmieniają `subprocess` / `czy_macos` same i tej zmiennej nie potrzebują.
"""
import os
import unittest

os.environ["SF_KIT_BEZ_PEKU"] = "1"


class TestBezPeku(unittest.TestCase):
    def test_podprocesy_z_czystym_env_tez_bez_peku(self):
        """Bramka 0.25.13 (seweryn-sklep): `env={"PATH": …}` nie dziedziczy zmiennej z tego pliku — każdy test, który
        buduje czyste środowisko dla podprocesu, musi sam wstawić SF_KIT_BEZ_PEKU."""
        from pathlib import Path
        brak = [p.name for p in Path(__file__).resolve().parent.glob("test_*.py")
                if '"PATH": "/usr/bin:/bin"' in p.read_text(encoding="utf-8")
                and "SF_KIT_BEZ_PEKU" not in p.read_text(encoding="utf-8")]
        self.assertEqual(brak, [], "podprocesy z czystym env bez SF_KIT_BEZ_PEKU")

    def test_zestaw_nie_uzywa_peku(self):
        from sf_kit import klucz
        self.assertEqual(os.environ.get("SF_KIT_BEZ_PEKU"), "1")
        self.assertFalse(klucz.czy_macos(), "w testach magazyn klucza = plik 600, nie pęk macOS")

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
    def test_zestaw_nie_uzywa_peku(self):
        from sf_kit import klucz
        self.assertEqual(os.environ.get("SF_KIT_BEZ_PEKU"), "1")
        self.assertFalse(klucz.czy_macos(), "w testach magazyn klucza = plik 600, nie pęk macOS")

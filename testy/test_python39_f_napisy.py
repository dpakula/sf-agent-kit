"""Kit działa na Pythonie 3.9+ (README, install.sh): kod nie może używać f-napisów dopiero z 3.12.

v1.0.0 (30.12.2026) - seweryn-watcher. `f'…{s['id']}…'` w `pakiet.py` dawało SyntaxError na 3.9–3.11, więc `sf-kit codex`,
`gemini` i `kimi` padały. Testy idą na nowszym Pythonie i tego nie widziały, a `ast.parse(feature_version=…)` też nie.
"""
import io
import sys
import tokenize
import unittest
from pathlib import Path

KORZEN = Path(__file__).resolve().parents[1]


def naruszenia(kod: str) -> list[int]:
    """Linie, w których w `{…}` f-napisu stoi napis z tym samym cudzysłowem albo odwrotny ukośnik (3.12+)."""
    wynik, stos = [], []
    for t in tokenize.generate_tokens(io.StringIO(kod).readline):
        nazwa = tokenize.tok_name[t.type]
        if nazwa in ("STRING", "FSTRING_START"):
            cudzyslow = t.string.lstrip("rRbBfFuU")
            cudzyslow = cudzyslow[:3] if cudzyslow[:3] in ('"""', "'''") else cudzyslow[:1]
            if any(cudzyslow == c or (len(c) == 1 and c in t.string) for c in stos) or (stos and "\\" in t.string):
                wynik.append(t.start[0])
            if nazwa == "FSTRING_START":
                stos.append(cudzyslow)
        elif nazwa == "FSTRING_END":
            stos.pop()
    return wynik


class TestPython39(unittest.TestCase):
    def test_kod_kita(self):
        zle = []
        for p in sorted([*(KORZEN / "sf_kit").rglob("*.py"), KORZEN / "sf-kit"]):
            kod = p.read_text(encoding="utf-8")
            if sys.version_info >= (3, 12):
                zle += [f"{p.name}:{n}" for n in naruszenia(kod)]
            else:
                compile(kod, str(p), "exec")
        self.assertEqual(zle, [], "ta składnia f-napisu działa dopiero od Pythona 3.12, a Kit obiecuje 3.9")

    @unittest.skipIf(sys.version_info < (3, 12), "tokeny f-napisów są od 3.12")
    def test_wykrywa(self):
        self.assertEqual(naruszenia("a = f'x{s['id']}'\n"), [1])
        self.assertEqual(naruszenia("a = f\"x{', '.join(f'{s['id']}' for s in w)}\"\n"), [1])
        self.assertEqual(naruszenia("a = f\"x{s['id']}\" + f'{b}'\n"), [])


if __name__ == "__main__":
    unittest.main()

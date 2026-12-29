"""`sf-kit nastepne` nie bierze zadań z niespełnionymi zależnościami (SF-637, wpis dariusza 8ebd2eb6).

v1.0 (14.12.2026) - APro Agents / ireneusz · decyzja Agaty 14.12 05:2x: „sprawdzaj stan” (nie „zawsze pomijaj”)

Sześć zadań ADVERTPR-1420 przydzielonych i wziętych mimo niespełnionych zależności. O6 miał w tytule „(Z6, Z7)”,
a w treści „**Zależy od:** Z6, Z7, W4 · **Bramka:** brak” — W4 queued. Dwie luki Kita:
  1. `[czeka: E4, E5]` na początku tytułu (konwencja floty) — znany był tylko `[czeka na start]`;
  2. pole „Zależy od:” w treści — nieczytane.

CZEGO PILNUJEMY
1. Parsowanie: kody z `[czeka: …]` (także zakres E9–E18) i z „Zależy od:” (segment do „ · ” / końca zdania,
   separatory , / „i”); pozycja opisowa („opinia prawnika”) osobno; `[czeka na start]` to bramka 1615, nie zależność.
2. Kod zadania z początku tytułu rodzeństwa: „W4 · …”, „1420 E5v · …”.
3. Spełnione = każdy kod ma zadanie `completed` i żadne jego zadanie nie jest otwarte; kod nieznany, opisowe
   albo nieczytelna lista sprawy = pomijam z powodem.
4. Lista sprawy czytana tylko dla zadań z zależnościami i raz na sprawę.
5. CLI: O6 pominięte z powodem „czeka na W4 (queued)”, bierze następne; wszystko czeka = „Nic do wzięcia”, kod 0.
"""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sf_kit import cli, kolejka  # noqa: E402
from sf_kit.api import BladAPI  # noqa: E402
from sf_kit.tozsamosc import Organizacja, Tozsamosc  # noqa: E402
from test_kolejka_1488 import _Klient  # noqa: E402

SPRAWA = "t-1420"
#: O6 — tytuł i fragment treści jak w SF 14.12 (`sf-kit zadanie cb60c629…`).
O6 = {"id": "cb60c629-c017-4c53-b5e1-f898b2ca85de", "external_id": "szarlotka-o6-odbi-r-pow-oki-b",
      "title": "O6 · Odbiór powłoki B i testu DOM A=B (Z6, Z7)", "status": "queued", "priority": "high",
      "version": 3, "created_at": "2026-12-07T10:21:18Z", "ticket_id": SPRAWA,
      "body_md": ("# ADVERTPR-1420 · O6\n\n  **Kamień:** K7 (zaplecze A|B na Bramie) · **Pakiet:** (e) Testy awarii i "
                  "odbiory · **Szacunek:** 1.5 h · **Zależy od:** Z6, Z7, W4 · **Bramka:** brak · "
                  "**Termin:** 2026-12-21\n")}


def _r(kod, status, i=None, tytul=None):
    return {"id": f"r-{i or kod}", "title": tytul or f"{kod} · zadanie {kod}", "status": status, "ticket_id": SPRAWA}


RODZENSTWO = [_r("Z6", "completed"), _r("Z7", "completed"), _r("W4", "queued"), O6]

#: O2 — przypadek z 14.12 (wpis e752d168 na ADVERTPR-1581: k-radziborz dostał O2, które czeka na B3). Tytuł i linia
#: treści 1:1 z SF; w sprawie są DWA otwarte zadania z kodem B3 („B3 · Brama: zamówienia = wlasne” i „B3: alert kolejki
#: awaryjnej”) oraz jedno zamknięte.
O2 = {"id": "8106b115-8534-4295-8ae1-30e43a1a337e", "external_id": "szarlotka-o2-odbi-r-b2-b3",
      "title": "O2 · Odbiór B2+B3: model w Bramie, zapis u siebie, dosyłka do SF", "status": "queued",
      "priority": "high", "version": 2, "created_at": "2026-12-07T10:20:00Z", "ticket_id": SPRAWA,
      "body_md": ("# ADVERTPR-1420 · TOR Nowy sklep · statek SZ-1 · O2\n\n**Kamień:** K7 (zaplecze A|B na Bramie) · "
                  "**Pakiet:** (e) Testy awarii i odbiory · **Szacunek:** 3 h · **Zależy od:** B3 · **Bramka:** brak · "
                  "**Termin:** 2026-12-22\n")}
B3_14_12 = [_r("B2", "completed"), _r("B3", "completed", "b3-stary"),
            _r("B3", "queued", "b3-brama", tytul="B3 · Brama: zamówienia = wlasne — zapis najpierw u siebie"),
            _r("B3", "queued", "b3-alert", tytul="B3: alert kolejki awaryjnej na DEV (ReadWritePaths spool)")]


class TestParsowanie(unittest.TestCase):
    def test_o6_z_tresci(self):
        self.assertEqual(kolejka.zaleznosci(O6), (["Z6", "Z7", "W4"], []))

    def test_czeka_w_tytule_i_zakres(self):
        self.assertEqual(kolejka.zaleznosci({"title": "[czeka: E4, E5, E6] E7 · coś"}), (["E4", "E5", "E6"], []))
        self.assertEqual(kolejka.zaleznosci({"title": "[czeka: E9–E12] X"})[0], ["E9", "E10", "E11", "E12"])

    def test_zakres_roznych_liter_to_nie_kody(self):
        # mutant watchera: `E9–F12` nie jest zakresem — pozycja opisowa, czyli zadanie czeka (bezpiecznie)
        self.assertEqual(kolejka.zaleznosci({"title": "[czeka: E9–F12] X"}), ([], ["E9–F12"]))

    def test_opisowe_osobno(self):
        self.assertEqual(kolejka.zaleznosci({"title": "[czeka: opinia prawnika (pozytywna), E13] E14 · x"}),
                         (["E13"], ["opinia prawnika (pozytywna)"]))

    def test_czeka_na_start_to_nie_zaleznosc(self):
        self.assertEqual(kolejka.zaleznosci({"title": "[czeka na start] D05: x"}), ([], []))

    def test_formaty_z_floty(self):
        a = {"body_md": "**Zależy od:** E023/E024. Odpowiada na T20-a, T20-b, T18-a."}
        b = {"body_md": "**Zależy od:** E023 (mapa struktury v1, wpis f08a5425) i E024 (odbiór borysa). Ten słownik"}
        c = {"body_md": "zalezy od: W4\n"}
        self.assertEqual(kolejka.zaleznosci(a)[0], ["E023", "E024"])
        self.assertEqual(kolejka.zaleznosci(b)[0], ["E023", "E024"])
        self.assertEqual(kolejka.zaleznosci(c)[0], ["W4"])

    def test_bez_zaleznosci(self):
        self.assertEqual(kolejka.zaleznosci({"title": "Kit: nastepne (ADVERTPR-1615)", "body_md": "Zwykła treść."}),
                         ([], []))

    def test_kody_zadania_z_glowy_tytulu(self):
        k = lambda t: kolejka._kody_zadania({"title": t})  # noqa: E731
        self.assertEqual(k("W4 · Host powłoki B"), {"W4"})
        self.assertEqual(k("1420 E5v · klaudiusz-advertpro: zamknięcie"), {"E5v"})
        self.assertEqual(k("[czeka: E4] E7 · coś"), {"E7"})
        self.assertEqual(k("TOR Nowy sklep · E002: mapa obecnej struktury"), {"E002"})
        self.assertEqual(k("TOR · E028/E029/E032/E033 mapy znaczeń"), {"E028", "E029", "E032", "E033"})
        self.assertEqual(k("TOR · E044+E047 model v0.9"), {"E044", "E047"})
        # wzmianka dalej w tytule to INNE zadanie (odbiór, przegląd) — nie wykonawca kodu
        self.assertEqual(k("1420 odbiór E139a (kontener produktu)"), set())
        self.assertEqual(k("1420 przegląd kontraktu 1.0.0 (6b93458) przed E139b"), set())
        self.assertEqual(k("Kit: nastepne"), set())

    def test_odbior_nie_spelnia_zaleznosci(self):
        z = {"id": "x", "title": "E140 · coś", "body_md": "**Zależy od:** E139a"}
        self.assertIn("E139a (nie ma w sprawie)",
                      kolejka.niespelnione_zaleznosci(z, [_r("E139a", "completed", tytul="1420 odbiór E139a")]))
        self.assertIsNone(kolejka.niespelnione_zaleznosci(z, [_r("E139a", "completed", tytul="1420 E139a · kontener")]))


class TestStan(unittest.TestCase):
    def test_o2_czeka_na_b3_przypadek_14_12(self):
        self.assertEqual(kolejka.zaleznosci(O2), (["B3"], []))
        self.assertEqual(kolejka.niespelnione_zaleznosci(O2, B3_14_12), "czeka na B3 (completed/queued)")
        # B3 zrobione (otwarte zamknięte) = O2 do wzięcia
        gotowe = [{**z, "status": "completed"} for z in B3_14_12]
        self.assertIsNone(kolejka.niespelnione_zaleznosci(O2, gotowe))

    def test_w4_queued_blokuje(self):
        self.assertEqual(kolejka.niespelnione_zaleznosci(O6, RODZENSTWO), "czeka na W4 (queued)")

    def test_wszystko_completed_bierze(self):
        rodz = [_r("Z6", "completed"), _r("Z7", "completed"), _r("W4", "completed")]
        self.assertIsNone(kolejka.niespelnione_zaleznosci(O6, rodz))

    def test_nieznany_kod(self):
        self.assertIn("W4 (nie ma w sprawie)", kolejka.niespelnione_zaleznosci(O6, RODZENSTWO[:2]))

    def test_powtorka_failed_plus_completed_ok_a_otwarta_blokuje(self):
        rodz = [_r("Z6", "completed"), _r("Z7", "completed"), _r("W4", "failed", 1), _r("W4", "completed", 2)]
        self.assertIsNone(kolejka.niespelnione_zaleznosci(O6, rodz))
        rodz = rodz[:2] + [_r("W4", "completed", 1), _r("W4", "in_progress", 2)]
        self.assertIn("W4 (completed/in_progress)", kolejka.niespelnione_zaleznosci(O6, rodz))
        self.assertIn("W4 (failed)", kolejka.niespelnione_zaleznosci(O6, rodz[:2] + [_r("W4", "failed")]))

    def test_ponowienie_nie_czeka_na_samo_siebie(self):
        bis = {"id": "r-bis", "title": "W4 · ponowienie hosta", "body_md": "**Zależy od:** W4", "ticket_id": SPRAWA,
               "status": "queued"}
        self.assertIsNone(kolejka.niespelnione_zaleznosci(bis, [_r("W4", "completed"), bis]))

    def test_opisowe_blokuje_bez_listy(self):
        self.assertIn("opinia prawnika", kolejka.niespelnione_zaleznosci({"title": "[czeka: opinia prawnika] X"}, None))

    def test_lista_nieczytelna_blokuje(self):
        self.assertIn("nie odczytałem (403)", kolejka.niespelnione_zaleznosci(O6, None, blad="403"))

    def test_odsiej_raz_na_sprawe_i_tylko_z_zaleznosciami(self):
        wolania = []

        def lista(z):
            wolania.append(z.get("ticket_id"))
            return RODZENSTWO, None
        drugi = {**O6, "id": "o7", "external_id": "o7", "title": "[czeka: Z6] O7 · x", "body_md": ""}
        wolny = {"id": "w", "external_id": "w", "title": "Zwykłe", "ticket_id": SPRAWA}
        trzeci = {**drugi, "id": "o8", "external_id": "o8"}              # te same kody co `drugi` → bez odczytu
        brac, pom = kolejka.odsiej_zaleznosci([O6, drugi, trzeci, wolny], lista)
        # 0.25.33: raz na SPRAWĘ I ZESTAW KODÓW — od 0.25.31 (SF-755) odczyt bierze tylko zadania z kodami zależności,
        # więc wynik dla O6 (Z6, Z7, W4) nie jest listą dla O7 (Z6). Bez zależności (`wolny`) — bez odczytu.
        self.assertEqual(wolania, [SPRAWA, SPRAWA])
        brac = [z for z in brac if z["id"] != "o8"]
        self.assertEqual([z["id"] for z in brac], ["o7", "w"])
        self.assertEqual([z["id"] for z, _ in pom], [O6["id"]])


class _KlientSprawy(_Klient):
    def __init__(self, kolejki, rodzenstwo, blad=None, kompletne=True):
        super().__init__(kolejki)
        self.rodzenstwo, self.blad, self.kompletne = rodzenstwo, blad, kompletne

    def w_organizacji(self, uuid):
        klon = _KlientSprawy(self.kolejki, self.rodzenstwo, self.blad, self.kompletne)
        klon.organizacja, klon.statusy, klon.komentarze = uuid, self.statusy, self.komentarze
        return klon

    def zadania_sprawy_stronami(self, tid):
        if self.blad:
            raise BladAPI(self.blad, kod=403)
        return {"zadania": list(self.rodzenstwo), "razem": len(self.rodzenstwo) + (0 if self.kompletne else 7),
                "kompletne": self.kompletne}


class TestNastepne(unittest.TestCase):
    def setUp(self):
        self.kat = Path(tempfile.mkdtemp())
        self.konf = SimpleNamespace(slug="klaudiusz-radziborz", tryb="kolejka",
                                    rejestr_floty=str(self.kat / "brak.json"), tempo_katalog=str(self.kat),
                                    adres="https://sf.test")
        self.orgi = [Organizacja("u1", "advertpro-co", "ADVERTpro.co", uprawnienia=["a", "b", "c"])]
        self._stare = (cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc)
        cli.konfiguracja.wczytaj = lambda: self.konf
        cli._tozsamosc = lambda kl: Tozsamosc("A", "agent", "sk", "user", False, self.orgi)

    def tearDown(self):
        cli.konfiguracja.wczytaj, cli._klient_bez_organizacji, cli._tozsamosc = self._stare

    def _uruchom(self, klient, **flagi):
        cli._klient_bez_organizacji = lambda konf: klient
        args = SimpleNamespace(**{"po_end_task": False, "sucho": False, "mimo_to": False, "json": False,
                                  "org": None, **flagi})
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            kod = cli.polecenie_nastepne(args)
        return kod, out.getvalue(), err.getvalue()

    WOLNE = {"id": "id-wolne", "external_id": "wolne", "title": "Zwykłe zadanie", "status": "queued",
             "priority": "low", "version": 1, "created_at": "2026-12-01T00:00:00Z"}

    def test_o6_pominiete_bierze_nastepne(self):
        kl = _KlientSprawy({"u1": [O6, self.WOLNE]}, RODZENSTWO)
        kod, out, err = self._uruchom(kl)
        self.assertEqual(kod, 0)
        self.assertEqual([s[1] for s in kl.statusy], ["id-wolne"])
        self.assertIn(f"pomijam {O6['external_id']}: czeka na W4 (queued)", err)

    def test_wszystko_czeka_nic_nie_bierze_json(self):
        kl = _KlientSprawy({"u1": [O6]}, RODZENSTWO)
        kod, out, _ = self._uruchom(kl, json=True)
        dane = json.loads(out)
        self.assertEqual((kod, kl.statusy, dane["podjete"], dane["powod"]), (0, [], None, "zaleznosci"))
        self.assertEqual(dane["pominiete"], [{"external_id": O6["external_id"], "powod": "czeka na W4 (queued)"}])

    def test_brak_uprawnien_do_listy_nie_bierze(self):
        kl = _KlientSprawy({"u1": [O6]}, RODZENSTWO, blad="brak uprawnienia")
        kod, out, err = self._uruchom(kl)
        self.assertEqual((kod, kl.statusy), (0, []))
        self.assertIn("zadań sprawy nie odczytałem", err)

    def test_niekompletna_lista_nie_bierze(self):
        # mutant watchera (bramka 99baeb5): niekompletna lista sprawy przyjęta jak pełna
        rodz = [_r("Z6", "completed"), _r("Z7", "completed"), _r("W4", "completed")]
        kl = _KlientSprawy({"u1": [O6]}, rodz, kompletne=False)
        kod, _, err = self._uruchom(kl)
        self.assertEqual((kod, kl.statusy), (0, []))
        self.assertIn("lista zadań sprawy niekompletna", err)

    def test_o2_pominiete_przypadek_14_12(self):
        kl = _KlientSprawy({"u1": [{**O2}, self.WOLNE]}, B3_14_12)
        kod, out, err = self._uruchom(kl)
        self.assertEqual([s[1] for s in kl.statusy], ["id-wolne"])
        self.assertIn(f"pomijam {O2['external_id']}: czeka na B3 (completed/queued)", err)

    def test_spelnione_bierze(self):
        rodz = [_r("Z6", "completed"), _r("Z7", "completed"), _r("W4", "completed")]
        kl = _KlientSprawy({"u1": [O6]}, rodz)
        kod, _, err = self._uruchom(kl)
        self.assertEqual([s[1] for s in kl.statusy], [O6["id"]], err)


if __name__ == "__main__":
    unittest.main()

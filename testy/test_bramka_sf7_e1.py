"""SF-7 bramka wyjścia, etap E1 „cień” (ADVERTPR-1775; decyzje 26.12: Q1 TAK, Q3 = 16:00, Q4 = agent wołający + kopia).

v1.1.0 (26.12.2026) - Kit 0.25.47: id ze sprawy+zdania+terminu (ponowiony wpis = bez dubla), tło z limitem, zadania tylko
  w Organizacjach floty, asystent domyślnie wyłączony, treść bez żargonu, `zlec` przez CLI (watcher 77c076d8, Agata)
v1.0.0 (26.12.2026) - APro Agents / ireneusz-localhost · Kit 0.25.46

CZEGO PILNUJĘ
1. Wykrywacz v14 w Kicie = kopia bez zmian (`wykrywacz_v14.py` po nagłówku, sha paczki w nagłówku).
2. Obietnica NASZA z terminem → zadanie-bramka (agent wołający, deadline, high, kategoria `obietnica`, znacznik);
   termin bez godziny → 16:00 (Q3); cytat `>` i obietnica „ich” → nic.
3. Idempotencja: to samo źródło i zdanie = ten sam znacznik → drugi raz bez zadania.
4. Bez terminu → tylko ślad + linia (E2 zatrzymałoby). Obietnica człowieka (`na_rzecz`) → kopia do koordynatora (Q4).
5. Hak `Klient._po_wyjsciu`: tylko `external`/`public`; `internal` nic; błąd bramki NIE przerywa wpisu (wynik wraca).
6. Wpięcie w `wpis`, `wpis_z_plikami`, `raport`, klon `w_organizacji`; `z_ustawien` + `SF_KIT_BRAMKA=wylaczona`.
7. `zlec`: termin w treści bez `--termin` → ślad `kickoff_bez_terminu`; z `--termin` nic.
8. Ślad: jsonl z prawami 600.
"""
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sf_kit import bramka  # noqa: E402
from sf_kit.api import Klient  # noqa: E402

TERAZ = datetime(2026, 12, 26, 17, 0, tzinfo=timezone.utc)      # pt 26.12, 18:00 w Warszawie


class SF:
    """Atrapa klienta: konto, zadania sprawy, zakładanie zadań, wiadomości."""

    def __init__(self, na_rzecz=None, zadania=None, blad_zadania=None, organizacja="o-adv"):
        self.na_rzecz, self.zadania, self.blad_zadania = na_rzecz, list(zadania or []), blad_zadania
        self.zalozone, self.wiadomosci, self.organizacja = [], [], organizacja

    def kim_jestem(self):
        return {"konto": {"id": "u-agent"}, "organizacje": [{"tenant_uuid": "o-adv", "slug": "advertpro-co"},
                                                             {"tenant_uuid": "o-firma", "slug": "firma"}]}

    def zadania_sprawy(self, ticket_id):
        return self.zadania

    def zaloz_zadanie(self, **kw):
        if self.blad_zadania:
            raise self.blad_zadania
        z = {"id": f"z-{len(self.zalozone) + 1}", "body_md": kw.get("tresc")}
        self.zalozone.append(kw)
        self.zadania.append(z)
        return z

    def wiadomosc_do(self, slug, tresc, **kw):
        self.wiadomosci.append((slug, tresc))
        return {}


def _bramka(plik, koordynator="agata"):
    linie = []
    b = bramka.Bramka(koordynator=koordynator, plik_sladu=plik, wypisz=linie.append)
    return b, linie


class TestWykrywacz(unittest.TestCase):
    def test_kopia_v14_bez_zmian_tresci(self):
        zrodlo = Path(bramka._V14.__file__).read_text(encoding="utf-8").splitlines(keepends=True)   # 1.7.0: v14 do porównania
        self.assertTrue(zrodlo[0].startswith("# sf_kit/wykrywacz_v14.py"))
        self.assertIn("cc12a66f", "".join(zrodlo[:4]))
        tresc = "".join(zrodlo[4:])
        self.assertTrue(tresc.startswith('"""SF-7 · wykrywacz terminów i obietnic (PoC) · henryk · 25.12.2026'))

    def test_obietnica_z_terminem_i_godzina_domyslna(self):
        o1 = bramka.analizuj("Wyślę poprawioną ofertę jutro do 14:00.", teraz=TERAZ, sprawa="t-1")
        o2 = bramka.analizuj("Prześlę wycenę w poniedziałek.", teraz=TERAZ, sprawa="t-1")
        self.assertEqual((o1[0].termin, o1[0].termin_zrodlo), ("2026-12-27T14:00+01:00", "wyrazenie"))
        self.assertEqual((o2[0].termin, o2[0].termin_zrodlo), ("2026-12-28T16:00+01:00", "domyslna_godzina"), "Q3: 16:00")

    def test_cytat_i_pytanie_to_nie_nasza_obietnica(self):
        tekst = "> Wyślę panu umowę jutro do 12:00.\n\nCzy pasuje termin?"
        self.assertEqual(bramka.analizuj(tekst, teraz=TERAZ), [])

    def test_id_ze_sprawy_zdania_i_terminu(self):
        a = bramka.analizuj("Wyślę ofertę jutro.", teraz=TERAZ, sprawa="t-7")[0].id
        b = bramka.analizuj("**Wyślę  ofertę jutro**", teraz=TERAZ, sprawa="t-7")[0].id      # znaczniki, spacje, kropka
        c = bramka.analizuj("Wyślę ofertę jutro.", teraz=TERAZ, sprawa="t-8")[0].id
        d = bramka.analizuj("Wyślę ofertę pojutrze.", teraz=TERAZ, sprawa="t-7")[0].id
        self.assertEqual(a, b)
        self.assertEqual(len({a, c, d}), 3)


class TestPoWyjsciu(unittest.TestCase):
    """Mechanizm haka na regułach v14 (zdania bez terminu v14 uznaje za obietnicę; v16.1 — nie, test niżej)."""
    def setUp(self):
        self.kat = tempfile.TemporaryDirectory()
        self.plik = Path(self.kat.name) / "bramka-slad.jsonl"
        bramka.ustaw_reguly(SimpleNamespace(bramka_reguly="v14"))

    def tearDown(self):
        bramka.ustaw_reguly(None)
        self.kat.cleanup()

    def _wolaj(self, tekst, sf, zrodlo_id="w-1", **kw):
        """Hak z ustaloną chwilą „teraz” (pt 26.12 18:00 w Warszawie)."""
        b, linie = _bramka(self.plik, **kw)
        with mock.patch.object(bramka, "analizuj", side_effect=_analizuj_teraz):
            wyniki = b.po_wyjsciu(sf, rodzaj="odpowiedź", ticket_id="t-1", tresc=tekst, zrodlo_id=zrodlo_id, numer="ADV-1")
        return wyniki, linie

    def test_0_25_48_slad_przed_sf_i_wynik_osobno(self):
        """Watcher 7d74341c: wolny SF (Kit kończy po 5 s) nie może zgubić wykrycia — „wykryto” przed wołaniem SF."""
        sf = SF()
        zapis_przed_sf = []
        stare = sf.zaloz_zadanie

        def zaloz(**kw):
            zapis_przed_sf.append(self.plik.exists() and "wykryto" in self.plik.read_text())
            return stare(**kw)
        sf.zaloz_zadanie = zaloz
        wyniki, _ = self._wolaj("Wyślę ofertę jutro do 14:00.", sf)
        self.assertEqual(zapis_przed_sf, [True], "wiersz „wykryto” jest w śladzie, zanim Kit zawoła SF")
        wiersze = [json.loads(x) for x in self.plik.read_text().splitlines()]
        self.assertEqual([w["etap"] for w in wiersze], ["wyjscie", "wykryto", "wynik"])
        self.assertEqual((wiersze[0]["zrodlo_id"], wiersze[0]["obietnic"]), ("w-1", 1))
        self.assertNotIn("zdanie", wiersze[0], "wiersz wyjścia bez treści")
        self.assertEqual(wiersze[1]["obietnica_id"], wiersze[2]["obietnica_id"])
        self.assertEqual((wiersze[1]["termin"], wiersze[2]["zadanie"]), ("2026-12-27T14:00+01:00", "z-1"))

    def test_0_25_49_wolne_me_wykryto_juz_jest(self):
        """Bramka 0.25.48: wolne `/me` (6 s) — wiersz „wykryto” musi być w śladzie, zanim Kit zapyta o `/me`."""
        sf = SF()
        przed_me = []
        stare = sf.kim_jestem

        def wolne_me():
            przed_me.append(self.plik.exists() and "wykryto" in self.plik.read_text())
            return stare()
        sf.kim_jestem = wolne_me
        self._wolaj("Wyślę ofertę jutro do 14:00.", sf)
        self.assertEqual(przed_me, [True])

    def test_0_25_49_tozsamosc_z_poczatku_polecenia_bez_drugiego_me(self):
        sf = SF()
        sf.tozsamosc_odpowiedz = sf.kim_jestem()
        sf.kim_jestem = mock.Mock(side_effect=AssertionError("drugie /me"))
        wyniki, _ = self._wolaj("Wyślę ofertę jutro do 14:00.", sf)
        self.assertEqual(len(sf.zalozone), 1)
        sf.kim_jestem.assert_not_called()

    def test_0_25_49_klient_pamieta_me_i_kopia_tez(self):
        k = Klient(baza="https://sf.example", klucz="K", organizacja="o-1")
        with mock.patch.object(k, "_wywolaj", return_value={"konto": {"id": "u"}}):
            k.kim_jestem()
        self.assertEqual(k.w_organizacji("o-2").tozsamosc_odpowiedz, {"konto": {"id": "u"}})

    def test_organizacja_klienta_sam_slad(self):
        sf = SF(organizacja="o-firma")
        wyniki, linie = self._wolaj("Wyślę ofertę jutro do 14:00.", sf)
        self.assertEqual(sf.zalozone, [])
        self.assertIn("spoza floty", wyniki[0]["uwaga"])
        self.assertIn("tylko ślad", linie[0])
        self.assertTrue(self.plik.exists())

    def test_tresc_zadania_bez_zargonu(self):
        sf = SF()
        self._wolaj("Prześlę wycenę w poniedziałek.", sf)
        tresc = sf.zalozone[0]["tresc"]
        for zargon in ("SF-7", "cień", "henryk", "kontrahent", "E1"):
            self.assertNotIn(zargon, tresc)
        self.assertIn("godzina przyjęta: 16:00", tresc)

    def test_zadanie_bramka_agent_wolajacy(self):
        sf = SF()
        wyniki, linie = self._wolaj("Dzień dobry. Wyślę poprawioną ofertę jutro do 14:00.", sf)
        (z,) = sf.zalozone
        self.assertEqual((z["agent_id"], z["ticket_id"], z["priorytet"], z["kategoria"], z["termin"]),
                         ("u-agent", "t-1", "high", "obietnica", "2026-12-27T14:00+01:00"))
        self.assertTrue(z["tytul"].startswith("Obietnica do 27.12 14:00: Wyślę poprawioną ofertę"))
        self.assertIn(bramka.ZNACZNIK.format(wyniki[0]["obietnica_id"]), z["tresc"])
        self.assertIn("→ zadanie-bramka z-1", linie[0])
        self.assertEqual(sf.wiadomosci, [], "agent pisze sam — bez kopii")

    def test_idempotencja_ponowiony_wpis_nowy_numer(self):
        """Watcher 77c076d8: SF odpowiada wolno, agent wysyła drugi raz — nowy numer wpisu, ta sama treść = 1 zadanie."""
        sf = SF()
        self._wolaj("Wyślę ofertę jutro do 14:00.", sf, zrodlo_id="w-1")
        wyniki, _ = self._wolaj("Wyślę ofertę jutro do 14:00.", sf, zrodlo_id="w-2")
        self.assertEqual(len(sf.zalozone), 1)
        self.assertEqual(wyniki[0]["uwaga"], "już zarejestrowana")

    def test_bez_terminu_tylko_slad(self):
        sf = SF()
        wyniki, linie = self._wolaj("Przygotuję dla Pana nową wycenę.", sf)
        self.assertEqual(sf.zalozone, [])
        self.assertIn("BEZ TERMINU", linie[0])
        wiersz = [json.loads(x) for x in self.plik.read_text().splitlines() if '"wykryto"' in x][0]
        self.assertEqual((wiersz["termin"], wiersz["reguly"]), (None, "henryk-v14+k1"))
        self.assertEqual(stat.S_IMODE(os.stat(self.plik).st_mode), 0o600)

    def test_obietnica_czlowieka_kopia_dla_koordynatora(self):
        sf = SF(na_rzecz="michal@firma.pl")
        self._wolaj("Wyślę umowę jutro do 10:00.", sf)
        (slug, tresc), = sf.wiadomosci
        self.assertEqual(slug, "agata")
        self.assertIn("w imieniu michal@firma.pl", tresc)
        self.assertIn("w imieniu michal@firma.pl", sf.zalozone[0]["tresc"])

    def test_blad_zakladania_nie_przerywa(self):
        sf = SF(blad_zadania=RuntimeError("403"))
        wyniki, linie = self._wolaj("Wyślę ofertę jutro do 14:00.", sf)
        self.assertIn("zadania-bramki nie założyłem", wyniki[0]["uwaga"])
        self.assertTrue(self.plik.exists())


_PRAWDZIWA = bramka.analizuj


def _analizuj_teraz(tekst, **kw):
    kw.pop("teraz", None)
    return _PRAWDZIWA(tekst, teraz=TERAZ, **kw)


class TestHakKlienta(unittest.TestCase):
    def _klient(self):
        k = Klient(baza="https://sf.example", klucz="K", organizacja="o-1")
        k.bramka = mock.Mock()
        k.bramka_w_tle = False
        return k

    def test_w_tle_wpis_wraca_przed_bramka(self):
        """Watcher 77c076d8: numer wpisu przed analizą — wpis wraca od razu, bramka kończy w tle, `czekaj` ma limit."""
        import threading
        start, koniec = threading.Event(), threading.Event()
        k = Klient(baza="https://sf.example", klucz="K", organizacja="o-1")
        k.bramka = mock.Mock()
        k.bramka.po_wyjsciu.side_effect = lambda *a, **kw: (start.wait(2), koniec.set())
        with mock.patch.object(Klient, "_wywolaj", return_value={"id": "w-1"}):
            wynik = k.wpis("t-1", "Wyślę jutro.", widocznosc="external")
        self.assertEqual(wynik, {"id": "w-1"})
        self.assertFalse(koniec.is_set(), "wpis czekał na bramkę")
        start.set()
        self.assertTrue(bramka.czekaj(2))
        self.assertTrue(koniec.is_set())
        self.assertIsNot(k.bramka.po_wyjsciu.call_args.args[0], k, "bramka pracuje na kopii klienta")

    def test_czekaj_limit_fail_open(self):
        import threading
        stop = threading.Event()
        bramka.w_tle(lambda: stop.wait(3))
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertFalse(bramka.czekaj(0.05))
        self.assertIn("nie zdążyła", err.getvalue())
        stop.set()
        bramka.czekaj(2)

    def test_tylko_wyjscia_do_kontrahenta(self):
        k = self._klient()
        with mock.patch.object(k, "_wywolaj", return_value={"id": "w-9"}):
            k.wpis("t-1", "Wyślę jutro.", widocznosc="internal")
            k.wpis("t-1", "Wyślę jutro.", widocznosc="external", rodzaj="message")
            k.raport("t-1", "Wyślę jutro.", widocznosc="public")
        self.assertEqual([c.kwargs["rodzaj"] for c in k.bramka.po_wyjsciu.call_args_list], ["odpowiedź", "raport"])
        self.assertEqual(k.bramka.po_wyjsciu.call_args_list[0].kwargs["zrodlo_id"], "w-9")

    def test_wpis_z_plikami(self):
        k = self._klient()
        with mock.patch.object(k, "_wywolaj_surowo", return_value={"id": "w-3"}), \
                mock.patch("sf_kit.multipart.sprawdz_pliki", side_effect=lambda pliki: pliki), \
                mock.patch("sf_kit.multipart.zloz", return_value=(b"x", "multipart/form-data")):
            k.wpis_z_plikami("t-1", "Dośle plik jutro.", [Path(__file__)], widocznosc="external")
        self.assertEqual(k.bramka.po_wyjsciu.call_args.kwargs["rodzaj"], "wpis z plikami")

    def test_blad_bramki_nie_przerywa_wpisu(self):
        k = self._klient()
        k.bramka.po_wyjsciu.side_effect = RuntimeError("wykrywacz padł")
        err = io.StringIO()
        with mock.patch.object(k, "_wywolaj", return_value={"id": "w-1"}), redirect_stderr(err):
            wynik = k.wpis("t-1", "Wyślę jutro.", widocznosc="external")
        self.assertEqual(wynik, {"id": "w-1"})
        self.assertIn("wpis JEST wysłany", err.getvalue())

    def test_klon_niesie_bramke(self):
        k = self._klient()
        self.assertIs(k.w_organizacji("o-2").bramka, k.bramka)

    def test_z_ustawien_i_wylacznik(self):
        konf = SimpleNamespace(bramka_tryb="cien", koordynator_skrzynka="agata")
        self.assertIsInstance(bramka.z_ustawien(konf), bramka.Bramka)
        self.assertIsNone(bramka.z_ustawien(SimpleNamespace(bramka_tryb="wylaczona")))
        # 0.25.47: pusty tryb = zależnie od profilu (klient z asystentem: wyłączona, flota: cień)
        self.assertIsNone(bramka.z_ustawien(SimpleNamespace(bramka_tryb="", profil="asystent")))
        for profil in ("worker", "koordynator"):
            self.assertIsInstance(bramka.z_ustawien(SimpleNamespace(bramka_tryb="", profil=profil)), bramka.Bramka)
        self.assertIsInstance(bramka.z_ustawien(SimpleNamespace(bramka_tryb="cien", profil="asystent")), bramka.Bramka)
        self.assertEqual(bramka.organizacje_floty(SimpleNamespace(bramka_organizacje="")), ("advertpro-co", "sf"))
        self.assertEqual(bramka.organizacje_floty(SimpleNamespace(bramka_organizacje="a, b")), ("a", "b"))
        with mock.patch.dict(os.environ, {"SF_KIT_BRAMKA": "wylaczona"}):
            self.assertIsNone(bramka.z_ustawien(konf))


class TestKickoff(unittest.TestCase):
    def test_termin_w_tresci_bez_flagi_slad(self):
        with tempfile.TemporaryDirectory() as kat:
            plik = Path(kat) / "s.jsonl"
            b, linie = _bramka(plik)
            with mock.patch.object(bramka, "terminy_przyszle", side_effect=lambda t, **k: bramka_terminy(t)):
                b.kickoff(tresc="Zrób wycenę jutro do 12:00.", termin_podany=None, ticket_id="t-1", zadanie_id="z-1")
                b.kickoff(tresc="Zrób wycenę jutro do 12:00.", termin_podany="2026-12-27", ticket_id="t-1")
            wiersze = plik.read_text().splitlines()
            self.assertEqual(len(wiersze), 1)
            self.assertEqual(json.loads(wiersze[0])["rodzaj"], "kickoff_bez_terminu")
            self.assertIn("nie ma `--termin`", linie[0])


from testy.test_zlec_statek_1767 import ZlecZAtrapa  # noqa: E402


class TestZlecPrzezCli(ZlecZAtrapa):
    """Watcher 77c076d8 / Agata pkt 4: `sf-kit zlec` z terminem w treści, bez `--termin` → ślad bramki (przez CLI)."""

    def setUp(self):
        super().setUp()
        self.kat = tempfile.TemporaryDirectory()
        self.plik = Path(self.kat.name) / "s.jsonl"
        self.linie = []
        self.kl.bramka = bramka.Bramka(plik_sladu=self.plik, wypisz=self.linie.append)

    def tearDown(self):
        super().tearDown()
        self.kat.cleanup()

    def test_termin_w_tresci_bez_flagi(self):
        with mock.patch.object(bramka, "terminy_przyszle", side_effect=lambda t, **k: bramka_terminy(t)):
            kod, _, _ = self.zlec(agent_slug="arek", tresc="Wyślij klientowi ofertę jutro do 12:00.")
        self.assertEqual(kod, 0)
        self.assertEqual(len(self.kl.zalozone), 1, "zlecenie i tak powstaje (cień)")
        wiersz = json.loads(self.plik.read_text().splitlines()[0])
        self.assertEqual((wiersz["rodzaj"], wiersz["sprawa"], wiersz["zrodlo_id"]), ("kickoff_bez_terminu", "t-1", "nowe"))
        self.assertIn("nie ma `--termin`", self.linie[0])

    def test_z_flaga_termin_bez_sladu(self):
        with mock.patch.object(bramka, "terminy_przyszle", side_effect=lambda t, **k: bramka_terminy(t)):
            kod, _, _ = self.zlec(agent_slug="arek", tresc="Wyślij ofertę jutro do 12:00.", termin="2026-12-27T12:00")
        self.assertEqual((kod, self.plik.exists()), (0, False))

    def test_blad_bramki_nie_psuje_zlecenia(self):
        self.kl.bramka = mock.Mock()
        self.kl.bramka.kickoff.side_effect = RuntimeError("padło")
        kod, _, err = self.zlec(agent_slug="arek", tresc="Zrób to jutro.")
        self.assertEqual((kod, len(self.kl.zalozone)), (0, 1))


def bramka_terminy(tekst):
    return [t.data for t in bramka.wykrywacz.terminy(tekst, TERAZ) if t.data and not t.przeszly]


if __name__ == "__main__":
    unittest.main()

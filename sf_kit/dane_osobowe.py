"""Dane osobowe w wyjściu Kita — maskowanie e-maili i telefonów tak samo jak w SalesForge (0.25.3, AU-1 P1–P4).

v1.0.0 (17.12.2026) - APro Agents / borys-sf · Audyt 1 v2 (ADVERTPR-1523, wpis d6a1e650), polecenie Agaty 17.12:
  „P1–P5 dane osobowe w karcie leada (maskowanie e-mail/telefon w kontekście agenta)”.

DLACZEGO
Karta leada (`sf-kit leady <numer>`) i lista leadów wklejały imię, e-mail i telefon osoby do kontekstu agenta —
a stamtąd do logów modelu i do notatek. Agent do pracy z leadem potrzebuje wiedzieć, KTO to jest (imię, firma),
a nie znać adresu i numeru: odpowiedź do klienta idzie przez SalesForge (`odpowiedz`), który zna kontakt sam.

TE SAME ZNACZNIKI CO SF
`[e-mail]` i `[numer]` — wzorce przepisane 1:1 z modułu leadów CRM w SF (`backend/app/modules/zrodla/`) (SF PROD 81fb5cf8).
Dwa różne zapisy tej samej zasłony (Kit maskował do części przed „@”) czytałyby się jak dwie różne reguły.

CZEGO TU NIE MA (świadomie)
· Treść wpisów spraw nie jest maskowana: agent bywa w niej proszony o konkretny adres (np. dopisanie do białej listy).
· `pomiar_stron.bez_adresow` zostaje: to dziennik zmian ZESPOŁU (kto zmienił ustawienie), nie dane klientów.
"""
from __future__ import annotations

import re

E_MAIL = "[e-mail]"
NUMER = "[numer]"

#: Wzorce jak w SF (moduł leadów CRM): adres z domeną, numer od 7 znaków (cyfry, spacje, myślniki, opcjonalny „+”).
_ADRES = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_NUMER = re.compile(r"\+?\d[\d\s-]{5,}\d")

#: Pola osoby, które są samym kontaktem — maskowane w całości, nawet gdy wartość nie pasuje do wzorca.
POLA_KONTAKTU = ("email", "e_mail", "mail", "telefon", "phone", "tel")


_DATA = re.compile(r"\d{4}-\d{2}-\d{2}")


def _numer(m: re.Match) -> str:
    # Jedyna różnica wobec SF: data ISO (`2026-12-17`) pasuje do wzorca numeru, a w wyjściu Kita (tytuły, karty)
    # bywa często. SF stosuje wzorzec tylko do komunikatów błędów, gdzie dat nie ma.
    return m.group(0) if _DATA.fullmatch(m.group(0).strip()) else NUMER


def maskuj_tekst(tekst):
    """Tekst z adresami e-mail i numerami telefonów zastąpionymi znacznikami SF. Nie-napis wraca bez zmian."""
    if not isinstance(tekst, str):
        return tekst
    return _NUMER.sub(_numer, _ADRES.sub(E_MAIL, tekst))


def maskuj_osobe(osoba):
    """Kopia słownika osoby: pola kontaktu zasłonięte w całości, pozostałe napisy przez `maskuj_tekst`.

    Imię i nazwisko zostaje — agent ma wiedzieć, z kim ma do czynienia (to też jest w SF na karcie)."""
    if not isinstance(osoba, dict):
        return osoba
    wynik = {}
    for klucz, wartosc in osoba.items():
        if klucz in POLA_KONTAKTU and wartosc:
            wynik[klucz] = E_MAIL if "mail" in klucz else NUMER
        else:
            wynik[klucz] = maskuj_tekst(wartosc)
    return wynik


SLOWNIKI_OSOBY = ("osoba", "kontakt")


def maskuj_rekurencyjnie(wartosc):
    """Dla `--json`: słowniki `osoba`/`kontakt` przez `maskuj_osobe`, pola kontaktu zasłonięte w całości.

    Pozostałych napisów NIE ruszamy — w JSON-ie są identyfikatory, znaczniki czasu i liczby, które wzorzec numeru
    by zniszczył, a program czytający JSON polega na nich dosłownie."""
    if isinstance(wartosc, dict):
        wynik = {}
        for k, v in wartosc.items():
            if k in SLOWNIKI_OSOBY and isinstance(v, dict):
                wynik[k] = maskuj_osobe(v)
            elif k in POLA_KONTAKTU and isinstance(v, str) and v:
                wynik[k] = E_MAIL if "mail" in k else NUMER
            else:
                wynik[k] = maskuj_rekurencyjnie(v)
        return wynik
    if isinstance(wartosc, list):
        return [maskuj_rekurencyjnie(v) for v in wartosc]
    return wartosc


OSTRZEZENIE_PELNE = ("UWAGA: pokazuję pełne dane osobowe (--pelne). Nie wklejaj ich do notatek, wpisów ani "
                     "odpowiedzi — kontakt z osobą idzie przez SalesForge.")

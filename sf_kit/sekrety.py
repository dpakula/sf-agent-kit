"""Maskowanie sekretów w zapisach Kita (ślad bramki obietnic, dziennik audytu) — `maskuj(tekst)`.

v1.5.0 (31.12.2026) - APro Agents / ireneusz-localhost · fałszywy alarm przy śladzie Stron (bramka SF-792): id obrazu
  (32 hex) po `asset:` i w `/assets/img/[wN/]` oraz znacznik czasu `RRRRMMDDTHHMMSSZ` w nazwie pliku to nie sekret

v1.1.0 (30.12.2026) - APro Agents / ireneusz-localhost · reguły przeniesione z `bramka.py` (1.6.0 / 0.25.62–0.25.67) i:
  * „password is X”, „the pin was X”, „token = X” po angielsku (dotąd tylko polskie „hasło to/jest/brzmi X”);
  * „hasło do Wi-Fi to X”, „PIN do bramy jest X” — opis między słowem a „to/jest/brzmi” (uwaga z bramki 27.12);
  * fałszywe trafienie: „Hasło jest w sejfie” → „Hasło jest [sekret] sejfie”. Reguły „zawsze” nie biorą za wartość
    słowa z listy NIE_WARTOSC (przyimki, partykuły, słowa o stanie hasła) — „hasło jest tajemnica” dalej ukryte.

Kit NIE zmienia treści wpisów wysyłanych do SF — to treść, którą człowiek albo agent świadomie wysyła. Maskujemy lokalne
zapisy Kita, które mogłyby utrwalić sekret bez woli autora (ślad bramki, dziennik audytu).

v1.4.0 (30.12.2026, ADVERTPR-1601): słowo Klucz/Hasło + zwykłe zdanie nie zatrzymuje wiadomości do klienta — „Klucz będzie
  o 8:00” (dwukropek w godzinie to nie separator), „Klucz API to osobna umowa”, „Hasło Wi-Fi zmienimy jutro” (skrót i słowo
  z myślnikiem to nazwa, nie wartość), „Hasło to osobna sprawa”, „password is reset daily” (zdanie płynie dalej), „Hasło
  będzie jutro / o 8:00”, „Klucz: odbiór w recepcji”. Wartość z cyfrą, znakiem, `_`, „zielonyKot”, kod „ABCD-EFGH-1234”,
  ostatnie słowo zdania („hasło to tajemnica”), „Hasłem X” i hasło w nowej linii pod „Hasło:” — dalej STOP.
v1.3.0 (30.12.2026): pozostałe luki z przeglądu dd006581 — „hasło będzie/było X”, opis do 7 słów (bez przecinka),
  „klucz/token to X” (gdy wartość wygląda na sekret), „passphrase is X”, wartość po adresie e-mail (gdy wygląda na sekret).
v1.2.0 (30.12.2026): `sprawdz_przed_wysylka` — treść wpisu, która wygląda na sekret (te same reguły co `maskuj`):
  * wewnętrzna (zespół) → ostrzeżenie na stderr z fragmentem już zamaskowanym, wpis wychodzi;
  * do klienta (`external`/`public`, poczta) → STOP przed wysłaniem (`SekretWTresci`, kod 2): wiadomości do klienta nie
    da się cofnąć. Świadomie: `--mimo-sekretu` (`OPCJE["mimo_sekretu"]`) — wtedy samo ostrzeżenie.
"""
from __future__ import annotations

import re

#: Słowa, które po „hasło to/jest/brzmi”, „password is” NIE są wartością hasła (fałszywe trafienia, przegląd 30.12).
NIE_WARTOSC = (
    "w", "we", "na", "do", "u", "z", "ze", "za", "po", "od", "przy", "pod", "nad", "dla", "bez",
    "nie", "już", "juz", "też", "tez", "tam", "tu", "tutaj", "gdzieś", "gdzies", "teraz", "zawsze", "nadal", "wciąż",
    "wciaz", "jeszcze", "bardzo", "zbyt", "za", "ok", "takie", "taki", "inne", "inny", "nowe", "nowy", "stare", "stary",
    "to", "jest", "był", "było", "byl", "bylo", "a", "i", "lub", "albo", "ale", "oraz",
    "poprawne", "prawidłowe", "prawidlowe", "niepoprawne", "nieprawidłowe", "nieprawidlowe", "błędne", "bledne", "złe",
    "zle", "dobre", "ważne", "wazne", "nieważne", "niewazne", "zmienione", "ustawione", "zapisane", "wymagane", "puste",
    "słabe", "slabe", "silne", "krótkie", "krotkie", "długie", "dlugie", "tajne", "jawne", "znane", "nieznane",
    "wspólne", "wspolne", "proste", "łatwe", "latwe", "trudne", "skomplikowane", "zablokowane", "wygasłe", "wygasle", "aktualne", "nieaktualne", "potrzebne",
    "in", "on", "at", "the", "a", "an", "not", "now", "still", "set", "changed", "required", "wrong", "correct",
    "invalid", "valid", "expired", "missing", "empty", "stored", "saved", "same", "different", "weak", "strong",
    "dostępne", "dostepne", "generowane", "przechowywane", "tylko", "używane", "uzywane", "jednorazowe", "wysyłane", "wysylane",
    "wysłane", "wyslane", "minimum", "min", "obowiązkowe", "obowiazkowe", "opcjonalne", "konieczne", "niezbędne", "niezbedne",
    "ustawiane", "tworzone", "nadawane", "podane", "podawane", "resetowane", "unikalne", "bezpieczne", "indywidualne", "domyślne",
    "domyslne", "tymczasowe", "startowe", "osobno", "państwu", "panu", "pani", "pan", "przewodnim", "wyślę", "wysle", "wyślemy",
    "wyslemy", "prześlę", "przesle", "prześlemy", "przeslemy", "przyjdzie", "przyślę", "podam", "podamy", "poda", "ustawi",
    "ustawisz", "będzie", "bedzie", "przekażę", "przekaze", "przekażemy", "przekazemy", "4-cyfrowy", "4-cyfrowe", "6-cyfrowy", "6-cyfrowe",
    "zmieniane", "zmieniony", "gotowe", "gotowy", "generated", "used", "managed", "revoked", "optional", "rotated", "shared", "needed", "only", "sent", "available", "temporary",
    "unique", "secure", "created", "hidden", "active", "being", "your", "our",
    # 1.4.0 (ADVERTPR-1601, 30.12): czas i polecenia w zwykłym zdaniu do klienta — „Hasło będzie o 8:00”, „Hasło: proszę zmienić”
    "o", "około", "okolo", "ok.", "jutro", "dziś", "dzis", "dzisiaj", "pojutrze", "rano", "wieczorem", "później", "pozniej",
    "wkrótce", "wkrotce", "niedługo", "niedlugo", "proszę", "prosze", "prosimy", "zmień", "zmien", "ustaw", "wpisz", "zgodnie",
    "według", "wedlug", "wg", "jak", "brak",
)
#: Słowo z listy zwalnia tylko jako CAŁA wartość (za nim najwyżej interpunkcja, potem odstęp albo koniec): „Nowe!23x” to hasło.
_NIE_WARTOSC = r"(?!(?:" + "|".join(sorted({re.escape(s) for s in NIE_WARTOSC}, key=len, reverse=True)) + r")[.,;:!?)”\"']*(?:\s|$))"
#: Numer sprawy („ADVERTPR-1601”) i UUID jako wartość — to identyfikator w zdaniu, nie sekret.
_NIE_ID = r"(?![A-Za-z]{2,12}-\d+\b)(?![0-9a-fA-F]{8}-[0-9a-fA-F]{4}-)"

#: Wartość po „klucz/token to …”: co najmniej 6 znaków, z cyfrą i literą, `_` albo wielką literą w środku — nie „e-mail”, „0,5 zł”,
#: „24-godzinny” (bramka 30.12: zwykłe zdania zatrzymywały wiadomość do klienta).
_WYGLADA = r"(?!\d+-[a-ząćęłńóśźż]+\b)(?=\S{6})(?=\S*[A-Za-z]\S*\d|\S*\d\S*[A-Za-z]|\S*_|\S+?(?-i:[A-Z]))"
#: 1.4.0: zwykłe słowo, po którym zdanie płynie dalej („Hasło to osobna sprawa”, „password is reset daily”) — to nie wartość.
#: 1.4.1 (bramka 30.12): po „i/a/oraz/do/dla/od/…” i po słowie z wielkiej litery to dalej może być hasło („hasło to zielonykot
#: i proszę je zmienić”) — wtedy STOP.
_DALEJ_HASLO = r"(?:i|a|oraz|lub|albo|ale|do|dla|od|pisane|bez|proszę|prosze|login|and|or|but|for|to|please)\b"
_ZDANIE = r"(?!(?-i:[a-ząćęłńóśźż]+)\s+(?!" + _DALEJ_HASLO + r")(?-i:[a-ząćęłńóśźż]+\b))"
#: Koniec CAŁEGO słowa (najwyżej interpunkcja, potem odstęp albo koniec): „8:00!Kotek7”, „ABC!zima26”, „24h!Zima” to hasła.
_KONIEC = r"[.,;:!?)”\"']*(?:\s|$)"
#: 1.4.0: godzina, data, liczba z jednostką i krótki skrót z literą („8:00”, „31.12”, „24h”, „2FA”, „B2B”) — nie wartość.
_NIE_CZAS = (r"(?!\d{1,2}[:.]\d{2}(?:[:.]\d{2,4})?" + _KONIEC + r")(?!\d+(?:[.,]\d+)?(?:h|min|zł|szt|dni|godz|%)" + _KONIEC + r")"
             r"(?!(?-i:(?=[A-Z0-9]*[A-Z])[A-Z0-9]{2,3})" + _KONIEC + r")")
#: 1.4.0: wartość bez dwukropka „wygląda” na sekret: cyfra, `_`, znak spoza liter, wielka litera w środku. Nazwa jako CAŁE słowo
#: nie: skrót („API”, „HTTPS”), „OAuth”, „Wi-Fi”, „SMS-em”.
_WYGLADA_BEZ = (r"(?!(?-i:[A-Z]{2,5}|OAuth)" + _KONIEC + r")(?!(?-i:(?:[A-Z]?[a-ząćęłńóśźż]{1,5}|[A-Z]{2,5})-[A-Z]?[a-ząćęłńóśźż]{1,5})" + _KONIEC + r")"
                r"(?=\S*\d|\S*_|\S*[^\w\s.,;:!?)\]]|\S+?(?-i:[A-Z]))")
#: 1.5.0: człon `20261231T101010Z` (znacznik czasu UTC w nazwach plików Kita, np. `strony-…-przed-pola-<czas>.json`).
_CZLON = r"(?-i:\d{8}T\d{6}Z|[a-z]+|[A-Z][a-z]*|[A-Z]+|\d{1,8}|v\d+)"
_NIE_NAZWA = r"(?!-)(?!" + _CZLON + r"(?:[-_]+" + _CZLON + r"){2,40}(?![A-Za-z0-9_\-]))"
#: 1.5.0: plik stanu, który Kit sam zapisuje (`strony-<serwis>-przed-pola-<czas>.json`) — nazwa serwisu bywa z cyfrą („mg4-lodz”).
#: Człony do 20 znaków i końcówka z czasem; wzorzec pasuje też od środka nazwy serwisu (skan rusza po każdym łączniku).
_NIE_PLIK_STANU = r"(?!(?:[a-z0-9]{1,20}-){1,12}(?:przed|cofnij)-[a-z\-]{2,30}-\d{8}T\d{6}Z(?![A-Za-z0-9_\-]))"
_NIE_ID_OBRAZU = (r"(?!(?:(?<=asset:)|(?<=/assets/img/)|(?<=/assets/img/w\d{3}/)|(?<=/assets/img/w\d{4}/))[0-9a-f]{32}"
                  r"(?![A-Za-z0-9_\-]))")

#: 1.6.0: sekrety, które nie mogą trafić do śladu (zdanie wiadomości bywa z hasłem albo kluczem): klucze SF, Stripe,
#: Anthropic, JWT, Bearer, hasła w adresach, wartość po słowach hasło/klucz/token/…, długie ciągi losowe.
_SEKRETY = [
    (re.compile(r"\b(?:sfk|sk_live|sk_test|rk_live|pk_live)_[A-Za-z0-9_\-]{4,}"), "[sekret]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}"), "[sekret]"),
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "[sekret]"),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]{5,}"), "[sekret]"),
    (re.compile(r"(?i)\b(bearer)\s+\S+"), r"\1 [sekret]"),
    (re.compile(r"(?i)\b(\w+://[^:/\s]+:)[^@\s]+@"), r"\1[sekret]@"),
    # słowo-klucz (z odmianą i przedrostkiem, np. DB_PASSWORD, hasła, tokenem), do pięciu słów opisu bez przecinka
    # i kropki („hasło do panelu klienta: X”), potem `:` albo `=`; numer sprawy albo UUID jako wartość zostaje
    # 1.4.0: dwukropek w godzinie („Klucz będzie o 8:00”) to nie separator; po „klucz/token:” zwykłe słowo, za którym zdanie
    # płynie dalej („Klucz: odbiór w recepcji”), to opis — hasło/PIN/password z dwukropkiem dalej zawsze jako wartość
    (re.compile(r"(?i)\b([A-Za-z0-9_]*(?:has[łl]\w*|password|passwd|pass|(?P<kl>klucz(?!ow[aeyi])\w*|key|token\w*)|secret|sekret\w*|pin|"
                r"api[_-]?key)(?:\s+[^\s:=,.;]+){0,5}?(?:[*_`]|</?\w+>){0,4}\s*(?:=|(?<!\d):|:(?!\d))(?:[*_`]|</?\w+>){0,4}\s*)"      # „**Hasło:** X”, „<b>Hasło:</b> X”
                + _NIE_WARTOSC + r"(?(kl)" + _ZDANIE + r"|)(?![A-Z]{2,12}-\d+\b)(?![0-9a-f]{8}-[0-9a-f]{4}-)(\"[^\"]*\"|'[^']*'|\S+)"), r"\1[sekret]"),
    # „login jan / X”, „użytkownik: jan / X”, „user jan/X” — część po ukośniku to hasło
    # 1.5.0: granica słowa po nazwie pola — `/Users/jan/plik` (ścieżka domowa macOS) to nie „user jan / hasło”
    # Po ukośniku nazwa pola liczy się tylko ze spacją albo `:`/`=` za nią: „https://x.example/login jan / X” to dalej hasło.
    (re.compile(r"(?i)(?:(?<![/\\])\b|(?<=[/\\])(?=[^\W\d_]+\s*[\s:=]))((?:login|loginem|użytkownik|uzytkownik|user(?:name)?)\b\s*[:=]?\s*\S+?\s*/\s*)(\S+)"),
     r"\1[sekret]"),
    # bez dwukropka, ZAWSZE (jak 0.25.65): „hasło to/jest/brzmi X”, „hasłem X”, „PIN to/jest X” — wprost zapowiedź wartości;
    # 1.1.0: także z opisem między słowem a „to/jest/brzmi” (do 4 słów: „hasło do Wi-Fi to X”) i bez słów NIE_WARTOSC
    (re.compile(r"(?i)\b((?:has[łl]o|pin)(?:\s+[^\s:=,.;]+){0,7}?\s+(?:to|jest|brzmi|b[ęe]dzie|by[łl]o)\s+|(?P<hm>has[łl]em)\s+)(?![:=\[])"
                + _NIE_WARTOSC + _NIE_ID + _NIE_CZAS + r"(?(hm)|" + _ZDANIE + r")(\S+)"), r"\1[sekret]"),
    # 1.1.0: po angielsku, ZAWSZE: „password is X”, „the PIN was X”, „api key is X”, „token: X” (dwukropek łapie reguła wyżej)
    (re.compile(r"(?i)\b((?:password|passwd|passcode|passphrase|pin|token|secret|api[\s_-]?key)(?:\s+[^\s:=,.;]+){0,3}?\s+"
                r"(?:is|was|=)\s+)(?![:=\[])" + _NIE_WARTOSC + _NIE_ID + _NIE_CZAS + _ZDANIE + r"(\S+)"), r"\1[sekret]"),
    # 1.3.0: „klucz to X”, „token jest X”, „klucz do API będzie X” — tylko gdy wartość WYGLĄDA na sekret (cyfra, _, znak
    # spoza liter, wielka litera w środku): „klucz to podstawa sukcesu”, „token to coś, co…” zostają
    (re.compile(r"(?i)\b((?:klucz|token)(?:\s+[^\s:=,.;]+){0,4}?\s+(?:to|jest|b[ęe]dzie|by[łl])\s+)(?![:=\[])"
                + _NIE_WARTOSC + _NIE_ID + _WYGLADA + r"(\S+)"), r"\1[sekret]"),
    # 1.3.0: wartość po adresie e-mail („jan@firma.pl / X”, „jan@firma.pl:X”, „jan@firma.pl X”) — gdy wygląda na sekret;
    # „jan@firma.pl: dziękuję” zostaje
    # tylko po „/” albo „:” (nie po spacji): stopka „jan@firma.pl +48 600 100 200”, „biuro@firma.pl – odpowiemy” zostaje
    # (uwaga z przeglądu 30.12); numer telefonu („+48…”) i myślnik nie są wartością
    (re.compile(r"(\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\s*[/:]\s*)" + _NIE_ID + r"(?![+–—-])(?!\d[\d\s-]{5,}\b)(?!\S+@\S+\.)"
                r"(?=\S*[A-Za-z])(?=\S*\d)(?=\S{6})(?!\[sekret\])([^\s,;]+)"), r"\1[sekret]"),
    # bez dwukropka i bez „to/jest”: „Hasło X”, „PIN 4821”, „password X”, „klucz X”, „token X” — wartość maskowana tylko,
    # gdy wygląda na sekret (cyfra, _, znak spoza liter, wielka litera w środku): „hasło nie działa”, „klucz do sukcesu”
    # zostają; numer sprawy i UUID też (0.25.66, watcher c6113b36 i 95685904)
    (re.compile(r"(?i)\b((?:has[łl]o|has[łl]a|pin|password|passwd|klucz|kluczem|token)\s+(?:[=|–—-]\s+)?)(?![:=\[])(?![|–—-]\s)"   # „Hasło – X”, „| Hasło | X |”
               
                r"(?![A-Za-z]{2,12}-\d+\b)(?![0-9a-fA-F]{8}-[0-9a-fA-F]{4}-)" + _NIE_CZAS + _WYGLADA_BEZ + r"(\S+)"), r"\1[sekret]"),
    # długie ciągi losowe (≥ 32, cyfra i litera) — tylko w polach z treścią; UUID zostaje (to identyfikatory w zdaniu)
    # i nazwa ze słów i liczb („oferta-2026-12-kampania-noworoczna-v2” w adresie albo nazwie pliku) — to nie jest ciąg losowy
    # 1.5.0 (bramka SF-792): id obrazu SF (32 hex = skrót zawartości) po `asset:` i w ścieżce `/assets/img/[wN/]` — adres
    # pliku w serwisie, nie sekret; wyjątek TYLKO dla dokładnie 32 małych hex w tych miejscach.
    (re.compile(r"\b(?![0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b)" + _NIE_NAZWA + _NIE_PLIK_STANU + _NIE_ID_OBRAZU +
                r"(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{32,}\b"), "[sekret]"),
]


def maskuj(tekst):
    """Tekst bez sekretów (przed zapisem do śladu albo dziennika). Nie-tekst bez zmian."""
    if not isinstance(tekst, str) or not tekst:
        return tekst
    for wzorzec, zamiana in _SEKRETY:
        tekst = wzorzec.sub(zamiana, tekst)
    return tekst


#: Opcje bieżącego polecenia (CLI ustawia po parsowaniu argumentów; jeden proces = jedno polecenie).
OPCJE: dict = {"mimo_sekretu": False}
WYJSCIA_DO_KLIENTA = ("external", "public")


class SekretWTresci(Exception):
    """Treść do klienta wygląda na sekret — nic nie wysłano (CLI: kod 2)."""


def fragmenty_z_sekretem(tresc: str, ile: int = 3) -> list[str]:
    """Linie treści, w których `maskuj` coś ukrył — w postaci JUŻ zamaskowanej (komunikat nie powtarza sekretu)."""
    wynik = []
    linie = (tresc or "").splitlines()
    for i, linia in enumerate(linie):
        if re.search(r"[:=][*_`\s]*$", linia):          # „Hasło:” i wartość w następnej linii (jeden wyraz) — częste w mailach
            dalej = next((x.strip() for x in linie[i + 1:] if x.strip()), "")
            if dalej and len(dalej.split()) == 1:
                linia = f"{linia.rstrip()} {dalej}"
        m = maskuj(linia)
        if m != linia:
            wynik.append(" ".join(m.split())[:160])
            if len(wynik) >= ile:
                break
    return wynik


def sprawdz_przed_wysylka(tresc: str | None, widocznosc: str, rodzaj: str = "wpis", wypisz=None) -> list[str]:
    """Fragmenty z sekretem (zamaskowane); pusta lista = czysto. Do klienta bez `--mimo-sekretu` → `SekretWTresci`."""
    import sys as _sys
    fragmenty = fragmenty_z_sekretem(tresc or "")
    if not fragmenty:
        return []
    wypisz = wypisz or (lambda t: print(t, file=_sys.stderr))
    lista = "\n".join(f"  · {f}" for f in fragmenty)
    if widocznosc in WYJSCIA_DO_KLIENTA and not OPCJE.get("mimo_sekretu"):
        raise SekretWTresci(f"NIC NIE WYSŁAŁEM: {rodzaj} do klienta wygląda, jakby zawierał sekret (hasło, klucz, token):\n"
                            f"{lista}\nUsuń go z treści (sekret przekaż kanałem do tego przeznaczonym). Jeśli to nie sekret "
                            f"albo wysyłasz go świadomie: powtórz z `--mimo-sekretu`.")
    wypisz(f"UWAGA: {rodzaj} wygląda, jakby zawierał sekret (hasło, klucz, token) — wysyłam, bo "
           f"{'użyto --mimo-sekretu' if widocznosc in WYJSCIA_DO_KLIENTA else 'to wpis wewnętrzny'}; wpisy w SF zostają "
           f"na stałe:\n{lista}")
    return fragmenty


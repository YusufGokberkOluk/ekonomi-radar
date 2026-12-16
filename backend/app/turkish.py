"""Türkçe metin yardımcıları: sayı biçimi ve ek uyumu.

Haber dilinde "2017'den bu yana", "2019'dan bu yana", "2003'ten bu yana" gibi ekler
sayının okunuşunun son kelimesine göre değişir (ünlü uyumu + ünsüz sertleşmesi).
Bu modül bunu kurallı olarak hesaplar; böylece otomatik yazılan metinler doğal okunur.
"""

import datetime as dt

_UNITS = ["", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz"]
_TENS = ["", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan"]
_BACK_VOWELS = set("aıou")
_FRONT_VOWELS = set("eiöü")
_HARD_CONSONANTS = set("fstkçşhp")

MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
          "Eylül", "Ekim", "Kasım", "Aralık"]
MINUS = "−"


def last_word(n: int) -> str:
    """Bir tam sayının okunuşundaki son kelime (ek uyumu bu kelimeye bakar)."""
    n = abs(n)
    if n == 0:
        return "sıfır"
    if n % 10:
        return _UNITS[n % 10]
    if n % 100:
        return _TENS[(n % 100) // 10]
    if n % 1000:
        return "yüz"
    if n % 1_000_000:
        return "bin"
    return "milyon"


def _last_vowel(word: str) -> str:
    for ch in reversed(word):
        if ch in _BACK_VOWELS or ch in _FRONT_VOWELS:
            return ch
    return "e"


def ablative(n: int) -> str:
    """Ayrılma eki, kesme işaretiyle: 2017 -> "'den", 2019 -> "'dan", 2003 -> "'ten"."""
    word = last_word(n)
    vowel = "a" if _last_vowel(word) in _BACK_VOWELS else "e"
    consonant = "t" if word[-1] in _HARD_CONSONANTS else "d"
    return f"'{consonant}{vowel}n"


def since_year(year: int) -> str:
    """ "2017'den bu yana" """
    return f"{year}{ablative(year)} bu yana"


def number(value: float, digits: int | None = None) -> str:
    """Türkçe sayı biçimi: 1.234,56 (eksi işareti tipografik)."""
    a = abs(value)
    if digits is None:
        digits = 0 if a >= 1000 else 2 if a >= 1 else 4
    text = f"{a:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return (MINUS + text) if value < 0 and text.strip("0,.") else text


def date_long(day: dt.date, with_year: bool = True) -> str:
    text = f"{day.day} {MONTHS[day.month - 1]}"
    return f"{text} {day.year}" if with_year else text


def lower_tr(text: str) -> str:
    """Türkçe küçük harf: I -> ı, İ -> i (Python'un lower() bunu yanlış yapar)."""
    return text.replace("I", "ı").replace("İ", "i").lower()


def capitalize_tr(text: str) -> str:
    if not text:
        return text
    first = text[0]
    first = "İ" if first == "i" else "I" if first == "ı" else first.upper()
    return first + text[1:]

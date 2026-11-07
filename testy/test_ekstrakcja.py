"""Testy ekstrakcji pól faktury z tekstu."""
from backend.ocr.ekstrakcja import liczba, wyodrebnij
from testy.conftest import FAKTURY, wzorzec


def linie(teksty):
    return [{"tekst": t, "pewnosc": 1.0} for t in teksty]


def test_wszystkie_wygenerowane_faktury():
    """Na idealnym tekście każda faktura musi być odczytana w 100%."""
    for plik in sorted((FAKTURY / "json").glob("*.json")):
        f = wzorzec(plik.stem)
        wynik = wyodrebnij(linie(f["tekst"]))
        n = wynik["naglowek"]
        for pole in ("numer", "data_wystawienia", "data_sprzedazy", "sprzedawca", "nip_sprzedawcy",
                     "nabywca", "nip_nabywcy", "suma_netto", "suma_vat", "suma_brutto"):
            assert n[pole] == f[pole], f"{plik.stem}: {pole}"
        assert [p["nazwa"] for p in wynik["pozycje"]] == [p["nazwa"] for p in f["pozycje"]]
        assert [p["wartosc_brutto"] for p in wynik["pozycje"]] == [p["wartosc_brutto"] for p in f["pozycje"]]


def test_typowe_bledy_ocr_w_wierszu():
    """Brak Lp i jednostki, '239' zamiast '23%', kreska z ramki tabeli."""
    wynik = wyodrebnij(linie(["Tankowanie Pb95 Circle K 13,85 | 6,36 239 88,09 108,35"]))
    p = wynik["pozycje"][0]
    assert p["nazwa"] == "Tankowanie Pb95 Circle K"
    assert (p["ilosc"], p["cena_netto"], p["vat"], p["wartosc_brutto"]) == (13.85, 6.36, 23, 108.35)


def test_liczba():
    assert liczba("1234,56") == 1234.56
    assert liczba("abc") is None

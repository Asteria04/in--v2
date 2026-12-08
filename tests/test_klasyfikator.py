"""Testy klasyfikatora NLP."""
import pytest

from backend.config import METODA_NLP
from backend.nlp.klasyfikator import METODY, Klasyfikator


@pytest.mark.parametrize("metoda", list(METODY))
def test_znane_produkty(metoda):
    k = Klasyfikator(metoda).trenuj()
    assert k.przewiduj("Benzyna Pb95 Orlen")[0] == "Paliwo"
    assert k.przewiduj("Papier ksero A4 80g")[0] == "Artykuły biurowe"


def test_domyslna_metoda_z_configu():
    assert Klasyfikator().metoda == METODA_NLP


def test_pewnosc_w_przedziale():
    kategoria, pewnosc = Klasyfikator().trenuj().przewiduj("Laptop Lenovo")
    assert kategoria == "Sprzęt komputerowy"
    assert 0 <= pewnosc <= 1


def test_odpornosc_na_bledy_ocr():
    assert Klasyfikator().trenuj().przewiduj("Tankonanie Pb9S")[0] == "Paliwo"

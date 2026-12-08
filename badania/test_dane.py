"""Testy danych do badań NLP. Uruchomienie: py -3.11 -m pytest badania -v"""


def test_slownik_ma_100_produktow_w_kazdej_kategorii():
    """Zbiór do walidacji krzyżowej: 10 kategorii po 100 różnych produktów, bez powtórzeń."""
    from dataset.produkty import KATEGORIE
    wszystkie = [p.lower() for opis in KATEGORIE.values() for p in opis["produkty"]]
    assert len(KATEGORIE) == 10
    assert all(len(opis["produkty"]) == 100 for opis in KATEGORIE.values())
    assert len(set(wszystkie)) == len(wszystkie) == 1000


def test_walidacja_krzyzowa_rozdziela_produkty():
    """Warianty jednego produktu nigdy nie trafiają jednocześnie do treningu i testu."""
    from sklearn.model_selection import StratifiedGroupKFold
    from badania.porownanie_nlp import zbior_danych
    X, y, grupy = zbior_danych()
    assert len(X) == 11000 and len(set(grupy)) == 1000
    for uczace, testowe in StratifiedGroupKFold(5, shuffle=True, random_state=0).split(X, y, grupy):
        assert not {grupy[i] for i in uczace} & {grupy[i] for i in testowe}
        assert len({grupy[i] for i in testowe}) == 200

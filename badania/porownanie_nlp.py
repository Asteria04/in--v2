"""Badanie porównawcze metod klasyfikacji pozycji faktur.

Podział danych: 30% produktów każdej kategorii w ogóle nie trafia do treningu,
więc model jest testowany na nazwach, których nigdy nie widział.
Test wykonywany w dwóch wersjach: na czystych nazwach i z symulowanymi błędami OCR.
Miary: accuracy, precision, recall, F1 (uśrednione makro po kategoriach).

Uruchomienie (z folderu projekt):  python -m badania.porownanie_nlp
"""
import random
from pathlib import Path

import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, precision_recall_fscore_support

from dataset.produkty import KATEGORIE
from backend.nlp.klasyfikator import METODY, Klasyfikator

WYNIKI = Path(__file__).parent / "wyniki"

# typowe pomyłki OCR: litera -> podobny znak
POMYLKI = {"l": "I", "I": "l", "o": "0", "O": "0", "a": "e", "e": "c", "rn": "m", "m": "rn",
           "ł": "l", "ą": "a", "ę": "e", "ó": "o", "ś": "s", "ż": "z", "ć": "c", "5": "S", "1": "l"}


def zaszum(tekst, prawdopodobienstwo=0.15):
    """Każdą możliwą pomyłkę OCR stosuje z zadanym prawdopodobieństwem."""
    for zrodlo, cel in POMYLKI.items():
        if zrodlo in tekst and random.random() < prawdopodobienstwo * 3:
            tekst = tekst.replace(zrodlo, cel, 1)
    return tekst


def warianty(produkt, opis):
    return [produkt] + [f"{produkt} {d}" for d in opis["dodatki"]]


def podzial():
    """70% produktów każdej kategorii (z wariantami) do treningu, 30% do testu."""
    X_tr, y_tr, X_te, y_te = [], [], [], []
    for kategoria, opis in KATEGORIE.items():
        produkty = opis["produkty"][:]
        random.Random(0).shuffle(produkty)
        granica = int(len(produkty) * 0.7)
        for i, produkt in enumerate(produkty):
            X, y = (X_tr, y_tr) if i < granica else (X_te, y_te)
            for nazwa in warianty(produkt, opis):
                X.append(nazwa)
                y.append(kategoria)
    return X_tr, y_tr, X_te, y_te


def main():
    random.seed(0)
    WYNIKI.mkdir(exist_ok=True)
    X_tr, y_tr, X_te, y_te = podzial()
    testy = {"czysty": X_te, "z_bledami_ocr": [zaszum(t) for t in X_te]}

    wiersze = []
    for metoda in METODY:
        k = Klasyfikator(metoda).trenuj(X_tr, y_tr)
        for wariant, X in testy.items():
            pred = [kat for kat, _ in k.przewiduj_wiele(X)]
            p, r, f1, _ = precision_recall_fscore_support(y_te, pred, average="macro", zero_division=0)
            wiersze.append({"test": wariant, "metoda": metoda, "accuracy": accuracy_score(y_te, pred),
                            "precision": p, "recall": r, "F1": f1})
            if (wariant, metoda) == ("z_bledami_ocr", "svm"):
                raport = classification_report(y_te, pred, zero_division=0)

    df = pd.DataFrame(wiersze).round(4)
    df.to_csv(WYNIKI / "nlp_wyniki.csv", index=False)
    print(df.to_string(index=False))
    print("\nRaport SVM (z błędami OCR):\n", raport)
    (WYNIKI / "nlp_raport_svm.txt").write_text(raport, encoding="utf-8")


if __name__ == "__main__":
    main()

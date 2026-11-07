"""Klasyfikacja pozycji faktury do kategorii produktowych (scikit-learn).

Tekst -> TF-IDF na n-gramach znakowych -> model (Naive Bayes / regresja logistyczna / SVM).
N-gramy znakowe (fragmenty 2-4 liter) dobrze znoszą literówki z OCR,
np. "Tankonanie Pb9S" nadal ma wiele wspólnych fragmentów z "Tankowanie Pb95".

Przykład:
    k = Klasyfikator()          # metoda z backend/config.py (Naive Bayes)
    k.trenuj(nazwy, kategorie)
    k.przewiduj("Papier ksero A4")  # -> ("Artykuły biurowe", 0.93)
"""
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import make_pipeline
from sklearn.svm import LinearSVC

from backend.config import METODA_NLP
from dataset.produkty import wszystkie_nazwy

METODY = {
    "naive_bayes": lambda: MultinomialNB(alpha=0.1),
    "regresja_logistyczna": lambda: LogisticRegression(max_iter=2000, C=10),
    "svm": lambda: LinearSVC(C=1.0),
}


class Klasyfikator:
    def __init__(self, metoda=METODA_NLP):
        self.metoda = metoda
        self.model = make_pipeline(
            TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), lowercase=True),
            METODY[metoda](),
        )

    def trenuj(self, teksty=None, etykiety=None):
        """Bez argumentów uczy się na słowniku produktów z dataset/produkty.py."""
        if teksty is None:
            teksty, etykiety = zip(*wszystkie_nazwy())
        self.model.fit(list(teksty), list(etykiety))
        return self

    def przewiduj(self, nazwa):
        """Zwraca (kategoria, pewność 0-1)."""
        return self.przewiduj_wiele([nazwa])[0]

    def przewiduj_wiele(self, nazwy):
        model = self.model[-1]
        if hasattr(model, "predict_proba"):
            prawd = self.model.predict_proba(nazwy)
        else:  # SVM nie liczy prawdopodobieństw - zamieniamy wyniki funkcją softmax
            wyniki = self.model.decision_function(nazwy)
            e = np.exp(wyniki - wyniki.max(axis=1, keepdims=True))
            prawd = e / e.sum(axis=1, keepdims=True)
        indeksy = prawd.argmax(axis=1)
        return [(str(model.classes_[i]), round(float(p[i]), 3)) for i, p in zip(indeksy, prawd)]

"""Badanie porównawcze metod klasyfikacji pozycji faktur - 5-krotna walidacja krzyżowa.

Zbiór: 1000 produktów (100 w każdej z 10 kategorii), każdy w 11 wariantach nazwy
(sama nazwa i nazwa z każdym z 10 dodatków, np. marką) - razem 11 000 nazw.

Podział: StratifiedGroupKFold. Grupą jest produkt, więc wszystkie warianty jednego
produktu trafiają zawsze do tej samej części. Model uczy się na 800 produktach
(8800 nazw) i jest testowany na pozostałych 200 produktach (2200 nazw), których
nie widział podczas uczenia. Każda kategoria ma w każdej części tyle samo produktów
(80 uczących, 20 testowych). Każda metoda jest uczona i testowana 5 razy; wynik to
średnia i odchylenie standardowe, a każda nazwa jest testowana dokładnie raz.

Test w dwóch wariantach:
  wszystkie_nazwy - wszystkie 11 wariantów nazwy produktów testowych (2200 nazw),
  same_produkty   - tylko nazwy bez dodatku (np. "Benzyna Pb95" bez "Orlen"; 200 nazw).
                    Dodatki powtarzają się w obrębie kategorii, więc ten wariant pokazuje,
                    jak model radzi sobie z samą nazwą nowego produktu.
Miary: accuracy, precision, recall, F1 (uśrednione makro po kategoriach).

Wyniki (badania/wyniki/):
  nlp_wyniki.csv            - średnia i odchylenie miar dla każdej metody i wariantu testu
  nlp_wyniki_czesci.csv     - miary w każdej z 5 części
  nlp_wyniki_kategorie.csv  - precision, recall i F1 każdej kategorii (wariant wszystkie_nazwy)
  nlp_macierz_pomylek.png   - macierz pomyłek metody z config.METODA_NLP (wariant wszystkie_nazwy)

Uruchomienie (z folderu projekt):  python -m badania.porownanie_nlp
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import (ConfusionMatrixDisplay, accuracy_score,  # noqa: E402
                             precision_recall_fscore_support)
from sklearn.model_selection import StratifiedGroupKFold  # noqa: E402

from backend.config import METODA_NLP  # noqa: E402
from backend.nlp.klasyfikator import METODY, Klasyfikator  # noqa: E402
from dataset.produkty import KATEGORIE, LISTA_KATEGORII  # noqa: E402

WYNIKI = Path(__file__).parent / "wyniki"
LICZBA_CZESCI = 5
MIARY = ["accuracy", "precision", "recall", "F1"]


def zbior_danych():
    """Zwraca (nazwy, kategorie, grupy); grupa = numer produktu."""
    X, y, grupy = [], [], []
    for kategoria, opis in KATEGORIE.items():
        for produkt in opis["produkty"]:
            for nazwa in [produkt] + [f"{produkt} {d}" for d in opis["dodatki"]]:
                X.append(nazwa)
                y.append(kategoria)
                grupy.append(len(set(grupy)) if nazwa == produkt else grupy[-1])
    return X, y, grupy


def main():
    WYNIKI.mkdir(exist_ok=True)
    X, y, grupy = zbior_danych()
    podzial = StratifiedGroupKFold(n_splits=LICZBA_CZESCI, shuffle=True, random_state=0)
    czesci = list(podzial.split(X, y, grupy))
    produkty = {p for opis in KATEGORIE.values() for p in opis["produkty"]}
    print(f"{len(X)} nazw, {len(set(grupy))} produktów, {LICZBA_CZESCI} części")

    wiersze, kategorie = [], []
    for metoda in METODY:
        przewidziane = [None] * len(X)  # przewidywanie dla każdej nazwy, gdy była w części testowej
        for nr, (uczace, testowe) in enumerate(czesci, start=1):
            k = Klasyfikator(metoda).trenuj([X[i] for i in uczace], [y[i] for i in uczace])
            warianty = {"wszystkie_nazwy": list(testowe),
                        "same_produkty": [i for i in testowe if X[i] in produkty]}
            for test, indeksy in warianty.items():
                prawdziwe = [y[i] for i in indeksy]
                pred = [kat for kat, _ in k.przewiduj_wiele([X[i] for i in indeksy])]
                if test == "wszystkie_nazwy":
                    for i, kat in zip(indeksy, pred):
                        przewidziane[i] = kat
                p, r, f1, _ = precision_recall_fscore_support(prawdziwe, pred, average="macro", zero_division=0)
                wiersze.append({"test": test, "metoda": metoda, "czesc": nr, "liczba_uczacych": len(uczace),
                                "liczba_testowych": len(indeksy), "accuracy": accuracy_score(prawdziwe, pred),
                                "precision": p, "recall": r, "F1": f1})
                print(f"{test:16} {metoda:22} część {nr}: F1 = {f1:.4f}")

        p, r, f1, n = precision_recall_fscore_support(y, przewidziane, labels=LISTA_KATEGORII, zero_division=0)
        kategorie += [{"metoda": metoda, "kategoria": kat, "precision": p[i], "recall": r[i], "F1": f1[i],
                       "nazw": n[i]} for i, kat in enumerate(LISTA_KATEGORII)]
        if metoda == METODA_NLP:
            fig, ax = plt.subplots(figsize=(9, 8))
            ConfusionMatrixDisplay.from_predictions(y, przewidziane, labels=LISTA_KATEGORII, normalize="true",
                                                    values_format=".2f", cmap="Blues", ax=ax, colorbar=False,
                                                    xticks_rotation=45)
            ax.set_xlabel("kategoria przewidziana")
            ax.set_ylabel("kategoria prawdziwa")
            plt.setp(ax.get_xticklabels(), ha="right")
            plt.tight_layout()
            plt.savefig(WYNIKI / "nlp_macierz_pomylek.png", dpi=150)
            plt.close(fig)

    foldy = pd.DataFrame(wiersze)
    foldy.round(4).to_csv(WYNIKI / "nlp_wyniki_czesci.csv", index=False)
    podsumowanie = foldy.groupby(["test", "metoda"], sort=False)[MIARY].agg(["mean", "std"]).round(4)
    podsumowanie.columns = [f"{miara}_{stat}" for miara, stat in podsumowanie.columns]
    podsumowanie.to_csv(WYNIKI / "nlp_wyniki.csv")
    pd.DataFrame(kategorie).round(4).to_csv(WYNIKI / "nlp_wyniki_kategorie.csv", index=False)
    print("\n", podsumowanie.to_string())


if __name__ == "__main__":
    main()

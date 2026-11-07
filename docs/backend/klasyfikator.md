# `backend/nlp/klasyfikator.py` – klasyfikacja pozycji do kategorii

## Co robi
Dla nazwy pozycji z faktury (np. `"Benzyna Pb95 Orlen"`) zwraca kategorię produktową
i pewność: `("Paliwo", 0.87)`. Do wyboru są 3 metody uczenia maszynowego, żeby można było je
porównać w badaniach.

## Użycie
```python
from backend.nlp.klasyfikator import Klasyfikator
k = Klasyfikator().trenuj()                     # metoda z backend/config.py, uczy się na dataset/produkty.py
Klasyfikator("svm")                             # konkretna metoda (badania)
k.przewiduj("Papier ksero A4")                  # ("Artykuły biurowe", 0.41)
k.przewiduj_wiele(["Laptop HP", "Gaz LPG"])     # lista wyników
```

## Jak to działa

### Krok 1: zamiana tekstu na liczby (TF-IDF na n-gramach znakowych)
Model nie rozumie tekstu, potrzebuje wektora liczb. `TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))`:
* dzieli każde słowo na fragmenty 2–4 znaków: `"benzyna"` daje `" b", "be", "ben", "enz", ...`,
* każdemu fragmentowi nadaje wagę **TF-IDF**: wysoka, gdy fragment często występuje w danej
  nazwie, ale rzadko we wszystkich nazwach (typowe fragmenty jak `"ie"` mają niską wagę).

**Dlaczego n-gramy znakowe, a nie całe słowa?** Błędy OCR. `"Tankonanie Pb9S"` jako całe
słowa nie pasuje do niczego, ale ma wiele wspólnych fragmentów z `"Tankowanie Pb95"`
(`"tan"`, `"ank"`, `"nie"`, `"pb9"`…). Pomaga to też przy polskiej odmianie słów.

### Krok 2: model klasyfikujący (`METODY`)

| nazwa                  | algorytm                    | idea                                                                 |
|------------------------|-----------------------------|----------------------------------------------------------------------|
| `naive_bayes`          | `MultinomialNB(alpha=0.1)`  | prawdopodobieństwo kategorii z częstości fragmentów, zakłada ich niezależność |
| `regresja_logistyczna` | `LogisticRegression(C=10)`  | waga dla każdego fragmentu w każdej kategorii, funkcja softmax       |
| `svm`                  | `LinearSVC(C=1)`            | szuka granicy z największym marginesem między kategoriami            |

Oba kroki są połączone w jeden `Pipeline` (`make_pipeline`), więc `fit` i `predict`
wykonują je razem.

### Pewność
* Naive Bayes i regresja logistyczna mają `predict_proba`, czyli prawdziwe prawdopodobieństwa.
* SVM ich nie liczy, więc wyniki `decision_function` są zamieniane na liczby 0–1
  funkcją **softmax**: `e^x / suma(e^x)`.

Pewność pozwala później oznaczyć niepewne pozycje do sprawdzenia przez użytkownika.

### `trenuj()` bez argumentów
Uczy się na wszystkich 1650 nazwach z `dataset/produkty.py`. Można też podać własne listy
`trenuj(nazwy, kategorie)`, np. poszerzone o poprawki użytkownika.

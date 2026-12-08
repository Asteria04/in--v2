"""Ustawienia aplikacji: silnik OCR, metoda NLP, limity plików, sesje i miejsce na dane.

Wybór silnika i klasyfikatora wynika z badań porównawczych (badania/wyniki/):
  PaddleOCR   - najniższy CER na wszystkich poziomach jakości obrazu,
  Naive Bayes - F1 0,864 na pozycjach 10 000 faktur (regresja logistyczna 0,891), ale tylko
                przy nim próg pewności działa w praktyce: wyróżnia 13% pozycji i wyłapuje 56% błędów
                (regresja logistyczna wyróżnia 36% pozycji, SVM wszystkie).

Zmiana silnika lub klasyfikatora to zmiana jednej linijki poniżej.
Dostępne wartości:
  SILNIK_OCR: "paddleocr", "easyocr", "tesseract"   (backend/ocr/silniki.py, SILNIKI)
  METODA_NLP: "naive_bayes", "regresja_logistyczna", "svm"   (backend/nlp/klasyfikator.py, METODY)
"""
import os
from pathlib import Path

SILNIK_OCR = "paddleocr"
METODA_NLP = "naive_bayes"

# Pliki i baza aplikacji (zmienna środowiskowa pozwala testom użyć folderu tymczasowego)
KATALOG_DANYCH = Path(os.environ.get("KATALOG_DANYCH", Path(__file__).parent.parent / "dane_aplikacji"))

# Ograniczenia wgrywanych plików (wymagania niefunkcjonalne)
DOZWOLONE_ROZSZERZENIA = {".pdf", ".jpg", ".jpeg", ".png"}
MAX_ROZMIAR_MB = 10
MAX_STRON = 5

CZAS_SESJI_MIN = 30     # sesja wygasa po tylu minutach od zalogowania (WF-04)
# Kategoria lub odczyt OCR z pewnością niższą niż próg są wyróżnione w interfejsie (WF-15).
# Dla Naive Bayes na pozycjach 10 000 faktur próg 0,8 wyróżnia 56% błędnych kategorii i tylko 6% poprawnych.
PROG_PEWNOSCI = 0.8

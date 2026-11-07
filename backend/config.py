"""Ustawienia aplikacji: silnik OCR, metoda NLP, limity plików, sesje i miejsce na dane.

Wybór silnika i klasyfikatora wynika z badań porównawczych (badania/wyniki/):
  PaddleOCR   - najniższy CER na wszystkich poziomach jakości obrazu,
  Naive Bayes - najwyższe F1 na nowych produktach, także z błędami OCR.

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

CZAS_SESJI_MIN = 60     # po tylu minutach bez aktywności trzeba zalogować się ponownie
# Kategoria z mniejszą pewnością jest wyróżniona w interfejsie. Dla Naive Bayes na nowych
# produktach próg 0,8 wyróżnia 72% błędnych kategorii i tylko 14% poprawnych.
PROG_PEWNOSCI = 0.8

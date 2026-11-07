# `backend/przetwarzanie.py` – potok przetwarzania dokumentu

## Co robi
Łączy wszystkie moduły w jeden proces, uruchamiany w tle po wgraniu pliku:

```
plik ──► obrazy stron ──► OCR ──► ekstrakcja pól ──► klasyfikacja NLP ──► zapis w bazie
         (PyMuPDF)     (PaddleOCR)  (ekstrakcja.py)    (Naive Bayes)
```

## Jak to działa

### `przetworz_dokument(doc_id)`
1. Status `PROCESSING`, zapis użytego silnika OCR.
2. `wczytaj_strony()`: PDF zamienia na obrazy stron (200 DPI), a JPG/PNG wczytuje jako jedną stronę.
3. **Od razu** zapisuje podglądy stron (PNG), żeby użytkownik widział fakturę, zanim skończy się OCR.
4. OCR każdej strony, a linie ze wszystkich stron są łączone.
5. `wyodrebnij()` daje nagłówek i pozycje.
6. `klasyfikuj()` przypisuje każdej pozycji kategorię i pewność.
7. Zapis nagłówka i pozycji, status `DONE`, zapis surowego tekstu.

Każdy błąd w trakcie (uszkodzony plik, błąd modelu…) jest łapany. Dokument dostaje status
`FAILED` z opisem błędu widocznym w aplikacji, a serwer działa dalej.

### OCR w osobnym procesie: `pula_ocr()`, `rozpoznaj()`
Python w jednym procesie wykonuje naraz tylko jeden wątek kodu Pythona (tzw. GIL).
Gdy PaddleOCR pracował w procesie serwera, proste zapytanie (np. lista dokumentów) czekało
**12 sekund**. Dlatego OCR działa w osobnym **procesie roboczym**
(`ProcessPoolExecutor(max_workers=1)`):
* model ładuje się w nim raz (`rozgrzej_ocr()` przy starcie serwera) i zostaje w pamięci,
* `rozpoznaj(obraz)` wysyła obraz do tego procesu i czeka na wynik,
* serwer w tym czasie odpowiada w **ok. 0,02 s**, czyli spełnia wymaganie
  „przetwarzanie nie blokuje aplikacji” (≤ 500 ms).

Jeden proces roboczy oznacza, że faktury są przetwarzane po kolei. Model PaddleOCR i tak
używa wszystkich rdzeni procesora, więc równoległe przetwarzanie nie byłoby szybsze.

### Klasyfikacja z pamięcią poprawek
* `poprawki_kategorii()` zwraca słownik `{nazwa pozycji: kategoria}` z pozycji, którym
  użytkownik ręcznie zmienił kategorię.
* `klasyfikuj(nazwa)`:
  1. jeśli dokładnie taką nazwę już poprawiano, zwraca kategorię z poprawki (pewność 100%),
  2. w przeciwnym razie pyta klasyfikator Naive Bayes.
* `odswiez_klasyfikator()` uczy model od nowa na słowniku produktów **plus** poprawkach
  użytkowników. Jest wywoływana przy starcie i po każdej zmianie kategorii. Dzięki temu model
  uczy się też na nowych kategoriach dodanych przez użytkownika. Uczenie trwa poniżej sekundy.

Spełnia to wymaganie „System zapamiętuje korekty kategorii wprowadzone przez użytkownika”.

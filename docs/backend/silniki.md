# `backend/ocr/silniki.py` – integracja silników OCR

## Co robi
Obsługuje trzy silniki OCR (**Tesseract, EasyOCR, PaddleOCR**) przez jeden wspólny sposób
użycia. Każdy silnik ma metodę `rozpoznaj(obraz)`, która zwraca listę linii tekstu:

```python
[{"tekst": "Data wystawienia: 27.04.2026", "pewnosc": 0.96}, ...]
```

Dzięki temu reszta kodu (ekstrakcja, badania) nie musi wiedzieć, który silnik pracuje.
Wystarczy podać jego nazwę. Jest to **wzorzec strategii**, o którym warto wspomnieć w pracy
przy modułowości systemu.

## Użycie
```python
from backend.ocr.silniki import rozpoznaj, wczytaj_obraz
linie = rozpoznaj(wczytaj_obraz("faktura.png"))               # silnik z backend/config.py
linie = rozpoznaj(wczytaj_obraz("faktura.png"), "tesseract")  # konkretny silnik (badania)
```

## Jak to działa

### Tesseract (`class Tesseract`)
* Przez bibliotekę `pytesseract`, która uruchamia program `tesseract.exe` (ścieżka w `SCIEZKA_TESSERACT`).
* `image_to_data(..., lang="pol", config="--psm 6")` zwraca każde słowo z numerem bloku,
  akapitu i linii oraz pewnością 0–100. `--psm 6` oznacza, że strona to jeden blok tekstu.
* Słowa z tym samym numerem (blok, akapit, linia) są sklejane w jedną linię, a pewność
  linii to średnia pewność jej słów.

### EasyOCR (`class EasyOCR`)
* `easyocr.Reader(["pl"], gpu=False)` ładuje model detekcji CRAFT i model rozpoznawania CRNN.
* `readtext(obraz)` zwraca osobne ramki: `(4 narożniki, tekst, pewność)`.

### PaddleOCR (`class PaddleOCR`)
* `PaddleOCR(lang="pl", ...)` ładuje detektor DB i rozpoznawanie PP-OCR.
* Wyłączono dodatkowe moduły (obracanie dokumentu, prostowanie, klasyfikator orientacji),
  żeby porównanie było uczciwe, bez preprocessingu.
* `enable_mkldnn=False`: na Windows przyspieszenie oneDNN wywracało się błędem
  `NotImplementedError` na tych modelach.
* `predict(obraz)` zwraca `rec_texts`, `rec_scores` i `rec_polys` (ramki).

### `grupuj_w_linie(fragmenty)`
EasyOCR i Paddle zwracają pojedyncze ramki (słowa / fragmenty), nie linie. Funkcja:
1. sortuje ramki od lewej do prawej,
2. dokłada każdą ramkę do tej linii, której **ostatnia** ramka ma środek w pionie różniący się
   o mniej niż 0,6 wysokości litery (gdy pasuje kilka linii, wybiera najbliższą),
   a w przeciwnym razie zaczyna nową linię,
3. sortuje linie od góry do dołu i skleja ramki w każdej linii spacją.

Dlaczego porównanie z ostatnią ramką: na krzywym skanie wiersz tabeli „schodzi” w dół,
więc prawy koniec wiersza leży kilkanaście pikseli niżej niż lewy. Gdyby porównywać
z pierwszą ramką, wiersz rozpadłby się na dwie linie i ekstrakcja nie znalazłaby pozycji.
Sąsiednie ramki leżą blisko siebie, więc różnica między nimi jest mała nawet przy obrocie.

Dzięki temu wiersz tabeli `1 Tankowanie Pb95 ... 108,35` wychodzi jako jedna linia.
`ramka_na_fragment()` zamienia 4 narożniki ramki na `(x, środek_y, wysokość, tekst, pewność)`.

### Ładowanie i wątki
* `pobierz_silnik(nazwa)` ładuje model **raz** i trzyma go w `_zaladowane`. Ładowanie
  EasyOCR/Paddle trwa kilkanaście sekund, więc nie można tego robić przy każdej fakturze.
* `_blokada` (`threading.Lock`) pilnuje, żeby jeden model nie był używany przez dwa wątki naraz.

### `zaladuj(nazwa)`
Ładuje model z wyprzedzeniem i nic nie zwraca. Aplikacja wywołuje ją przy starcie w osobnym
procesie roboczym OCR (`backend/przetwarzanie.py`). Wyniku nie trzeba przesyłać między
procesami, a samego obiektu modelu PaddleOCR nie dałoby się przesłać.

### `wczytaj_obraz(sciezka)`
`cv2.imread` na Windows nie otwiera plików ze ścieżką zawierającą polskie znaki
(np. `Inżynierka`). Dlatego plik jest czytany jako bajty i dekodowany przez `cv2.imdecode`.

## Brak preprocessingu
Obraz trafia do silnika bez obróbki (bez binaryzacji, prostowania itp.). Tesseract dostaje
tylko zamianę kolorów BGR→RGB, bo tego formatu oczekuje.

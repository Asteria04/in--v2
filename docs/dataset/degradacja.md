# `dataset/degradacja.py` – zamiana PDF na obraz i psucie jakości

## Co robi
1. Zamienia każdą fakturę PDF na obraz PNG (200 DPI), tak jakby została zeskanowana.
2. Z każdego obrazu robi 3 wersje o różnej jakości, żeby sprawdzić, jak silniki OCR radzą
   sobie z gorszymi skanami i zdjęciami telefonem.

## Uruchomienie
```bash
python -m dataset.degradacja
```
Wynik: `dataset/wygenerowane/obrazy/{dobra,srednia,zla}/faktura_XXXX.png`

## Jak to działa

### `pdf_na_obrazy(sciezka, dpi=200)`
Biblioteka **PyMuPDF** (`pymupdf`) renderuje stronę do bitmapy (`get_pixmap`). Bajty pikseli
są zamieniane na tablicę NumPy, a kolory z RGB na BGR, bo tego formatu używa OpenCV.

### Pojedyncze degradacje
Każda to osobna, krótka funkcja (łatwo je opisać w pracy i testować osobno):

| funkcja                 | co symuluje                              | jak (biblioteka)                                     |
|-------------------------|------------------------------------------|------------------------------------------------------|
| `szum`                  | ziarno skanera / matrycy                 | dodanie losowego szumu Gaussa (NumPy)                |
| `rozmycie`              | nieostre zdjęcie                         | `cv2.GaussianBlur`                                   |
| `obrot`                 | krzywo położona kartka                   | `cv2.getRotationMatrix2D` + `warpAffine`             |
| `perspektywa`           | zdjęcie telefonem pod kątem              | losowe przesunięcie 4 narożników, `warpPerspective`  |
| `oswietlenie`           | cień, nierówne światło                   | maska jasności malejąca od losowego punktu (NumPy)   |
| `niska_rozdzielczosc`   | słaby skaner                             | pomniejszenie o połowę i powiększenie z powrotem     |
| `jpeg`                  | artefakty kompresji                      | zapis do JPEG o niskiej jakości i odczyt             |

### `degraduj(obraz, poziom)` – trzy poziomy
* **dobra**: obraz bez zmian (czysty skan).
* **srednia**: obrót ±1,5°, lekkie rozmycie, szum σ=12, JPEG 60%.
* **zla**: perspektywa, obrót ±4°, cień, połowa rozdzielczości, mocne rozmycie, szum σ=25, JPEG 35%.

`random.seed(1)` i `np.random.seed(1)` sprawiają, że degradacja jest powtarzalna.

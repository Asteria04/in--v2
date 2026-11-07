# `badania/porownanie_ocr.py` – badanie porównawcze silników OCR

## Co robi
Uruchamia wybrane silniki OCR na fakturach w trzech jakościach (dobra / średnia / zła)
i porównuje wynik z prawdziwym tekstem z plików JSON. Wyniki (tabele i wykres) idą
prosto do rozdziału „Badania porównawcze”.

## Uruchomienie
```bash
python -m badania.porownanie_ocr --limit 10 --silniki tesseract easyocr paddleocr
```
* `--limit`: ile faktur na każdy poziom jakości,
* `--silniki`: które silniki porównać.

Wynik w `badania/wyniki/`:
* `ocr_szczegoly.csv`: jeden wiersz na (silnik, jakość, faktura),
* `ocr_podsumowanie.csv`: średnie dla (silnik, jakość),
* `ocr_wykres.png`: wykres CER i WER.

## Miary

### CER (Character Error Rate)
```
CER = odległość Levenshteina(wzorzec, wynik OCR) / liczba znaków wzorca
```
Odległość Levenshteina to minimalna liczba wstawień, usunięć i zamian znaków potrzebna,
żeby z jednego tekstu zrobić drugi. CER = 0 oznacza bezbłędny odczyt, a 0,05 to 5% błędnych
znaków (próg z wymagań niefunkcjonalnych: CER ≤ 5% dla dobrej jakości).

### WER (Word Error Rate)
To samo, tylko na listach słów zamiast znaków. Jedna zła litera psuje całe słowo,
dlatego WER jest zawsze wyższy niż CER.

### Czas
Sekundy na stronę, mierzone `time.time()` wokół samego `rozpoznaj()`.
Przed pomiarem jest „rozgrzewka”: jedno rozpoznanie, żeby czas ładowania modelu nie
zawyżył pierwszego wyniku.

## Jak to działa
1. Dla każdego silnika i każdego poziomu jakości wczytuje obraz i odpowiadający mu JSON.
2. Tekst wzorca (`faktura["tekst"]`) i tekst z OCR są sklejane w jeden ciąg, a wielokrotne
   spacje usuwane (`normalizuj`), żeby różnice w odstępach nie liczyły się jako błędy.
3. Liczy CER i WER.
4. `pandas` zapisuje szczegóły, a `groupby(...).mean()` daje podsumowanie.
5. `matplotlib` rysuje dwa wykresy słupkowe.

Odległość Levenshteina liczy biblioteka `rapidfuzz` (szybka implementacja w C).

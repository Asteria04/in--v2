# `backend/config.py` – ustawienia aplikacji

## Co robi
Zbiera w jednym miejscu wszystkie ustawienia aplikacji. Zmiana działania aplikacji to zmiana
jednej linijki tutaj, bez szukania po kodzie.

| ustawienie               | wartość                    | znaczenie                                                |
|--------------------------|----------------------------|----------------------------------------------------------|
| `SILNIK_OCR`             | `"paddleocr"`              | silnik OCR używany przez aplikację                       |
| `METODA_NLP`             | `"naive_bayes"`            | klasyfikator kategorii używany przez aplikację           |
| `KATALOG_DANYCH`         | `projekt/dane_aplikacji`   | gdzie leżą baza, wgrane pliki i podglądy                 |
| `DOZWOLONE_ROZSZERZENIA` | PDF, JPG, JPEG, PNG        | jakie pliki można wgrać                                  |
| `MAX_ROZMIAR_MB`         | 10                         | maksymalny rozmiar pliku                                 |
| `MAX_STRON`              | 5                          | maksymalna liczba stron PDF                              |
| `CZAS_SESJI_MIN`         | 60                         | po ilu minutach bez aktywności sesja wygasa              |
| `PROG_PEWNOSCI`          | 0,8                        | poniżej tej pewności kategoria jest wyróżniona na żółto  |

Limity plików pochodzą wprost z wymagań niefunkcjonalnych w pracy (10 MB, 5 stron).

## Silnik OCR i klasyfikator: dlaczego te dwa
W projekcie są 3 silniki OCR i 3 metody klasyfikacji, bo są potrzebne do badań porównawczych.
Aplikacja korzysta jednak tylko z **jednego silnika i jednego klasyfikatora**, czyli tych,
które wypadły najlepiej w badaniach.

| ustawienie | wybór       | uzasadnienie (wyniki z `badania/wyniki/`)                                      |
|------------|-------------|--------------------------------------------------------------------------------|
| OCR        | PaddleOCR   | najniższy CER na każdej jakości: 0,3% (dobra), 7,3% (średnia), 17% (zła)       |
| NLP        | Naive Bayes | najwyższe F1 na nowych produktach: 0,83 (czyste nazwy), 0,79 (z błędami OCR)   |

Koszt wyboru PaddleOCR: na samym procesorze (CPU) przetwarza stronę w ok. 48 s.
Jest to wolniej, niż zakłada wymaganie ≤ 15 s. W pracy warto to omówić jako świadomy
kompromis: dokładność kwot i NIP-ów jest w księgowości ważniejsza niż czas. Przetwarzanie
odbywa się w tle i nie blokuje aplikacji, a na komputerze z kartą graficzną (GPU) działa
znacznie szybciej.

* `backend/ocr/silniki.py`: `rozpoznaj(obraz)` bez podania nazwy używa `SILNIK_OCR`.
* `backend/nlp/klasyfikator.py`: `Klasyfikator()` bez podania metody używa `METODA_NLP`.

Skrypty z `badania/` podają silnik i metodę jawnie, więc dalej porównują wszystkie warianty.
Możliwość podmiany jedną linijką to praktyczny przykład wymagania „rozszerzalności”.

## Próg pewności: dlaczego 0,8
Sprawdzone na teście „nowe produkty” z `badania/porownanie_nlp.py`. Naive Bayes przy
**trafnych** kategoriach ma medianę pewności 0,99, a przy **błędnych** 0,64.

| próg | odsetek błędnych kategorii wyróżnionych | odsetek poprawnych wyróżnionych niepotrzebnie |
|------|-----------------------------------------|-----------------------------------------------|
| 0,6  | 48%                                     | 7%                                            |
| 0,8  | **72%**                                 | **14%**                                       |
| 0,9  | 83%                                     | 20%                                           |

0,8 wyłapuje większość błędów, a nie zalewa użytkownika fałszywymi alarmami.

## Folder danych w testach
`KATALOG_DANYCH` można nadpisać zmienną środowiskową o tej samej nazwie. Robią to testy
(`testy/conftest.py`), żeby pracować na tymczasowej bazie.

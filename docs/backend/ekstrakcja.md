# `backend/ocr/ekstrakcja.py` – wyodrębnianie pól faktury z tekstu

## Co robi
OCR zwraca tylko surowe linie tekstu. Ten plik zamienia je na **dane strukturalne**:
nagłówek faktury i listę pozycji. Jest to brakujący krok między OCR a NLP, o którym pisze
promotor w pkt X.2.2 instrukcji.

```
wejście: [{"tekst": "NIP: 524-164-75-27", "pewnosc": 0.92}, ...]
wyjście: {"naglowek": {"numer": ..., "nip_sprzedawcy": ..., "suma_brutto": ...},
          "pozycje":  [{"nazwa": ..., "ilosc": ..., "cena_netto": ..., "vat": ..., ...}]}
```

## Jak to działa

### Nagłówek: słowa kluczowe w liniach
Funkcja `wyodrebnij()` przechodzi linia po linii i szuka słów kluczowych (bez względu na wielkość liter):

| jeśli linia zawiera                  | to wyciąga                                       |
|--------------------------------------|--------------------------------------------------|
| `faktura`                            | numer: tekst po `nr`                             |
| `wystaw` + data                      | data wystawienia                                 |
| `data` + `sprzeda` + data            | data sprzedaży                                   |
| `sprzedawc` / `nabywc`               | nazwa firmy = **następna** linia                 |
| `nip` (po sprzedawcy/nabywcy)        | 10 cyfr, sformatowane jako `123-456-78-90`       |
| `razem` + `netto` / `vat` / `brutto` | ostatnia kwota w linii                           |

Zmienna `rola` pamięta, czy jesteśmy w bloku sprzedawcy czy nabywcy, więc pierwszy NIP
trafia do sprzedawcy, a drugi do nabywcy.

### Pozycje: wyrażenie regularne `WIERSZ`
Wiersz tabeli ma postać: `[Lp] nazwa ilość [j.m.] cena VAT netto brutto`, np.
`2 Paliwo Ultimate Diesel BP 43,20 l 6,83 23% 295,06 362,92`.

Regex jest celowo **tolerancyjny na typowe błędy OCR**:
* `Lp` opcjonalne, bo EasyOCR często gubi pojedynczą cyfrę „1”,
* jednostka opcjonalna, bo litera „l” (litr) bywa pomijana lub czytana jako `|`,
* po stawce VAT dowolny jeden znak, bo `23%` bywa czytane jako `239`,
* jednostka może zawierać cyfrę (`m2`).

Nazwa jest dopasowywana „leniwie” (`.+?`), więc liczby w nazwie (np. `Papier 500 ark.`)
nie są mylone z ilością: regex cofa się, dopóki po ilości nie wystąpią cena, VAT i dwie kwoty.

### Funkcje pomocnicze
* `wyczysc()` usuwa znaki, które OCR „widzi” w ramkach tabeli (`| [ ] _ 一`).
* `liczba("1234,56")` daje `1234.56`, a przy błędzie zwraca `None` zamiast wywracać program.
* `ostatnia_kwota()` zwraca ostatnią liczbę w formacie `xx,yy` z linii.

## Skuteczność
Na idealnym tekście (wzorzec z JSON) ekstrakcja poprawnie odczytuje 30/30 faktur.
Na tekście z OCR skuteczność zależy od silnika i jakości obrazu.

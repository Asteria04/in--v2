# `dataset/produkty.py` – słownik kategorii i produktów

## Co robi
Przechowuje „bazę wiedzy” całego projektu: 10 kategorii produktowych i przykładowe nazwy
pozycji, które mogą wystąpić na fakturze. Korzystają z niego dwa miejsca:
* **generator faktur** losuje z niego pozycje,
* **klasyfikator NLP** uczy się na nim, która nazwa należy do jakiej kategorii.

## Jak to działa

### Słownik `KATEGORIE`
Każda kategoria (np. `"Paliwo"`) ma:

| klucz       | znaczenie                                    | przykład                       |
|-------------|----------------------------------------------|--------------------------------|
| `jednostki` | jednostki miary losowane na fakturze         | `["l"]`                        |
| `cena`      | zakres ceny netto (min, max)                 | `(5, 8)`                       |
| `produkty`  | 15 bazowych nazw produktów                   | `"Benzyna Pb95"`               |
| `dodatki`   | 10 dopisków (marka, rozmiar, wariant)        | `"Orlen"`, `"Shell"`           |

Kategorie: Artykuły biurowe, Sprzęt komputerowy, Usługi IT, Paliwo, Żywność i napoje,
Środki czystości, Usługi transportowe, Telekomunikacja, Materiały budowlane, Szkolenia.

### `wszystkie_nazwy()`
Tworzy zbiór uczący: każdy produkt **bez dodatku** oraz **z każdym dodatkiem**.
Daje to 15 × (1 + 10) = 165 nazw na kategorię, łącznie **1650 przykładów** w postaci
`("Benzyna Pb95 Orlen", "Paliwo")`.

### `losowa_pozycja()`
Losuje kategorię, produkt, a w 60% przypadków dokleja też dodatek. Do tego losuje jednostkę
i cenę z zakresu danej kategorii. Zwraca słownik, który generator faktur uzupełnia o ilość i VAT.

## Jak rozszerzyć
Nowa kategoria to po prostu nowy wpis w `KATEGORIE`. Generator i klasyfikator
same ją uwzględnią.

# `backend/schematy.py` – modele danych Pydantic

## Co robi
Opisuje, jak muszą wyglądać dane JSON wysyłane do API. FastAPI sprawdza każde żądanie według
tych klas, **zanim** wywoła funkcję endpointu. Spełnia to wymaganie „walidacja danych
wejściowych za pomocą modeli Pydantic” z rozdziału 4.3.2.

## Klasy

| klasa           | gdzie używana                     | co sprawdza                                                   |
|-----------------|-----------------------------------|---------------------------------------------------------------|
| `Logowanie`     | `POST /api/logowanie`             | poprawny format e-maila (zamieniany na małe litery)           |
| `Rejestracja`   | `POST /api/rejestracja`           | jak wyżej + hasło co najmniej 6 znaków                        |
| `Naglowek`      | `PUT /api/dokumenty/{id}/naglowek`| typy pól (tekst / liczba), wszystkie opcjonalne               |
| `Pozycja`       | `PUT /api/pozycje/{id}`           | typy pól, stawka VAT 0–100                                    |
| `NowaKategoria` | `POST /api/kategorie`             | nazwa 1–50 znaków, nie same spacje                            |

## Jak to działa
* `@field_validator` to własna reguła dla pola. Rzucony `ValueError("...")` staje się
  komunikatem błędu 422, który `main.py` przekazuje użytkownikowi po polsku.
* Pola z `= None` są opcjonalne. Przy edycji `model_dump(exclude_unset=True)` zwraca tylko
  pola **faktycznie wysłane** przez klienta, więc aktualizowane są tylko one.
* `Field(ge=0, le=100)` oznacza, że wartość musi być ≥ 0 i ≤ 100.

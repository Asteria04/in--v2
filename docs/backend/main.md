# `backend/main.py` – serwer aplikacji (FastAPI)

## Co robi
Uruchamia serwer HTTP, który:
* udostępnia **REST API** pod adresem `/api/...` (dane w formacie JSON),
* serwuje **frontend** (pliki z folderu `frontend/`) pod adresem `/`.

Przeglądarka (frontend) rozmawia z serwerem wyłącznie przez API. Jest to architektura
klient–serwer opisana w rozdziale 4.3 pracy.

## Uruchomienie
```bash
uvicorn backend.main:app --port 8000
```
* aplikacja: http://localhost:8000
* automatyczna dokumentacja API (Swagger): http://localhost:8000/docs, generuje ją sam FastAPI

## Tabela endpointów (do rozdziału „Projekt API”)

| metoda | ścieżka                                 | opis                                               |
|--------|-----------------------------------------|----------------------------------------------------|
| POST   | `/api/rejestracja`                      | załóż konto (e-mail, hasło)                        |
| POST   | `/api/logowanie`                        | zaloguj, zwraca token sesji                        |
| POST   | `/api/wylogowanie`                      | unieważnij token                                   |
| GET    | `/api/ja`                               | dane zalogowanego użytkownika                      |
| GET    | `/api/kategorie`                        | słownik kategorii (z liczbą pozycji)               |
| POST   | `/api/kategorie`                        | dodaj kategorię                                    |
| DELETE | `/api/kategorie/{id}`                   | usuń kategorię                                     |
| POST   | `/api/dokumenty`                        | wgraj jeden lub kilka plików (PDF/JPG/PNG)         |
| GET    | `/api/dokumenty`                        | lista dokumentów użytkownika ze statusami          |
| GET    | `/api/dokumenty/{id}`                   | szczegóły: nagłówek + pozycje                      |
| GET    | `/api/dokumenty/{id}/podglad/{strona}`  | obraz strony (PNG) do podglądu                     |
| PUT    | `/api/dokumenty/{id}/naglowek`          | popraw pola nagłówka                               |
| POST   | `/api/dokumenty/{id}/pozycje`           | dodaj pustą pozycję                                |
| PUT    | `/api/pozycje/{id}`                     | popraw pozycję (w tym kategorię)                   |
| DELETE | `/api/pozycje/{id}`                     | usuń pozycję                                       |
| POST   | `/api/dokumenty/{id}/zatwierdz`         | zatwierdź dokument (blokuje dalszą edycję)         |
| DELETE | `/api/dokumenty/{id}`                   | usuń dokument z plikami                            |
| GET    | `/api/dokumenty/{id}/eksport?format=`   | eksport `csv` lub `json`                           |

Wszystkie endpointy poza rejestracją i logowaniem wymagają nagłówka `Authorization: Bearer <token>`.

## Najważniejsze mechanizmy

### Logowanie na każdym endpoincie: `Depends(aktualny_uzytkownik)`
Parametr `user=Depends(aktualny_uzytkownik)` sprawia, że FastAPI **przed** wykonaniem funkcji
sprawdza token (`backend/auth.py`). Bez ważnego tokenu klient dostaje błąd 401.

### Izolacja danych: `pobierz_dokument()`
Każde zapytanie o dokument ma warunek `WHERE id = ? AND user_id = ?`. Użytkownik nie zobaczy
ani nie zmieni cudzej faktury: dla cudzego dokumentu dostaje 404, tak jakby go nie było.

### Wgrywanie: `wgraj()` + `waliduj_plik()`
Każdy plik jest sprawdzany osobno:
* rozszerzenie (PDF/JPG/PNG),
* czy nie jest pusty i nie przekracza 10 MB,
* czy zawartość naprawdę jest PDF-em (nagłówek `%PDF`) albo obrazem (`cv2.imdecode`),
* czy PDF ma najwyżej 5 stron.

Poprawny plik jest zapisywany na dysku pod nazwą `<id>.pdf`, a nie nazwą od użytkownika,
co chroni przed nadpisaniem innych plików. Następnie trafia do kolejki
`BackgroundTasks`. Odpowiedź wraca **od razu**, a przetwarzanie trwa w tle
(`backend/przetwarzanie.py`). Klient dostaje listę wyników: dla każdego pliku `ok` i komunikat.

### Blokada edycji: `wymagaj_edycji()`
Edytować można tylko dokument w statusie `DONE` (do weryfikacji). Zatwierdzony (`APPROVED`)
albo jeszcze przetwarzany zwraca błąd 409.

### Historia korekt: `zapisz_zmiany()`
Przy edycji porównuje nowe wartości ze starymi (`rozne()` traktuje `12` i `12.0` jako to samo).
Każda **realna** zmiana trafia do tabeli `corrections` (pole, wartość przed, po, data).
Zmiana kategorii dodatkowo:
* ustawia `kategoria_reczna = 1` i pewność 100%,
* uruchamia w tle ponowne uczenie klasyfikatora (`odswiez_klasyfikator`).

### Eksport
* JSON: nagłówek i pozycje.
* CSV: jeden wiersz na pozycję. Separator to średnik, a na początku jest znak BOM,
  żeby polski Excel poprawnie otworzył plik z polskimi znakami.

### Polskie komunikaty walidacji: `blad_walidacji()`
Błędy Pydantic (np. za krótkie hasło) są zamieniane na jeden komunikat po polsku.

### Start serwera: `cykl_zycia()`
Przy starcie, w tle, uczy klasyfikator i ładuje model OCR, żeby pierwsza faktura nie czekała
na ładowanie. Przy zamknięciu zatrzymuje proces roboczy OCR.

### Frontend
`app.mount("/", StaticFiles(...))` na końcu pliku serwuje `frontend/index.html` i skrypty.
Jest montowany jako ostatni, żeby nie przesłaniał ścieżek `/api`.

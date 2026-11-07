# `backend/baza.py` – baza danych SQLite

## Co robi
Tworzy bazę danych (plik `dane_aplikacji/baza.db`) i daje funkcję `polacz()` do pracy z nią.
SQLite to baza w jednym pliku, wbudowana w Pythona, więc nie trzeba instalować żadnego serwera.

## Tabele (do diagramu ERD w pracy)

| tabela            | klasa w pracy  | zawartość                                                                 |
|-------------------|----------------|---------------------------------------------------------------------------|
| `users`           | User           | e-mail, hash hasła, sól                                                   |
| `sesje`           | –              | token logowania, właściciel, czas wygaśnięcia                             |
| `documents`       | Document       | nazwa, ścieżka pliku, data przesłania, **status**, użyty silnik OCR, surowy tekst, błąd |
| `invoice_headers` | InvoiceHeader  | numer, daty, sprzedawca i nabywca z NIP-ami, sumy netto/VAT/brutto        |
| `invoice_items`   | InvoiceItem    | nazwa, ilość, j.m., cena, VAT, wartości, **kategoria**, **pewność** klasyfikacji i OCR, `kategoria_reczna` |
| `categories`      | Category       | słownik kategorii                                                         |
| `corrections`     | Correction     | która wartość została zmieniona: pole, przed, po, data                    |

Relacje: użytkownik ma wiele dokumentów, a dokument ma jeden nagłówek, wiele pozycji
i wiele korekt.

Pola `pewnosc` i `kategoria_reczna` to propozycja promotora z instrukcji (X.3): GUI wyróżnia
niepewne pozycje, a rozróżnienie „automatyczna / poprawiona ręcznie” daje dane do oceny skuteczności.

### Status dokumentu
```
PENDING ──► PROCESSING ──► DONE ──► APPROVED
                 │
                 └──► FAILED
```

## Jak to działa

### `polacz()`
Menedżer kontekstu (`@contextmanager`), używany tak:
```python
with polacz() as db:
    db.execute("UPDATE ...")
```
* `row_factory = sqlite3.Row`: wiersz można czytać po nazwie kolumny (`wiersz["email"]`),
* `PRAGMA foreign_keys = ON`: usunięcie dokumentu automatycznie usuwa jego nagłówek,
  pozycje i korekty (`ON DELETE CASCADE`),
* na końcu bloku `with` zmiany są zatwierdzane (albo cofane przy błędzie), a połączenie zamykane.

Wszystkie zapytania używają parametrów `?`, a nie sklejania tekstu, co chroni przed
atakiem SQL injection.

### `inicjalizuj()`
Wywoływana przy starcie serwera:
1. tworzy foldery `dane_aplikacji/pliki` i `dane_aplikacji/podglady`,
2. tworzy tabele (`CREATE TABLE IF NOT EXISTS`, więc ponowne uruchomienie niczego nie psuje),
3. przy pustym słowniku wpisuje 10 kategorii z `dataset/produkty.py`,
4. dokumenty, które były w trakcie przetwarzania w chwili wyłączenia serwera, oznacza jako
   `FAILED`. Inaczej wisiałyby w nieskończoność jako „Przetwarzanie”.

Folder danych można zmienić zmienną środowiskową `KATALOG_DANYCH`. Korzystają z tego testy,
żeby nie ruszać prawdziwej bazy.

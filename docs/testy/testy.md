# `testy/` – testy automatyczne (pytest)

## Uruchomienie
```bash
python -m pytest testy -v
```
Trwa ok. 15 sekund. Wynik: 24 testy.

## Pliki

| plik                   | co testuje                                                           |
|------------------------|----------------------------------------------------------------------|
| `conftest.py`          | przygotowanie: tymczasowa baza, klient HTTP, zalogowany użytkownik   |
| `test_ekstrakcja.py`   | ekstrakcja pól: wszystkie wygenerowane faktury + typowe błędy OCR    |
| `test_klasyfikator.py` | klasyfikator: 3 metody, pewność 0–1, odporność na literówki          |
| `test_api.py`          | testy funkcjonalne API, po jednym na wymaganie funkcjonalne z pracy  |

## Jak to działa

### `conftest.py`
pytest wczytuje ten plik automatycznie przed testami.
* **Osobna baza**: na samej górze ustawia `KATALOG_DANYCH` na folder tymczasowy, **zanim**
  zaimportuje backend. Testy nigdy nie ruszają prawdziwych danych aplikacji.
* **Fixture `klient`**: `TestClient` z FastAPI wysyła żądania do aplikacji bez uruchamiania
  serwera. OCR jest **podmieniany** (`monkeypatch`) na funkcję zwracającą prawdziwy tekst
  faktury z JSON. Test nie czeka minuty na PaddleOCR, a sprawdza całą resztę potoku.
* **Fixture `zalogowany`**: dla każdego testu tworzy nowe konto i zwraca nagłówek z tokenem.
* `wgraj_fakture()`: wgrywa PDF z `dataset/wygenerowane/pdf`. `TestClient` wykonuje zadanie
  w tle od razu po odpowiedzi, więc zaraz potem dokument ma status `DONE`.

### Testy funkcjonalne (`test_api.py`) a wymagania z pracy

| wymaganie funkcjonalne                                  | test                                           |
|---------------------------------------------------------|------------------------------------------------|
| rejestracja i logowanie e-mailem i hasłem               | `test_rejestracja_i_logowanie`, `test_walidacja_danych_konta` |
| wylogowanie, wygaśnięcie sesji                          | `test_wylogowanie_unieważnia_token`, `test_bez_logowania_brak_dostepu` |
| wgranie PDF/JPG/PNG, weryfikacja pliku                  | `test_walidacja_plikow`                        |
| kilka plików jednocześnie                               | `test_kilka_plikow_naraz`                      |
| odczyt pól i pozycji, automatyczna kategoria            | `test_wgranie_i_przetworzenie`                 |
| edycja nagłówka, pozycji i kategorii                    | `test_edycja_naglowka_zapisuje_historie`, `test_dodanie_i_usuniecie_pozycji` |
| system zapamiętuje korekty kategorii                    | `test_korekta_kategorii_jest_zapamietana`      |
| zatwierdzenie dokumentu                                 | `test_zatwierdzony_dokument_jest_zablokowany`  |
| eksport CSV/JSON                                        | `test_eksport_csv_i_json`                      |
| usunięcie dokumentu                                     | `test_usuniecie_dokumentu`                     |
| izolacja danych między użytkownikami                    | `test_izolacja_uzytkownikow`                   |
| zarządzanie słownikiem kategorii                        | `test_slownik_kategorii`                       |

Tę tabelę można wprost wykorzystać w rozdziale „Testy funkcjonalne”.

## Czego testy automatyczne nie sprawdzają
* Prawdziwego OCR: jego skuteczność mierzy `badania/porownanie_ocr.py`.
* Wyglądu interfejsu: sprawdzany ręcznie w przeglądarce.

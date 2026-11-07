# Automatyczna ekstrakcja i klasyfikacja danych z faktur (OCR + NLP)

Projekt inżynierski: aplikacja webowa do odczytu faktur (OCR) i przypisywania pozycji do
kategorii produktowych (NLP), wraz z badaniami porównawczymi silników OCR i metod klasyfikacji.

**Pełny proces:** wgranie pliku → rozpoznanie tekstu (PaddleOCR) → wyodrębnienie pól i pozycji
→ klasyfikacja (Naive Bayes) → weryfikacja i korekta przez użytkownika → zatwierdzenie → eksport.

## Szybki start

```bash
pip install -r requirements.txt
uvicorn backend.main:app --port 8000
```
Otwórz **http://localhost:8000**, załóż konto i wgraj fakturę (np. z `dataset/wygenerowane/pdf/`).
Odczyt jednej strony trwa ok. 50 s, a lista sama się odświeża.

W VS Code: panel **Run and Debug** (`Ctrl+Shift+D`), wybierz **„Aplikacja”** i naciśnij **F5**.

## Struktura projektu

```
projekt/
├── backend/                     serwer (Python, FastAPI)
│   ├── main.py                  REST API + serwowanie frontendu
│   ├── config.py                ustawienia: silnik OCR, metoda NLP, limity, sesje
│   ├── baza.py                  baza SQLite: tabele i połączenie
│   ├── auth.py                  konta, hashowanie haseł, sesje z tokenem
│   ├── schematy.py              modele Pydantic (walidacja danych wejściowych)
│   ├── przetwarzanie.py         potok: obraz → OCR → ekstrakcja → klasyfikacja → baza
│   ├── ocr/
│   │   ├── silniki.py           Tesseract, EasyOCR, PaddleOCR ze wspólnym interfejsem
│   │   └── ekstrakcja.py        z surowego tekstu wyciąga numer, daty, NIP-y, sumy i pozycje
│   └── nlp/
│       └── klasyfikator.py      przypisanie pozycji do kategorii (3 metody)
│
├── frontend/                    interfejs (React + React-Bootstrap)
│   ├── index.html
│   ├── css/style.css
│   └── js/                      api.js, Logowanie, Dokumenty, Weryfikacja, Kategorie, App
│
├── dataset/                     zbiór danych testowych
│   ├── produkty.py              słownik kategorii i nazw produktów
│   ├── generuj_faktury.py       generator syntetycznych faktur PDF + JSON z prawdziwymi danymi
│   ├── degradacja.py            PDF -> obraz PNG + psucie jakości (3 poziomy)
│   └── wygenerowane/            (tworzone przez skrypty) pdf/, json/, obrazy/dobra|srednia|zla/
│
├── badania/                     badania porównawcze do pracy
│   ├── porownanie_ocr.py        badanie OCR: CER, WER, czas
│   ├── porownanie_nlp.py        badanie NLP: accuracy, precision, recall, F1
│   └── wyniki/                  CSV i wykresy
│
├── testy/                       testy automatyczne (pytest), 24 testy
│
├── docs/                        opis każdego pliku: co robi i jak
│   ├── backend/  frontend/  dataset/  badania/  testy/
│
├── dane_aplikacji/              (tworzony przy starcie) baza.db, wgrane pliki, podglądy
├── .vscode/launch.json          gotowe konfiguracje uruchamiania (F5)
├── README.md
├── requirements.txt
└── .gitignore
```

## Funkcje aplikacji

| funkcja                                                          | gdzie                                   |
|------------------------------------------------------------------|-----------------------------------------|
| rejestracja i logowanie (e-mail + hasło), wylogowanie, wygasanie sesji po 60 min | `auth.py`, `Logowanie.jsx` |
| wgranie PDF/JPG/PNG, kilka plików naraz, przeciągnij i upuść     | `main.py`, `Dokumenty.jsx`              |
| weryfikacja pliku (format, ≤ 10 MB, ≤ 5 stron, poprawna zawartość) | `main.py` → `waliduj_plik`            |
| status przetwarzania na żywo, przetwarzanie w tle bez blokowania | `przetwarzanie.py`, `Dokumenty.jsx`     |
| odczyt: numer, daty, sprzedawca/nabywca z NIP, sumy, pozycje     | `ocr/`                                  |
| automatyczna kategoria każdej pozycji z pewnością                | `nlp/`, `przetwarzanie.py`              |
| podgląd faktury obok edytowalnych pól, wyróżnienie niepewnych    | `Weryfikacja.jsx`                       |
| edycja nagłówka, pozycji i kategorii, dodawanie/usuwanie pozycji | `main.py`, `Weryfikacja.jsx`            |
| zapamiętywanie poprawek kategorii i douczanie klasyfikatora      | `przetwarzanie.py`                      |
| historia korekt                                                  | tabela `corrections`                    |
| zatwierdzanie dokumentu                                          | `main.py`, `Weryfikacja.jsx`            |
| lista dokumentów ze statystykami, wyszukiwaniem i filtrem statusu | `Dokumenty.jsx`                        |
| usuwanie dokumentów, eksport CSV/JSON                            | `main.py`                               |
| zarządzanie słownikiem kategorii                                 | `Kategorie.jsx`                         |
| izolacja danych między użytkownikami                             | `main.py` → `pobierz_dokument`          |

## Pozostałe polecenia

Wszystkie polecenia wykonuj **z folderu `projekt`**.

```bash
python -m pytest testy -v                # testy automatyczne (~15 s)
python -m dataset.generuj_faktury 50     # 50 faktur
python -m dataset.degradacja             # obrazy w 3 jakościach
python -m badania.porownanie_nlp         # badanie NLP, kilka sekund
python -m badania.porownanie_ocr --limit 10 --silniki tesseract easyocr paddleocr   # ~1 h
```

Te same polecenia są w VS Code pod F5 (plik `.vscode/launch.json`). Przycisk ▷ „Run Python File”
w rogu edytora **nie zadziała**, bo uruchamia plik jako skrypt i importy `backend.` / `dataset.`
nie zostaną znalezione.

## Wymagania spoza pip

* **Python 3.11**: w nim są zainstalowane biblioteki projektu. Na tym komputerze są też
  Pythony 3.10, 3.12 i 3.13 (bez bibliotek), dlatego `.vscode/launch.json` i `.vscode/settings.json`
  wskazują wprost na 3.11. W terminalu można użyć `py -3.11 -m uvicorn backend.main:app --port 8000`.

* **Tesseract** zainstalowany w `C:\Program Files\Tesseract-OCR\` z językiem `pol`, potrzebny
  tylko do badań (ścieżkę zmienisz w `backend/ocr/silniki.py`, stała `SCIEZKA_TESSERACT`).
* Modele EasyOCR i PaddleOCR pobierają się same przy pierwszym użyciu.
* Czcionki do generowanych faktur są brane z `C:/Windows/Fonts/` (Arial, Times, Verdana).
* Frontend pobiera React, React-Bootstrap i Bootstrap z CDN, więc przeglądarka potrzebuje internetu.

## Szyfrowanie komunikacji (HTTPS)

Lokalnie aplikacja działa po HTTP. Na serwerze uruchamia się ją z certyfikatem:
```bash
uvicorn backend.main:app --port 443 --ssl-keyfile klucz.pem --ssl-certfile certyfikat.pem
```

## Świadome uproszczenia

* **Brak preprocessingu obrazu**: każdy silnik dostaje obraz taki, jaki jest.
* Kwoty bez separatora tysięcy (`1234,56`), żeby ekstrakcja była prosta.
* Ekstrakcja pól jest dopasowana do układu wygenerowanych faktur (etykiety „Sprzedawca:”, „NIP:”,
  „Razem brutto:”). Faktury o zupełnie innym układzie mogą wymagać więcej ręcznych poprawek.
* Frontend bez budowania (Babel w przeglądarce), więc nie trzeba instalować Node.js.

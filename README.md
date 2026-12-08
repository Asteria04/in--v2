# Faktury OCR + NLP

Aplikacja webowa do automatycznego odczytu faktur (OCR) i przypisywania pozycji do kategorii
produktowych (NLP) oraz badania porównawcze silników OCR i metod klasyfikacji.

**Jak działa:** wgranie pliku → odczyt tekstu (PaddleOCR) → wyciągnięcie pól i pozycji
→ kategorie (Naive Bayes) → sprawdzenie i poprawki przez użytkownika → zatwierdzenie → eksport.

## Jak uruchomić

1. W VS Code: **File → Open Folder** → wybierz folder `projekt`.
2. Panel **Run and Debug** (`Ctrl+Shift+D`) → wybierz **„Aplikacja”** → **F5**.
3. Otwórz w przeglądarce **https://localhost:8000**, załóż konto i wgraj fakturę
   (przykładowe są w `dataset/wygenerowane/pdf/`). Odczyt jednej strony trwa ok. 50 s.

Połączenie jest szyfrowane (TLS 1.2 lub nowszy, wymaganie WNF-08) certyfikatem z folderu
`certyfikat/`. To certyfikat z podpisem własnym, tylko dla `localhost`, więc przy pierwszym
wejściu przeglądarka pokaże ostrzeżenie: **Zaawansowane → Przejdź do localhost**.
Zwykłe `http://` nie działa.

Zatrzymanie: czerwony kwadrat na pasku u góry (`Shift+F5`).

Na liście F5 są też **Testy**, **Badanie NLP** i **Badanie OCR**.

## Co jest gdzie

```
projekt/
├── backend/          serwer (Python, FastAPI)
│   ├── main.py           adresy API i serwowanie strony
│   ├── config.py         ustawienia: silnik OCR, metoda NLP, limity plików
│   ├── baza.py           baza danych SQLite
│   ├── auth.py           konta i logowanie
│   ├── schematy.py       sprawdzanie danych wysyłanych do API
│   ├── przetwarzanie.py  obraz → OCR → pola → kategorie → baza
│   ├── ocr/              silniki OCR i wyciąganie pól z tekstu
│   └── nlp/              klasyfikator kategorii
├── frontend/         strona w przeglądarce (React + React-Bootstrap): App.jsx, api.js, widoki .jsx
├── dataset/          generator faktur testowych i psucie jakości obrazów
├── badania/          porównanie silników OCR i metod NLP + wyniki
├── tests/            testy automatyczne (pytest)
├── certyfikat/       certyfikat TLS dla localhost
├── docs/             opis architektury (architektura.md) i każdego pliku
└── dane_aplikacji/   baza i wgrane pliki (tworzy się sama)
```

## Polecenia w terminalu (z folderu `projekt`)

```bash
py -3.11 -m uvicorn backend.main:app --port 8000 --ssl-keyfile certyfikat/klucz.pem --ssl-certfile certyfikat/certyfikat.pem   # aplikacja
py -3.11 -m pytest tests -v                            # testy
py -3.11 -m dataset.generuj_faktury 30                 # nowe faktury testowe
py -3.11 -m dataset.degradacja                         # obrazy faktur w 3 jakościach (potrzebne do badania OCR)
py -3.11 -m badania.porownanie_nlp                     # badanie NLP (słownik)
py -3.11 -m badania.porownanie_nlp_faktury             # badanie NLP (10 000 faktur)
py -3.11 -m badania.porownanie_ocr --limit 10          # badanie OCR (~1 h)
```

`py -3.11` wymusza Pythona 3.11, bo tylko w nim są zainstalowane biblioteki
(instalacja: `py -3.11 -m pip install -r requirements.txt`).

Nowy certyfikat (gdy stary wygaśnie, ważny 825 dni) – w Git Bash:

```bash
MSYS_NO_PATHCONV=1 openssl req -x509 -newkey rsa:2048 -nodes -days 825 -keyout certyfikat/klucz.pem -out certyfikat/certyfikat.pem -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
```

## Wymagania

* **Python 3.11** z bibliotekami z `requirements.txt`.
* **Tesseract** w `C:\Program Files\Tesseract-OCR\` z językiem `pol` (tylko do badania OCR).
* Internet przy pierwszym uruchomieniu (modele OCR) i w przeglądarce (React, Bootstrap).

# `dataset/generuj_faktury.py` – generator syntetycznych faktur

## Co robi
Tworzy dowolną liczbę zmyślonych, ale realistycznych faktur VAT w PDF. Dla każdej zapisuje
też plik JSON z **prawdziwymi danymi** (tzw. ground truth), czyli tym, co OCR powinien odczytać.
Bez tego nie dałoby się policzyć skuteczności OCR i ekstrakcji.

Dlaczego dane syntetyczne: prawdziwe faktury zawierają dane osobowe i NIP-y (RODO),
a generator daje dowolnie dużą próbkę ze znaną poprawną odpowiedzią.

## Uruchomienie
```bash
python -m dataset.generuj_faktury 50
```
Wynik:
* `dataset/wygenerowane/pdf/faktura_0001.pdf`
* `dataset/wygenerowane/json/faktura_0001.json`

## Jak to działa

### 1. `losuj_fakture(numer)` – losowanie treści
* **Faker** (`Faker("pl_PL")`) generuje polskie nazwy firm, adresy i NIP-y.
* Data wystawienia to losowy dzień 2026 r., a data sprzedaży jest 0–3 dni wcześniej.
* Losuje 2–8 pozycji przez `losowa_pozycja()` z `dataset/produkty.py`:
  * ilość jest całkowita (szt, op…) albo ułamkowa dla l/kg/km,
  * VAT to 23% (najczęściej), 8% lub 5%,
  * netto = ilość × cena, brutto = netto × (1 + VAT).
* Liczy sumy netto, VAT i brutto.

### 2. `rysuj_pdf(...)` – rysowanie dokumentu (fpdf2)
* Są 3 układy graficzne (`UKLADY`) różniące się czcionką (Arial / Times / Verdana),
  kolorem nagłówka tabeli i obramowaniem (pełna siatka / tylko dół / góra i dół).
* Funkcja pomocnicza `linia()` rysuje jeden wiersz tekstu **i jednocześnie zapisuje go
  do listy `linie`**. Ta lista trafia do JSON jako `"tekst"` i jest wzorcem do liczenia CER/WER.
* Tabela pozycji: 8 kolumn o stałej szerokości (`KOLUMNY`). Za długa nazwa produktu
  dostaje mniejszą czcionkę (pętla `while get_string_width(...)`), żeby nie wychodziła poza komórkę.
* Kwoty są w zapisie polskim z przecinkiem i bez separatora tysięcy (`kwota()`).

### 3. `main()` – pętla
Dla `i = 1..liczba` losuje fakturę i układ, rysuje PDF i zapisuje JSON.
`random.seed(42)` i `Faker.seed(42)` sprawiają, że **każde uruchomienie daje te same faktury**,
co pozwala powtórzyć badania.

## Zawartość JSON (skrót)
```json
{
  "numer": "FV/1/02/2026",
  "data_wystawienia": "27.02.2026",
  "sprzedawca": "Kluczek Sp.k.", "nip_sprzedawcy": "244-890-83-88",
  "pozycje": [{"nazwa": "Mleko UHT Lipton", "kategoria": "Żywność i napoje", "ilosc": 3, ...}],
  "suma_brutto": 1234.56,
  "uklad": 1,
  "tekst": ["FAKTURA VAT nr FV/1/02/2026", "Data wystawienia: 27.02.2026", ...]
}
```

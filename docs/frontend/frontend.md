# `frontend/` – interfejs użytkownika (React + React-Bootstrap)

## Co robi
Aplikacja w przeglądarce: logowanie, pulpit z listą faktur i wgrywaniem, widok weryfikacji
oraz słownik kategorii. Z serwerem rozmawia **tylko przez REST API** (JSON). Działa w modelu
renderowania po stronie klienta (CSR).

## Jak jest zbudowany (bez Node.js i bez budowania)
`index.html` ładuje biblioteki z sieci (CDN):
* **React 18** i **ReactDOM**: komponenty i wirtualny DOM,
* **React-Bootstrap**: gotowe komponenty (karty, tabele, formularze, przyciski),
* **Babel Standalone**: tłumaczy składnię JSX (`<Button>...`) na zwykły JavaScript
  **w przeglądarce**.

Dzięki temu nie trzeba instalować Node.js ani niczego budować. Serwer FastAPI po prostu
wysyła te pliki. Wada: pierwsze wczytanie strony trwa chwilę dłużej, a aplikacja potrzebuje
internetu do pobrania bibliotek. W wersji produkcyjnej kod zbudowano by narzędziem Vite.

## Pliki

| plik                   | co zawiera                                                                    |
|------------------------|-------------------------------------------------------------------------------|
| `index.html`           | szkielet strony, biblioteki i kolejność skryptów                              |
| `css/style.css`        | kilka własnych stylów (strefa wgrywania, podgląd, żółte tło niskiej pewności) |
| `js/api.js`            | funkcja `api()` do zapytań, token, słownik statusów, formatowanie kwot        |
| `js/Logowanie.jsx`     | logowanie i rejestracja (zakładki)                                            |
| `js/Dokumenty.jsx`     | pulpit: kafelki ze statystykami, wgrywanie (przeciągnij i upuść), lista z filtrami |
| `js/Weryfikacja.jsx`   | podgląd faktury + edycja nagłówka, pozycji i kategorii, zatwierdzanie, eksport |
| `js/Kategorie.jsx`     | dodawanie i usuwanie kategorii                                                |
| `js/App.jsx`           | główny komponent: pasek nawigacji, przełączanie widoków, wygasanie sesji      |

## Najważniejsze mechanizmy

### `api()` w `api.js`
Jedno miejsce do komunikacji z serwerem:
* dokleja nagłówek `Authorization: Bearer <token>`,
* wysyła JSON albo pliki (`FormData`),
* przy błędzie rzuca wyjątek z polskim komunikatem z serwera (pole `detail`),
* przy odpowiedzi **401** usuwa token i wysyła zdarzenie `sesja-wygasla`. `App.jsx` je
  odbiera i pokazuje ekran logowania z komunikatem.

Token jest w `localStorage`, więc odświeżenie strony nie wylogowuje.

### Hooki React
* `useState`: lokalny stan komponentu (np. lista pozycji edytowana przez użytkownika),
* `useEffect`: pobieranie danych z serwera po wyświetleniu komponentu oraz **odpytywanie co
  3 s**, dopóki któryś dokument jest w trakcie przetwarzania. Gdy wszystko jest gotowe,
  odpytywanie się wyłącza.

### Widok weryfikacji (`Weryfikacja.jsx`)
* Trzyma dwie wersje danych: `dok` (stan z serwera) i edytowaną kopię (`naglowek`, `pozycje`).
  Porównanie obu wylicza, co się zmieniło. Przycisk „Zapisz zmiany” jest aktywny tylko wtedy,
  a do serwera trafiają **tylko zmienione pola**.
* „Zatwierdź” najpierw zapisuje niezapisane zmiany, potem zatwierdza.
* **Żółte tło** pojawia się, gdy:
  * kategoria ma pewność poniżej progu z `config.py` (0,8) i nie była ustawiona ręcznie,
  * nazwa pozycji ma pewność odczytu OCR poniżej 80%.
* Ostrzeżenie, gdy suma brutto pozycji różni się od sumy brutto z nagłówka. To szybki sposób
  na wyłapanie źle odczytanej lub brakującej pozycji.
* Podgląd strony jest pobierany jako `blob` z tokenem. Zwykły `<img src>` nie wysłałby
  nagłówka `Authorization`.
* Eksport CSV/JSON działa tak samo: pobranie `blob` i zapis przez tymczasowy link.

### Wgrywanie (`Dokumenty.jsx`)
Strefa obsługuje przeciąganie plików (`onDrop`) i kliknięcie (ukryte `<input type="file" multiple>`).
Wszystkie pliki idą jednym żądaniem, a pod strefą pojawia się wynik dla każdego pliku osobno
(zielony albo czerwony komunikat).

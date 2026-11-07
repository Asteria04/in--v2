# `backend/auth.py` – konta, hasła i sesje

## Co robi
Obsługuje rejestrację, logowanie, wylogowanie i sprawdzanie, czy żądanie pochodzi od
zalogowanego użytkownika.

## Jak to działa

### Hasła: `hashuj(haslo, sol)`
Hasło **nigdy** nie jest zapisywane w bazie wprost. Zapisywane są:
* **sól**: losowe 16 bajtów, inne dla każdego konta (`secrets.token_hex(16)`),
* **hash**: wynik `PBKDF2-HMAC-SHA256(hasło, sól)` liczony **200 000 razy**.

Dzięki soli dwa identyczne hasła mają różne hashe. Wielokrotne liczenie sprawia, że
zgadywanie haseł po wycieku bazy jest bardzo wolne. Wszystko to biblioteka standardowa
Pythona (`hashlib`), bez dodatkowych pakietów.

### Logowanie: `zaloguj(email, haslo)`
1. Znajduje użytkownika po e-mailu.
2. Liczy hash podanego hasła z jego solą i porównuje z zapisanym przez `hmac.compare_digest`.
   To porównanie trwa zawsze tyle samo, więc czas odpowiedzi nie zdradza, ile znaków się zgadza.
3. Tworzy losowy **token** (`secrets.token_urlsafe(32)`) i zapisuje go w tabeli `sesje`
   z czasem wygaśnięcia.

Przeglądarka wysyła token przy każdym żądaniu w nagłówku `Authorization: Bearer <token>`.

### Sprawdzanie zalogowania: `aktualny_uzytkownik()`
Używana w `main.py` jako `Depends(aktualny_uzytkownik)`. Dla każdego żądania:
* brak tokenu albo nieznany token daje błąd **401**,
* token przeterminowany jest usuwany i też daje 401 („Sesja wygasła”),
* ważny token przedłuża sesję o kolejne `CZAS_SESJI_MIN` minut (domyślnie 60) i zwraca
  `{"id", "email"}` użytkownika.

Wygasanie liczy się więc od **ostatniej aktywności**, a nie od zalogowania.

### Wylogowanie: `wyloguj(token)`
Usuwa token z bazy, więc nie da się go już użyć.

## Dlaczego nie JWT?
JWT to token podpisany kluczem, którego serwer nie przechowuje. Tokeny w bazie są prostsze,
a do tego dają się natychmiast unieważnić (wylogowanie, wygaśnięcie). Dla aplikacji z jednym
serwerem to wystarcza. JWT warto wymienić w pracy jako alternatywę przy wielu serwerach.

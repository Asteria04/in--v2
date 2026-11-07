# `badania/porownanie_nlp.py` – badanie porównawcze metod klasyfikacji

## Co robi
Uczy każdą z 3 metod (Naive Bayes, regresja logistyczna, SVM) na części danych,
testuje na reszcie i liczy miary jakości. Sprawdza też odporność na błędy OCR.

## Uruchomienie
```bash
python -m badania.porownanie_nlp
```
Wynik w `badania/wyniki/`:
* `nlp_wyniki.csv`: tabela wszystkich wyników,
* `nlp_raport_svm.txt`: wyniki SVM w rozbiciu na kategorie.

## Podział danych: test na nowych produktach
W każdej kategorii 30% produktów (razem ze wszystkimi wariantami) **w ogóle nie trafia do
treningu**. Model jest więc sprawdzany na nazwach, których nigdy nie widział, tak jak
w prawdziwym użyciu, gdzie na fakturze pojawiają się nowe towary.

Dlaczego nie zwykły losowy podział: wtedy ten sam produkt trafia i do treningu, i do testu,
tylko z innym dodatkiem (np. „Papier ksero A4 80g” w treningu, a „Papier ksero A4 Donau”
w teście). Wszystkie metody miały wtedy ~100%, czyli wynik był zawyżony. Warto o tym
wspomnieć w pracy.

## Symulacja błędów OCR: `zaszum(tekst)`
Słownik `POMYLKI` zawiera typowe pomyłki OCR: `l↔I`, `o→0`, `rn↔m`, utrata polskich liter
(`ł→l`, `ą→a`…), `5→S`. Każda pomyłka jest stosowana z pewnym prawdopodobieństwem.
Każdy test jest więc wykonywany w dwóch wersjach: `czysty` i `z_bledami_ocr`.

## Miary
Dla każdej kategorii liczone są:
* **precision**: z pozycji oznaczonych jako „Paliwo”, ile naprawdę jest paliwem,
* **recall**: ze wszystkich pozycji paliwowych, ile model znalazł,
* **F1**: średnia harmoniczna precision i recall, `2·P·R / (P+R)`.

Wyniki są uśredniane **makro** (każda kategoria liczy się tak samo). Do tego dochodzi
**accuracy**, czyli odsetek wszystkich trafień.
Próg z wymagań niefunkcjonalnych to F1 ≥ 0,85.

## Jak to działa
1. `podzial()` w każdej kategorii tasuje 15 produktów: 10 idzie do treningu, a 5 do testu
   (razem ze wszystkimi swoimi wariantami). Każda kategoria ma więc tyle samo przykładów
   testowych.
2. Dla każdej metody i wersji testu (`czysty`, `z_bledami_ocr`) liczy miary funkcjami
   ze `sklearn.metrics`.
3. Zapisuje tabelę przez `pandas`.

## Wyniki

| metoda               | F1 (czysty) | F1 (z błędami OCR) |
|----------------------|-------------|--------------------|
| naive_bayes          | 0,834       | 0,792              |
| regresja_logistyczna | 0,808       | 0,763              |
| svm                  | 0,799       | 0,754              |

"""WNF-01: czas od „Przetwarzanie” do „Do weryfikacji” w działającej aplikacji, bez innych żądań w tle.

Uruchomienie: py -3.11 -X utf8 tests/pomiar_wnf01.py
"""
import json
import sqlite3
import time

import numpy as np

from serwer import czekaj_na_koniec, nowy_klient, serwer, wgraj, zaloguj
from weryfikacja_serwera import WYNIKI, faktura

with serwer() as katalog:
    k = zaloguj(nowy_klient())
    wgraj(k, faktura(1))          # rozgrzewka: ładowanie modelu nie wchodzi do pomiaru
    czekaj_na_koniec(k)
    czasy = []
    for nr in range(2, 12):
        doc = wgraj(k, faktura(nr))[0]["id"]
        start = None
        while True:               # status czytany z bazy, żeby nie obciążać serwera
            db = sqlite3.connect(katalog / "baza.db", timeout=20)
            status = db.execute("SELECT status FROM documents WHERE id = ?", (doc,)).fetchone()[0]
            db.close()
            if status == "PROCESSING" and start is None:
                start = time.perf_counter()
            if status in ("DONE", "FAILED"):
                break
            time.sleep(0.1)
        assert status == "DONE"
        czasy.append(round(time.perf_counter() - start, 1))
        print(nr, czasy[-1], flush=True)
wynik = {"n": len(czasy), "czasy": czasy, "srednia": round(float(np.mean(czasy)), 1),
         "mediana": round(float(np.median(czasy)), 1), "min": min(czasy), "max": max(czasy)}
print(wynik)
(WYNIKI / "wnf01.json").write_text(json.dumps(wynik), encoding="utf-8")

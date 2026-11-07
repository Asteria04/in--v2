"""Serwer aplikacji (FastAPI): REST API w /api oraz pliki frontendu pod adresem /.

Uruchomienie (z folderu projekt):
    uvicorn backend.main:app --port 8000
i w przeglądarce: http://localhost:8000   (dokumentacja API: http://localhost:8000/docs)
"""
import csv
import io
import json
import threading
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from fastapi import BackgroundTasks, Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from backend import auth, baza, przetwarzanie
from backend.auth import aktualny_uzytkownik
from backend.config import DOZWOLONE_ROZSZERZENIA, KATALOG_DANYCH, MAX_ROZMIAR_MB, MAX_STRON, PROG_PEWNOSCI
from backend.schematy import Logowanie, Naglowek, NowaKategoria, Pozycja, Rejestracja

FRONTEND = Path(__file__).parent.parent / "frontend"

baza.inicjalizuj()


@asynccontextmanager
async def cykl_zycia(app):
    # ładowanie modeli trwa kilkanaście sekund - robimy to w tle, serwer działa od razu
    threading.Thread(target=przetwarzanie.odswiez_klasyfikator, daemon=True).start()
    przetwarzanie.rozgrzej_ocr()
    yield
    przetwarzanie.zamknij_ocr()


app = FastAPI(title="Faktury OCR + NLP", lifespan=cykl_zycia)


@app.exception_handler(RequestValidationError)
async def blad_walidacji(request, exc):
    """Błędy walidacji Pydantic jako jeden czytelny komunikat po polsku."""
    komunikaty = [str(e["msg"]).removeprefix("Value error, ") for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": "; ".join(komunikaty)})


# ---------- konta ----------

@app.post("/api/rejestracja", status_code=201)
def rejestracja(dane: Rejestracja):
    if not auth.zarejestruj(dane.email, dane.haslo):
        raise HTTPException(409, "Konto z tym adresem e-mail już istnieje")
    return {"komunikat": "Konto utworzone"}


@app.post("/api/logowanie")
def logowanie(dane: Logowanie):
    token = auth.zaloguj(dane.email, dane.haslo)
    if not token:
        raise HTTPException(401, "Nieprawidłowy e-mail lub hasło")
    return {"token": token, "email": dane.email}


@app.post("/api/wylogowanie")
def wylogowanie(authorization: str = Header(None)):
    auth.wyloguj(auth.wyciagnij_token(authorization))
    return {"komunikat": "Wylogowano"}


@app.get("/api/ja")
def ja(user=Depends(aktualny_uzytkownik)):
    return user


# ---------- kategorie ----------

@app.get("/api/kategorie")
def kategorie(user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        wiersze = db.execute("SELECT c.id, c.nazwa, (SELECT COUNT(*) FROM invoice_items i "
                             "WHERE i.kategoria = c.nazwa) AS liczba_pozycji "
                             "FROM categories c ORDER BY c.nazwa").fetchall()
    return [dict(w) for w in wiersze]


@app.post("/api/kategorie", status_code=201)
def dodaj_kategorie(dane: NowaKategoria, user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        if db.execute("SELECT 1 FROM categories WHERE nazwa = ?", (dane.nazwa,)).fetchone():
            raise HTTPException(409, "Taka kategoria już istnieje")
        nowe_id = db.execute("INSERT INTO categories (nazwa) VALUES (?)", (dane.nazwa,)).lastrowid
    return {"id": nowe_id, "nazwa": dane.nazwa}


@app.delete("/api/kategorie/{kat_id}")
def usun_kategorie(kat_id: int, user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        if db.execute("DELETE FROM categories WHERE id = ?", (kat_id,)).rowcount == 0:
            raise HTTPException(404, "Nie ma takiej kategorii")
    return {"komunikat": "Usunięto"}


# ---------- dokumenty ----------

def waliduj_plik(nazwa, dane):
    """Zwraca opis błędu albo None, gdy plik spełnia wymagania."""
    rozszerzenie = Path(nazwa).suffix.lower()
    if rozszerzenie not in DOZWOLONE_ROZSZERZENIA:
        return "Niedozwolony format - dozwolone: PDF, JPG, PNG"
    if not dane:
        return "Plik jest pusty"
    if len(dane) > MAX_ROZMIAR_MB * 1024 * 1024:
        return f"Plik jest większy niż {MAX_ROZMIAR_MB} MB"
    if rozszerzenie == ".pdf":
        if not dane.startswith(b"%PDF"):
            return "Plik nie jest poprawnym dokumentem PDF"
        try:
            with pymupdf.open(stream=dane, filetype="pdf") as pdf:
                if pdf.page_count > MAX_STRON:
                    return f"Dokument ma {pdf.page_count} stron (maksymalnie {MAX_STRON})"
        except Exception:
            return "Uszkodzony plik PDF"
    elif cv2.imdecode(np.frombuffer(dane, np.uint8), cv2.IMREAD_COLOR) is None:
        return "Plik nie jest poprawnym obrazem"
    return None


@app.post("/api/dokumenty")
async def wgraj(tla: BackgroundTasks, pliki: list[UploadFile] = File(...), user=Depends(aktualny_uzytkownik)):
    """Przyjmuje kilka plików naraz; każdy jest sprawdzany osobno i (jeśli poprawny) trafia do kolejki."""
    wyniki = []
    for plik in pliki:
        dane = await plik.read()
        blad = waliduj_plik(plik.filename, dane)
        if blad:
            wyniki.append({"nazwa": plik.filename, "ok": False, "komunikat": blad})
            continue
        with baza.polacz() as db:
            doc_id = db.execute("INSERT INTO documents (user_id, nazwa, sciezka, data_przeslania, status) "
                                "VALUES (?, ?, '', ?, 'PENDING')",
                                (user["id"], plik.filename, datetime.now().isoformat(timespec="seconds"))).lastrowid
            # na dysku plik ma nazwę z numeru, więc nazwa od użytkownika nie może nic nadpisać
            sciezka = KATALOG_DANYCH / "pliki" / f"{doc_id}{Path(plik.filename).suffix.lower()}"
            sciezka.write_bytes(dane)
            db.execute("UPDATE documents SET sciezka = ? WHERE id = ?", (str(sciezka), doc_id))
        tla.add_task(przetwarzanie.przetworz_dokument, doc_id)
        wyniki.append({"nazwa": plik.filename, "ok": True, "id": doc_id, "komunikat": "Przyjęto do przetwarzania"})
    return wyniki


@app.get("/api/dokumenty")
def lista_dokumentow(user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        wiersze = db.execute("""
            SELECT d.id, d.nazwa, d.data_przeslania, d.status, d.blad, d.liczba_stron,
                   h.numer, h.sprzedawca, h.nip_sprzedawcy, h.data_wystawienia, h.suma_brutto,
                   (SELECT COUNT(*) FROM invoice_items i WHERE i.document_id = d.id) AS liczba_pozycji
            FROM documents d LEFT JOIN invoice_headers h ON h.document_id = d.id
            WHERE d.user_id = ? ORDER BY d.id DESC""", (user["id"],)).fetchall()
    return [dict(w) for w in wiersze]


def pobierz_dokument(db, doc_id, user):
    """Dokument tylko jeśli należy do zalogowanego użytkownika (izolacja danych)."""
    doc = db.execute("SELECT * FROM documents WHERE id = ? AND user_id = ?", (doc_id, user["id"])).fetchone()
    if doc is None:
        raise HTTPException(404, "Nie znaleziono dokumentu")
    return doc


def wymagaj_edycji(doc):
    if doc["status"] != "DONE":
        powod = "jest zatwierdzony" if doc["status"] == "APPROVED" else "nie jest gotowy do weryfikacji"
        raise HTTPException(409, f"Nie można edytować - dokument {powod}")


@app.get("/api/dokumenty/{doc_id}")
def szczegoly(doc_id: int, user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        doc = pobierz_dokument(db, doc_id, user)
        naglowek = db.execute("SELECT * FROM invoice_headers WHERE document_id = ?", (doc_id,)).fetchone()
        pozycje = db.execute("SELECT * FROM invoice_items WHERE document_id = ? ORDER BY id", (doc_id,)).fetchall()
    wynik = {k: doc[k] for k in ("id", "nazwa", "data_przeslania", "status", "blad", "liczba_stron", "silnik_ocr")}
    wynik["naglowek"] = dict(naglowek) if naglowek else None
    wynik["pozycje"] = [dict(p) for p in pozycje]
    wynik["prog_pewnosci"] = PROG_PEWNOSCI
    return wynik


@app.get("/api/dokumenty/{doc_id}/podglad/{strona}")
def podglad(doc_id: int, strona: int, user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        pobierz_dokument(db, doc_id, user)
    sciezka = przetwarzanie.sciezka_podgladu(doc_id, strona)
    if not sciezka.exists():
        raise HTTPException(404, "Podgląd jeszcze niedostępny")
    return FileResponse(sciezka, media_type="image/png")


def rozne(a, b):
    """Porównanie odporne na 12 vs 12.0 i None vs ''."""
    if a in (None, "") and b in (None, ""):
        return False
    try:
        return abs(float(a) - float(b)) > 1e-9
    except (TypeError, ValueError):
        return str(a) != str(b)


def zapisz_zmiany(db, tabela, kolumna_id, id_wiersza, zmiany, doc_id, item_id, prefiks):
    """Aktualizuje wiersz i zapisuje każdą realną zmianę w tabeli corrections."""
    stary = db.execute(f"SELECT * FROM {tabela} WHERE {kolumna_id} = ?", (id_wiersza,)).fetchone()
    zmienione = {pole: nowa for pole, nowa in zmiany.items() if rozne(stary[pole], nowa)}
    teraz = datetime.now().isoformat(timespec="seconds")
    for pole, nowa in zmienione.items():
        db.execute("INSERT INTO corrections (document_id, item_id, pole, stara_wartosc, nowa_wartosc, data) "
                   "VALUES (?, ?, ?, ?, ?, ?)", (doc_id, item_id, f"{prefiks}.{pole}", stary[pole], nowa, teraz))
    if zmienione:  # nazwy kolumn pochodzą z modelu Pydantic, nie od użytkownika
        db.execute(f"UPDATE {tabela} SET {', '.join(f'{p} = ?' for p in zmienione)} WHERE {kolumna_id} = ?",
                   [*zmienione.values(), id_wiersza])
    return zmienione


@app.put("/api/dokumenty/{doc_id}/naglowek")
def edytuj_naglowek(doc_id: int, dane: Naglowek, user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        wymagaj_edycji(pobierz_dokument(db, doc_id, user))
        db.execute("INSERT OR IGNORE INTO invoice_headers (document_id) VALUES (?)", (doc_id,))
        zmienione = zapisz_zmiany(db, "invoice_headers", "document_id", doc_id,
                                  dane.model_dump(exclude_unset=True), doc_id, None, "naglowek")
    return {"zmienione_pola": list(zmienione)}


def pobierz_pozycje(db, item_id, user):
    pozycja = db.execute("SELECT * FROM invoice_items WHERE id = ?", (item_id,)).fetchone()
    if pozycja is None:
        raise HTTPException(404, "Nie znaleziono pozycji")
    doc = pobierz_dokument(db, pozycja["document_id"], user)
    wymagaj_edycji(doc)
    return pozycja


@app.post("/api/dokumenty/{doc_id}/pozycje", status_code=201)
def dodaj_pozycje(doc_id: int, user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        wymagaj_edycji(pobierz_dokument(db, doc_id, user))
        item_id = db.execute("INSERT INTO invoice_items (document_id, nazwa, kategoria_reczna) VALUES (?, '', 1)",
                             (doc_id,)).lastrowid
        db.execute("INSERT INTO corrections (document_id, item_id, pole, data) VALUES (?, ?, 'pozycja.dodana', ?)",
                   (doc_id, item_id, datetime.now().isoformat(timespec="seconds")))
        return dict(db.execute("SELECT * FROM invoice_items WHERE id = ?", (item_id,)).fetchone())


@app.put("/api/pozycje/{item_id}")
def edytuj_pozycje(item_id: int, dane: Pozycja, tla: BackgroundTasks, user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        pozycja = pobierz_pozycje(db, item_id, user)
        zmiany = dane.model_dump(exclude_unset=True)
        zmienione = zapisz_zmiany(db, "invoice_items", "id", item_id, zmiany,
                                  pozycja["document_id"], item_id, "pozycja")
        if "kategoria" in zmienione:
            # ręczna kategoria: pewność 100%, a klasyfikator uczy się na tej poprawce
            db.execute("UPDATE invoice_items SET kategoria_reczna = 1, pewnosc = 1.0 WHERE id = ?", (item_id,))
            tla.add_task(przetwarzanie.odswiez_klasyfikator)
        return dict(db.execute("SELECT * FROM invoice_items WHERE id = ?", (item_id,)).fetchone())


@app.delete("/api/pozycje/{item_id}")
def usun_pozycje(item_id: int, user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        pozycja = pobierz_pozycje(db, item_id, user)
        db.execute("INSERT INTO corrections (document_id, item_id, pole, stara_wartosc, data) "
                   "VALUES (?, ?, 'pozycja.usunieta', ?, ?)",
                   (pozycja["document_id"], item_id, pozycja["nazwa"], datetime.now().isoformat(timespec="seconds")))
        db.execute("DELETE FROM invoice_items WHERE id = ?", (item_id,))
    return {"komunikat": "Usunięto"}


@app.post("/api/dokumenty/{doc_id}/zatwierdz")
def zatwierdz(doc_id: int, user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        wymagaj_edycji(pobierz_dokument(db, doc_id, user))
        db.execute("UPDATE documents SET status = 'APPROVED' WHERE id = ?", (doc_id,))
    return {"status": "APPROVED"}


@app.delete("/api/dokumenty/{doc_id}")
def usun_dokument(doc_id: int, user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        doc = pobierz_dokument(db, doc_id, user)
        db.execute("DELETE FROM documents WHERE id = ?", (doc_id,))  # pozycje i nagłówek usuwa CASCADE
    Path(doc["sciezka"]).unlink(missing_ok=True)
    for podglad_strony in (KATALOG_DANYCH / "podglady").glob(f"{doc_id}_*.png"):
        podglad_strony.unlink(missing_ok=True)
    return {"komunikat": "Usunięto"}


@app.get("/api/dokumenty/{doc_id}/eksport")
def eksport(doc_id: int, format: str = "csv", user=Depends(aktualny_uzytkownik)):
    dane = szczegoly(doc_id, user)
    naglowek = dane["naglowek"] or {}
    nazwa_pliku = f"faktura_{doc_id}"
    if format == "json":
        tresc = json.dumps({"naglowek": naglowek, "pozycje": dane["pozycje"]}, ensure_ascii=False, indent=2)
        return Response(tresc, media_type="application/json",
                        headers={"Content-Disposition": f"attachment; filename={nazwa_pliku}.json"})
    if format != "csv":
        raise HTTPException(400, "Dozwolone formaty: csv, json")
    # CSV: jeden wiersz na pozycję, dane nagłówka powtórzone; średnik i BOM - Excel w polskiej wersji
    bufor = io.StringIO()
    kolumny_n = ["numer", "data_wystawienia", "sprzedawca", "nip_sprzedawcy", "nabywca", "nip_nabywcy"]
    kolumny_p = przetwarzanie.POLA_POZYCJI + ["kategoria"]
    zapis = csv.writer(bufor, delimiter=";")
    zapis.writerow(kolumny_n + kolumny_p)
    for p in dane["pozycje"]:
        zapis.writerow([naglowek.get(k) for k in kolumny_n] + [p[k] for k in kolumny_p])
    return Response("﻿" + bufor.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={nazwa_pliku}.csv"})


# Frontend (index.html, skrypty) - montowany na końcu, żeby nie zasłaniał ścieżek /api
app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")

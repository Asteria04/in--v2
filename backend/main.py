"""Serwer aplikacji (FastAPI): REST API w /api oraz pliki frontendu pod adresem /.

Uruchomienie (z folderu projekt) - z szyfrowaniem TLS (WNF-08):
    uvicorn backend.main:app --port 8000 --ssl-keyfile certyfikat/klucz.pem --ssl-certfile certyfikat/certyfikat.pem
i w przeglądarce: https://localhost:8000   (dokumentacja API: https://localhost:8000/docs)
"""
import csv
import io
import json
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from fastapi import BackgroundTasks, Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend import auth, baza, przetwarzanie
from backend.auth import aktualny_uzytkownik, teraz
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


# ---------- komunikaty błędów po polsku (WNF-06) ----------

KOMUNIKATY_WALIDACJI = {
    "float_parsing": "Wartość musi być liczbą", "float_type": "Wartość musi być liczbą",
    "finite_number": "Wartość musi być liczbą", "int_parsing": "Wartość musi być liczbą całkowitą",
    "int_type": "Wartość musi być liczbą całkowitą", "greater_than_equal": "Wartość nie może być ujemna",
    "date_parsing": "Niepoprawna data", "date_from_datetime_parsing": "Niepoprawna data",
    "date_from_datetime_inexact": "Niepoprawna data", "date_type": "Niepoprawna data",
    "string_type": "Wartość musi być tekstem", "string_too_short": "Pole nie może być puste",
    "string_too_long": "Za długi tekst", "missing": "Pole jest wymagane", "json_invalid": "Niepoprawne dane",
}


@app.exception_handler(RequestValidationError)
async def blad_walidacji(request, exc):
    """Błąd 422: ogólny komunikat i osobny komunikat dla każdego błędnego pola (WF-18)."""
    pola = {}
    for e in exc.errors():
        komunikat = KOMUNIKATY_WALIDACJI.get(e["type"], str(e["msg"]).removeprefix("Value error, "))
        pole = str(e["loc"][-1]) if len(e["loc"]) > 1 else "dane"
        pola.setdefault(pole, komunikat)
    return JSONResponse(status_code=422, content={"detail": "; ".join(dict.fromkeys(pola.values())), "pola": pola})


TLUMACZENIA_HTTP = {"Not Found": "Nie znaleziono", "Method Not Allowed": "Niedozwolona metoda HTTP"}


@app.exception_handler(StarletteHTTPException)
async def blad_http(request, exc):
    return JSONResponse(status_code=exc.status_code, headers=getattr(exc, "headers", None),
                        content={"detail": TLUMACZENIA_HTTP.get(exc.detail, exc.detail)})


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
        wiersze = db.execute("SELECT c.id, c.name, c.description, (SELECT COUNT(*) FROM invoice_items i "
                             "WHERE i.category_id = c.id) AS item_count "
                             "FROM categories c ORDER BY c.name").fetchall()
    return [dict(w) for w in wiersze]


@app.post("/api/kategorie", status_code=201)
def dodaj_kategorie(dane: NowaKategoria, user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        if db.execute("SELECT 1 FROM categories WHERE name = ?", (dane.name,)).fetchone():
            raise HTTPException(409, "Taka kategoria już istnieje")
        nowe_id = db.execute("INSERT INTO categories (name, description) VALUES (?, ?)",
                             (dane.name, dane.description)).lastrowid
    return {"id": nowe_id, "name": dane.name, "description": dane.description}


@app.delete("/api/kategorie/{kat_id}")
def usun_kategorie(kat_id: int, tla: BackgroundTasks, user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:  # pozycje z tą kategorią zostają bez kategorii (ON DELETE SET NULL)
        if db.execute("DELETE FROM categories WHERE id = ?", (kat_id,)).rowcount == 0:
            raise HTTPException(404, "Nie ma takiej kategorii")
    tla.add_task(przetwarzanie.odswiez_klasyfikator)  # klasyfikator przestaje przypisywać usuniętą kategorię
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
            return "Zawartość pliku nie jest dokumentem PDF"
        try:
            with pymupdf.open(stream=dane, filetype="pdf") as pdf:
                if pdf.page_count > MAX_STRON:
                    return f"Dokument ma {pdf.page_count} stron (maksymalnie {MAX_STRON})"
        except Exception:
            return "Uszkodzony plik PDF"
    elif cv2.imdecode(np.frombuffer(dane, np.uint8), cv2.IMREAD_COLOR) is None:
        return "Zawartość pliku nie jest obrazem JPG ani PNG"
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
            doc_id = db.execute("INSERT INTO documents (user_id, filename, file_path, uploaded_at, status) "
                                "VALUES (?, ?, '', ?, 'PENDING')", (user["id"], plik.filename, teraz())).lastrowid
            # na dysku plik ma nazwę z numeru, więc nazwa od użytkownika nie może nic nadpisać
            sciezka = KATALOG_DANYCH / "pliki" / f"{doc_id}{Path(plik.filename).suffix.lower()}"
            sciezka.write_bytes(dane)
            db.execute("UPDATE documents SET file_path = ? WHERE id = ?", (str(sciezka), doc_id))
        tla.add_task(przetwarzanie.przetworz_dokument, doc_id)
        wyniki.append({"nazwa": plik.filename, "ok": True, "id": doc_id, "komunikat": "Przyjęto do przetwarzania"})
    return wyniki


@app.get("/api/dokumenty")
def lista_dokumentow(user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        wiersze = db.execute("""
            SELECT d.id, d.filename, d.uploaded_at, d.status, d.error_message, d.page_count,
                   h.invoice_number, h.seller_nip, h.issue_date, h.gross_total,
                   (SELECT COUNT(*) FROM invoice_items i WHERE i.document_id = d.id) AS item_count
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


def pozycja_z_kategoria(db, item_id):
    return dict(db.execute("SELECT i.*, c.name AS category FROM invoice_items i "
                           "LEFT JOIN categories c ON c.id = i.category_id WHERE i.id = ?", (item_id,)).fetchone())


@app.get("/api/dokumenty/{doc_id}")
def szczegoly(doc_id: int, user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        doc = pobierz_dokument(db, doc_id, user)
        naglowek = db.execute("SELECT * FROM invoice_headers WHERE document_id = ?", (doc_id,)).fetchone()
        pozycje = db.execute("SELECT i.*, c.name AS category FROM invoice_items i "
                             "LEFT JOIN categories c ON c.id = i.category_id "
                             "WHERE i.document_id = ? ORDER BY i.position_no, i.id", (doc_id,)).fetchall()
    wynik = {k: doc[k] for k in ("id", "filename", "uploaded_at", "status", "error_message", "page_count", "ocr_engine")}
    wynik["header"] = dict(naglowek) if naglowek else None
    wynik["items"] = [dict(p) for p in pozycje]
    wynik["confidence_threshold"] = PROG_PEWNOSCI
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


def zapisz_zmiany(db, tabela, kolumna_id, id_wiersza, zmiany, doc_id, item_id):
    """Zapisuje każdą realną zmianę w historii korekt (Correction), a potem aktualizuje wiersz."""
    stary = db.execute(f"SELECT * FROM {tabela} WHERE {kolumna_id} = ?", (id_wiersza,)).fetchone()
    zmienione = {pole: nowa for pole, nowa in zmiany.items() if rozne(stary[pole], nowa)}
    for pole, nowa in zmienione.items():
        db.execute("INSERT INTO corrections (document_id, item_id, field, old_value, new_value, corrected_at) "
                   "VALUES (?, ?, ?, ?, ?, ?)", (doc_id, item_id, pole, stary[pole], nowa, teraz()))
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
                                  dane.model_dump(mode="json", exclude_unset=True), doc_id, None)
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
        nr = db.execute("SELECT COALESCE(MAX(position_no), 0) + 1 FROM invoice_items WHERE document_id = ?",
                        (doc_id,)).fetchone()[0]
        item_id = db.execute("INSERT INTO invoice_items (document_id, position_no, name) VALUES (?, ?, '')",
                             (doc_id, nr)).lastrowid
        db.execute("INSERT INTO corrections (document_id, item_id, field, new_value, corrected_at) "
                   "VALUES (?, ?, 'pozycja', 'dodana', ?)", (doc_id, item_id, teraz()))
        return pozycja_z_kategoria(db, item_id)


@app.put("/api/pozycje/{item_id}")
def edytuj_pozycje(item_id: int, dane: Pozycja, tla: BackgroundTasks, user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        pozycja = pobierz_pozycje(db, item_id, user)
        zmiany = dane.model_dump(mode="json", exclude_unset=True)
        if zmiany.get("category_id") is not None and not db.execute(
                "SELECT 1 FROM categories WHERE id = ?", (zmiany["category_id"],)).fetchone():
            raise HTTPException(422, "Nie ma takiej kategorii w słowniku")
        zmienione = zapisz_zmiany(db, "invoice_items", "id", item_id, zmiany, pozycja["document_id"], item_id)
        if "category_id" in zmienione:
            # kategoria ustawiona przez człowieka: pewność 100%, a klasyfikator uczy się na tej poprawce
            db.execute("UPDATE invoice_items SET is_verified = 1, confidence = 1.0 WHERE id = ?", (item_id,))
            tla.add_task(przetwarzanie.odswiez_klasyfikator)
        return pozycja_z_kategoria(db, item_id)


@app.delete("/api/pozycje/{item_id}")
def usun_pozycje(item_id: int, user=Depends(aktualny_uzytkownik)):
    with baza.polacz() as db:
        pozycja = pobierz_pozycje(db, item_id, user)
        db.execute("INSERT INTO corrections (document_id, item_id, field, old_value, corrected_at) "
                   "VALUES (?, ?, 'pozycja', ?, ?)", (pozycja["document_id"], item_id, pozycja["name"], teraz()))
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
        db.execute("DELETE FROM documents WHERE id = ?", (doc_id,))  # nagłówek, pozycje i korekty usuwa CASCADE
    if doc["file_path"]:
        Path(doc["file_path"]).unlink(missing_ok=True)
    for podglad_strony in (KATALOG_DANYCH / "podglady").glob(f"{doc_id}_*.png"):
        podglad_strony.unlink(missing_ok=True)
    return {"komunikat": "Usunięto"}


@app.get("/api/dokumenty/{doc_id}/eksport")
def eksport(doc_id: int, format: str = "csv", user=Depends(aktualny_uzytkownik)):
    dane = szczegoly(doc_id, user)
    naglowek = dane["header"] or {}
    nazwa_pliku = f"faktura_{doc_id}"
    if format == "json":
        tresc = json.dumps({"header": naglowek, "items": dane["items"]}, ensure_ascii=False, indent=2)
        return Response(tresc, media_type="application/json",
                        headers={"Content-Disposition": f"attachment; filename={nazwa_pliku}.json"})
    if format != "csv":
        raise HTTPException(400, "Dozwolone formaty: csv, json")
    # CSV: jeden wiersz na pozycję, dane nagłówka powtórzone; średnik i BOM - Excel w polskiej wersji
    bufor = io.StringIO()
    kolumny_n = list(przetwarzanie.POLA_NAGLOWKA)
    kolumny_p = ["position_no", "name", "quantity", "unit", "unit_price_net", "vat_rate", "net_value", "gross_value",
                 "category"]
    zapis = csv.writer(bufor, delimiter=";")
    zapis.writerow(kolumny_n + kolumny_p)
    for p in dane["items"]:
        zapis.writerow([naglowek.get(k) for k in kolumny_n] + [p[k] for k in kolumny_p])
    return Response("﻿" + bufor.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename={nazwa_pliku}.csv"})


# Frontend (index.html, skrypty) - montowany na końcu, żeby nie zasłaniał ścieżek /api
app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")

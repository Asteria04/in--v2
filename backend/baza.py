"""Baza danych SQLite: tworzenie tabel i połączenie.

Tabele odpowiadają klasom modelu domenowego z pracy:
  users, sesje          - konta i zalogowane sesje,
  documents             - wgrany plik i jego status (PENDING/PROCESSING/DONE/FAILED/APPROVED),
  invoice_headers       - pola nagłówka faktury (1 wiersz na dokument),
  invoice_items         - pozycje faktury z przypisaną kategorią,
  categories            - słownik kategorii,
  corrections           - historia ręcznych poprawek użytkownika.
"""
import sqlite3
from contextlib import contextmanager

from backend.config import KATALOG_DANYCH
from dataset.produkty import LISTA_KATEGORII

SCHEMAT = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    haslo_hash TEXT NOT NULL,
    sol TEXT NOT NULL,
    utworzono TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sesje (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    wygasa TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    nazwa TEXT NOT NULL,
    sciezka TEXT NOT NULL,
    liczba_stron INTEGER DEFAULT 0,
    data_przeslania TEXT NOT NULL,
    status TEXT NOT NULL,
    silnik_ocr TEXT,
    surowy_tekst TEXT,
    blad TEXT
);
CREATE TABLE IF NOT EXISTS invoice_headers (
    document_id INTEGER PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
    numer TEXT, data_wystawienia TEXT, data_sprzedazy TEXT,
    sprzedawca TEXT, nip_sprzedawcy TEXT, nabywca TEXT, nip_nabywcy TEXT,
    suma_netto REAL, suma_vat REAL, suma_brutto REAL
);
CREATE TABLE IF NOT EXISTS invoice_items (
    id INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    nazwa TEXT, ilosc REAL, jednostka TEXT, cena_netto REAL, vat INTEGER,
    wartosc_netto REAL, wartosc_brutto REAL,
    kategoria TEXT, pewnosc REAL, pewnosc_ocr REAL,
    kategoria_reczna INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY,
    nazwa TEXT UNIQUE NOT NULL
);
CREATE TABLE IF NOT EXISTS corrections (
    id INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    item_id INTEGER,
    pole TEXT NOT NULL,
    stara_wartosc TEXT,
    nowa_wartosc TEXT,
    data TEXT NOT NULL
);
"""


def sciezka_bazy():
    return KATALOG_DANYCH / "baza.db"


@contextmanager
def polacz():
    """Użycie: `with polacz() as db: ...` - na końcu zatwierdza zmiany i zamyka połączenie.

    Każde żądanie HTTP i każde zadanie w tle ma własne połączenie.
    """
    polaczenie = sqlite3.connect(sciezka_bazy(), timeout=30)
    polaczenie.row_factory = sqlite3.Row          # wiersze dostępne jak słownik: wiersz["email"]
    polaczenie.execute("PRAGMA foreign_keys = ON")  # usunięcie dokumentu usuwa jego pozycje
    try:
        with polaczenie:  # commit przy sukcesie, rollback przy błędzie
            yield polaczenie
    finally:
        polaczenie.close()


def inicjalizuj():
    """Tworzy foldery i tabele, wypełnia słownik kategorii, porządkuje przerwane zadania."""
    (KATALOG_DANYCH / "pliki").mkdir(parents=True, exist_ok=True)
    (KATALOG_DANYCH / "podglady").mkdir(parents=True, exist_ok=True)
    with polacz() as db:
        db.executescript(SCHEMAT)
        if db.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
            db.executemany("INSERT INTO categories (nazwa) VALUES (?)", [(k,) for k in LISTA_KATEGORII])
        # dokumenty przetwarzane w chwili wyłączenia serwera nigdy się nie skończą
        db.execute("UPDATE documents SET status = 'FAILED', blad = 'Przetwarzanie przerwane (restart serwera)' "
                   "WHERE status IN ('PENDING', 'PROCESSING')")

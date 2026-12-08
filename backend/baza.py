"""Baza danych SQLite: tworzenie tabel i połączenie.

Tabele odpowiadają klasom diagramu klas modelu domenowego z pracy
(nazwy tabel i kolumn są takie same jak nazwy atrybutów na diagramie):
  users            - User: konto użytkownika,
  documents        - Document: wgrany plik i jego status (DocumentStatus),
  invoice_headers  - InvoiceHeader: pola nagłówka faktury (najwyżej 1 na dokument),
  invoice_items    - InvoiceItem: pozycje faktury z kategorią i miarą pewności,
  categories       - Category: słownik kategorii produktowych,
  corrections      - Correction: historia ręcznych poprawek użytkownika,
  sessions         - zalogowane sesje (techniczna, poza modelem domenowym).

Nagłówek, pozycje i korekty nie istnieją bez dokumentu (ON DELETE CASCADE).
Po usunięciu kategorii pozycje zostają bez kategorii (ON DELETE SET NULL).
"""
import sqlite3
from contextlib import contextmanager

from backend.config import KATALOG_DANYCH
from dataset.produkty import LISTA_KATEGORII

SCHEMAT = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    file_path TEXT NOT NULL,
    uploaded_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('PENDING', 'PROCESSING', 'DONE', 'FAILED', 'APPROVED')),
    raw_text TEXT,
    error_message TEXT,
    page_count INTEGER DEFAULT 0,
    ocr_engine TEXT
);
CREATE TABLE IF NOT EXISTS invoice_headers (
    id INTEGER PRIMARY KEY,
    document_id INTEGER UNIQUE NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    invoice_number TEXT,
    issue_date TEXT,
    sale_date TEXT,
    seller_name TEXT,
    seller_nip TEXT,
    buyer_name TEXT,
    buyer_nip TEXT,
    net_total REAL,
    vat_total REAL,
    gross_total REAL
);
CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,
    description TEXT
);
CREATE TABLE IF NOT EXISTS invoice_items (
    id INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    position_no INTEGER,
    name TEXT,
    quantity REAL,
    unit TEXT,
    unit_price_net REAL,
    vat_rate TEXT,
    net_value REAL,
    gross_value REAL,
    confidence REAL,
    ocr_confidence REAL,
    is_verified INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS corrections (
    id INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    item_id INTEGER REFERENCES invoice_items(id) ON DELETE SET NULL,
    field TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT,
    corrected_at TEXT NOT NULL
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
    polaczenie.execute("PRAGMA foreign_keys = ON")  # SQLite domyślnie nie sprawdza kluczy obcych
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
            db.executemany("INSERT INTO categories (name) VALUES (?)", [(k,) for k in LISTA_KATEGORII])
        # dokumenty przetwarzane w chwili wyłączenia serwera nigdy się nie skończą
        db.execute("UPDATE documents SET status = 'FAILED', "
                   "error_message = 'Przetwarzanie przerwane (restart serwera)' "
                   "WHERE status IN ('PENDING', 'PROCESSING')")

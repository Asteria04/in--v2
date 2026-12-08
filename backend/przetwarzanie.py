"""Potok przetwarzania dokumentu (uruchamiany w tle po wgraniu pliku).

    plik -> obrazy stron -> OCR -> ekstrakcja pól i pozycji -> klasyfikacja NLP -> baza

Status dokumentu: PENDING -> PROCESSING -> DONE (do weryfikacji) albo FAILED (błąd).
"""
import threading
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import cv2

from backend.baza import polacz
from backend.config import KATALOG_DANYCH, SILNIK_OCR
from backend.nlp.klasyfikator import Klasyfikator
from backend.ocr import silniki
from backend.ocr.ekstrakcja import wyodrebnij
from dataset.degradacja import pdf_na_obrazy
from dataset.produkty import wszystkie_nazwy

# kolumna w bazie (InvoiceHeader / InvoiceItem) <- klucz zwracany przez ekstrakcja.wyodrebnij
POLA_NAGLOWKA = {"invoice_number": "numer", "issue_date": "data_wystawienia", "sale_date": "data_sprzedazy",
                 "seller_name": "sprzedawca", "seller_nip": "nip_sprzedawcy",
                 "buyer_name": "nabywca", "buyer_nip": "nip_nabywcy",
                 "net_total": "suma_netto", "vat_total": "suma_vat", "gross_total": "suma_brutto"}
POLA_POZYCJI = {"name": "nazwa", "quantity": "ilosc", "unit": "jednostka", "unit_price_net": "cena_netto",
                "vat_rate": "vat", "net_value": "wartosc_netto", "gross_value": "wartosc_brutto", "ocr_confidence": "pewnosc_ocr"}

_klasyfikator = None
_pula_ocr = None
_blokada = threading.Lock()


# ---------- OCR w osobnym procesie ----------
# Python w jednym procesie wykonuje naraz tylko jeden wątek kodu Pythona (GIL).
# Gdyby OCR działał w procesie serwera, każde żądanie czekałoby na niego kilka-kilkanaście
# sekund. Dlatego OCR pracuje w osobnym procesie roboczym, a serwer odpowiada od razu.

def pula_ocr():
    """Jeden proces roboczy OCR (model ładuje się w nim raz i zostaje w pamięci)."""
    global _pula_ocr
    with _blokada:
        if _pula_ocr is None:
            _pula_ocr = ProcessPoolExecutor(max_workers=1)
        return _pula_ocr


def rozgrzej_ocr():
    """Ładuje model OCR w procesie roboczym zaraz po starcie serwera."""
    pula_ocr().submit(silniki.zaladuj, SILNIK_OCR)


def zamknij_ocr():
    if _pula_ocr is not None:
        _pula_ocr.shutdown(cancel_futures=True)


def rozpoznaj(obraz):
    """Wysyła obraz do procesu roboczego i czeka na rozpoznane linie."""
    return pula_ocr().submit(silniki.rozpoznaj, obraz, SILNIK_OCR).result()


# ---------- klasyfikacja z pamięcią poprawek ----------

def kategorie_slownika():
    """{nazwa kategorii: id} - aktualny słownik kategorii."""
    with polacz() as db:
        return {w["name"]: w["id"] for w in db.execute("SELECT id, name FROM categories")}


def poprawki_kategorii():
    """{nazwa pozycji małymi literami: nazwa kategorii} z pozycji, którym użytkownik zmienił kategorię."""
    with polacz() as db:
        wiersze = db.execute("SELECT i.name, c.name AS kategoria FROM invoice_items i "
                             "JOIN categories c ON c.id = i.category_id "
                             "WHERE i.is_verified = 1 AND i.name != '' ORDER BY i.id").fetchall()
    return {w["name"].strip().lower(): w["kategoria"] for w in wiersze}  # nowsza poprawka nadpisuje starszą


def odswiez_klasyfikator():
    """Uczy klasyfikator od nowa: słownik produktów + pozycje poprawione przez użytkowników.

    Uczy tylko kategorii, które są w słowniku - usunięta kategoria nie będzie już przypisywana.
    """
    global _klasyfikator
    slownik = kategorie_slownika()
    przyklady = wszystkie_nazwy() + list(poprawki_kategorii().items())
    przyklady = [(nazwa, kat) for nazwa, kat in przyklady if kat in slownik]
    nazwy, kategorie = map(list, zip(*przyklady))
    nowy = Klasyfikator().trenuj(nazwy, kategorie)
    with _blokada:
        _klasyfikator = nowy


def klasyfikuj(nazwa):
    """Zwraca (nazwa kategorii, pewność). Najpierw sprawdza, czy użytkownik już poprawiał taką nazwę."""
    poprawki = poprawki_kategorii()
    if nazwa.strip().lower() in poprawki:
        return poprawki[nazwa.strip().lower()], 1.0
    if _klasyfikator is None:
        odswiez_klasyfikator()
    return _klasyfikator.przewiduj(nazwa)


# ---------- potok ----------

def sciezka_podgladu(doc_id, strona):
    return KATALOG_DANYCH / "podglady" / f"{doc_id}_{strona}.png"


def wczytaj_strony(sciezka):
    """PDF -> lista obrazów stron; JPG/PNG -> jeden obraz."""
    if sciezka.suffix.lower() == ".pdf":
        return pdf_na_obrazy(sciezka)
    return [silniki.wczytaj_obraz(sciezka)]


def data_iso(tekst):
    """"27.02.2026" -> "2026-02-27" (typ date w bazie); nieczytelna data -> None."""
    if not tekst:
        return None
    for format_daty in ("%d.%m.%Y", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(tekst, format_daty).date().isoformat()
        except ValueError:
            pass
    return None


def przetworz_dokument(doc_id):
    with polacz() as db:
        doc = db.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if doc is None:  # usunięty, zanim przyszła jego kolej
            return
        db.execute("UPDATE documents SET status = 'PROCESSING', ocr_engine = ? WHERE id = ?", (SILNIK_OCR, doc_id))
    try:
        strony = wczytaj_strony(Path(doc["file_path"]))
        # podglądy zapisujemy od razu, żeby użytkownik widział dokument jeszcze w trakcie OCR
        for nr, obraz in enumerate(strony):
            cv2.imencode(".png", obraz)[1].tofile(str(sciezka_podgladu(doc_id, nr)))
        with polacz() as db:
            db.execute("UPDATE documents SET page_count = ? WHERE id = ?", (len(strony), doc_id))

        linie = []
        for obraz in strony:
            linie += rozpoznaj(obraz)
        dane = wyodrebnij(linie)
        n = dane["naglowek"]
        naglowek = {kol: n[klucz] for kol, klucz in POLA_NAGLOWKA.items()}
        naglowek["issue_date"] = data_iso(naglowek["issue_date"])
        naglowek["sale_date"] = data_iso(naglowek["sale_date"])

        slownik = kategorie_slownika()
        pozycje = []
        for nr, p in enumerate(dane["pozycje"], start=1):
            wiersz = {kol: p[klucz] for kol, klucz in POLA_POZYCJI.items()}
            wiersz["vat_rate"] = str(wiersz["vat_rate"])
            kategoria, wiersz["confidence"] = klasyfikuj(p["nazwa"])
            wiersz["category_id"] = slownik.get(kategoria)
            wiersz["position_no"] = nr
            pozycje.append(wiersz)

        with polacz() as db:
            db.execute(f"INSERT OR REPLACE INTO invoice_headers (document_id, {', '.join(naglowek)}) "
                       f"VALUES (?{', ?' * len(naglowek)})", [doc_id, *naglowek.values()])
            for wiersz in pozycje:
                db.execute(f"INSERT INTO invoice_items (document_id, {', '.join(wiersz)}) "
                           f"VALUES (?{', ?' * len(wiersz)})", [doc_id, *wiersz.values()])
            db.execute("UPDATE documents SET status = 'DONE', error_message = NULL, raw_text = ? WHERE id = ?",
                       ("\n".join(l["tekst"] for l in linie), doc_id))
    except Exception as e:  # każdy błąd kończy się statusem FAILED z opisem widocznym w aplikacji
        with polacz() as db:
            db.execute("UPDATE documents SET status = 'FAILED', error_message = ? WHERE id = ?",
                       (f"{type(e).__name__}: {e}", doc_id))

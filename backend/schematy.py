"""Modele Pydantic: opisują i sprawdzają dane JSON przychodzące do API.

FastAPI sam waliduje każde żądanie według tych klas. Gdy wartość ma zły format
(np. tekst "abc" w polu kwoty albo niepoprawna data), żądanie jest odrzucane
z kodem 422, a baza pozostaje bez zmian (WF-18). Komunikaty po polsku dla
każdego pola tworzy main.py (funkcja blad_walidacji).
"""
import re
from datetime import date
from typing import Optional

from pydantic import BaseModel, Field, field_validator

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
STAWKA_VAT = re.compile(r"^(\d{1,2}|zw|np)$")   # 23, 8, 5, 0 albo zw (zwolniony) / np (nie podlega)

Kwota = Optional[float]


def kwota(opis="Kwota"):
    """Liczba nieujemna; NaN i nieskończoność są odrzucane."""
    return Field(None, ge=0, allow_inf_nan=False, description=opis)


class Logowanie(BaseModel):
    email: str
    haslo: str

    @field_validator("email")
    @classmethod
    def sprawdz_email(cls, v):
        v = v.strip().lower()
        if not EMAIL.match(v):
            raise ValueError("Niepoprawny adres e-mail")
        return v


class Rejestracja(Logowanie):
    @field_validator("haslo")
    @classmethod
    def sprawdz_haslo(cls, v):
        if len(v) < 6:
            raise ValueError("Hasło musi mieć co najmniej 6 znaków")
        return v


class Naglowek(BaseModel):
    """Pola InvoiceHeader. Wszystkie opcjonalne: klient wysyła tylko te, które zmienił."""
    invoice_number: Optional[str] = None
    issue_date: Optional[date] = None        # format RRRR-MM-DD
    sale_date: Optional[date] = None
    seller_name: Optional[str] = None
    seller_nip: Optional[str] = None
    buyer_name: Optional[str] = None
    buyer_nip: Optional[str] = None
    net_total: Kwota = kwota()
    vat_total: Kwota = kwota()
    gross_total: Kwota = kwota()


class Pozycja(BaseModel):
    """Pola InvoiceItem, które użytkownik może poprawić."""
    name: Optional[str] = None
    quantity: Kwota = kwota("Ilość")
    unit: Optional[str] = None
    unit_price_net: Kwota = kwota()
    vat_rate: Optional[str] = None
    net_value: Kwota = kwota()
    gross_value: Kwota = kwota()
    category_id: Optional[int] = None

    @field_validator("vat_rate")
    @classmethod
    def sprawdz_vat(cls, v):
        if v is None or v.strip() == "":
            return None
        v = v.strip().lower().removesuffix("%")
        if not STAWKA_VAT.match(v):
            raise ValueError("Stawka VAT musi być liczbą od 0 do 99 albo „zw” / „np”")
        return v


class NowaKategoria(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    description: Optional[str] = Field(None, max_length=200)

    @field_validator("name")
    @classmethod
    def przytnij(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("Nazwa kategorii nie może być pusta")
        return v

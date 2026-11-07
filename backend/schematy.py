"""Modele Pydantic: opisują i sprawdzają dane JSON przychodzące do API.

FastAPI sam waliduje każde żądanie według tych klas. Gdy coś się nie zgadza
(np. za krótkie hasło), klient dostaje błąd 422 z opisem po polsku.
"""
import re
from typing import Optional

from pydantic import BaseModel, Field, field_validator

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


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
    """Wszystkie pola opcjonalne: klient wysyła tylko te, które zmienił."""
    numer: Optional[str] = None
    data_wystawienia: Optional[str] = None
    data_sprzedazy: Optional[str] = None
    sprzedawca: Optional[str] = None
    nip_sprzedawcy: Optional[str] = None
    nabywca: Optional[str] = None
    nip_nabywcy: Optional[str] = None
    suma_netto: Optional[float] = None
    suma_vat: Optional[float] = None
    suma_brutto: Optional[float] = None


class Pozycja(BaseModel):
    nazwa: Optional[str] = None
    ilosc: Optional[float] = None
    jednostka: Optional[str] = None
    cena_netto: Optional[float] = None
    vat: Optional[int] = Field(None, ge=0, le=100)
    wartosc_netto: Optional[float] = None
    wartosc_brutto: Optional[float] = None
    kategoria: Optional[str] = None


class NowaKategoria(BaseModel):
    nazwa: str = Field(min_length=1, max_length=50)

    @field_validator("nazwa")
    @classmethod
    def przytnij(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("Nazwa kategorii nie może być pusta")
        return v

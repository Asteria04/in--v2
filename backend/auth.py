"""Konta użytkowników: hashowanie haseł, sesje z tokenem i sprawdzanie zalogowania.

Hasło nigdy nie jest zapisywane wprost. Zapisujemy sól (losowy ciąg) oraz
PBKDF2-SHA256(hasło + sól) liczony 200 000 razy, co spowalnia łamanie haseł.
Po zalogowaniu użytkownik dostaje losowy token, który przeglądarka wysyła
w nagłówku "Authorization: Bearer <token>". Token wygasa po CZAS_SESJI_MIN
minutach bez aktywności.
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from fastapi import Header, HTTPException

from backend.baza import polacz
from backend.config import CZAS_SESJI_MIN


def hashuj(haslo, sol):
    return hashlib.pbkdf2_hmac("sha256", haslo.encode(), bytes.fromhex(sol), 200_000).hex()


def zarejestruj(email, haslo):
    """Tworzy konto; zwraca False, gdy e-mail jest już zajęty."""
    sol = secrets.token_hex(16)
    with polacz() as db:
        if db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            return False
        db.execute("INSERT INTO users (email, haslo_hash, sol, utworzono) VALUES (?, ?, ?, ?)",
                   (email, hashuj(haslo, sol), sol, datetime.now().isoformat(timespec="seconds")))
    return True


def zaloguj(email, haslo):
    """Sprawdza hasło i zwraca nowy token sesji albo None."""
    with polacz() as db:
        u = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        # compare_digest porównuje w stałym czasie, więc czas odpowiedzi nie zdradza hasła
        if not u or not hmac.compare_digest(u["haslo_hash"], hashuj(haslo, u["sol"])):
            return None
        token = secrets.token_urlsafe(32)
        db.execute("INSERT INTO sesje VALUES (?, ?, ?)", (token, u["id"], _nowe_wygasniecie()))
        return token


def wyloguj(token):
    with polacz() as db:
        db.execute("DELETE FROM sesje WHERE token = ?", (token,))


def _nowe_wygasniecie():
    return (datetime.now() + timedelta(minutes=CZAS_SESJI_MIN)).isoformat(timespec="seconds")


def wyciagnij_token(authorization):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Brak tokenu - zaloguj się")
    return authorization.removeprefix("Bearer ")


def aktualny_uzytkownik(authorization: str = Header(None)):
    """Zależność FastAPI: zwraca zalogowanego użytkownika albo błąd 401.

    Każde użycie przedłuża sesję o kolejne CZAS_SESJI_MIN minut.
    """
    token = wyciagnij_token(authorization)
    with polacz() as db:
        s = db.execute("SELECT * FROM sesje WHERE token = ?", (token,)).fetchone()
        if not s or s["wygasa"] < datetime.now().isoformat(timespec="seconds"):
            db.execute("DELETE FROM sesje WHERE token = ?", (token,))
            raise HTTPException(401, "Sesja wygasła - zaloguj się ponownie")
        db.execute("UPDATE sesje SET wygasa = ? WHERE token = ?", (_nowe_wygasniecie(), token))
        return dict(db.execute("SELECT id, email FROM users WHERE id = ?", (s["user_id"],)).fetchone())

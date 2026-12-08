"""Konta użytkowników: hashowanie haseł, sesje z tokenem i sprawdzanie zalogowania.

Hasło nigdy nie jest zapisywane wprost. W kolumnie password_hash zapisujemy
"sól$skrót", gdzie sól to losowy ciąg, a skrót to PBKDF2-SHA256(hasło, sól)
liczony 200 000 razy, co spowalnia łamanie haseł.
Po zalogowaniu użytkownik dostaje losowy token, który przeglądarka wysyła
w nagłówku "Authorization: Bearer <token>". Token traci ważność po
CZAS_SESJI_MIN minutach od zalogowania (wymaganie WF-04).
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from fastapi import Header, HTTPException

from backend.baza import polacz
from backend.config import CZAS_SESJI_MIN


def hashuj(haslo, sol=None):
    """Zwraca "sól$skrót"; bez podanej soli losuje nową."""
    sol = sol or secrets.token_hex(16)
    skrot = hashlib.pbkdf2_hmac("sha256", haslo.encode(), bytes.fromhex(sol), 200_000).hex()
    return f"{sol}${skrot}"


def teraz():
    return datetime.now().isoformat(timespec="seconds")


def zarejestruj(email, haslo):
    """Tworzy konto; zwraca False, gdy e-mail jest już zajęty."""
    with polacz() as db:
        if db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            return False
        db.execute("INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
                   (email, hashuj(haslo), teraz()))
    return True


def zaloguj(email, haslo):
    """Sprawdza hasło i zwraca nowy token sesji albo None."""
    with polacz() as db:
        u = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        # compare_digest porównuje w stałym czasie, więc czas odpowiedzi nie zdradza hasła
        if not u or not hmac.compare_digest(u["password_hash"], hashuj(haslo, u["password_hash"].split("$")[0])):
            return None
        token = secrets.token_urlsafe(32)
        wygasa = (datetime.now() + timedelta(minutes=CZAS_SESJI_MIN)).isoformat(timespec="seconds")
        db.execute("INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)", (token, u["id"], wygasa))
        return token


def wyloguj(token):
    with polacz() as db:
        db.execute("DELETE FROM sessions WHERE token = ?", (token,))


def wyciagnij_token(authorization):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Brak tokenu - zaloguj się")
    return authorization.removeprefix("Bearer ")


def aktualny_uzytkownik(authorization: str = Header(None)):
    """Zależność FastAPI: zwraca zalogowanego użytkownika albo błąd 401.

    Sesja jest ważna CZAS_SESJI_MIN minut od zalogowania - aktywność jej nie przedłuża.
    """
    token = wyciagnij_token(authorization)
    with polacz() as db:
        s = db.execute("SELECT * FROM sessions WHERE token = ?", (token,)).fetchone()
        if not s or s["expires_at"] < teraz():
            db.execute("DELETE FROM sessions WHERE token = ?", (token,))
            raise HTTPException(401, "Sesja wygasła - zaloguj się ponownie")
        return dict(db.execute("SELECT id, email FROM users WHERE id = ?", (s["user_id"],)).fetchone())

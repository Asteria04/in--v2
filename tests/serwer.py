"""Uruchamia prawdziwy serwer (TLS, prawdziwy OCR) na osobnej, pustej bazie tymczasowej."""
import contextlib
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

PROJEKT = Path(__file__).resolve().parent.parent
PORT = 8443
ADRES = f"https://127.0.0.1:{PORT}"


@contextlib.contextmanager
def serwer(projekt=PROJEKT):
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", PORT)) == 0:
            raise RuntimeError(f"Port {PORT} jest zajęty")
    katalog = tempfile.mkdtemp(prefix="faktury_weryfikacja_")
    with open(Path(katalog) / "serwer.log", "w") as log:
        proces = subprocess.Popen(
            [sys.executable, "-X", "utf8", "-m", "uvicorn", "backend.main:app", "--port", str(PORT),
             "--ssl-keyfile", str(PROJEKT / "certyfikat/klucz.pem"),
             "--ssl-certfile", str(PROJEKT / "certyfikat/certyfikat.pem")],
            cwd=projekt, env={**os.environ, "KATALOG_DANYCH": katalog}, stdout=log, stderr=log)
        try:
            for _ in range(120):
                with contextlib.suppress(httpx.TransportError):
                    httpx.get(ADRES + "/api/kategorie", verify=False)
                    break
                time.sleep(1)
            else:
                raise RuntimeError("Serwer nie wystartował: " + katalog)
            yield Path(katalog)
        finally:
            # razem z procesem roboczym OCR
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proces.pid)], capture_output=True)
            proces.wait()


def zaloguj(klient, email="weryfikacja@przyklad.pl", haslo="haslo123"):
    klient.post("/api/rejestracja", json={"email": email, "haslo": haslo})
    klient.headers["Authorization"] = "Bearer " + klient.post(
        "/api/logowanie", json={"email": email, "haslo": haslo}).json()["token"]
    return klient


def nowy_klient():
    return httpx.Client(base_url=ADRES, verify=False, timeout=120)


def wgraj(klient, *pliki):
    """pliki: (nazwa, bajty); zwraca wyniki z serwera."""
    return klient.post("/api/dokumenty", files=[("pliki", p) for p in pliki]).json()


def czekaj_na_koniec(klient, limit=1700):
    koniec = time.time() + limit
    while time.time() < koniec:
        lista = klient.get("/api/dokumenty").json()
        if isinstance(lista, dict):   # sesja wygasła (30 min)
            zaloguj(klient)
            continue
        if all(d["status"] not in ("PENDING", "PROCESSING") for d in lista):
            return lista
        time.sleep(0.5)
    raise TimeoutError("Dokumenty nie zostały przetworzone")

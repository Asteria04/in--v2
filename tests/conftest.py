"""Wspólne przygotowanie testów: osobna, tymczasowa baza i podmieniony OCR.

Zmienna KATALOG_DANYCH musi być ustawiona, ZANIM zaimportujemy backend,
bo config.py czyta ją przy imporcie - dlatego jest tu, na samej górze.
"""
import json
import os
import tempfile
from pathlib import Path

os.environ["KATALOG_DANYCH"] = tempfile.mkdtemp(prefix="faktury_testy_")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend import main, przetwarzanie  # noqa: E402

FAKTURY = Path(__file__).parent.parent / "dataset" / "wygenerowane"


def wzorzec(nazwa="faktura_0001"):
    return json.loads((FAKTURY / "json" / f"{nazwa}.json").read_text(encoding="utf-8"))


@pytest.fixture
def klient(monkeypatch):
    """Klient HTTP; OCR zwraca prawdziwy tekst faktury, żeby test nie czekał na model."""
    def falszywy_ocr(obraz, nazwa=None):
        return [{"tekst": t, "pewnosc": 0.99} for t in wzorzec()["tekst"]]
    monkeypatch.setattr(przetwarzanie, "rozpoznaj", falszywy_ocr)
    return TestClient(main.app)


_licznik = iter(range(10**6))


@pytest.fixture
def zalogowany(klient):
    """Nowe konto dla każdego testu; zwraca (klient, nagłówki z tokenem)."""
    email = f"test{next(_licznik)}@przyklad.pl"
    klient.post("/api/rejestracja", json={"email": email, "haslo": "tajne123"})
    token = klient.post("/api/logowanie", json={"email": email, "haslo": "tajne123"}).json()["token"]
    return klient, {"Authorization": f"Bearer {token}"}


def wgraj_fakture(klient, naglowki, nazwa="faktura_0001"):
    plik = (FAKTURY / "pdf" / f"{nazwa}.pdf").read_bytes()
    odp = klient.post("/api/dokumenty", headers=naglowki,
                      files=[("pliki", (f"{nazwa}.pdf", plik, "application/pdf"))])
    return odp.json()[0]["id"]

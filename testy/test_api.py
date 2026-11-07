"""Testy funkcjonalne API - każdy test odpowiada wymaganiu funkcjonalnemu z pracy."""
from testy.conftest import wgraj_fakture, wzorzec


# ---- konta i sesje ----

def test_rejestracja_i_logowanie(klient):
    assert klient.post("/api/rejestracja", json={"email": "ala@przyklad.pl", "haslo": "haslo12"}).status_code == 201
    assert klient.post("/api/rejestracja", json={"email": "ala@przyklad.pl", "haslo": "haslo12"}).status_code == 409
    assert klient.post("/api/logowanie", json={"email": "ala@przyklad.pl", "haslo": "zle"}).status_code == 401
    odp = klient.post("/api/logowanie", json={"email": "ala@przyklad.pl", "haslo": "haslo12"})
    assert odp.status_code == 200 and odp.json()["token"]


def test_walidacja_danych_konta(klient):
    odp = klient.post("/api/rejestracja", json={"email": "zly-email", "haslo": "123"})
    assert odp.status_code == 422
    assert "e-mail" in odp.json()["detail"] and "6 znaków" in odp.json()["detail"]


def test_bez_logowania_brak_dostepu(klient):
    assert klient.get("/api/dokumenty").status_code == 401
    assert klient.get("/api/dokumenty", headers={"Authorization": "Bearer zly"}).status_code == 401


def test_wylogowanie_unieważnia_token(zalogowany):
    klient, naglowki = zalogowany
    klient.post("/api/wylogowanie", headers=naglowki)
    assert klient.get("/api/ja", headers=naglowki).status_code == 401


# ---- wgrywanie i przetwarzanie ----

def test_wgranie_i_przetworzenie(zalogowany):
    klient, naglowki = zalogowany
    doc_id = wgraj_fakture(klient, naglowki)
    # TestClient wykonuje zadanie w tle od razu po odpowiedzi
    d = klient.get(f"/api/dokumenty/{doc_id}", headers=naglowki).json()
    f = wzorzec()
    assert d["status"] == "DONE"
    assert d["naglowek"]["numer"] == f["numer"]
    assert d["naglowek"]["nip_sprzedawcy"] == f["nip_sprzedawcy"]
    assert len(d["pozycje"]) == len(f["pozycje"])
    assert all(p["kategoria"] and 0 <= p["pewnosc"] <= 1 for p in d["pozycje"])
    assert klient.get(f"/api/dokumenty/{doc_id}/podglad/0", headers=naglowki).status_code == 200


def test_walidacja_plikow(zalogowany):
    klient, naglowki = zalogowany
    pliki = [("pliki", ("notatka.txt", b"tekst", "text/plain")),
             ("pliki", ("udawany.pdf", b"to nie jest pdf", "application/pdf")),
             ("pliki", ("pusty.png", b"", "image/png")),
             ("pliki", ("duzy.jpg", b"\xff" * (11 * 1024 * 1024), "image/jpeg"))]
    wyniki = klient.post("/api/dokumenty", headers=naglowki, files=pliki).json()
    assert [w["ok"] for w in wyniki] == [False] * 4
    assert "Niedozwolony format" in wyniki[0]["komunikat"]
    assert "PDF" in wyniki[1]["komunikat"]
    assert "pusty" in wyniki[2]["komunikat"]
    assert "10 MB" in wyniki[3]["komunikat"]


def test_kilka_plikow_naraz(zalogowany):
    klient, naglowki = zalogowany
    wgraj_fakture(klient, naglowki, "faktura_0001")
    wgraj_fakture(klient, naglowki, "faktura_0002")
    assert len(klient.get("/api/dokumenty", headers=naglowki).json()) == 2


def test_izolacja_uzytkownikow(zalogowany, klient):
    klient_a, naglowki_a = zalogowany
    doc_id = wgraj_fakture(klient_a, naglowki_a)
    klient.post("/api/rejestracja", json={"email": "obcy@przyklad.pl", "haslo": "haslo12"})
    token = klient.post("/api/logowanie", json={"email": "obcy@przyklad.pl", "haslo": "haslo12"}).json()["token"]
    obcy = {"Authorization": f"Bearer {token}"}
    assert klient.get(f"/api/dokumenty/{doc_id}", headers=obcy).status_code == 404
    assert klient.delete(f"/api/dokumenty/{doc_id}", headers=obcy).status_code == 404
    assert klient.get("/api/dokumenty", headers=obcy).json() == []


# ---- weryfikacja, korekty, zatwierdzenie ----

def test_korekta_kategorii_jest_zapamietana(zalogowany):
    klient, naglowki = zalogowany
    doc_id = wgraj_fakture(klient, naglowki)
    pozycja = klient.get(f"/api/dokumenty/{doc_id}", headers=naglowki).json()["pozycje"][0]
    nowa = "Szkolenia" if pozycja["kategoria"] != "Szkolenia" else "Paliwo"
    odp = klient.put(f"/api/pozycje/{pozycja['id']}", headers=naglowki, json={"kategoria": nowa}).json()
    assert odp["kategoria"] == nowa and odp["kategoria_reczna"] == 1
    # ta sama faktura wgrana ponownie: pozycja dostaje kategorię z poprawki
    doc2 = wgraj_fakture(klient, naglowki)
    pozycja2 = klient.get(f"/api/dokumenty/{doc2}", headers=naglowki).json()["pozycje"][0]
    assert pozycja2["kategoria"] == nowa and pozycja2["pewnosc"] == 1.0


def test_edycja_naglowka_zapisuje_historie(zalogowany):
    klient, naglowki = zalogowany
    doc_id = wgraj_fakture(klient, naglowki)
    odp = klient.put(f"/api/dokumenty/{doc_id}/naglowek", headers=naglowki,
                     json={"numer": "FV/POPRAWIONY", "suma_brutto": wzorzec()["suma_brutto"]})
    assert odp.json()["zmienione_pola"] == ["numer"]  # suma bez zmian - nie jest korektą
    from backend.baza import polacz
    with polacz() as db:
        korekta = db.execute("SELECT * FROM corrections WHERE document_id = ?", (doc_id,)).fetchone()
    assert korekta["pole"] == "naglowek.numer" and korekta["nowa_wartosc"] == "FV/POPRAWIONY"


def test_dodanie_i_usuniecie_pozycji(zalogowany):
    klient, naglowki = zalogowany
    doc_id = wgraj_fakture(klient, naglowki)
    przed = len(klient.get(f"/api/dokumenty/{doc_id}", headers=naglowki).json()["pozycje"])
    nowa = klient.post(f"/api/dokumenty/{doc_id}/pozycje", headers=naglowki).json()
    assert len(klient.get(f"/api/dokumenty/{doc_id}", headers=naglowki).json()["pozycje"]) == przed + 1
    klient.delete(f"/api/pozycje/{nowa['id']}", headers=naglowki)
    assert len(klient.get(f"/api/dokumenty/{doc_id}", headers=naglowki).json()["pozycje"]) == przed


def test_zatwierdzony_dokument_jest_zablokowany(zalogowany):
    klient, naglowki = zalogowany
    doc_id = wgraj_fakture(klient, naglowki)
    assert klient.post(f"/api/dokumenty/{doc_id}/zatwierdz", headers=naglowki).json()["status"] == "APPROVED"
    assert klient.put(f"/api/dokumenty/{doc_id}/naglowek", headers=naglowki, json={"numer": "X"}).status_code == 409


def test_eksport_csv_i_json(zalogowany):
    klient, naglowki = zalogowany
    doc_id = wgraj_fakture(klient, naglowki)
    csv = klient.get(f"/api/dokumenty/{doc_id}/eksport?format=csv", headers=naglowki).text
    assert csv.startswith("﻿numer;") and wzorzec()["numer"] in csv
    dane = klient.get(f"/api/dokumenty/{doc_id}/eksport?format=json", headers=naglowki).json()
    assert len(dane["pozycje"]) == len(wzorzec()["pozycje"])


def test_usuniecie_dokumentu(zalogowany):
    klient, naglowki = zalogowany
    doc_id = wgraj_fakture(klient, naglowki)
    assert klient.delete(f"/api/dokumenty/{doc_id}", headers=naglowki).status_code == 200
    assert klient.get(f"/api/dokumenty/{doc_id}", headers=naglowki).status_code == 404


# ---- kategorie ----

def test_slownik_kategorii(zalogowany):
    klient, naglowki = zalogowany
    assert len(klient.get("/api/kategorie", headers=naglowki).json()) >= 10
    nowa = klient.post("/api/kategorie", headers=naglowki, json={"nazwa": "Testowa kategoria"})
    assert nowa.status_code == 201
    assert klient.post("/api/kategorie", headers=naglowki, json={"nazwa": "Testowa kategoria"}).status_code == 409
    assert klient.delete(f"/api/kategorie/{nowa.json()['id']}", headers=naglowki).status_code == 200

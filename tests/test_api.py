"""Testy funkcjonalne API - każdy test odpowiada wymaganiu (WF / WNF) z pracy."""
import cv2
import numpy as np
import pymupdf

from backend import przetwarzanie
from backend.baza import polacz
from conftest import FAKTURY, wgraj_fakture, wzorzec

PDF = (FAKTURY / "pdf" / "faktura_0001.pdf").read_bytes()


def wyslij(klient, naglowki, *pliki):
    """Jedno żądanie z wieloma plikami: (nazwa, zawartość)."""
    return klient.post("/api/dokumenty", headers=naglowki,
                       files=[("pliki", (n, d, "application/octet-stream")) for n, d in pliki]).json()


def pdf(stron=1, haslo=None):
    """Nowy PDF o podanej liczbie stron; z hasłem przechodzi walidację, ale nie da się go odczytać."""
    with pymupdf.open() as d:
        for _ in range(stron):
            d.new_page()
        if haslo:
            return d.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=haslo, owner_pw=haslo)
        return d.tobytes()


def dokument(klient, naglowki, doc_id):
    return klient.get(f"/api/dokumenty/{doc_id}", headers=naglowki).json()


# ---- konta i sesje ----

def test_rejestracja_i_logowanie(klient):
    assert klient.post("/api/rejestracja", json={"email": "ala@przyklad.pl", "haslo": "haslo12"}).status_code == 201
    assert klient.post("/api/rejestracja", json={"email": "ala@przyklad.pl", "haslo": "haslo12"}).status_code == 409
    assert klient.post("/api/logowanie", json={"email": "ala@przyklad.pl", "haslo": "zle"}).status_code == 401
    odp = klient.post("/api/logowanie", json={"email": "ala@przyklad.pl", "haslo": "haslo12"})
    assert odp.status_code == 200 and odp.json()["token"]
    odp = klient.post("/api/rejestracja", json={"email": "zly-email", "haslo": "123"})
    assert odp.status_code == 422
    assert "e-mail" in odp.json()["detail"] and "6 znaków" in odp.json()["detail"]


def test_haslo_nie_jest_przechowywane_jawnie(klient):
    klient.post("/api/rejestracja", json={"email": "jawne@przyklad.pl", "haslo": "sekret99"})
    with polacz() as db:
        u = db.execute("SELECT * FROM users WHERE email = 'jawne@przyklad.pl'").fetchone()
    assert "sekret99" not in u["password_hash"] and u["created_at"]
    for email in ("sol1@przyklad.pl", "sol2@przyklad.pl"):
        klient.post("/api/rejestracja", json={"email": email, "haslo": "sekret99"})
    with polacz() as db:
        wiersze = [tuple(w) for w in db.execute("SELECT * FROM users WHERE email LIKE 'sol_@przyklad.pl'")]
        skroty = [w[0] for w in db.execute("SELECT password_hash FROM users WHERE email LIKE 'sol_@przyklad.pl'")]
    assert not any("sekret99" in str(pole) for w in wiersze for pole in w)   # w żadnej kolumnie
    assert len(set(skroty)) == 2


def test_bez_logowania_brak_dostepu(klient):
    assert klient.get("/api/dokumenty").status_code == 401
    assert klient.get("/api/dokumenty", headers={"Authorization": "Bearer zly"}).status_code == 401


def test_wylogowanie_unieważnia_token(zalogowany):
    klient, naglowki = zalogowany
    klient.post("/api/wylogowanie", headers=naglowki)
    assert klient.get("/api/ja", headers=naglowki).status_code == 401


def test_sesja_wygasa_30_minut_od_zalogowania(zalogowany):
    klient, naglowki = zalogowany
    token = naglowki["Authorization"].removeprefix("Bearer ")
    with polacz() as db:
        wygasa = db.execute("SELECT expires_at FROM sessions WHERE token = ?", (token,)).fetchone()[0]
    klient.get("/api/ja", headers=naglowki)
    with polacz() as db:  # aktywność nie przedłuża sesji
        assert db.execute("SELECT expires_at FROM sessions WHERE token = ?", (token,)).fetchone()[0] == wygasa
        db.execute("UPDATE sessions SET expires_at = '2000-01-01T00:00:00' WHERE token = ?", (token,))
    assert klient.get("/api/ja", headers=naglowki).status_code == 401


# ---- wgrywanie i przetwarzanie ----

def test_wgranie_i_przetworzenie(zalogowany):
    klient, naglowki = zalogowany
    doc_id = wgraj_fakture(klient, naglowki)
    # TestClient wykonuje zadanie w tle od razu po odpowiedzi
    d = dokument(klient, naglowki, doc_id)
    f = wzorzec()
    assert d["status"] == "DONE"
    assert d["header"]["invoice_number"] == f["numer"]
    assert d["header"]["seller_nip"] == f["nip_sprzedawcy"]
    assert d["header"]["seller_name"] == f["sprzedawca"] and d["header"]["buyer_name"] == f["nabywca"]
    assert [p["net_value"] for p in d["items"]] == [p["wartosc_netto"] for p in f["pozycje"]]
    dzien, miesiac, rok = f["data_wystawienia"].split(".")
    assert d["header"]["issue_date"] == f"{rok}-{miesiac}-{dzien}"
    assert len(d["items"]) == len(f["pozycje"])
    slownik = {k["name"] for k in klient.get("/api/kategorie", headers=naglowki).json()}
    assert all(p["category"] in slownik and 0 <= p["confidence"] <= 1 for p in d["items"])
    assert [p["position_no"] for p in d["items"]] == list(range(1, len(f["pozycje"]) + 1))
    assert klient.get(f"/api/dokumenty/{doc_id}/podglad/0", headers=naglowki).status_code == 200


def test_przyjmowane_formaty(zalogowany, monkeypatch):
    klient, naglowki = zalogowany
    obraz = np.full((200, 200, 3), 255, np.uint8)
    pliki = [("f.pdf", PDF)] + [("f" + r, cv2.imencode(r, obraz)[1].tobytes()) for r in (".jpg", ".jpeg", ".png")]
    for w in wyslij(klient, naglowki, *pliki):
        assert w["ok"] and dokument(klient, naglowki, w["id"])["status"] == "DONE"
    # zanim ruszy zadanie w tle, dokument ma status „Oczekuje”
    monkeypatch.setattr(przetwarzanie, "przetworz_dokument", lambda doc_id: None)
    doc_id = wyslij(klient, naglowki, ("f.pdf", PDF))[0]["id"]
    assert dokument(klient, naglowki, doc_id)["status"] == "PENDING"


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
    piec, szesc = wyslij(klient, naglowki, ("5.pdf", pdf(5)), ("6.pdf", pdf(6)))
    assert piec["ok"] and not szesc["ok"] and "6 stron" in szesc["komunikat"]


def test_blad_jednego_dokumentu(zalogowany):
    klient, naglowki = zalogowany
    wyniki = wyslij(klient, naglowki, ("a.pdf", PDF), ("zly.pdf", pdf(haslo="x")), ("b.pdf", PDF))
    dokumenty = [dokument(klient, naglowki, w["id"]) for w in wyniki]
    assert [d["status"] for d in dokumenty] == ["DONE", "FAILED", "DONE"]
    assert dokumenty[1]["error_message"]
    assert klient.get("/api/ja", headers=naglowki).status_code == 200


def test_kilka_plikow_naraz(zalogowany):
    klient, naglowki = zalogowany
    wyniki = wyslij(klient, naglowki, ("a.pdf", PDF), ("zly.pdf", b"tekst"), ("b.pdf", PDF))
    assert [w["ok"] for w in wyniki] == [True, False, True] and wyniki[1]["komunikat"]
    assert len(klient.get("/api/dokumenty", headers=naglowki).json()) == 2
    lista = klient.get("/api/dokumenty", headers=naglowki).json()
    assert all(d["filename"] and d["uploaded_at"] and d["status"] for d in lista)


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
    pozycja = dokument(klient, naglowki, doc_id)["items"][0]
    kategorie = {k["name"]: k["id"] for k in klient.get("/api/kategorie", headers=naglowki).json()}
    nowa = "Szkolenia" if pozycja["category"] != "Szkolenia" else "Paliwo"
    odp = klient.put(f"/api/pozycje/{pozycja['id']}", headers=naglowki,
                     json={"category_id": kategorie[nowa]}).json()
    assert odp["category"] == nowa and odp["is_verified"] == 1
    # ta sama faktura wgrana ponownie: pozycja dostaje kategorię z poprawki
    pozycja2 = dokument(klient, naglowki, wgraj_fakture(klient, naglowki))["items"][0]
    assert pozycja2["category"] == nowa and pozycja2["confidence"] == 1.0


def test_edycja_zapisuje_historie(zalogowany):
    klient, naglowki = zalogowany
    doc_id = wgraj_fakture(klient, naglowki)
    odp = klient.put(f"/api/dokumenty/{doc_id}/naglowek", headers=naglowki,
                     json={"invoice_number": "FV/POPRAWIONY", "gross_total": wzorzec()["suma_brutto"]})
    assert odp.json()["zmienione_pola"] == ["invoice_number"]  # suma bez zmian - nie jest korektą
    with polacz() as db:
        korekty = db.execute("SELECT * FROM corrections WHERE document_id = ?", (doc_id,)).fetchall()
    assert len(korekty) == 1
    k = korekty[0]
    assert (k["field"], k["old_value"], k["new_value"]) == ("invoice_number", wzorzec()["numer"], "FV/POPRAWIONY")
    assert k["corrected_at"] and k["item_id"] is None
    assert dokument(klient, naglowki, doc_id)["header"]["invoice_number"] == "FV/POPRAWIONY"
    doc_id = wgraj_fakture(klient, naglowki)
    pozycja = dokument(klient, naglowki, doc_id)["items"][0]
    nowe = {"name": "Nowa nazwa", "quantity": 7.5, "unit": "kg", "unit_price_net": 11.5,
            "vat_rate": "8", "net_value": 86.25, "gross_value": 93.15}
    assert klient.put(f"/api/pozycje/{pozycja['id']}", headers=naglowki, json=nowe).status_code == 200
    po = dokument(klient, naglowki, doc_id)["items"][0]
    assert {k: po[k] for k in nowe} == nowe
    with polacz() as db:
        pola = [w[0] for w in db.execute("SELECT field FROM corrections WHERE document_id = ?", (doc_id,))]
    zmienione = {k for k in nowe if str(pozycja[k]) != str(nowe[k])}
    assert len(pola) == len(set(pola)) and zmienione == set(pola)   # dokładnie jeden wpis na zmienione pole


def test_niepoprawny_format_jest_odrzucany(zalogowany):
    klient, naglowki = zalogowany
    doc_id = wgraj_fakture(klient, naglowki)
    przed = dokument(klient, naglowki, doc_id)
    odp = klient.put(f"/api/dokumenty/{doc_id}/naglowek", headers=naglowki,
                     json={"gross_total": "abc", "issue_date": "32.13.2026"})
    assert odp.status_code == 422
    assert set(odp.json()["pola"]) == {"gross_total", "issue_date"}   # komunikat przy każdym polu
    pozycja = przed["items"][0]
    odp = klient.put(f"/api/pozycje/{pozycja['id']}", headers=naglowki, json={"quantity": "abc", "vat_rate": "x"})
    assert odp.status_code == 422 and set(odp.json()["pola"]) == {"quantity", "vat_rate"}
    assert dokument(klient, naglowki, doc_id) == przed   # dane w bazie bez zmian
    with polacz() as db:
        assert db.execute("SELECT COUNT(*) FROM corrections WHERE document_id = ?", (doc_id,)).fetchone()[0] == 0


def test_dodanie_i_usuniecie_pozycji(zalogowany):
    klient, naglowki = zalogowany
    doc_id = wgraj_fakture(klient, naglowki)
    przed = len(dokument(klient, naglowki, doc_id)["items"])
    nowa = klient.post(f"/api/dokumenty/{doc_id}/pozycje", headers=naglowki).json()
    assert nowa["position_no"] == przed + 1
    assert len(dokument(klient, naglowki, doc_id)["items"]) == przed + 1
    klient.delete(f"/api/pozycje/{nowa['id']}", headers=naglowki)
    assert len(dokument(klient, naglowki, doc_id)["items"]) == przed


def test_zatwierdzony_dokument_jest_zablokowany(zalogowany):
    klient, naglowki = zalogowany
    doc_id = wgraj_fakture(klient, naglowki)
    assert klient.post(f"/api/dokumenty/{doc_id}/zatwierdz", headers=naglowki).json()["status"] == "APPROVED"
    assert klient.put(f"/api/dokumenty/{doc_id}/naglowek", headers=naglowki,
                      json={"invoice_number": "X"}).status_code == 409
    item = dokument(klient, naglowki, doc_id)["items"][0]["id"]
    przed = dokument(klient, naglowki, doc_id)
    assert klient.put(f"/api/pozycje/{item}", headers=naglowki, json={"name": "X"}).status_code == 409
    assert klient.delete(f"/api/pozycje/{item}", headers=naglowki).status_code == 409
    assert klient.post(f"/api/dokumenty/{doc_id}/pozycje", headers=naglowki).status_code == 409
    assert dokument(klient, naglowki, doc_id) == przed


def test_usuniecie_dokumentu(zalogowany):
    klient, naglowki = zalogowany
    doc_id = wgraj_fakture(klient, naglowki)
    assert klient.delete(f"/api/dokumenty/{doc_id}", headers=naglowki).status_code == 200
    assert klient.get(f"/api/dokumenty/{doc_id}", headers=naglowki).status_code == 404
    with polacz() as db:
        assert db.execute("SELECT COUNT(*) FROM invoice_items WHERE document_id = ?", (doc_id,)).fetchone()[0] == 0
    doc_id = wgraj_fakture(klient, naglowki)
    with polacz() as db:
        plik = przetwarzanie.Path(db.execute("SELECT file_path FROM documents WHERE id = ?", (doc_id,)).fetchone()[0])
    podglad = przetwarzanie.sciezka_podgladu(doc_id, 0)
    assert plik.exists() and podglad.exists()
    klient.delete(f"/api/dokumenty/{doc_id}", headers=naglowki)
    assert not plik.exists() and not podglad.exists()
    with polacz() as db:
        for tabela in ("invoice_headers", "invoice_items", "corrections"):
            assert db.execute(f"SELECT COUNT(*) FROM {tabela} WHERE document_id = ?", (doc_id,)).fetchone()[0] == 0


# ---- słownik kategorii ----

def test_slownik_kategorii(zalogowany):
    klient, naglowki = zalogowany
    assert len(klient.get("/api/kategorie", headers=naglowki).json()) >= 10
    nowa = klient.post("/api/kategorie", headers=naglowki, json={"name": "Testowa kategoria", "description": "opis"})
    assert nowa.status_code == 201
    assert klient.post("/api/kategorie", headers=naglowki, json={"name": "Testowa kategoria"}).status_code == 409
    # pozycja z usuniętą kategorią zostaje bez kategorii
    doc_id = wgraj_fakture(klient, naglowki)
    pozycja = dokument(klient, naglowki, doc_id)["items"][0]
    klient.put(f"/api/pozycje/{pozycja['id']}", headers=naglowki, json={"category_id": nowa.json()["id"]})
    assert klient.delete(f"/api/kategorie/{nowa.json()['id']}", headers=naglowki).status_code == 200
    assert dokument(klient, naglowki, doc_id)["items"][0]["category_id"] is None
    assert "Testowa kategoria" not in {k["name"] for k in klient.get("/api/kategorie", headers=naglowki).json()}


def test_komunikaty_po_polsku(klient):
    assert klient.get("/api/nie-ma-takiej-sciezki").json()["detail"] == "Nie znaleziono"

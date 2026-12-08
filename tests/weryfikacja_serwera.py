"""Pomiary wymagań na działającym serwerze: WNF-01, 02, 03, 08, 10, 11 oraz WF-10, WF-11.

Uruchomienie: py -3.11 -X utf8 tests/weryfikacja_serwera.py [liczba faktur, domyślnie 10]
Pomiary czasu API (WNF-02, WNF-03) i czasu OCR (WNF-01) są rozdzielone, żeby się nie zakłócały.
"""
import json
import shutil
import socket
import ssl
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
import pymupdf

from serwer import PORT, PROJEKT, czekaj_na_koniec, nowy_klient, serwer, wgraj, zaloguj

WYNIKI = PROJEKT / "tests/wyniki"
FAKTURY = PROJEKT / "dataset/wygenerowane"
wyniki = {}


def zapisz(klucz, wartosc):
    wyniki[klucz] = wartosc
    print(klucz, json.dumps(wartosc, ensure_ascii=False), flush=True)
    (WYNIKI / "weryfikacja_serwera.json").write_text(
        json.dumps(wyniki, ensure_ascii=False, indent=1), encoding="utf-8")


def faktura(nr):
    nazwa = f"faktura_{nr:04d}"
    return nazwa + ".pdf", (FAKTURY / "pdf" / f"{nazwa}.pdf").read_bytes()


def wzorzec(nazwa):
    return json.loads((FAKTURY / "json" / (Path(nazwa).stem + ".json")).read_text(encoding="utf-8"))


def czasy_api(k, doc, n=100):
    """Po n kolejnych żądań każdego typu (WNF-02); czasy w ms."""
    item = k.get(f"/api/dokumenty/{doc}").json()["items"][0]["id"]
    zadania = {
        "lista dokumentów": lambda i: k.get("/api/dokumenty"),
        "zapis nagłówka": lambda i: k.put(f"/api/dokumenty/{doc}/naglowek", json={"invoice_number": f"FV/{i}"}),
        "zapis pozycji": lambda i: k.put(f"/api/pozycje/{item}", json={"quantity": i + 1}),
        "korekta kategorii": lambda i: k.put(f"/api/pozycje/{item}", json={"category_id": i % 2 + 1}),
        "logowanie": lambda i: k.post("/api/logowanie", json={"email": "weryfikacja@przyklad.pl", "haslo": "haslo123"}),
    }
    wynik = {}
    for nazwa, zadanie in zadania.items():
        t = []
        for i in range(n):
            start = time.perf_counter()
            odp = zadanie(i)
            t.append((time.perf_counter() - start) * 1000)
            assert odp.status_code == 200, (nazwa, odp.status_code, odp.text)
        wynik[nazwa] = {"mediana": round(float(np.median(t)), 1),
                        "p95": round(float(np.percentile(t, 95)), 1), "max": round(max(t), 1)}
    return wynik


def tls(wersja):
    """Próba połączenia tylko w podanej wersji TLS (klient dopuszcza stare wersje, decyduje serwer)."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    ctx.set_ciphers("DEFAULT:@SECLEVEL=0")
    ctx.minimum_version = ctx.maximum_version = wersja
    try:
        with socket.create_connection(("127.0.0.1", PORT), 5) as s, ctx.wrap_socket(s) as t:
            return "połączono: " + t.version()
    except OSError as e:
        return "odmowa: " + str(e)


def http_jawne():
    try:
        with socket.create_connection(("127.0.0.1", PORT), 5) as s:
            s.sendall(b"GET /api/kategorie HTTP/1.1\r\nHost: localhost\r\n\r\n")
            return "odebrane bajty: " + repr(s.recv(100))
    except OSError as e:
        return "odmowa: " + str(e)


def sledz_statusy(k, czasy, stop):
    while not stop.is_set():
        if k.get("/api/ja").status_code == 401:   # sesja trwa 30 min
            zaloguj(k)
        for d in k.get("/api/dokumenty").json():
            czasy.setdefault(d["id"], {}).setdefault(d["status"], time.perf_counter())
        time.sleep(0.5)


def glowne_pomiary(n):
    with serwer():
        k = zaloguj(nowy_klient())
        zapisz("WNF-08", {"http": http_jawne(), **{w.name: tls(w) for w in (
            ssl.TLSVersion.TLSv1, ssl.TLSVersion.TLSv1_1, ssl.TLSVersion.TLSv1_2, ssl.TLSVersion.TLSv1_3)}})
        # pierwszy dokument czeka na załadowanie modelu, więc nie wchodzi do pomiaru czasu
        doc = wgraj(k, faktura(1))[0]["id"]
        czekaj_na_koniec(k)
        time.sleep(5)
        zapisz("WNF-02", czasy_api(k, doc))

        # WNF-03: te same żądania, gdy w tle trwa OCR (pomiar z zapasem dokumentów w kolejce)
        w_tle = [w["id"] for w in wgraj(k, *[faktura(i) for i in range(2, 6)])]
        while k.get(f"/api/dokumenty/{w_tle[0]}").json()["status"] == "PENDING":
            time.sleep(0.1)
        czasy_ocr = czasy_api(k, doc)
        lista = {d["id"]: d["status"] for d in k.get("/api/dokumenty").json()}
        zapisz("WNF-03", {**czasy_ocr, "ocr_trwal_do_konca_pomiaru": "PROCESSING" in [lista[i] for i in w_tle]})
        czekaj_na_koniec(k)
        zaloguj(k)
        stop, czasy = threading.Event(), {}
        watek = threading.Thread(target=sledz_statusy, args=(zaloguj(nowy_klient()), czasy, stop))
        watek.start()
        nowe = [w["id"] for w in wgraj(k, *[faktura(i) for i in range(2, n + 2)])]
        czekaj_na_koniec(k)
        time.sleep(1)
        stop.set()
        watek.join()
        t = [czasy[i]["DONE"] - czasy[i]["PROCESSING"] for i in nowe if "DONE" in czasy[i]]
        zapisz("WNF-01", {"n": len(t), "srednia": round(float(np.mean(t)), 1), "mediana": round(float(np.median(t)), 1),
                          "min": round(min(t), 1), "max": round(max(t), 1), "do_15_s": sum(x <= 15 for x in t)})

        zaloguj(k)
        klucze = {"invoice_number": "numer", "issue_date": "data_wystawienia", "sale_date": "data_sprzedazy",
                  "seller_nip": "nip_sprzedawcy", "buyer_nip": "nip_nabywcy", "net_total": "suma_netto",
                  "vat_total": "suma_vat", "gross_total": "suma_brutto"}
        zgodne_poz, pola_ok, szczegoly = 0, 0, []
        for i in nowe:
            d = k.get(f"/api/dokumenty/{i}").json()
            f = wzorzec(d["filename"])
            zgodne_poz += len(d["items"]) == len(f["pozycje"])
            zle = []
            for pole, klucz in klucze.items():
                oczekiwane = "-".join(reversed(f[klucz].split("."))) if pole.endswith("_date") else f[klucz]
                if d["header"][pole] != oczekiwane:
                    zle.append([pole, d["header"][pole], oczekiwane])
            pola_ok += len(klucze) - len(zle)
            szczegoly.append([d["filename"], len(d["items"]), len(f["pozycje"]), zle])
        zapisz("WF-10_WF-11", {"n": n, "faktury_ze_zgodna_liczba_pozycji": zgodne_poz,
                               "pola_naglowka_zgodne": pola_ok, "pola_naglowka": len(klucze) * n,
                               "szczegoly": szczegoly})

        with pymupdf.open() as p:
            p.new_page()
            zly = p.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="x")
        k2 = zaloguj(nowy_klient(), "wnf10@przyklad.pl")
        wgraj(k2, faktura(1), ("uszkodzony.pdf", zly), faktura(2))
        zapisz("WNF-10", [[d["filename"], d["status"], d["error_message"]] for d in reversed(czekaj_na_koniec(k2))])


def przelaczanie():
    """WNF-11: kopia projektu, zmieniana jest wyłącznie jedna linia w config.py."""
    kopia = Path(tempfile.mkdtemp(prefix="faktury_wnf11_"))
    for folder in ("backend", "dataset", "frontend"):
        shutil.copytree(PROJEKT / folder, kopia / folder,
                        ignore=shutil.ignore_patterns("__pycache__", "wygenerowane"))
    config = kopia / "backend/config.py"
    oryginal = config.read_text(encoding="utf-8")
    wynik = {}
    warianty = [("SILNIK_OCR", "paddleocr", s) for s in ("tesseract", "easyocr", "paddleocr")] + \
               [("METODA_NLP", "naive_bayes", m) for m in ("naive_bayes", "regresja_logistyczna", "svm")]
    for ustawienie, domyslne, wartosc in warianty:
        stara = f'\n{ustawienie} = "{domyslne}"'
        assert oryginal.count(stara) == 1
        config.write_text(oryginal.replace(stara, f'\n{ustawienie} = "{wartosc}"'), encoding="utf-8")
        with serwer(kopia):
            k = zaloguj(nowy_klient())
            doc = wgraj(k, faktura(1))[0]["id"]
            czekaj_na_koniec(k)
            d = k.get(f"/api/dokumenty/{doc}").json()
            wynik[f"{ustawienie}={wartosc}"] = {
                "status": d["status"], "silnik": d["ocr_engine"], "numer": d["header"] and d["header"]["invoice_number"],
                "pozycje": len(d["items"]), "wzorzec": len(wzorzec("faktura_0001")["pozycje"]),
                "kategorie": all(p["category"] for p in d["items"]), "blad": d["error_message"],
                "pewnosci": [round(p["confidence"], 4) for p in d["items"]]}
        zapisz("WNF-11", wynik)


if __name__ == "__main__":
    WYNIKI.mkdir(exist_ok=True)
    glowne_pomiary(int(sys.argv[1]) if len(sys.argv) > 1 else 10)
    przelaczanie()

"""Scenariusze w prawdziwych przeglądarkach (WNF-12) na działającym serwerze z prawdziwym OCR.

Uruchomienie: py -3.11 -X utf8 tests/weryfikacja_przegladarki.py
Każde sprawdzenie jest niezależnie zapisywane do tests/wyniki/weryfikacja_przegladarki.json.
"""
import json
import sqlite3
import time
import traceback

import pymupdf
from playwright.sync_api import expect, sync_playwright

from serwer import ADRES, PROJEKT, serwer
from weryfikacja_serwera import WYNIKI, faktura

PRZEGLADARKI = {"Chrome": ("chromium", "chrome"), "Edge": ("chromium", "msedge"),
                "Firefox": ("firefox", "moz-firefox"), "Firefox (Playwright)": ("firefox", None)}


def zly_pdf():
    with pymupdf.open() as p:
        p.new_page()
        return p.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="x")


class Scenariusz:
    def __init__(self, strona, katalog, email, zdjecia):
        self.zdjecia = zdjecia
        zdjecia.mkdir(parents=True, exist_ok=True)
        self.s, self.email, self.wyniki = strona, email, {}
        self.baza = next(p for p in katalog.iterdir() if p.suffix in (".db", ".sqlite", ".sqlite3"))

    def sql(self, zapytanie, *parametry):
        db = sqlite3.connect(self.baza, timeout=20)
        with db:
            wynik = db.execute(zapytanie, parametry).fetchall()
        db.close()
        return wynik

    def zdjecie(self, nazwa):
        """Zrzut ekranu jako dowód wykonania testu (dokumentacja testów)."""
        self.s.screenshot(path=str(self.zdjecia / f"{nazwa}.png"))

    def sprawdz(self, nazwa, funkcja):
        try:
            dodatek = funkcja()
            self.wyniki[nazwa] = "OK" + (f" ({dodatek})" if dodatek else "")
        except Exception as e:
            self.wyniki[nazwa] = "BŁĄD: " + str(e)[:400]
            traceback.print_exc()
            self.zdjecie("BLAD_" + nazwa.replace("/", "_").replace(" ", "_"))
        print("  ", nazwa, self.wyniki[nazwa], flush=True)

    def wiersz(self, plik):
        return self.s.locator("tbody tr", has_text=plik)

    def pole(self, etykieta):
        return self.s.locator(".form-group, div:has(> label)", has=self.s.get_by_text(etykieta, exact=True)).last.locator("input")

    def formularz(self, zakladka, haslo="haslo123"):
        self.s.get_by_role("tab", name=zakladka).click()
        self.s.locator("input[type=email]").fill(self.email)
        self.s.locator("input[type=password]").fill(haslo)
        self.s.locator("button[type=submit]").click()

    def naliscie(self):
        expect(self.s.get_by_text("Przeciągnij faktury tutaj")).to_be_visible(timeout=20000)

    def na_liste(self):
        self.s.get_by_role("button", name="← Dokumenty").click()
        self.naliscie()

    def otworz(self, plik):
        self.wiersz(plik).get_by_role("button", name="Weryfikuj").or_(
            self.wiersz(plik).get_by_role("button", name="Otwórz")).click()
        expect(self.pole("Numer faktury")).to_be_visible()

    # ---- sprawdzenia ----
    def rejestracja(self):
        self.formularz("Rejestracja")
        self.naliscie()

    def wylogowanie(self):
        self.s.get_by_role("button", name="Wyloguj").click()
        expect(self.s.locator("input[type=password]")).to_be_visible()
        self.s.reload()
        expect(self.s.locator("input[type=password]")).to_be_visible(timeout=20000)

    def zajety_email(self):
        self.formularz("Rejestracja")
        expect(self.s.get_by_text("już istnieje")).to_be_visible()
        self.zdjecie("01_zajety_email")

    def zle_haslo(self):
        self.formularz("Logowanie", "niepoprawne")
        expect(self.s.get_by_text("Nieprawidłowy e-mail lub hasło")).to_be_visible()
        self.zdjecie("02_bledne_haslo")

    def logowanie(self):
        self.formularz("Logowanie")
        self.naliscie()

    def wgranie(self):
        a, b = faktura(1), faktura(2)
        pliki = [(a[0], a[1]), ("falszywy.pdf", b"to nie jest pdf"), (b[0], b[1])]
        self.s.locator("input[type=file]").set_input_files(
            [{"name": n, "mimeType": "application/pdf", "buffer": d} for n, d in pliki])
        expect(self.s.get_by_text("Zawartość pliku nie jest dokumentem PDF")).to_be_visible(timeout=20000)
        expect(self.wiersz(b[0])).to_contain_text("Oczekuje")
        expect(self.s.locator("tbody tr")).to_have_count(2)
        self.zdjecie("03_wgranie_trzech_plikow")

    def statusy_bez_odswiezania(self):
        a, b = faktura(1)[0], faktura(2)[0]
        expect(self.wiersz(a)).to_contain_text("Przetwarzanie", timeout=15000)
        self.zdjecie("04_status_przetwarzanie")
        opoznienia = []
        for nazwa in (a, b):
            koniec = time.time() + 600
            while time.time() < koniec and not self.sql(
                    "SELECT 1 FROM documents d JOIN users u ON u.id = d.user_id WHERE u.email = ? "
                    "AND d.filename = ? AND d.status = 'DONE'", self.email, nazwa):
                time.sleep(0.1)
            start = time.time()
            expect(self.wiersz(nazwa)).to_contain_text("Do weryfikacji", timeout=20000)
            opoznienia.append(time.time() - start)
        self.zdjecie("05_status_do_weryfikacji")
        assert max(opoznienia) <= 5, opoznienia
        return f"opóźnienie {max(opoznienia):.1f} s"

    def widok_weryfikacji(self):
        self.otworz(faktura(1)[0])
        expect(self.s.get_by_alt_text("Podgląd faktury")).to_be_visible(timeout=20000)
        for etykieta in ("Numer faktury", "Data wystawienia", "Data sprzedaży", "NIP sprzedawcy", "NIP nabywcy",
                         "Suma netto", "Suma VAT", "Suma brutto"):
            expect(self.pole(etykieta)).to_be_visible()
        expect(self.s.locator(".tabela-pozycji")).to_be_visible()
        self.zdjecie("06_widok_weryfikacji")
        self.na_liste()

    def wyroznienia(self):
        """Pewność 0,79 ma być wyróżniona, 0,80 nie; puste pole nagłówka wyróżnione."""
        doc = self.sql("SELECT d.id FROM documents d JOIN users u ON u.id = d.user_id "
                       "WHERE u.email = ? AND d.filename = ?", self.email, faktura(1)[0])[0][0]
        p = [w[0] for w in self.sql("SELECT id FROM invoice_items WHERE document_id = ? ORDER BY position_no", doc)]
        self.sql("UPDATE invoice_items SET confidence = 0.79, ocr_confidence = 0.79 WHERE id = ?", p[0])
        self.sql("UPDATE invoice_items SET confidence = 0.8, ocr_confidence = 0.8 WHERE id = ?", p[1])
        self.sql("UPDATE invoice_headers SET sale_date = NULL WHERE document_id = ?", doc)
        self.otworz(faktura(1)[0])
        tabela = self.s.locator(".tabela-pozycji tbody tr")
        expect(tabela.nth(0).locator(".niska-pewnosc")).to_have_count(2)
        expect(tabela.nth(1).locator(".niska-pewnosc")).to_have_count(0)
        expect(self.pole("Data sprzedaży")).to_have_class(__import__("re").compile("niska-pewnosc"))
        expect(self.pole("Data sprzedaży")).to_have_value("")
        self.zdjecie("07_wyroznienia")
        self.na_liste()

    def edycja(self):
        self.otworz(faktura(1)[0])
        self.pole("Numer faktury").fill("FV/TEST/1")
        self.s.locator(".tabela-pozycji tbody tr").first.locator("input").first.fill("Zmieniona nazwa")
        self.s.get_by_role("button", name="Zapisz zmiany").click()
        expect(self.s.get_by_text("Zapisano zmiany")).to_be_visible()
        self.zdjecie("08_zapis_zmian")
        self.na_liste()
        self.otworz(faktura(1)[0])
        expect(self.pole("Numer faktury")).to_have_value("FV/TEST/1")
        expect(self.s.locator(".tabela-pozycji tbody tr").first.locator("input").first).to_have_value("Zmieniona nazwa")

    def zly_format(self):
        self.pole("Suma brutto").fill("abc")
        self.s.get_by_role("button", name="Zapisz zmiany").click()
        expect(self.s.locator(".invalid-feedback", has_text="Wartość musi być liczbą")).to_be_visible()
        self.zdjecie("09_zly_format")
        self.s.once("dialog", lambda d: d.accept())
        self.na_liste()
        self.otworz(faktura(1)[0])
        assert self.pole("Suma brutto").input_value() not in ("", "abc")

    def zatwierdzenie(self):
        """Niezapisana zmiana ma się zapisać przy zatwierdzeniu, a pola zablokować."""
        self.pole("Numer faktury").fill("FV/TEST/2")
        self.s.get_by_role("button", name="Zatwierdź").click()
        expect(self.s.get_by_text("nie można go już edytować")).to_be_visible()
        expect(self.pole("Numer faktury")).to_have_value("FV/TEST/2")
        self.zdjecie("10_zatwierdzony")
        assert self.s.locator(".form-control:enabled, .form-select:enabled").count() == 0
        self.na_liste()
        expect(self.wiersz(faktura(1)[0])).to_contain_text("Zatwierdzony")

    def blad_przetwarzania(self):
        self.s.locator("input[type=file]").set_input_files(
            [{"name": "uszkodzony.pdf", "mimeType": "application/pdf", "buffer": zly_pdf()}])
        wiersz = self.wiersz("uszkodzony.pdf").filter(has_text="Błąd")
        expect(wiersz).to_be_visible(timeout=20000)
        self.zdjecie("11_blad_przetwarzania")
        return "komunikat: " + wiersz.locator(".text-danger").first.inner_text()

    def filtrowanie(self):
        self.s.locator("select").select_option("DONE")
        expect(self.s.locator("tbody tr")).to_have_count(1)
        expect(self.wiersz(faktura(2)[0])).to_contain_text("Do weryfikacji")
        self.s.locator("select").select_option("")
        expect(self.s.locator("tbody tr")).to_have_count(3)

    def usuniecie_dokumentu(self):
        self.s.once("dialog", lambda d: d.accept())
        self.wiersz("uszkodzony.pdf").get_by_role("button", name="Usuń").click()
        expect(self.wiersz("uszkodzony.pdf")).to_have_count(0)

    def kategorie(self):
        nazwa = "Kategoria " + self.email.split("@")[0]
        self.s.get_by_text("Kategorie", exact=True).click()
        self.s.get_by_placeholder("Nazwa nowej kategorii").fill(nazwa)
        self.s.get_by_role("button", name="Dodaj", exact=True).click()
        expect(self.wiersz(nazwa)).to_be_visible()
        self.zdjecie("12_dodana_kategoria")
        self.s.get_by_text("Dokumenty", exact=True).click()
        self.otworz(faktura(2)[0])
        opcje = self.s.locator(".tabela-pozycji select").first.locator("option", has_text=nazwa)
        expect(opcje).to_have_count(1)
        self.s.get_by_text("Kategorie", exact=True).click()
        self.s.once("dialog", lambda d: d.accept())
        self.wiersz(nazwa).get_by_role("button", name="Usuń").click()
        expect(self.wiersz(nazwa)).to_have_count(0)
        self.s.get_by_text("Dokumenty", exact=True).click()
        self.otworz(faktura(2)[0])
        expect(self.s.locator(".tabela-pozycji select").first.locator("option").nth(1)).to_be_attached()
        expect(opcje).to_have_count(0)
        self.na_liste()

    def wygasniecie_sesji(self):
        self.sql("UPDATE sessions SET expires_at = '2000-01-01T00:00:00'")
        self.s.reload()
        expect(self.s.get_by_text("Sesja wygasła")).to_be_visible(timeout=20000)
        self.zdjecie("13_sesja_wygasla")

    def wszystko(self):
        self.s.goto(ADRES)
        expect(self.s.locator("input[type=password]")).to_be_visible(timeout=60000)
        for nazwa, f in [
                ("WF-01 rejestracja", self.rejestracja), ("WF-03 wylogowanie", self.wylogowanie),
                ("WF-01 zajęty e-mail", self.zajety_email), ("WF-02 błędne hasło", self.zle_haslo),
                ("WF-02 logowanie", self.logowanie), ("WF-05/06/07 wgranie trzech plików", self.wgranie),
                ("WF-08 statusy bez odświeżania", self.statusy_bez_odswiezania),
                ("WF-10/14 widok weryfikacji", self.widok_weryfikacji), ("WF-10/15 wyróżnienia", self.wyroznienia),
                ("WF-16/17 edycja", self.edycja), ("WF-18 zły format", self.zly_format),
                ("WF-20/21 zatwierdzenie", self.zatwierdzenie), ("WF-09 błąd przetwarzania", self.blad_przetwarzania),
                ("WF-22/23 lista i filtrowanie", self.filtrowanie), ("WF-24 usunięcie", self.usuniecie_dokumentu),
                ("WF-25/26 kategorie", self.kategorie), ("WF-04 wygaśnięcie sesji", self.wygasniecie_sesji)]:
            self.sprawdz(nazwa, f)


if __name__ == "__main__":
    WYNIKI.mkdir(exist_ok=True)
    calosc = {}
    with sync_playwright() as p:
        for i, (nazwa, (silnik, kanal)) in enumerate(PRZEGLADARKI.items()):
            print(nazwa, flush=True)
            try:
                przegladarka = getattr(p, silnik).launch(channel=kanal, headless=True)
            except Exception as e:
                calosc[nazwa] = "nie uruchomiono: " + str(e)[:300]
                print(calosc[nazwa], flush=True)
                continue
            try:
                with serwer() as katalog:
                    strona = przegladarka.new_context(ignore_https_errors=True, locale="pl-PL",
                                                      viewport={"width": 1600, "height": 1000}).new_page()
                    strona.set_default_timeout(10000)
                    bledy_js = []
                    strona.on("pageerror", lambda e: bledy_js.append(str(e)))
                    sc = Scenariusz(strona, katalog, f"przegladarka{i}@przyklad.pl",
                                    WYNIKI / "zrzuty" / nazwa)
                    try:
                        sc.wszystko()
                    except Exception as e:
                        sc.wyniki["start"] = "BŁĄD: " + str(e)[:300]
                        print(sc.wyniki["start"], flush=True)
                    calosc[nazwa] = {"wersja": przegladarka.version, "sprawdzenia": sc.wyniki, "bledy_js": bledy_js}
            finally:
                przegladarka.close()
            (WYNIKI / "weryfikacja_przegladarki.json").write_text(
                json.dumps(calosc, ensure_ascii=False, indent=1), encoding="utf-8")

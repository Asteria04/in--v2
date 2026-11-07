"""Generator syntetycznych faktur PDF (fpdf2 + Faker).

Dla każdej faktury powstają dwa pliki:
  wygenerowane/pdf/faktura_XXXX.pdf   - dokument do OCR,
  wygenerowane/json/faktura_XXXX.json - prawdziwe dane (ground truth) do badań.

Uruchomienie (z folderu projekt):  python -m dataset.generuj_faktury 50
"""
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

from faker import Faker
from fpdf import FPDF

from dataset.produkty import losowa_pozycja

FOLDER = Path(__file__).parent / "wygenerowane"
FONTY = "C:/Windows/Fonts/"

# Trzy układy graficzne: różne czcionki, kolory i obramowania tabeli.
UKLADY = [
    {"font": ("arial.ttf", "arialbd.ttf"), "kolor": (255, 255, 255), "tekst_naglowka": (0, 0, 0), "ramka": 1},
    {"font": ("times.ttf", "timesbd.ttf"), "kolor": (30, 70, 150), "tekst_naglowka": (255, 255, 255), "ramka": "B"},
    {"font": ("verdana.ttf", "verdanab.ttf"), "kolor": (220, 220, 220), "tekst_naglowka": (0, 0, 0), "ramka": "TB"},
]

KOLUMNY = [("Lp", 8), ("Nazwa", 72), ("Ilość", 16), ("J.m.", 12),
           ("Cena netto", 22), ("VAT", 12), ("Netto", 24), ("Brutto", 24)]

fake = Faker("pl_PL")


def kwota(x):
    """1234.5 -> '1234,50' (polski zapis bez separatora tysięcy)."""
    return f"{x:.2f}".replace(".", ",")


def nip():
    n = fake.company_vat()
    return f"{n[:3]}-{n[3:6]}-{n[6:8]}-{n[8:]}"


def losuj_fakture(numer):
    """Tworzy słownik z danymi jednej faktury."""
    wystawienie = date(2026, 1, 1) + timedelta(days=random.randint(0, 290))
    sprzedaz = wystawienie - timedelta(days=random.randint(0, 3))
    pozycje = []
    for lp in range(1, random.randint(2, 8) + 1):
        p = losowa_pozycja()
        if p["jednostka"] in ("l", "kg", "km"):
            ilosc = round(random.uniform(1, 80), 2)
        else:
            ilosc = random.randint(1, 20)
        vat = random.choice([23, 23, 23, 8, 5])
        netto = round(ilosc * p["cena_netto"], 2)
        p.update(lp=lp, ilosc=ilosc, vat=vat, wartosc_netto=netto,
                 wartosc_brutto=round(netto * (1 + vat / 100), 2))
        pozycje.append(p)
    suma_netto = round(sum(p["wartosc_netto"] for p in pozycje), 2)
    suma_brutto = round(sum(p["wartosc_brutto"] for p in pozycje), 2)
    return {
        "numer": f"FV/{numer}/{wystawienie.month:02d}/{wystawienie.year}",
        "data_wystawienia": wystawienie.strftime("%d.%m.%Y"),
        "data_sprzedazy": sprzedaz.strftime("%d.%m.%Y"),
        "sprzedawca": fake.company(), "adres_sprzedawcy": fake.address().split("\n"), "nip_sprzedawcy": nip(),
        "nabywca": fake.company(), "adres_nabywcy": fake.address().split("\n"), "nip_nabywcy": nip(),
        "pozycje": pozycje,
        "suma_netto": suma_netto, "suma_vat": round(suma_brutto - suma_netto, 2), "suma_brutto": suma_brutto,
    }


def rysuj_pdf(f, sciezka, uklad):
    """Rysuje fakturę w PDF i zwraca listę linii tekstu (wzorzec do liczenia CER/WER)."""
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("F", "", FONTY + uklad["font"][0])
    pdf.add_font("F", "B", FONTY + uklad["font"][1])
    linie = []

    def linia(tekst, rozmiar=10, styl="", wyrownanie="L"):
        pdf.set_font("F", styl, rozmiar)
        pdf.cell(0, rozmiar * 0.6, tekst, align=wyrownanie, new_x="LMARGIN", new_y="NEXT")
        linie.append(tekst)

    linia(f"FAKTURA VAT nr {f['numer']}", 16, "B", "C" if uklad["ramka"] == "TB" else "L")
    pdf.ln(3)
    linia(f"Data wystawienia: {f['data_wystawienia']}")
    linia(f"Data sprzedaży: {f['data_sprzedazy']}")
    for rola, klucz in (("Sprzedawca", "sprzedawcy"), ("Nabywca", "nabywcy")):
        pdf.ln(3)
        linia(f"{rola}:", 10, "B")
        linia(f[rola.lower()])
        for adres in f["adres_" + klucz]:
            linia(adres)
        linia(f"NIP: {f['nip_' + klucz]}")
    pdf.ln(5)

    # Nagłówek tabeli
    pdf.set_font("F", "B", 9)
    pdf.set_fill_color(*uklad["kolor"])
    pdf.set_text_color(*uklad["tekst_naglowka"])
    for nazwa, szer in KOLUMNY:
        pdf.cell(szer, 7, nazwa, border=uklad["ramka"], align="C", fill=True)
    pdf.ln()
    pdf.set_text_color(0, 0, 0)
    linie.append(" ".join(n for n, _ in KOLUMNY))

    # Wiersze tabeli
    for p in f["pozycje"]:
        ilosc = kwota(p["ilosc"]) if isinstance(p["ilosc"], float) else str(p["ilosc"])
        komorki = [str(p["lp"]), p["nazwa"], ilosc, p["jednostka"], kwota(p["cena_netto"]),
                   f"{p['vat']}%", kwota(p["wartosc_netto"]), kwota(p["wartosc_brutto"])]
        for (_, szer), tekst in zip(KOLUMNY, komorki):
            rozmiar = 9
            pdf.set_font("F", "", rozmiar)
            while pdf.get_string_width(tekst) > szer - 2:  # za długa nazwa -> mniejsza czcionka
                rozmiar -= 0.5
                pdf.set_font("F", "", rozmiar)
            pdf.cell(szer, 7, tekst, border=uklad["ramka"], align="L" if szer == 72 else "R")
        pdf.ln()
        linie.append(" ".join(komorki))

    pdf.ln(4)
    linia(f"Razem netto: {kwota(f['suma_netto'])} zł", wyrownanie="R")
    linia(f"Razem VAT: {kwota(f['suma_vat'])} zł", wyrownanie="R")
    linia(f"Razem brutto: {kwota(f['suma_brutto'])} zł", 11, "B", "R")
    pdf.ln(4)
    linia("Sposób płatności: przelew, termin 14 dni")
    pdf.output(str(sciezka))
    return linie


def main(liczba=50):
    (FOLDER / "pdf").mkdir(parents=True, exist_ok=True)
    (FOLDER / "json").mkdir(parents=True, exist_ok=True)
    for i in range(1, liczba + 1):
        nazwa = f"faktura_{i:04d}"
        faktura = losuj_fakture(i)
        uklad = random.randrange(len(UKLADY))
        faktura["uklad"] = uklad
        faktura["tekst"] = rysuj_pdf(faktura, FOLDER / "pdf" / f"{nazwa}.pdf", UKLADY[uklad])
        with open(FOLDER / "json" / f"{nazwa}.json", "w", encoding="utf-8") as plik:
            json.dump(faktura, plik, ensure_ascii=False, indent=2)
    print(f"Wygenerowano {liczba} faktur w {FOLDER}")


if __name__ == "__main__":
    random.seed(42)
    Faker.seed(42)
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 50)

"""Ekstrakcja struktury faktury z surowych linii OCR (wyrażenia regularne).

Wejście: lista linii [{"tekst", "pewnosc"}] z silnika OCR.
Wyjście: {"naglowek": {...}, "pozycje": [{...}, ...]}
"""
import re

KWOTA = r"\d+[.,]\d{2}"
DATA = r"\d{2}[.\-/]\d{2}[.\-/]\d{4}"

# Wiersz tabeli: [Lp] nazwa ilość [j.m.] cena VAT netto brutto
WIERSZ = re.compile(
    rf"^(?:(?P<lp>\d{{1,2}})[\s.]+)?(?P<nazwa>.+?)\s+(?P<ilosc>\d+(?:[.,]\d+)?)\s+"
    rf"(?:(?P<jm>[A-Za-ząćęłńóśźż][A-Za-ząćęłńóśźż0-9]{{0,4}})\.?\s+)?(?P<cena>{KWOTA})\s+"
    rf"(?P<vat>\d{{1,2}})\S?\s+(?P<netto>{KWOTA})\s+(?P<brutto>{KWOTA})$")


def liczba(tekst):
    """'1234,56' -> 1234.56; None gdy się nie da."""
    try:
        return float(tekst.replace(" ", "").replace(",", "."))
    except (AttributeError, ValueError):
        return None


def ostatnia_kwota(tekst):
    kwoty = re.findall(KWOTA, tekst)
    return liczba(kwoty[-1]) if kwoty else None


def wyczysc(tekst):
    """Usuwa śmieci, które OCR odczytuje z ramek tabeli."""
    return re.sub(r"[|\[\]一_]", " ", tekst).strip()


def wyodrebnij(linie):
    teksty = [wyczysc(l["tekst"]) for l in linie]
    pewnosci = [l.get("pewnosc", 1.0) for l in linie]
    n = {"numer": None, "data_wystawienia": None, "data_sprzedazy": None,
         "sprzedawca": None, "nip_sprzedawcy": None, "nabywca": None, "nip_nabywcy": None,
         "suma_netto": None, "suma_vat": None, "suma_brutto": None}
    rola = None  # czy jesteśmy w bloku sprzedawcy czy nabywcy
    pozycje = []

    for i, t in enumerate(teksty):
        maly = t.lower()
        if n["numer"] is None and "faktura" in maly:
            m = re.search(r"nr\.?\s*(\S+)", t, re.I)
            n["numer"] = m.group(1) if m else None
        elif "wystaw" in maly and re.search(DATA, t):
            n["data_wystawienia"] = re.search(DATA, t).group()
        elif "sprzeda" in maly and "data" in maly and re.search(DATA, t):
            n["data_sprzedazy"] = re.search(DATA, t).group()
        elif "sprzedawc" in maly or "nabywc" in maly:
            rola = "sprzedawc" if "sprzedawc" in maly else "nabyw"
            if i + 1 < len(teksty):
                n["sprzedawca" if rola == "sprzedawc" else "nabywca"] = teksty[i + 1]
        elif "nip" in maly and rola:
            cyfry = re.sub(r"\D", "", t)
            if len(cyfry) == 10:
                cyfry = f"{cyfry[:3]}-{cyfry[3:6]}-{cyfry[6:8]}-{cyfry[8:]}"
            n["nip_sprzedawcy" if rola == "sprzedawc" else "nip_nabywcy"] = cyfry
            rola = None
        elif "razem" in maly or "zapłaty" in maly:
            if "netto" in maly:
                n["suma_netto"] = ostatnia_kwota(t)
            elif "vat" in maly:
                n["suma_vat"] = ostatnia_kwota(t)
            elif "brutto" in maly or "zapłaty" in maly:
                n["suma_brutto"] = ostatnia_kwota(t)
        else:
            m = WIERSZ.match(t)
            if m:
                pozycje.append({
                    "nazwa": m["nazwa"].strip(), "ilosc": liczba(m["ilosc"]), "jednostka": m["jm"] or "",
                    "cena_netto": liczba(m["cena"]), "vat": int(m["vat"]),
                    "wartosc_netto": liczba(m["netto"]), "wartosc_brutto": liczba(m["brutto"]),
                    "pewnosc_ocr": pewnosci[i],
                })
    return {"naglowek": n, "pozycje": pozycje}

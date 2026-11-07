"""Zamiana PDF na obraz (PyMuPDF) i degradacja obrazu (OpenCV + NumPy).

Symuluje skany o różnej jakości. Dla każdej faktury powstają 3 obrazy:
  wygenerowane/obrazy/dobra/   - czysty obraz 200 DPI,
  wygenerowane/obrazy/srednia/ - lekki obrót, szum, rozmycie, kompresja JPEG,
  wygenerowane/obrazy/zla/     - mocny obrót, perspektywa, szum, cień, niska rozdzielczość.

Uruchomienie (z folderu projekt):  python -m dataset.degradacja
"""
import random
from pathlib import Path

import cv2
import numpy as np
import pymupdf

FOLDER = Path(__file__).parent / "wygenerowane"


def pdf_na_obrazy(sciezka_pdf, dpi=200, max_stron=5):
    """Zwraca listę stron PDF jako obrazy BGR (tablice NumPy)."""
    obrazy = []
    with pymupdf.open(sciezka_pdf) as dokument:
        for strona in list(dokument)[:max_stron]:
            pix = strona.get_pixmap(dpi=dpi)
            obraz = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
            obrazy.append(cv2.cvtColor(obraz, cv2.COLOR_RGB2BGR if pix.n == 3 else cv2.COLOR_RGBA2BGR))
    return obrazy


# ---- pojedyncze degradacje ----

def szum(obraz, sila):
    """Szum Gaussa o odchyleniu standardowym `sila`."""
    s = np.random.normal(0, sila, obraz.shape)
    return np.clip(obraz + s, 0, 255).astype(np.uint8)


def rozmycie(obraz, rozmiar):
    """Rozmycie Gaussa; rozmiar jądra musi być nieparzysty."""
    return cv2.GaussianBlur(obraz, (rozmiar, rozmiar), 0)


def obrot(obraz, kat):
    """Obrót o `kat` stopni (krzywo położona kartka na skanerze)."""
    h, w = obraz.shape[:2]
    macierz = cv2.getRotationMatrix2D((w / 2, h / 2), kat, 1.0)
    return cv2.warpAffine(obraz, macierz, (w, h), borderValue=(255, 255, 255))


def perspektywa(obraz, sila):
    """Zniekształcenie perspektywiczne (zdjęcie telefonem pod kątem)."""
    h, w = obraz.shape[:2]
    d = sila * w
    zrodlo = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    cel = np.float32([[random.uniform(0, d), random.uniform(0, d)], [w - random.uniform(0, d), random.uniform(0, d)],
                      [w - random.uniform(0, d), h - random.uniform(0, d)], [random.uniform(0, d), h - random.uniform(0, d)]])
    macierz = cv2.getPerspectiveTransform(zrodlo, cel)
    return cv2.warpPerspective(obraz, macierz, (w, h), borderValue=(255, 255, 255))


def oswietlenie(obraz, sila):
    """Nierównomierne oświetlenie: obraz ciemnieje wraz z odległością od losowego punktu."""
    h, w = obraz.shape[:2]
    y, x = np.mgrid[0:h, 0:w]
    odl = np.hypot(x - random.uniform(0, w), y - random.uniform(0, h))
    maska = 1 - sila * odl / odl.max()
    return np.clip(obraz * maska[..., None], 0, 255).astype(np.uint8)


def niska_rozdzielczosc(obraz, skala):
    """Pomniejszenie i powiększenie z powrotem - utrata szczegółów."""
    h, w = obraz.shape[:2]
    male = cv2.resize(obraz, (int(w * skala), int(h * skala)), interpolation=cv2.INTER_AREA)
    return cv2.resize(male, (w, h), interpolation=cv2.INTER_LINEAR)


def jpeg(obraz, jakosc):
    """Kompresja JPEG o zadanej jakości (artefakty)."""
    _, bufor = cv2.imencode(".jpg", obraz, [cv2.IMWRITE_JPEG_QUALITY, jakosc])
    return cv2.imdecode(bufor, cv2.IMREAD_COLOR)


def degraduj(obraz, poziom):
    """Nakłada zestaw degradacji zależny od poziomu jakości."""
    if poziom == "dobra":
        return obraz
    if poziom == "srednia":
        obraz = obrot(obraz, random.uniform(-1.5, 1.5))
        obraz = rozmycie(obraz, 3)
        obraz = szum(obraz, 12)
        return jpeg(obraz, 60)
    # poziom "zla"
    obraz = perspektywa(obraz, 0.03)
    obraz = obrot(obraz, random.uniform(-4, 4))
    obraz = oswietlenie(obraz, 0.5)
    obraz = niska_rozdzielczosc(obraz, 0.5)
    obraz = rozmycie(obraz, 5)
    obraz = szum(obraz, 25)
    return jpeg(obraz, 35)


POZIOMY = ["dobra", "srednia", "zla"]


def main():
    random.seed(1)
    np.random.seed(1)
    pliki = sorted((FOLDER / "pdf").glob("*.pdf"))
    for poziom in POZIOMY:
        (FOLDER / "obrazy" / poziom).mkdir(parents=True, exist_ok=True)
    for pdf in pliki:
        obraz = pdf_na_obrazy(pdf)[0]
        for poziom in POZIOMY:
            cv2.imwrite(str(FOLDER / "obrazy" / poziom / f"{pdf.stem}.png"), degraduj(obraz, poziom))
    print(f"Przetworzono {len(pliki)} faktur x {len(POZIOMY)} poziomy jakości")


if __name__ == "__main__":
    main()

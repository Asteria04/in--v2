"""Silniki OCR ze wspólnym interfejsem (wzorzec strategii).

Każdy silnik ma metodę rozpoznaj(obraz) zwracającą listę linii:
    [{"tekst": "Data wystawienia: 12.10.2026", "pewnosc": 0.97}, ...]
Dzięki temu aplikacja i badania mogą podmieniać silnik jednym parametrem.
"""
import threading

import cv2
import numpy as np

from backend.config import SILNIK_OCR

SCIEZKA_TESSERACT = r"C:\Program Files\Tesseract-OCR\tesseract.exe"


def grupuj_w_linie(fragmenty):
    """Skleja fragmenty tekstu (x, y, wysokosc, tekst, pewnosc) w linie.

    EasyOCR i PaddleOCR zwracają osobne ramki słów. Idziemy od lewej do prawej
    i dokładamy ramkę do linii, której OSTATNIA ramka ma podobny środek w pionie.
    Porównanie z ostatnią (a nie pierwszą) ramką sprawia, że na krzywym skanie
    wiersz "schodzący" w dół nadal zostaje jedną linią.
    """
    linie = []  # każda linia to lista fragmentów, od lewej do prawej
    for frag in sorted(fragmenty, key=lambda f: f[0]):
        pasujace = [l for l in linie if abs(frag[1] - l[-1][1]) < frag[2] * 0.6]
        if pasujace:
            min(pasujace, key=lambda l: abs(frag[1] - l[-1][1])).append(frag)
        else:
            linie.append([frag])
    linie.sort(key=lambda l: l[0][1])  # linie od góry do dołu
    return [{"tekst": " ".join(f[3] for f in l),
             "pewnosc": round(sum(f[4] for f in l) / len(l), 3)} for l in linie]


def ramka_na_fragment(punkty, tekst, pewnosc):
    """Zamienia 4 narożniki ramki na (x_lewy, y_srodka, wysokosc, tekst, pewnosc)."""
    xs = [p[0] for p in punkty]
    ys = [p[1] for p in punkty]
    return (min(xs), (min(ys) + max(ys)) / 2, max(ys) - min(ys), tekst, float(pewnosc))


class Tesseract:
    nazwa = "tesseract"

    def __init__(self):
        import pytesseract
        pytesseract.pytesseract.tesseract_cmd = SCIEZKA_TESSERACT
        self.pt = pytesseract

    def rozpoznaj(self, obraz):
        dane = self.pt.image_to_data(cv2.cvtColor(obraz, cv2.COLOR_BGR2RGB), lang="pol", config="--psm 6",
                                     output_type=self.pt.Output.DICT)
        linie = {}
        for i, slowo in enumerate(dane["text"]):
            if slowo.strip():
                klucz = (dane["block_num"][i], dane["par_num"][i], dane["line_num"][i])
                linie.setdefault(klucz, []).append((slowo, float(dane["conf"][i]) / 100))
        return [{"tekst": " ".join(s for s, _ in slowa),
                 "pewnosc": round(sum(p for _, p in slowa) / len(slowa), 3)}
                for slowa in linie.values()]


class EasyOCR:
    nazwa = "easyocr"

    def __init__(self):
        import easyocr
        self.czytnik = easyocr.Reader(["pl"], gpu=False, verbose=False)

    def rozpoznaj(self, obraz):
        wyniki = self.czytnik.readtext(obraz)
        return grupuj_w_linie([ramka_na_fragment(r, t, p) for r, t, p in wyniki])


class PaddleOCR:
    nazwa = "paddleocr"

    def __init__(self):
        from paddleocr import PaddleOCR as Paddle
        self.ocr = Paddle(lang="pl", use_doc_orientation_classify=False,
                          use_doc_unwarping=False, use_textline_orientation=False,
                          enable_mkldnn=False)  # oneDNN na Windows wywraca się na tych modelach

    def rozpoznaj(self, obraz):
        wynik = self.ocr.predict(obraz)[0]
        return grupuj_w_linie([ramka_na_fragment(r.tolist(), t, p) for r, t, p in
                               zip(wynik["rec_polys"], wynik["rec_texts"], wynik["rec_scores"])])


SILNIKI = {"tesseract": Tesseract, "easyocr": EasyOCR, "paddleocr": PaddleOCR}
_zaladowane = {}
_blokada = threading.Lock()


def pobierz_silnik(nazwa):
    """Zwraca (jednorazowo ładowany) silnik o podanej nazwie."""
    with _blokada:
        if nazwa not in _zaladowane:
            _zaladowane[nazwa] = SILNIKI[nazwa]()
        return _zaladowane[nazwa]


def zaladuj(nazwa=SILNIK_OCR):
    """Ładuje model z wyprzedzeniem (nic nie zwraca, więc można wywołać w innym procesie)."""
    pobierz_silnik(nazwa)


def rozpoznaj(obraz, nazwa=SILNIK_OCR):
    """Rozpoznaje tekst (domyślnie silnikiem z backend/config.py).

    Blokada, bo modele nie lubią pracy w kilku wątkach naraz.
    """
    silnik = pobierz_silnik(nazwa)
    with _blokada:
        return silnik.rozpoznaj(obraz)


def wczytaj_obraz(sciezka):
    """cv2.imread nie obsługuje polskich znaków w ścieżce na Windows - czytamy przez bajty."""
    with open(sciezka, "rb") as plik:
        return cv2.imdecode(np.frombuffer(plik.read(), np.uint8), cv2.IMREAD_COLOR)

"""Badanie porównawcze silników OCR na fakturach o różnej jakości.

Miary:
  CER  - Character Error Rate = odległość Levenshteina na znakach / liczba znaków wzorca,
  WER  - Word Error Rate      = to samo na słowach,
  czas - sekundy na stronę.

Uruchomienie (z folderu projekt):
  python -m badania.porownanie_ocr --limit 10 --silniki tesseract easyocr paddleocr
"""
import argparse
import json
import time
from pathlib import Path

import matplotlib
import pandas as pd
from rapidfuzz.distance import Levenshtein

from dataset.degradacja import POZIOMY
from backend.ocr.silniki import rozpoznaj, wczytaj_obraz

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

DANE = Path(__file__).parent.parent / "dataset" / "wygenerowane"
WYNIKI = Path(__file__).parent / "wyniki"


def normalizuj(tekst):
    return " ".join(tekst.split())


def cer(wzorzec, wynik):
    return Levenshtein.distance(wzorzec, wynik) / max(len(wzorzec), 1)


def wer(wzorzec, wynik):
    slowa = wzorzec.split()
    return Levenshtein.distance(slowa, wynik.split()) / max(len(slowa), 1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--silniki", nargs="+", default=["tesseract", "easyocr", "paddleocr"])
    parser.add_argument("--limit", type=int, default=10, help="ile faktur na poziom jakości")
    args = parser.parse_args()

    WYNIKI.mkdir(exist_ok=True)
    pliki = sorted((DANE / "json").glob("*.json"))[:args.limit]
    wiersze = []
    for silnik in args.silniki:
        rozpoznaj(wczytaj_obraz(DANE / "obrazy" / "dobra" / f"{pliki[0].stem}.png"), silnik)  # rozgrzewka (ładowanie modelu)
        for poziom in POZIOMY:
            for plik in pliki:
                faktura = json.loads(plik.read_text(encoding="utf-8"))
                obraz = wczytaj_obraz(DANE / "obrazy" / poziom / f"{plik.stem}.png")
                start = time.time()
                linie = rozpoznaj(obraz, silnik)
                czas = time.time() - start
                wzorzec = normalizuj(" ".join(faktura["tekst"]))
                tekst = normalizuj(" ".join(l["tekst"] for l in linie))
                wiersze.append({"silnik": silnik, "jakosc": poziom, "plik": plik.stem,
                                "CER": cer(wzorzec, tekst), "WER": wer(wzorzec, tekst), "czas_s": czas})
                print(f"{silnik:10} {poziom:8} {plik.stem}  CER={wiersze[-1]['CER']:.3f}  czas={czas:.1f}s",
                      flush=True)
            # zapis częściowych wyników po każdym poziomie jakości (badanie trwa kilka godzin)
            pd.DataFrame(wiersze).to_csv(WYNIKI / "ocr_szczegoly.csv", index=False)

    df = pd.DataFrame(wiersze)
    df.to_csv(WYNIKI / "ocr_szczegoly.csv", index=False)
    podsumowanie = podsumuj(df)
    podsumowanie.to_csv(WYNIKI / "ocr_podsumowanie.csv")
    print("\n", podsumowanie.to_string())
    rysuj_wykres(podsumowanie)
    print(f"Wyniki zapisano w {WYNIKI}")


def podsumuj(df):
    """Dla każdego silnika i jakości: średnia, odchylenie standardowe, mediana i połowa
    szerokości 95% przedziału ufności średniej (1,96 * odchylenie / pierwiastek z n)."""
    grupy = df.groupby(["silnik", "jakosc"])
    wynik = pd.DataFrame({"n": grupy.size()})
    for miara in ("CER", "WER", "czas_s"):
        wynik[miara] = grupy[miara].mean()
        wynik[f"{miara}_std"] = grupy[miara].std()
        wynik[f"{miara}_mediana"] = grupy[miara].median()
        wynik[f"{miara}_ci95"] = 1.96 * wynik[f"{miara}_std"] / wynik["n"] ** 0.5
    return wynik.reindex(POZIOMY, level="jakosc").round(4)


def rysuj_wykres(podsumowanie):
    """Wykres średnich CER i WER dla każdego silnika i jakości."""
    nazwy = {"dobra": "bez degradacji", "srednia": "umiarkowana degradacja", "zla": "silna degradacja"}
    silniki = {"tesseract": "Tesseract", "easyocr": "EasyOCR", "paddleocr": "PaddleOCR"}
    fig, osie = plt.subplots(1, 2, figsize=(11, 4))
    for os_, miara, litera in ((osie[0], "CER", "a"), (osie[1], "WER", "b")):
        dane = podsumowanie[miara].unstack("silnik").reindex(POZIOMY).rename(index=nazwy, columns=silniki)
        dane.plot.bar(ax=os_, rot=0)
        os_.set_xlabel("jakość obrazu")
        os_.set_ylabel(miara)
        os_.set_title(f"({litera}) {miara}")
        os_.legend(title="silnik")
    plt.tight_layout()
    plt.savefig(WYNIKI / "ocr_wykres.png", dpi=150)


if __name__ == "__main__":
    main()

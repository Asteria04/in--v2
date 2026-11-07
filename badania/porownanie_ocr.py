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
                print(f"{silnik:10} {poziom:8} {plik.stem}  CER={wiersze[-1]['CER']:.3f}  czas={czas:.1f}s")

    df = pd.DataFrame(wiersze)
    df.to_csv(WYNIKI / "ocr_szczegoly.csv", index=False)
    podsumowanie = df.groupby(["silnik", "jakosc"])[["CER", "WER", "czas_s"]].mean().round(4)
    podsumowanie = podsumowanie.reindex(POZIOMY, level="jakosc")
    podsumowanie.to_csv(WYNIKI / "ocr_podsumowanie.csv")
    print("\n", podsumowanie)

    # wykres: CER i WER dla każdego silnika i poziomu jakości
    fig, osie = plt.subplots(1, 2, figsize=(11, 4))
    for os_, miara, tytul in ((osie[0], "CER", "CER (mniej = lepiej)"),
                              (osie[1], "WER", "WER (mniej = lepiej)")):
        podsumowanie[miara].unstack("silnik").reindex(POZIOMY).plot.bar(ax=os_, rot=0)
        os_.set_title(tytul)
        os_.set_xlabel("jakość obrazu")
    plt.tight_layout()
    plt.savefig(WYNIKI / "ocr_wykres.png", dpi=150)
    print(f"Wyniki zapisano w {WYNIKI}")


if __name__ == "__main__":
    main()

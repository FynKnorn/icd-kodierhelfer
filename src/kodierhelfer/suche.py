"""Schritt 3: Textsuche ohne KI (BM25) über die Systematik.

BM25 ist das klassische Ranking von Suchmaschinen: Ein Code bekommt Punkte für jedes Suchwort,
das in seinem Text vorkommt, umso mehr, je seltener das Wort im ganzen Katalog ist. Kurze Texte
werden leicht bevorzugt, weil ein Treffer dort mehr Gewicht hat.

Zwei Varianten, wie Texte in Suchbausteine zerlegt werden:
- „wort“:   ganze Wörter
- „ngramm“: Buchstaben-Dreiergruppen je Wort („#leber#“ → „#le“, „leb“, „ebe“, …). Das findet
            auch Teile von Komposita („Schenkelhalsfraktur“ ↔ „Fraktur des Schenkelhalses“) und
            verzeiht Tippfehler („depresive“).

Durchsucht wird nur die Systematik (Titel und Inklusiva der als Hauptkode zugelassenen Codes,
dazu die Inklusiva des Dreistellers), nie das Alphabet, aus dem die Testfälle stammen.

Aufruf: python -m kodierhelfer.suche   (sucht alle Testfälle und schreibt die Tabelle ergebnisse)
"""

import re
import time
import unicodedata
from collections import Counter

import duckdb
import numpy as np

from kodierhelfer import config
from kodierhelfer.ergebnisse import speichern

K1, B = 1.5, 0.75   # übliche BM25-Werte: Sättigung der Worthäufigkeit, Gewicht der Textlänge


def woerter(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text).lower().replace("ß", "ss")
    return re.findall(r"[a-zäöü0-9]+", text)


def ngramme(text: str, n: int = 3) -> list[str]:
    return [w[i:i + n] for w in (f"#{w}#" for w in woerter(text)) for i in range(len(w) - n + 1)]


ZERLEGER = {"wort": woerter, "ngramm": ngramme}


class BM25:
    def __init__(self, codes: list[str], texte: list[str], zerleger):
        self.codes, self.zerleger = codes, zerleger
        docs = [Counter(zerleger(t)) for t in texte]
        laenge = np.array([sum(d.values()) for d in docs], dtype=float)
        self.norm = K1 * (1 - B + B * laenge / laenge.mean())
        # Für jeden Baustein: in welchen Texten er wie oft vorkommt
        listen: dict[str, list] = {}
        for i, d in enumerate(docs):
            for baustein, tf in d.items():
                listen.setdefault(baustein, []).append((i, tf))
        n = len(docs)
        self.index = {}
        for baustein, eintraege in listen.items():
            idx, tf = map(np.array, zip(*eintraege))
            idf = np.log(1 + (n - len(idx) + 0.5) / (len(idx) + 0.5))
            self.index[baustein] = (idx, idf * tf * (K1 + 1), tf)

    def suchen(self, text: str, k: int = 20) -> list[tuple[str, float]]:
        punkte = np.zeros(len(self.codes))
        for baustein, anzahl in Counter(self.zerleger(text)).items():
            if baustein in self.index:
                idx, zaehler, tf = self.index[baustein]
                punkte[idx] += anzahl * zaehler / (tf + self.norm[idx])
        beste = np.argsort(-punkte)[:k]
        return [(self.codes[i], float(punkte[i])) for i in beste if punkte[i] > 0]


def suchtexte(con: duckdb.DuckDBPyConnection) -> tuple[list[str], list[str]]:
    """Ein Suchtext je zugelassenem Hauptkode: Titel, eigene Inklusiva, Inklusiva des Dreistellers."""
    zeilen = con.execute("""
        SELECT k.code,
               concat_ws(' ', k.titel, array_to_string(k.inklusiva, ' '),
                         CASE WHEN k.code <> d.code THEN array_to_string(d.inklusiva, ' ') END)
        FROM kodes k LEFT JOIN klassen d ON d.code = k.dreisteller
        WHERE k.para301 = 'P'
        ORDER BY k.code
    """).fetchall()
    return [c for c, _ in zeilen], [t for _, t in zeilen]


def index_bauen(variante: str = "ngramm", con=None) -> BM25:
    """Baut den Suchindex; eine übergebene Verbindung bleibt offen."""
    if con is not None:
        return BM25(*suchtexte(con), ZERLEGER[variante])
    with duckdb.connect(str(config.DB_PATH), read_only=True) as c:
        return BM25(*suchtexte(c), ZERLEGER[variante])


def alle_testfaelle_suchen() -> None:
    with duckdb.connect(str(config.DB_PATH)) as con:
        faelle = con.execute("SELECT id, text FROM testfaelle ORDER BY id").fetchall()
        for variante in ZERLEGER:
            index = BM25(*suchtexte(con), ZERLEGER[variante])
            zeilen = []
            for id_, text in faelle:
                start = time.perf_counter()
                treffer = index.suchen(text, k=20)
                zeilen.append({"id": id_, "vorschlaege": [c for c, _ in treffer],
                               "code": treffer[0][0] if treffer else None,
                               "unsicher": not treffer, "zeit_s": time.perf_counter() - start})
            speichern(con, f"bm25_{variante}", zeilen)
            print(f"bm25_{variante}: {len(zeilen)} Testfälle gesucht")


if __name__ == "__main__":
    alle_testfaelle_suchen()
    from kodierhelfer.ergebnisse import kennzahlen_zeigen
    kennzahlen_zeigen()

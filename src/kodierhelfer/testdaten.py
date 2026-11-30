"""Schritt 2: Testdatensatz bauen und als Tabelle `testfaelle` in DuckDB ablegen.

Zwei Quellen:

(a) Alphabet-Stichprobe: Einträge des Alphabetischen Verzeichnisses, die nicht wörtlich in der
    Systematik stehen (Synonyme, andere Wortstellung, Umgangssprache), je Kapitel gleich viele,
    damit seltene Kapitel nicht untergehen. Aufgeteilt in „dev“ (zum Einstellen von Suche und
    Prompts) und „test“ (nur für die Bewertung, nicht zum Ausprobieren ansehen).
(b) Handgeschriebene Diagnosezeilen (references/testfaelle_hand.csv) mit Abkürzungen, Tippfehlern
    und einigen Zeilen ohne Diagnose, bei denen „unsicher“ die richtige Antwort ist.

Wichtig für die nächsten Schritte: Die Suche darf nur die Systematik durchsuchen, nicht das
Alphabet, sonst stünde die richtige Antwort schon im Suchindex.

Aufruf (nach `python -m kodierhelfer.katalog`): python -m kodierhelfer.testdaten
"""

import duckdb
import pandas as pd

from kodierhelfer import config

HAND_CSV = config.ROOT / "references" / "testfaelle_hand.csv"
JE_KAPITEL_TEST = 14
JE_KAPITEL_DEV = 3
MAX_LAENGE = 100     # sehr lange Einträge sind eher Katalogsprache als Diagnosezeilen
SEED = 2026


def alphabet_stichprobe(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    kandidaten = con.execute(r"""
        WITH systematik AS (   -- alle Texte der Systematik, vereinheitlicht
            SELECT DISTINCT lower(trim(regexp_replace(t, '\s+', ' ', 'g'))) AS t
            FROM (SELECT titel AS t FROM klassen UNION ALL SELECT unnest(inklusiva) FROM klassen)
        ), a AS (
            -- nur Einträge mit genau einem Primärkode, der stationär als Hauptkode zugelassen ist;
            -- „a.n.k.“ (anderenorts nicht klassifiziert) ist Katalogsprache und fällt weg
            SELECT a.nr, trim(regexp_replace(a.text, '\s*a\.n\.k\.', '', 'g')) AS text,
                   a.kode AS code, k.kapitel
            FROM alphabet a JOIN kodes k ON k.code = a.kode
            WHERE a.kodierart = 1 AND k.para301 = 'P'
        ), eindeutig AS (      -- Texte, die (nach dem Kürzen) mehreren Codes zugeordnet sind, fallen weg
            SELECT lower(text) AS t FROM a GROUP BY 1 HAVING count(DISTINCT code) = 1
        )
        SELECT DISTINCT ON (lower(text)) nr, text, code, kapitel
        FROM a
        WHERE length(text) <= ?
          AND lower(regexp_replace(text, '\s+', ' ', 'g')) NOT IN (SELECT t FROM systematik)
          AND lower(text) IN (SELECT t FROM eindeutig)
        ORDER BY lower(text), nr
    """, [MAX_LAENGE]).df().sort_values("nr")

    n = JE_KAPITEL_TEST + JE_KAPITEL_DEV
    stichprobe = kandidaten.groupby("kapitel").sample(n=n, random_state=SEED)
    rang = stichprobe.groupby("kapitel").cumcount()
    return pd.DataFrame({
        "id": "a" + stichprobe["nr"].astype(str),
        "quelle": "alphabet",
        "split": ["dev" if r < JE_KAPITEL_DEV else "test" for r in rang],
        "text": stichprobe["text"],
        "code": stichprobe["code"],
        "auch_richtig": [[] for _ in range(len(stichprobe))],
        "notiz": None,
    })


def handfaelle(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    df = pd.read_csv(HAND_CSV, dtype=str, keep_default_na=False)
    df["auch_richtig"] = [s.split() for s in df["auch_richtig"]]
    df[["code", "notiz"]] = df[["code", "notiz"]].replace("", None)
    # Jeder Code muss ein kodierbarer, als Hauptkode zugelassener Code sein
    erlaubt = {c for (c,) in con.execute("SELECT code FROM kodes WHERE para301 = 'P'").fetchall()}
    falsch = [c for c in df["code"].dropna().tolist() + sum(df["auch_richtig"], []) if c not in erlaubt]
    if falsch:
        raise ValueError(f"Kein gültiger Hauptkode in {HAND_CSV.name}: {falsch}")
    return df.assign(quelle="hand", split="test")


def bauen() -> None:
    with duckdb.connect(str(config.DB_PATH)) as con:
        faelle = pd.concat([alphabet_stichprobe(con), handfaelle(con)], ignore_index=True)
        con.execute("""
            CREATE OR REPLACE TABLE testfaelle AS
            SELECT f.id, f.quelle, f.split, f.text, f.code, f.auch_richtig::VARCHAR[] AS auch_richtig,
                   left(f.code, 3) AS dreisteller, k.kapitel, f.notiz
            FROM faelle f LEFT JOIN kodes k ON k.code = f.code
        """)
        q = lambda sql: con.execute(sql).fetchall()
        print("Testfälle:", q("SELECT quelle, split, count(*), count(code) FROM testfaelle GROUP BY ALL ORDER BY ALL"),
              "(Quelle, Teil, Anzahl, davon mit Code)")
        print("Kapitel:", q("SELECT count(DISTINCT kapitel) FROM testfaelle WHERE quelle = 'alphabet'")[0][0])
        print("Beispiele aus dev:")
        for text, code in q("SELECT text, code FROM (FROM testfaelle WHERE split = 'dev') USING SAMPLE 10 ROWS (reservoir, 1)"):
            print(f"  {code:7} {text}")


if __name__ == "__main__":
    bauen()

"""Gemeinsame Ergebnistabelle aller Varianten und erste Kennzahlen.

Jede Variante (Suche, KI ohne Suche, KI mit Suche, …) schreibt je Testfall eine Zeile in
`ergebnisse`. So lassen sich alle Varianten gleich bewerten, und das Dashboard liest später nur
diese eine Tabelle. Gespeichert wird mit INSERT OR REPLACE: Ein abgebrochener KI-Lauf kann
weiterlaufen, ohne Fertiges zu wiederholen.
"""

import duckdb
import pandas as pd

from kodierhelfer import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS ergebnisse (
    variante     VARCHAR,
    id           VARCHAR,
    vorschlaege  VARCHAR[],   -- Codes nach Rang (bei der Suche die Top 20)
    kandidaten   VARCHAR[],   -- bei „mit Suche“: die Kandidaten, aus denen das Modell wählen durfte
    code         VARCHAR,     -- endgültige Antwort (NULL, wenn unsicher)
    unsicher     BOOLEAN,
    sicherheit   DOUBLE,      -- Selbsteinschätzung 0–1, falls die Variante eine hat
    begruendung  VARCHAR,
    zeit_s       DOUBLE,
    tokens_ein   INTEGER,
    tokens_aus   INTEGER,
    kosten_usd   DOUBLE,
    zeitpunkt    TIMESTAMP DEFAULT current_timestamp,
    PRIMARY KEY (variante, id)
)
"""


def speichern(con: duckdb.DuckDBPyConnection, variante: str, zeilen: list[dict]) -> None:
    con.execute(SCHEMA)
    con.execute("ALTER TABLE ergebnisse ADD COLUMN IF NOT EXISTS kandidaten VARCHAR[]")  # ältere Datenbanken
    df = pd.DataFrame(zeilen).assign(variante=variante)  # noqa: F841 (DuckDB liest df über den Namen)
    con.execute("INSERT OR REPLACE INTO ergebnisse BY NAME SELECT * FROM df")


def kennzahlen(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Trefferquoten je Variante, Teil (dev/test) und Quelle (alphabet/hand)."""
    return con.execute("""
        WITH j AS (
            SELECT e.*, t.quelle, t.split, t.code IS NULL AS ohne_diagnose,
                   list_append(t.auch_richtig, t.code) AS gold
            FROM ergebnisse e JOIN testfaelle t USING (id)
        )
        SELECT variante, split, quelle,
               count(*) FILTER (NOT ohne_diagnose)                                     AS n,
               avg((NOT unsicher AND list_contains(gold, code))::INT)
                   FILTER (NOT ohne_diagnose)                                          AS top1,
               avg(list_has_any(vorschlaege[1:3], gold)::INT) FILTER (NOT ohne_diagnose) AS top3,
               avg(list_has_any(vorschlaege, gold)::INT) FILTER (NOT ohne_diagnose)    AS top20,
               avg((NOT unsicher AND list_contains(list_transform(gold, lambda g: left(g, 3)),
                                                   left(code, 3)))::INT)
                   FILTER (NOT ohne_diagnose)                                          AS top1_dreisteller,
               avg(list_has_any(kandidaten, gold)::INT) FILTER (NOT ohne_diagnose)     AS in_kandidaten,
               avg(unsicher::INT) FILTER (NOT ohne_diagnose)                           AS unsicher_mit_diagnose,
               avg(unsicher::INT) FILTER (ohne_diagnose)                               AS unsicher_ohne_diagnose,
               median(zeit_s)                                                          AS zeit_median_s,
               1000 * avg(coalesce(kosten_usd, 0))                                     AS usd_je_1000
        FROM j GROUP BY ALL ORDER BY variante, split, quelle
    """).df()


def kennzahlen_zeigen() -> None:
    with duckdb.connect(str(config.DB_PATH), read_only=True) as con:
        df = kennzahlen(con)
    prozent = ["top1", "top3", "top20", "top1_dreisteller", "in_kandidaten",
               "unsicher_mit_diagnose", "unsicher_ohne_diagnose"]
    df[prozent] = (100 * df[prozent]).round(0)
    df["zeit_median_s"] = df["zeit_median_s"].map(lambda s: f"{s:.3f}")
    print(df.to_string(index=False))


if __name__ == "__main__":
    kennzahlen_zeigen()

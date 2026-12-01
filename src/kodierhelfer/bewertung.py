"""Schritt 5: Bewertung aller Varianten auf Grundlage der Tabelle `ergebnisse`.

1. Trefferquoten mit 95-%-Intervall (Wilson): voller Code und Dreisteller, je Variante und Quelle
2. Gepaarter Vergleich KI mit Suche gegen Suche allein (exakter McNemar-Test): Dieselben Fälle,
   gezählt wird, wo nur die eine oder nur die andere Variante richtig liegt
3. Kalibrierung: Passt die Selbsteinschätzung („90 % sicher“) zur tatsächlichen Trefferquote?
4. Ampel: Wann sollte der Assistent lieber „unsicher“ sagen? Signal (auf dev festgelegt): Die KI
   wählt etwas anderes als den ersten Suchtreffer. Geprüft wird auf test.
5. Fehlerarten sowie Zeit und Kosten je 1.000 Anfragen

Ergebnis: Tabellen `bewertung_*` in DuckDB (für das Dashboard) und dieselben Zahlen als CSV in
results/tables (nur Kennzahlen, keine Katalogtexte).

Aufruf: python -m kodierhelfer.bewertung
"""

import math

import duckdb
import pandas as pd

from kodierhelfer import config

KI = "mit_suche/gemma3:4b"
SUCHE = "bm25_ngramm"
# Annahmen für die Stromkosten des lokalen Modells (Laptop unter Volllast, Haushaltsstrom)
LEISTUNG_W = 30
STROMPREIS_EUR_KWH = 0.35


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95-%-Intervall für eine Trefferquote k/n (Wilson; auch bei kleinem n brauchbar)."""
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    mitte = (p + z * z / (2 * n)) / (1 + z * z / n)
    breite = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (mitte - breite, mitte + breite)


def mcnemar(b: int, c: int) -> float:
    """Exakter zweiseitiger McNemar-Test: b, c = Fälle, in denen nur A bzw. nur B richtig liegt."""
    n = b + c
    if n == 0:
        return 1.0
    p = sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n
    return min(1.0, 2 * p)


def faelle(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Eine Zeile je Variante und Testfall, mit richtig/falsch."""
    return con.execute("""
        SELECT e.variante, e.id, t.quelle, t.split, t.code IS NULL AS ohne_diagnose,
               NOT e.unsicher AND list_contains(list_append(t.auch_richtig, t.code), e.code) AS richtig,
               NOT e.unsicher AND list_contains(list_transform(list_append(t.auch_richtig, t.code),
                                                lambda g: left(g, 3)), left(e.code, 3)) AS richtig3,
               list_has_any(e.kandidaten, list_append(t.auch_richtig, t.code)) AS in_kandidaten,
               e.unsicher,
               -- Das Modell hat seine Sicherheit vereinzelt auf einer Skala bis 10 oder 100 angegeben
               CASE WHEN e.sicherheit > 10 THEN e.sicherheit / 100 WHEN e.sicherheit > 1 THEN e.sicherheit / 10
                    ELSE e.sicherheit END AS sicherheit,
               e.code = e.kandidaten[1] AS wie_platz1,
               e.zeit_s, e.tokens_ein, e.tokens_aus, coalesce(e.kosten_usd, 0) AS kosten_usd
        FROM ergebnisse e JOIN testfaelle t USING (id)
    """).df()


def kennzahlen(df: pd.DataFrame) -> pd.DataFrame:
    zeilen = []
    for (variante, split, quelle), g in df[~df.ohne_diagnose].groupby(["variante", "split", "quelle"]):
        n, k, k3 = len(g), int(g.richtig.sum()), int(g.richtig3.sum())
        lo, hi = wilson(k, n)
        lo3, hi3 = wilson(k3, n)
        zeit = df[(df.variante == variante) & (df.split == split) & (df.quelle == quelle)].zeit_s
        zeilen.append({
            "variante": variante, "split": split, "quelle": quelle, "n": n,
            "top1": k / n, "top1_lo": lo, "top1_hi": hi,
            "dreisteller": k3 / n, "dreisteller_lo": lo3, "dreisteller_hi": hi3,
            "zeit_median_s": zeit.median(), "zeit_p95_s": zeit.quantile(0.95),
            "usd_je_1000": 1000 * g.kosten_usd.mean(),
            "rechenzeit_h_je_1000": 1000 * zeit.mean() / 3600,
            "strom_eur_je_1000": 1000 * zeit.mean() / 3600 * LEISTUNG_W / 1000 * STROMPREIS_EUR_KWH
            if variante.endswith("gemma3:4b") else 0.0,
        })
    return pd.DataFrame(zeilen)


def vergleich(df: pd.DataFrame, a: str = SUCHE, b: str = KI) -> pd.DataFrame:
    zeilen = []
    for (split, quelle), g in df[~df.ohne_diagnose & df.variante.isin([a, b])].groupby(["split", "quelle"]):
        p = g.pivot(index="id", columns="variante", values="richtig").dropna()
        nur_a, nur_b = int((p[a] & ~p[b]).sum()), int((~p[a] & p[b]).sum())
        zeilen.append({"split": split, "quelle": quelle, "n": len(p), "a": a, "b": b,
                       "top1_a": p[a].mean(), "top1_b": p[b].mean(),
                       "nur_a_richtig": nur_a, "nur_b_richtig": nur_b, "p_mcnemar": mcnemar(nur_a, nur_b)})
    return pd.DataFrame(zeilen)


def kalibrierung(df: pd.DataFrame, variante: str = KI) -> pd.DataFrame:
    g = df[(df.variante == variante) & ~df.ohne_diagnose & ~df.unsicher].copy()
    g["stufe"] = pd.cut(g.sicherheit, [0, 0.5, 0.7, 0.9, 1.0001], right=False,
                        labels=["unter 0,5", "0,5–0,7", "0,7–0,9", "0,9–1"])
    t = (g.groupby(["split", "stufe"], observed=True)
          .agg(n=("richtig", "size"), sicherheit=("sicherheit", "mean"), trefferquote=("richtig", "mean"))
          .reset_index())
    # Erwarteter Kalibrierungsfehler (ECE): mittlerer Abstand zwischen Sicherheit und Trefferquote
    t["ece_anteil"] = t.n / t.groupby("split").n.transform("sum") * (t.sicherheit - t.trefferquote).abs()
    return t


def ampel(df: pd.DataFrame, variante: str = KI) -> pd.DataFrame:
    """Grün: KI wählt den ersten Suchtreffer. Gelb: KI weicht davon ab. Rot: Modell sagt „unsicher“."""
    g = df[(df.variante == variante) & ~df.ohne_diagnose].copy()
    g["ampel"] = g.unsicher.map({True: "rot"}).fillna(g.wie_platz1.map({True: "grün", False: "gelb"}))
    t = (g.groupby(["split", "quelle", "ampel"]).agg(n=("richtig", "size"), trefferquote=("richtig", "mean"))
          .reset_index())
    t["anteil"] = t.n / t.groupby(["split", "quelle"]).n.transform("sum")
    return t


def fehlerarten(df: pd.DataFrame, variante: str = KI) -> pd.DataFrame:
    g = df[df.variante == variante].copy()
    g["art"] = "falsch gewählt (andere Gruppe)"
    g.loc[g.richtig3 & ~g.richtig, "art"] = "richtige Gruppe, falsche Endstelle"
    g.loc[~g.in_kandidaten & ~g.richtig3, "art"] = "richtiger Code nicht unter den Kandidaten"
    g.loc[g.richtig, "art"] = "richtig"
    g.loc[g.unsicher, "art"] = "unsicher"
    g.loc[g.ohne_diagnose, "art"] = ["richtig: unsicher" if u else "keine Diagnose, aber Code erfunden"
                                     for u in g.loc[g.ohne_diagnose, "unsicher"]]
    return g.groupby(["split", "quelle", "art"]).size().rename("n").reset_index()


def bewerten() -> dict[str, pd.DataFrame]:
    with duckdb.connect(str(config.DB_PATH), read_only=True) as con:
        df = faelle(con)
    tabellen = {"kennzahlen": kennzahlen(df), "vergleich": vergleich(df), "kalibrierung": kalibrierung(df),
                "ampel": ampel(df), "fehlerarten": fehlerarten(df)}
    ziel = config.RESULTS_DIR / "tables"
    ziel.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(config.DB_PATH)) as con:
        for name, t in tabellen.items():
            con.register("t", t)
            con.execute(f"CREATE OR REPLACE TABLE bewertung_{name} AS SELECT * FROM t")
            con.unregister("t")
            t.round(4).to_csv(ziel / f"bewertung_{name}.csv", index=False)
    return tabellen


def zeigen(tabellen: dict[str, pd.DataFrame]) -> None:
    pd.set_option("display.width", 200)
    k = tabellen["kennzahlen"]
    k = k[k.split == "test"]
    for spalte in ["top1", "dreisteller"]:
        k[spalte] = [f"{100 * v:.0f} % ({100 * lo:.0f}–{100 * hi:.0f})"
                     for v, lo, hi in zip(k[spalte], k[f"{spalte}_lo"], k[f"{spalte}_hi"])]
    print("Trefferquoten auf test (95-%-Intervall):")
    print(k[["variante", "quelle", "n", "top1", "dreisteller", "zeit_median_s", "zeit_p95_s",
             "rechenzeit_h_je_1000", "strom_eur_je_1000"]].round(2).to_string(index=False))
    print("\nKI mit Suche gegen Suche allein (gepaart):")
    print(tabellen["vergleich"].round(3).to_string(index=False))
    print("\nKalibrierung (KI mit Suche):")
    print(tabellen["kalibrierung"].round(2).to_string(index=False))
    print("\nAmpel (KI mit Suche):")
    print(tabellen["ampel"].round(2).to_string(index=False))
    print("\nFehlerarten (KI mit Suche, test):")
    f = tabellen["fehlerarten"]
    print(f[f.split == "test"].to_string(index=False))


if __name__ == "__main__":
    zeigen(bewerten())

"""Schritt 6: Qualitäts-Dashboard als eine HTML-Datei (lädt nichts von fremden Servern).

Aufruf aus dem Projektordner:  python -m kodierhelfer.dashboard [--zurueck URL]

Schreibt results/dashboard/index.html und die Schrift daneben. Die Seite rechnet nichts Neues,
sondern zeigt die Zahlen aus Schritt 5 (Testteil): Trefferquoten mit 95-%-Intervall, den gepaarten
Vergleich, Selbsteinschätzung gegen Ampel, Fehlerarten, Zeit und Kosten. Einzelfälle zeigt sie nur
für die selbst geschriebenen Diagnosezeilen; ICD-Codes und -Titel stammen aus der ICD-10-GM 2026
(Quellenangabe im Fuß der Seite). Die Vorlage liegt daneben in dashboard.html.
"""

import argparse
import html
import json
import shutil
from datetime import date
from pathlib import Path

import duckdb

from kodierhelfer import config
from kodierhelfer.bewertung import (KI, LEISTUNG_W, STROMPREIS_EUR_KWH, ampel, faelle, fehlerarten,
                                    kennzahlen, vergleich)

ZIEL = config.RESULTS_DIR / "dashboard"
VORLAGE = Path(__file__).with_name("dashboard.html")
FONTS = Path(__file__).with_name("fonts")
REPO = "https://github.com/FynKnorn/icd-kodierhelfer"
NAMEN = {"bm25_wort": "Suche nach ganzen Wörtern", "bm25_ngramm": "Suche nach Buchstabengruppen",
         "ohne_suche/gemma3:4b": "KI allein", KI: "KI mit Suche"}


def _r(x, n=3):
    return None if x is None or x != x else round(float(x), n)


def daten_sammeln(con: duckdb.DuckDBPyConnection) -> dict:
    df = faelle(con)
    df = df[df.variante.isin(NAMEN)]
    k, v, a, f = kennzahlen(df), vergleich(df), ampel(df), fehlerarten(df)
    quellen = {}
    for q in ["alphabet", "hand"]:
        kq = k[(k.split == "test") & (k.quelle == q)].set_index("variante")
        vq = v[(v.split == "test") & (v.quelle == q)].iloc[0]
        aq = a[(a.split == "test") & (a.quelle == q)]
        fq = f[(f.split == "test") & (f.quelle == q)]
        ki = df[(df.variante == KI) & (df.split == "test") & (df.quelle == q) & ~df.ohne_diagnose & ~df.unsicher]
        quellen[q] = {
            "n": int(kq.loc[KI, "n"]),
            "varianten": [{"name": NAMEN[name], "ki": name == KI,
                           "top1": _r(r.top1), "lo": _r(r.top1_lo), "hi": _r(r.top1_hi),
                           "d3": _r(r.dreisteller), "d3lo": _r(r.dreisteller_lo), "d3hi": _r(r.dreisteller_hi),
                           "zeit": _r(r.zeit_median_s, 4), "p95": _r(r.zeit_p95_s, 4)}
                          for name, r in kq.loc[list(NAMEN)].iterrows()],
            "vergleich": {"suche": _r(vq.top1_a), "ki": _r(vq.top1_b), "nur_suche": int(vq.nur_a_richtig),
                          "nur_ki": int(vq.nur_b_richtig), "p": _r(vq.p_mcnemar, 4)},
            "sicherheit": {"mittel": _r(ki.sicherheit.mean()), "treffer": _r(ki.richtig.mean()),
                           "hoch": _r((ki.sicherheit >= 0.9).mean())},
            "ampel": {r.ampel: {"n": int(r.n), "anteil": _r(r.anteil), "treffer": _r(r.trefferquote)}
                      for r in aq.itertuples()},
            "fehler": {r.art: int(r.n) for r in fq.itertuples()},
        }
    zeit = df[(df.variante == KI) & (df.split == "test")].zeit_s.mean()

    titel = dict(con.execute("SELECT code, titel FROM kodes").fetchall())
    hand = con.execute("""
        SELECT t.id, t.text, t.code, t.auch_richtig, e.code, e.kandidaten[1], e.begruendung, o.code,
               f.kategorie, f.notiz
        FROM testfaelle t
        JOIN ergebnisse e ON e.id = t.id AND e.variante = ?
        JOIN ergebnisse o ON o.id = t.id AND o.variante = 'ohne_suche/gemma3:4b'
        LEFT JOIN read_csv(?, header = true) f ON f.id = t.id
        WHERE t.quelle = 'hand' ORDER BY t.id
    """, [KI, str(config.ROOT / "references" / "fehleranalyse_hand.csv")]).fetchall()
    faelle_hand = []
    for id_, text, soll, auch, ki, platz1, begr, ohne, kat, notiz in hand:
        richtig = (ki is None and soll is None) or (ki is not None and ki in [soll, *auch])
        faelle_hand.append({
            "id": id_, "text": text, "soll": soll, "soll_t": titel.get(soll), "ki": ki, "ki_t": titel.get(ki),
            "ok": richtig, "ampel": "grün" if ki and ki == platz1 else "gelb", "begr": begr,
            "ohne": ohne, "kat": kat or ("Keine Diagnose" if soll is None else None), "notiz": notiz,
        })
    return {
        "quellen": quellen,
        "kosten": {"rechenzeit_h": _r(1000 * zeit / 3600, 1),
                   "strom_eur": _r(1000 * zeit / 3600 * LEISTUNG_W / 1000 * STROMPREIS_EUR_KWH, 2),
                   "watt": LEISTUNG_W, "preis": STROMPREIS_EUR_KWH},
        "faelle": faelle_hand,
        "stand": date.today().strftime("%d.%m.%Y"),
    }


def bauen(zurueck: str = "") -> Path:
    with duckdb.connect(str(config.DB_PATH), read_only=True) as con:
        d = daten_sammeln(con)
    ZIEL.mkdir(parents=True, exist_ok=True)
    (ZIEL / "schrift").mkdir(exist_ok=True)
    for f in FONTS.glob("*"):
        shutil.copy(f, ZIEL / "schrift" / f.name)
    # ohne --zurueck bleibt die Marke stehen; die Website setzt dort den Link zur Projektseite ein
    zurueck_html = f'<a class="zurueck" href="{html.escape(zurueck)}">← Zur Projektseite</a>' if zurueck else "<!--ZURUECK-->"
    seite = (VORLAGE.read_text(encoding="utf-8")
             .replace("/*DATEN*/null", json.dumps(d, ensure_ascii=False, separators=(",", ":")))
             .replace("<!--ZURUECK-->", zurueck_html)
             .replace("{QUELLE}", html.escape(config.QUELLE))
             .replace("{REPO}", REPO))
    ziel = ZIEL / "index.html"
    ziel.write_text(seite, encoding="utf-8")
    print(f"{ziel}: {ziel.stat().st_size / 1e3:.0f} kB")
    return ziel


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--zurueck", default="", help="Link zurück zur Projektseite (auf der Website)")
    bauen(ap.parse_args().zurueck)

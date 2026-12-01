"""Schritt 4: KI-Assistent, ohne und mit Suche im Katalog (RAG).

Zwei Varianten je Diagnosezeile:
- „ohne Suche“: Das Sprachmodell nennt aus eigenem Wissen einen Code (und einen Fachbegriff).
- „mit Suche“: BM25 liefert die 20 besten Kandidaten aus der Systematik, in der Reihenfolge der
  Suche. Das Modell wählt einen davon oder sagt „unsicher“. Das JSON-Schema lässt nur die
  Kandidaten zu, erfundene Codes sind also ausgeschlossen.

Erster Versuch auf dev (Variante „mit_suche_umschreiben“, Schalter UMSCHREIBEN): zusätzlich mit dem
Fachbegriff des Modells suchen und die Nachbarn seines Code-Tipps aufnehmen. Mit gemma3:4b hat das
geschadet (Trefferquote der Kandidaten 68 statt 70 %, Platz 1 der Liste 30 statt 41 %), deshalb
ist es aus. Mit einem stärkeren Modell lohnt ein neuer Versuch.

Aufruf: python -m kodierhelfer.assistent --split dev [--limit 5] [--modell gemma3:4b]
"""

import argparse
import re
import time

import duckdb

from kodierhelfer import config
from kodierhelfer.ergebnisse import speichern
from kodierhelfer.modelle import Ollama
from kodierhelfer.suche import index_bauen

KANDIDATEN = 20
UMSCHREIBEN = False
RRF_K = 60          # übliche Konstante der Reciprocal Rank Fusion (nur mit UMSCHREIBEN)
ENTLADEN_ALLE = 5   # Fälle; leert den Prompt-Zwischenspeicher des lokalen Modells (siehe modelle.py)

SYSTEM = ("Du bist eine erfahrene Kodierfachkraft für die ICD-10-GM 2026 in Deutschland. "
          "Du antwortest knapp und genau im verlangten JSON-Format.")

PROMPT_TIPP = """Diagnosezeile aus einem Arztbrief: „{text}“

Fülle diese Felder aus:
- fachbegriff: die Diagnose als medizinischer Fachbegriff, so wie er im ICD-10-GM-Katalog stehen könnte. Schreibe Abkürzungen aus und übersetze Umgangssprache.
- keine_diagnose: true, wenn die Zeile gar keine Diagnose enthält (zum Beispiel nur einen Termin oder Verweis), sonst false.
- code: der passendste endständige ICD-10-GM-Code, so spezifisch wie möglich (leer, wenn keine Diagnose).
- sicherheit: wie sicher du beim Code bist, von 0 (geraten) bis 1 (ganz sicher)."""

SCHEMA_TIPP = {
    "type": "object",
    "properties": {
        "fachbegriff": {"type": "string"},
        "keine_diagnose": {"type": "boolean"},
        "code": {"type": "string"},
        "sicherheit": {"type": "number", "minimum": 0, "maximum": 1},
    },
    "required": ["fachbegriff", "keine_diagnose", "code", "sicherheit"],
}

PROMPT_WAHL = """Diagnosezeile aus einem Arztbrief: „{text}“

Kandidaten aus dem ICD-10-GM-Katalog, sortiert nach Suchtreffer (der erste passt dem Wortlaut nach am besten):
{liste}

Wähle den Kandidaten, der die Diagnose am genauesten trifft. Nimm den ersten, außer ein anderer passt fachlich klar besser. Antworte mit „unsicher“, wenn keiner wirklich passt, die Zeile keine Diagnose enthält oder du zwischen mehreren schwankst: Eine falsche Auswahl ist schlimmer als „unsicher“. Begründe zuerst in einem kurzen Satz (höchstens 20 Wörter), nenne dann den Code und deine Sicherheit von 0 bis 1."""


def schema_wahl(kandidaten: list[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "begruendung": {"type": "string"},
            "code": {"type": "string", "enum": kandidaten + ["unsicher"]},
            "sicherheit": {"type": "number", "minimum": 0, "maximum": 1},
        },
        "required": ["begruendung", "code", "sicherheit"],
    }


class Katalog:
    """Was der Assistent aus der Datenbank braucht: Titel, Inklusiva, Nachbarn."""

    def __init__(self, con: duckdb.DuckDBPyConnection):
        zeilen = con.execute("SELECT k.code, k.titel, k.inklusiva, kl.oberklasse FROM kodes k "
                             "JOIN klassen kl ON kl.code = k.code WHERE k.para301 = 'P'").fetchall()
        self.titel = {c: t for c, t, _, _ in zeilen}
        self.inklusiva = {c: i for c, _, i, _ in zeilen}
        self.oben = {c: o for c, _, _, o in zeilen}
        self.kinder: dict[str, list[str]] = {}
        for c, _, _, o in zeilen:
            self.kinder.setdefault(o, []).append(c)
        self.alle = sorted(self.titel)

    def normieren(self, code: str) -> str:
        code = re.sub(r"[\s†*!+]", "", code.upper())
        if re.fullmatch(r"[A-Z]\d{3,4}", code):   # „E1174“ → „E11.74“
            code = f"{code[:3]}.{code[3:]}"
        return code.rstrip(".-")

    def umfeld(self, code: str, n: int = 8) -> list[str]:
        """Der Code selbst und seine Nachbarn; bei nicht endständigen Codes die Unterklassen."""
        if code in self.titel:
            geschwister = self.kinder[self.oben[code]]
            return [code] + [c for c in geschwister if c != code][:n - 1]
        for praefix in (code, code[:5], code[:3]):
            if len(praefix) >= 3:
                treffer = [c for c in self.alle if c.startswith(praefix)]
                if treffer:
                    return treffer[:n]
        return []

    def zeile(self, code: str) -> str:
        zeile = f"{code} – {self.titel[code]}"
        if self.inklusiva[code]:
            zeile += f" (auch: {'; '.join(self.inklusiva[code][:2])})"
        return zeile[:160]


def rrf(*listen: list[str], n: int = KANDIDATEN) -> list[str]:
    punkte: dict[str, float] = {}
    for liste in listen:
        for rang, code in enumerate(liste, start=1):
            punkte[code] = punkte.get(code, 0) + 1 / (RRF_K + rang)
    return sorted(punkte, key=punkte.get, reverse=True)[:n]


def ohne_suche(text: str, modell, kat: Katalog) -> dict:
    """Code aus dem Wissen des Modells, dazu ein Fachbegriff."""
    a = modell.json(SYSTEM, PROMPT_TIPP.format(text=text), SCHEMA_TIPP)
    tipp = kat.normieren(a.daten.get("code", ""))
    return {"vorschlaege": [tipp] if tipp else [], "code": tipp or None,
            "unsicher": bool(a.daten.get("keine_diagnose")) or not tipp,
            "sicherheit": a.daten.get("sicherheit"), "begruendung": a.daten.get("fachbegriff", "").strip(),
            "zeit_s": a.zeit_s, "tokens_ein": a.tokens_ein, "tokens_aus": a.tokens_aus,
            "kosten_usd": a.kosten_usd}


def mit_suche(text: str, modell, index, kat: Katalog, tipp: dict | None = None) -> dict:
    """Suche liefert Kandidaten, das Modell wählt. `tipp` (Ergebnis von ohne_suche) nur mit UMSCHREIBEN."""
    start = time.perf_counter()
    kandidaten = [c for c, _ in index.suchen(text, KANDIDATEN)]
    if UMSCHREIBEN and tipp:
        kandidaten = rrf(kat.umfeld(tipp["code"]) if tipp["code"] else [], kandidaten,
                         [c for c, _ in index.suchen(tipp["begruendung"], KANDIDATEN)])
    zeit_suche = time.perf_counter() - start
    if not kandidaten:   # nichts gefunden, etwa bei „s. Vorbefund“: ohne Modellaufruf unsicher
        return {"vorschlaege": [], "kandidaten": [], "code": None, "unsicher": True,
                "zeit_s": zeit_suche, "tokens_ein": 0, "tokens_aus": 0, "kosten_usd": 0.0}

    liste = "\n".join(f"{i}. {kat.zeile(c)}" for i, c in enumerate(kandidaten, start=1))
    a = modell.json(SYSTEM, PROMPT_WAHL.format(text=text, liste=liste), schema_wahl(kandidaten))
    wahl = a.daten.get("code", "unsicher")
    vorher = tipp if (UMSCHREIBEN and tipp) else {"zeit_s": 0, "tokens_ein": 0, "tokens_aus": 0, "kosten_usd": 0}
    return {"vorschlaege": [] if wahl == "unsicher" else [wahl], "kandidaten": kandidaten,
            "code": None if wahl == "unsicher" else wahl, "unsicher": wahl == "unsicher",
            "sicherheit": a.daten.get("sicherheit"), "begruendung": a.daten.get("begruendung"),
            "zeit_s": vorher["zeit_s"] + zeit_suche + a.zeit_s,
            "tokens_ein": vorher["tokens_ein"] + a.tokens_ein, "tokens_aus": vorher["tokens_aus"] + a.tokens_aus,
            "kosten_usd": vorher["kosten_usd"] + a.kosten_usd}


def laufen(split: str | None, limit: int | None, modellname: str) -> None:
    modell = Ollama(modellname)
    v_ohne = f"ohne_suche/{modell.name}"
    v_mit = f"{'mit_suche_umschreiben' if UMSCHREIBEN else 'mit_suche'}/{modell.name}"
    with duckdb.connect(str(config.DB_PATH), read_only=True) as con:
        kat, index = Katalog(con), index_bauen("ngramm", con=con)
        fertig = {v: {r[0] for r in con.execute("SELECT id FROM ergebnisse WHERE variante = ?", [v]).fetchall()}
                  for v in (v_ohne, v_mit)}
        faelle = con.execute("SELECT id, text, code FROM testfaelle WHERE split = coalesce(?, split) "
                             "ORDER BY split, id", [split]).fetchall()
    offen = [f for f in faelle if f[0] not in fertig[v_ohne] or f[0] not in fertig[v_mit]][:limit]
    print(f"{len(offen)} Fälle offen, Modell {modell.name}", flush=True)
    for i, (id_, text, gold) in enumerate(offen, start=1):
        if i % ENTLADEN_ALLE == 0 and hasattr(modell, "entladen"):   # nur lokale Modelle
            modell.entladen()
        neu = {}
        if id_ not in fertig[v_ohne]:
            neu[v_ohne] = ohne_suche(text, modell, kat)
        if id_ not in fertig[v_mit]:
            neu[v_mit] = mit_suche(text, modell, index, kat, tipp=neu.get(v_ohne))
        # Nach jedem Fall speichern und die Datenbank gleich wieder freigeben
        with duckdb.connect(str(config.DB_PATH)) as con:
            for variante, zeile in neu.items():
                speichern(con, variante, [{"id": id_, **zeile}])
        mit = neu.get(v_mit, {})
        print(f"{i:3}/{len(offen)} {id_:8} soll {gold or '–':7} mit {mit.get('code') or 'unsicher':8} "
              f"{'✓' if mit.get('code') == gold else ' '} {mit.get('zeit_s', 0):5.1f} s  {text[:40]}", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--split", choices=["dev", "test"])
    p.add_argument("--limit", type=int)
    p.add_argument("--modell", default="gemma3:4b")
    a = p.parse_args()
    laufen(a.split, a.limit, a.modell)

"""Schritt 1: ICD-10-GM 2026 aus den BfArM-ZIPs lesen und in DuckDB ablegen.

Die ZIPs bleiben unverändert in data/raw, gelesen wird direkt daraus. Ergebnis ist
data/interim/icd.duckdb mit zwei Tabellen und einer Sicht:

- klassen:  alle Klassen der Systematik (Kapitel, Gruppen, Kategorien) mit Titel,
            Inklusiva, Exklusiva und Einordnung in die Hierarchie
- kodes:    Sicht auf die endständigen, also tatsächlich kodierbaren Schlüsselnummern
- alphabet: das Alphabetische Verzeichnis, ein Diagnosetext je Zeile

Eine Besonderheit der ClaML-Datei: Viele 4. und 5. Stellen stehen nicht als eigene
Klasse darin, sondern als „Modifier“, also Bausteine, die an mehrere Kategorien
angehängt werden (z. B. bei Diabetes E10–E14 „.7 Mit multiplen Komplikationen“ und
„4 Mit diabetischem Fußsyndrom, nicht als entgleist bezeichnet“ → E11.74). Diese
Kombinationen werden hier ausmultipliziert, unter Beachtung der Ausschlussregeln
(excludeOnPrecedingModifier).

Aufruf: python -m kodierhelfer.katalog
"""

import zipfile
import xml.etree.ElementTree as ET

import duckdb
import pandas as pd

from kodierhelfer import config

ART = {"chapter": "Kapitel", "block": "Gruppe", "category": "Kategorie"}
# Zulassung nach usage: P = als Primärkode, O = nur als Sternkode, Z = nur als Zusatzkode (!)
ZULASSUNG = {None: "P", "dagger": "P", "aster": "O", "optional": "Z"}


def _text(label: ET.Element) -> str:
    """Text eines <Label> ohne Markup; Fragmente und Verweise durch Leerzeichen getrennt."""
    return " ".join(" ".join(label.itertext()).split())


def _rubriken(el: ET.Element, art: str) -> list[str]:
    """Alle Texte einer Rubrik-Art (z. B. 'inclusion') eines Elements."""
    return [_text(lab) for r in el.findall("Rubric") if r.get("kind") == art
            for lab in r.findall("Label")]


def _titel(el: ET.Element) -> str:
    """Langer Titel, falls vorhanden (z. B. 'Schenkelhalsfraktur: Intrakapsulär'), sonst der kurze."""
    lang = _rubriken(el, "preferredLong")
    return lang[0] if lang else _rubriken(el, "preferred")[0]


def systematik_lesen() -> pd.DataFrame:
    """Liest die ClaML-Systematik und gibt eine Zeile je Klasse zurück (inkl. Modifier-Kombinationen)."""
    with zipfile.ZipFile(config.SYSTEMATIK_ZIP) as z:
        root = ET.fromstring(z.read(config.SYSTEMATIK_XML))

    # Modifier: Code → Liste der Unterklassen; (Modifier, Unterklasse) → Element
    modifier = {m.get("code"): [s.get("code") for s in m.findall("SubClass")]
                for m in root.findall("Modifier")}
    modklassen = {(mc.get("modifier"), mc.get("code")): mc for mc in root.findall("ModifierClass")}

    zeilen = []
    for c in root.findall("Class"):
        meta = {m.get("name"): m.get("value") for m in c.findall("Meta")}
        oben = c.find("SuperClass")
        zeile = {
            "code": c.get("code"),
            "art": ART[c.get("kind")],
            "oberklasse": oben.get("code") if oben is not None else None,
            "titel": _titel(c),
            "inklusiva": _rubriken(c, "inclusion"),
            "exklusiva": _rubriken(c, "exclusion"),
            "hinweise": _rubriken(c, "coding-hint") + _rubriken(c, "note"),
            "usage": c.get("usage"),             # dagger (†), aster (*), optional (!) oder leer
            "para295": meta.get("Para295"),      # Zulassung ambulant (P = als Primärkode)
            "para301": meta.get("Para301"),      # Zulassung stationär
            "aus_modifier": False,
            "endstaendig": not c.findall("SubClass") and not c.findall("ModifiedBy"),
        }
        zeilen.append(zeile)

        # Modifier-Ketten ausmultiplizieren (höchstens zwei: 4. und 5. Stelle)
        kette = []
        for mb in c.findall("ModifiedBy"):
            gueltig = [v.get("code") for v in mb.findall("ValidModifierClass")]
            kette.append((mb.get("code"), modifier[mb.get("code")] if mb.get("all") != "false" else gueltig))
        zeilen += _erweitern(zeile, kette, modklassen, vorher=set())

    return pd.DataFrame(zeilen)


def _erweitern(eltern: dict, kette: list, modklassen: dict, vorher: set) -> list[dict]:
    """Erzeugt rekursiv die Klassen, die aus Kategorie + Modifier entstehen."""
    if not kette:
        return []
    (mod, unterklassen), rest = kette[0], kette[1:]
    neu = []
    for uk in unterklassen:
        mc = modklassen[(mod, uk)]
        ausgeschlossen = {tuple(m.get("value").split()) for m in mc.findall("Meta")
                          if m.get("name") == "excludeOnPrecedingModifier"}
        if ausgeschlossen & vorher:
            continue
        kind = dict(eltern,
                    code=eltern["code"] + uk,
                    oberklasse=eltern["code"],
                    titel=f"{eltern['titel']}: {_titel(mc)}",
                    inklusiva=_rubriken(mc, "inclusion"),
                    exklusiva=_rubriken(mc, "exclusion"),
                    hinweise=_rubriken(mc, "coding-hint") + _rubriken(mc, "note"),
                    aus_modifier=True)
        nachfolger = _erweitern(kind, rest, modklassen, vorher | {(mod, uk)})
        kind["endstaendig"] = not nachfolger
        # Für Modifier-Codes enthält die XML keine Zulassung (die Eltern-Klasse hat „V“, weil sie
        # selbst nicht kodierbar ist). Bei allen ausgeschriebenen Codes folgt sie eindeutig aus usage.
        zulassung = ZULASSUNG[kind["usage"]] if kind["endstaendig"] else "V"
        kind["para295"] = kind["para301"] = zulassung
        neu += [kind] + nachfolger
    return neu


def hierarchie_ergaenzen(df: pd.DataFrame) -> pd.DataFrame:
    """Ergänzt je Klasse Kapitel, Gruppe (die engste) und Dreisteller."""
    oben = {c: o for c, o in zip(df["code"], df["oberklasse"]) if isinstance(o, str)}  # Kapitel: keine
    art = dict(zip(df["code"], df["art"]))

    def vorfahren(code):
        while code is not None:
            yield code
            code = oben.get(code)

    df["kapitel"] = [next(a for a in vorfahren(c) if art[a] == "Kapitel") for c in df["code"]]
    df["gruppe"] = [next((a for a in vorfahren(c) if art[a] == "Gruppe"), None) for c in df["code"]]
    df["dreisteller"] = [c[:3] if a == "Kategorie" else None for c, a in zip(df["code"], df["art"])]
    df["ebene"] = [sum(1 for _ in vorfahren(c)) for c in df["code"]]
    return df


def alphabet_lesen() -> pd.DataFrame:
    """Liest das Alphabetische Verzeichnis (EDV-Fassung, 8 Felder mit '|')."""
    spalten = ["kodierart", "nr", "im_buch", "kode1", "stern", "zusatz", "kode2", "text"]
    with zipfile.ZipFile(config.ALPHABET_ZIP) as z:
        zeilen = z.read(config.ALPHABET_TXT).decode("utf-8-sig").splitlines()
    df = pd.DataFrame([z.split("|", 7) for z in zeilen if z.strip()], columns=spalten)
    df = df.replace("", None)
    df["kodierart"] = df["kodierart"].astype(int)   # 0 = nur Verweis, 1 = ein Primärkode, … (siehe Liesmich)
    df["nr"] = df["nr"].astype(int)
    df["im_buch"] = df["im_buch"] == "1"
    # Primärkode ohne Kreuz (+), so wie er in der Systematik steht
    df["kode"] = df["kode1"].str.rstrip("+")
    return df


def bauen() -> None:
    klassen = hierarchie_ergaenzen(systematik_lesen())
    alphabet = alphabet_lesen()

    config.INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    # Nur die eigenen Tabellen ersetzen: spätere Schritte (Testfälle, teure KI-Ergebnisse)
    # liegen in derselben Datenbank und sollen ein erneutes Einlesen überstehen.
    with duckdb.connect(str(config.DB_PATH)) as con:
        con.execute("CREATE OR REPLACE TABLE klassen AS SELECT * FROM klassen")
        con.execute("CREATE OR REPLACE TABLE alphabet AS SELECT * FROM alphabet")
        con.execute("""
            CREATE OR REPLACE VIEW kodes AS
            SELECT code, titel, dreisteller, gruppe, kapitel, inklusiva, exklusiva, hinweise,
                   usage, para295, para301, aus_modifier
            FROM klassen WHERE endstaendig AND art = 'Kategorie'
        """)
    print(f"{config.DB_PATH.relative_to(config.ROOT)} geschrieben "
          f"({config.DB_PATH.stat().st_size / 1e6:.1f} MB)")
    pruefen()


def pruefen() -> None:
    """Plausibilitätsprüfungen: Mengen, Beispiele und Abgleich Alphabet ↔ Systematik."""
    with duckdb.connect(str(config.DB_PATH), read_only=True) as con:
        q = lambda sql: con.execute(sql).fetchall()
        print("Klassen je Art:", q("SELECT art, count(*) FROM klassen GROUP BY art ORDER BY 2"))
        print("Kodierbare Codes:", q("SELECT count(*), count(*) FILTER (aus_modifier) FROM kodes")[0],
              "(gesamt, davon aus Modifiern)")
        print("Zulassung stationär (sollte kein V enthalten):",
              q("SELECT para301, count(*) FROM kodes GROUP BY 1 ORDER BY 2 DESC"))
        for code in ["E11.74", "E11.01", "M54.5", "S72.01", "J06.9"]:
            print(f"  {code}:", q(f"SELECT titel FROM kodes WHERE code = '{code}'"))
        # E11.7 ist nur Zwischenstufe; E11.00 und E11.70 schließen die Modifier-Regeln aus
        print("Nicht kodierbar (sollte leer sein):", q("SELECT code FROM kodes WHERE code IN ('E11.00','E11.70','E11.7')"))
        print("Alphabet:", q("SELECT count(*), count(kode) FROM alphabet")[0], "(Einträge, davon mit Code)")
        # Jeder Code im Alphabet (Primär-, Stern-, Zusatzkode) sollte kodierbar in der Systematik stehen
        fehlt = q("""
            WITH a AS (
                SELECT unnest([kode1, stern, zusatz, kode2]) AS roh FROM alphabet
            )
            SELECT rtrim(roh, '+*!') AS c, count(*) n FROM a
            LEFT JOIN kodes k ON k.code = rtrim(roh, '+*!')
            WHERE roh IS NOT NULL AND k.code IS NULL
            GROUP BY 1 ORDER BY 2 DESC
        """)
        print(f"Alphabet-Codes ohne kodierbaren Code in der Systematik: {len(fehlt)} verschiedene,",
              f"{sum(n for _, n in fehlt)} Einträge; häufigste: {fehlt[:10]}")


if __name__ == "__main__":
    bauen()

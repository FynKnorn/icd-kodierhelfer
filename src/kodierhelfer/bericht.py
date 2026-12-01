"""Kurzbericht für Leser ohne den Code: A4-Seiten in HTML und CSS, von Chrome auf der Windows-Seite
als PDF gedruckt (wie die übrigen Berichte der Reihen „Leipzig in Daten“ und „Gesundheit in Daten“).

Roter Faden: ein bewusst kleiner Versuch mit einem kostenlosen Modell → was ICD-Codes sind und wie
getestet wurde → vier Wege zum Code → Selbsteinschätzung und Ampel → Fehlerarten → was als Grundlage
entstanden ist und wie es sich ausbauen lässt → Technik. Alle Zahlen kommen aus denselben Tabellen
wie das Dashboard (Testteil). Diagramme sind HTML wie im Dashboard. Nach dem Drucken meldet eine
Prüfung jede Seite, deren Text in die Fußzeile läuft.

    python -m kodierhelfer.bericht "/mnt/c/Users/PC/Desktop/Projekte/ICD-Kodierhelfer/ICD-Kodierhelfer_2026-12.pdf"
"""

import argparse
import base64
import html
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import duckdb

from kodierhelfer import config
from kodierhelfer.dashboard import daten_sammeln

CHROME = "/mnt/c/Program Files/Google/Chrome/Application/chrome.exe"
CHROME_PROFILE = r"C:\Users\PC\AppData\Local\Temp\kodierhelfer-bericht-chrome"  # getrennt vom offenen Chrome
FONTS = Path(__file__).with_name("fonts")
SIGNET = Path(__file__).with_name("signet.png")   # Zeichen der Reihe (aus dem Krankenhaus-Projekt)
TITEL = "Ein KI-Kodierhelfer für die ICD-10-GM 2026 im Test"
UNTERTITEL = ("Wie oft ein kleines, kostenloses Sprachmodell auf dem Laptop den richtigen Diagnoseschlüssel "
              "findet, wann ein Mensch genauer hinsehen sollte und worauf sich aufbauen lässt")
AUTOR, AUSGABE = "Fyn Knorn", "Dezember 2026"
REIHE, REIHE_NR = "Gesundheit in Daten", 2
REPO = "github.com/FynKnorn/icd-kodierhelfer"
DASHBOARD = "fynknorn.de/kodierhelfer/dashboard/"
BEISPIELE = ["h14", "h25", "h51", "h37", "h41", "h13", "h58"]   # handgeschriebene Fälle für die Tabelle

KAPITEL = [
    ("kurz", "Überblick", "Ergebnisse im Überblick", "vier Befunde auf einer Seite"),
    ("frage", "Überblick", "Frage, Katalog und Testfälle", "was ICD-Codes sind und wie getestet wurde"),
    ("wege", "Ergebnisse", "Vier Wege zum Code", "Suche, KI allein und KI mit Suche im Vergleich"),
    ("ampel", "Ergebnisse", "Selbsteinschätzung und Ampel", "wann ein Mensch genauer hinsehen sollte"),
    ("fehler", "Ergebnisse", "Woran es scheitert", "Fehlerarten und Beispiele"),
    ("ausbau", "Einordnung", "Grundlage und Ausbau", "was der Versuch liefert und wie es weitergeht"),
    ("technik", "Einordnung", "Technik, Daten und Dashboard", "Rechenweg, Befehle, Quellen"),
]
TEIL_NR = {teil: str(i + 1) for i, teil in enumerate(dict.fromkeys(t for _, t, *_ in KAPITEL))}

UEBERLAUF = """<script>
addEventListener("load", () => {
  for (const page of document.querySelectorAll(".page")) {
    const end = page.querySelector("footer, .by");
    const foot = end ? end.getBoundingClientRect().top : page.getBoundingClientRect().bottom;
    let bottom = 0;
    for (const el of page.children)
      if (el !== end && getComputedStyle(el).position !== "absolute") bottom = Math.max(bottom, el.getBoundingClientRect().bottom);
    if (bottom > foot - 4) page.dataset.overflow = Math.round((bottom - foot + 4) / 3.78);
  }
});
</script>"""

CSS = """
@font-face { font-family: Inter; font-weight: 400; src: url(data:font/ttf;base64,{400}); }
@font-face { font-family: Inter; font-weight: 600; src: url(data:font/ttf;base64,{600}); }
@font-face { font-family: Inter; font-weight: 700; src: url(data:font/ttf;base64,{700}); }
:root { --ink: #0b0b0b; --secondary: #52514e; --muted: #898781; --line: #e8e7e1;
        --tile: #f6f5f2; --akzent: #0079a8; --cyan: #00a1da; --orange: #b3471b;
        --grau: #c2c0b8; --gruen: #1f9d55; --gelb: #e0a100; --rot: #d9534f; --hellcyan: #9ed8ee; --lachs: #f0a27a; }
@page { size: A4; margin: 0; }
* { box-sizing: border-box; }
html, body { margin: 0; }
body { font: 400 9pt/1.5 Inter, sans-serif; color: var(--ink); background: #dcdad3;
       -webkit-print-color-adjust: exact; print-color-adjust: exact; font-feature-settings: "cv11" 1; }
@media screen { .page { margin: 6mm auto; box-shadow: 0 1mm 4mm rgba(0,0,0,.12); } }
.page { width: 210mm; height: 297mm; padding: 13mm 16mm 0; position: relative;
        overflow: hidden; background: #fff; break-after: page; }
.kicker { display: flex; gap: 2.2mm; font: 600 8.4pt Inter; letter-spacing: .1em;
          text-transform: uppercase; color: var(--akzent); }
.kicker .right { margin-left: auto; font-weight: 400; opacity: .7; }
h1 { font: 700 20pt/1.12 Inter; letter-spacing: -.025em; margin: 4.5mm 0 3mm; }
h2 { font: 600 11pt/1.3 Inter; margin: 0 0 2mm; }
h3 { font: 600 8pt/1.3 Inter; letter-spacing: .06em; text-transform: uppercase;
     color: var(--secondary); margin: 0 0 1.8mm; }
p { margin: 0 0 2.6mm; }
p, li, td, .tile span { text-wrap: pretty; }
h1, h2, .lead { text-wrap: balance; }
.lead { font-size: 10pt; line-height: 1.6; color: var(--secondary); margin: 0 0 4mm; }
.unter { font-size: 12pt; line-height: 1.38; color: var(--secondary); margin: -1mm 0 3mm; text-wrap: balance; }
.how { font-size: 8.4pt; line-height: 1.55; color: var(--secondary); margin: 0; }
.tiles { display: grid; gap: 3mm; margin: 4mm 0; }
.tile { background: var(--tile); border-radius: 2.5mm; padding: 2.6mm 3.6mm 2.4mm; }
.tile b { display: block; font: 600 14pt/1.15 Inter; letter-spacing: -.01em; }
.tile b.ki { color: var(--akzent); }
.tile span { display: block; font-size: 7.4pt; line-height: 1.35; color: var(--secondary); margin-top: 1mm; }
.cols { column-count: 2; column-gap: 8mm; margin-top: 4mm; font-size: 8.6pt; line-height: 1.62; }
.cols > * { break-inside: avoid; }
.cols h3 { break-after: avoid; margin-top: 3.5mm; }
.cols > h3:first-child { margin-top: 0; }
.text { font-size: 8.8pt; line-height: 1.62; }
ul { margin: 0 0 2.6mm; padding-left: 4mm; }
li { margin-bottom: 1.6mm; }
table { width: 100%; border-collapse: collapse; margin: 2mm 0 4mm; font-size: 8pt; }
th { font: 600 6.5pt/1.3 Inter; letter-spacing: .05em; text-transform: uppercase;
     color: var(--muted); text-align: left; padding: 0 1.5mm 1.5mm; vertical-align: bottom; }
td { padding: 1.8mm 1.5mm 1.7mm; border-top: .25mm solid var(--line); vertical-align: top; line-height: 1.4; }
td small { display: block; color: var(--secondary); font-size: 7pt; line-height: 1.35; margin-top: .4mm; }
td b { font-weight: 600; }
.url { white-space: nowrap; }
a { color: var(--akzent); text-decoration: none; }
.note { background: var(--tile); border-radius: 2.5mm; padding: 3mm 4mm; font-size: 8.4pt;
        line-height: 1.58; margin: 3mm 0; }
.note b { font-weight: 600; }
footer { position: absolute; left: 16mm; right: 16mm; bottom: 8mm; display: flex;
         justify-content: space-between; font-size: 6.8pt; color: var(--muted);
         border-top: .25mm solid var(--line); padding-top: 2mm; }
code { font: 500 7.6pt "Cascadia Mono", Consolas, monospace; background: var(--tile);
       padding: 0 1mm; border-radius: 1mm; }
pre.befehle { font: 500 7.4pt/1.65 "Cascadia Mono", Consolas, monospace; background: var(--tile);
              border-radius: 2.5mm; padding: 3mm 4mm; margin: 2mm 0 4mm; white-space: pre; }
pre.befehle i { font-style: normal; color: var(--muted); }
.cover { padding: 0; }
.cover .bild { height: 150mm; position: relative; overflow: hidden; background: #fbfaf8; }
.cover .nennung { position: absolute; right: 4mm; bottom: 2.5mm; font-size: 6pt; color: var(--muted); }
.cover .balken { height: 2.2mm; background: var(--cyan); }
.cover .text { padding: 11mm 18mm 0; }
.cover .reihe { display: flex; align-items: center; gap: 3mm; font: 600 8.4pt Inter; letter-spacing: .1em;
                text-transform: uppercase; color: var(--akzent); margin-bottom: 9mm; }
.cover .reihe img { height: 10mm; }
.cover .reihe small { font: 400 8.4pt Inter; letter-spacing: .1em; opacity: .75; }
.cover h1 { font: 700 27pt/1.1 Inter; letter-spacing: -.025em; margin: 0 0 4.5mm; }
.cover .subtitle { font-size: 12pt; line-height: 1.45; color: var(--secondary); max-width: 165mm; margin: 0; }
.cover .autor { margin-top: 6mm; font-size: 10pt; color: var(--secondary); }
.cover .autor b { color: var(--ink); font-weight: 600; }
.wand { position: absolute; inset: -2mm -3mm; display: grid; grid-template-columns: repeat(19, 1fr);
        align-content: center; gap: 1.2mm 1mm; font: 600 7.6pt/1 Inter; font-variant-numeric: tabular-nums; }
.wand span { color: #cfccc4; text-align: center; padding: 1.1mm 0; border-radius: 1mm; }
.wand .fam { color: var(--akzent); background: #e6f4fa; }
.wand .ziel { color: #fff; background: var(--cyan); font-weight: 700; position: relative; z-index: 2;
              box-shadow: 0 0 0 .8mm var(--cyan), 0 .8mm 3mm rgba(0,121,168,.4); }
.wand-blende { position: absolute; inset: 0; background: radial-gradient(ellipse at 50% 50%, rgba(251,250,248,0) 35%, #fbfaf8 92%); }
.meta { position: absolute; left: 18mm; right: 18mm; bottom: 14mm; display: grid;
        grid-template-columns: 1.3fr 1fr 1fr; gap: 6mm; font-size: 7.6pt; line-height: 1.5;
        color: var(--secondary); border-top: .3mm solid var(--ink); padding-top: 3mm; }
.meta b, .impressum b { display: block; font: 600 6.6pt Inter; letter-spacing: .06em; text-transform: uppercase;
          color: var(--muted); margin-bottom: .6mm; }
.impressum { display: grid; grid-template-columns: 1fr 1fr; gap: 4mm 8mm; border-top: .3mm solid var(--ink);
             padding-top: 4mm; font-size: 7.8pt; line-height: 1.55; color: var(--secondary); }
.impressum p { margin: 0; }
.toc .entry { display: grid; grid-template-columns: 11mm 1fr; padding: 1.4mm 0 1.2mm;
              border-top: .25mm solid var(--line); line-height: 1.35; }
.toc h3 { margin: 4mm 0 1.2mm; }
.toc .p { font: 600 9pt/1.35 Inter; color: var(--muted); font-variant-numeric: tabular-nums; }
.toc .name { font-size: 9.6pt; font-weight: 600; }
.toc .what { display: block; color: var(--secondary); font-size: 7.9pt; font-weight: 400; margin-top: .4mm; }
.finding { display: grid; grid-template-columns: 40mm 1fr; gap: 6mm; padding: 3.8mm 0 3.6mm;
           border-top: .25mm solid var(--line); break-inside: avoid; }
.finding .big { font: 600 16pt/1.1 Inter; letter-spacing: -.01em; }
.finding .big span { display: block; font: 400 7.2pt/1.35 Inter; color: var(--secondary); margin-top: 1.2mm; }
.finding h2 { font-size: 10.5pt; margin: 0 0 1mm; }
.finding p { margin: 0; font-size: 8.6pt; line-height: 1.6; color: var(--secondary); }
.effekte { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 3.4mm; margin: 4mm 0; }
.effekt { background: var(--tile); border-radius: 2.5mm; padding: 3.4mm 3.8mm 3.6mm; border-left: 1mm solid var(--cyan);
          font-size: 8pt; line-height: 1.55; color: var(--secondary); }
.effekt h2 { font-size: 9.8pt; margin: 0 0 1.2mm; color: var(--ink); }
.effekt p { margin: 0; }
/* Diagramme */
.gruppen { display: grid; grid-template-columns: 1fr 1fr; gap: 4mm 8mm; margin: 4mm 0 2mm; }
.gruppe h3 { margin-bottom: 2.4mm; }
.bz { display: grid; grid-template-columns: 30mm 1fr 10mm; align-items: center; gap: 2.4mm; font-size: 7.6pt;
      line-height: 1.25; margin-bottom: 2mm; }
.bz.ki { font-weight: 600; }
.bz .wert { text-align: right; font-weight: 600; font-variant-numeric: tabular-nums; }
.bahn { position: relative; height: 3.4mm; background: var(--tile); border-radius: 9mm; }
.bahn .fuell { position: absolute; left: 0; top: 0; bottom: 0; border-radius: 9mm; background: var(--grau); }
.bz.ki .bahn .fuell { background: var(--cyan); }
.bahn .ci { position: absolute; top: 50%; height: .45mm; background: var(--ink); opacity: .6; translate: 0 -50%; }
.bahn .ci::before, .bahn .ci::after { content: ""; position: absolute; top: -.9mm; height: 2.2mm; border-left: .45mm solid var(--ink); }
.bahn .ci::before { left: 0; } .bahn .ci::after { right: 0; }
.achse { display: grid; grid-template-columns: 30mm 1fr 10mm; gap: 2.4mm; font-size: 6.4pt; color: var(--muted); }
.achse div { display: flex; justify-content: space-between; }
.fluss { display: grid; grid-template-columns: 1fr 5mm 1fr 5mm 1fr 5mm .8fr; align-items: center; margin: 4mm 0 3mm; }
.fluss .schritt { background: var(--tile); border-radius: 2.5mm; padding: 2.6mm 3mm; font-size: 7.6pt; line-height: 1.4;
                  color: var(--secondary); min-height: 17mm; }
.fluss .schritt b { display: block; color: var(--ink); font-size: 8.6pt; margin-bottom: .6mm; }
.fluss .schritt.ki { background: #e6f4fa; }
.fluss .schritt.ziel { background: var(--cyan); color: #fff; }
.fluss .schritt.ziel b { color: #fff; font-size: 13pt; }
.fluss i { text-align: center; color: var(--muted); font-style: normal; font-size: 11pt; }
.stapel { display: flex; height: 6mm; border-radius: 1.5mm; overflow: hidden; margin: 1mm 0 2.6mm; }
.stapel i { display: block; height: 100%; }
.legende { display: grid; gap: 1.4mm; font-size: 7.6pt; }
.legende div { display: grid; grid-template-columns: 3mm 1fr auto; gap: 2mm; align-items: center; color: var(--secondary); }
.legende i { width: 2.6mm; height: 2.6mm; border-radius: .6mm; }
.legende b { font-weight: 600; color: var(--ink); font-variant-numeric: tabular-nums; }
.ampelbox { display: grid; grid-template-columns: 4mm 1fr; gap: 2.4mm; background: var(--tile); border-radius: 2.5mm;
         padding: 2.6mm 3.2mm; font-size: 7.8pt; line-height: 1.45; color: var(--secondary); margin-bottom: 2.4mm; }
.ampelbox .punkt { width: 3.4mm; height: 3.4mm; border-radius: 50%; margin-top: .6mm; }
.ampelbox b.gross { display: block; font: 600 14pt/1.15 Inter; color: var(--ink); }
"""


def de(x: float, n: int = 0) -> str:
    return f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pz(x: float) -> str:
    return f"{round(100 * x)} %"


def pwert(p: float) -> str:
    return "p < 0,001" if p < 0.001 else f"p = {de(p, 3).rstrip('0').rstrip(',')}"


class Fakten:
    """Alle Zahlen des Berichts an einer Stelle (Testteil, wie im Dashboard)."""

    def __init__(self):
        with duckdb.connect(str(config.DB_PATH), read_only=True) as con:
            self.d = daten_sammeln(con)
            q = lambda sql: con.execute(sql).fetchone()
            self.n_kodes, self.n_modifier = q("SELECT count(*), count(*) FILTER (aus_modifier) FROM kodes")
            self.n_alphabet, self.n_alphabet_code = q("SELECT count(*), count(kode) FROM alphabet")
            self.n_dev = q("SELECT count(*) FROM testfaelle WHERE split = 'dev'")[0]
            self.dev_ampel = dict(con.execute("""
                SELECT e.code = e.kandidaten[1], avg((e.code = t.code)::INT) FROM ergebnisse e JOIN testfaelle t USING (id)
                WHERE e.variante = 'mit_suche/gemma3:4b' AND t.split = 'dev' AND NOT e.unsicher GROUP BY 1""").fetchall())
            codes = [c for (c,) in con.execute("SELECT code FROM kodes ORDER BY code").fetchall()]
        self.a, self.h = self.d["quellen"]["alphabet"], self.d["quellen"]["hand"]
        self.faelle = {c["id"]: c for c in self.d["faelle"]}
        mitte = codes.index("E11.74")
        self.wand = codes[mitte - 9 * 19 - 9: mitte + 9 * 19 + 10]   # 19 Spalten × 19 Zeilen, E11.74 in der Mitte

    def v(self, quelle: dict, name: str) -> dict:
        return next(v for v in quelle["varianten"] if v["name"] == name)


def _schrift_css() -> str:
    css = CSS
    for gewicht in (400, 600, 700):
        css = css.replace("{%d}" % gewicht, base64.b64encode((FONTS / f"Inter-{gewicht}.ttf").read_bytes()).decode())
    return css


def _kacheln(eintraege: list) -> str:
    zellen = "".join(f'<div class=tile><b{" class=ki" if ki else ""}>{w}</b><span>{t}</span></div>'
                     for w, t, ki in eintraege)
    return f'<div class="tiles" style="grid-template-columns: repeat({len(eintraege)}, 1fr)">{zellen}</div>'


def _rahmen(klasse: str, links: str, rechts: str, inhalt: str, nr: int, bei: dict) -> str:
    return (f'<section class="page {klasse}"><div class="kicker"><span>{links}</span>'
            f'<span class="right">{rechts}</span></div>{inhalt}'
            f"<footer><span>{TITEL} · {AUTOR}</span><span>{nr} / {bei['gesamt']}</span></footer></section>")


def _seite(key: str, inhalt: str, bei: dict) -> str:
    teil, name = next((teil, name) for k, teil, name, *_ in KAPITEL if k == key)
    return _rahmen(key, f"{TEIL_NR[teil]} · {teil}", "", f"<h1>{name}</h1>{inhalt}", bei[key], bei)


def _balken(quelle: dict, feld: str) -> str:
    lo, hi = ("lo", "hi") if feld == "top1" else ("d3lo", "d3hi")
    zeilen = "".join(
        f'<div class="bz{" ki" if v["ki"] else ""}"><span>{v["name"]}</span><div class="bahn">'
        f'<i class="fuell" style="width:{100 * v[feld]}%"></i>'
        f'<i class="ci" style="left:{100 * v[lo]}%;width:{100 * (v[hi] - v[lo])}%"></i></div>'
        f'<span class="wert">{pz(v[feld])}</span></div>' for v in quelle["varianten"])
    return zeilen + '<div class="achse"><span></span><div><span>0 %</span><span>50 %</span><span>100 %</span></div><span></span></div>'


FEHLER = [
    ("richtig", "Richtig", "var(--cyan)"),
    ("richtige Gruppe, falsche Endstelle", "Richtige Gruppe, falsche Endstelle", "var(--hellcyan)"),
    ("falsch gewählt (andere Gruppe)", "Falsch gewählt, obwohl die Suche passende Codes lieferte", "var(--lachs)"),
    ("richtiger Code nicht unter den Kandidaten", "Richtiger Code nicht unter den 20 Suchtreffern", "var(--grau)"),
    ("keine Diagnose, aber Code erfunden", "Keine Diagnose, trotzdem einen Code vergeben", "var(--rot)"),
]


def _stapel(quelle: dict) -> str:
    f = quelle["fehler"]
    summe = sum(f.values())
    da = [(k, n, c) for k, n, c in FEHLER if f.get(k)]
    return ('<div class="stapel">' + "".join(f'<i style="width:{100 * f[k] / summe}%;background:{c}"></i>' for k, _, c in da)
            + '</div><div class="legende">' + "".join(f'<div><i style="background:{c}"></i><span>{n}</span><b>{f[k]}</b></div>'
                                                      for k, n, c in da) + "</div>")


# ---------------------------------------------------------------- Seiten
def deckblatt(f: Fakten, bei: dict) -> str:
    zellen = "".join(f'<span class="{"ziel" if c == "E11.74" else "fam" if c.startswith("E11.7") else ""}">{c}</span>'
                     for c in f.wand)
    signet = base64.b64encode(SIGNET.read_bytes()).decode()
    return f"""<section class="page cover">
  <div class="bild"><div class="wand">{zellen}</div><div class="wand-blende"></div>
    <div class="nennung">Ausschnitt aus den {de(f.n_kodes)} kodierbaren Codes der ICD-10-GM 2026, hervorgehoben E11.74
    (Typ-2-Diabetes mit diabetischem Fußsyndrom) · eigene Darstellung</div></div>
  <div class="balken"></div>
  <div class="text">
    <div class="reihe"><img src="data:image/png;base64,{signet}"><span>{REIHE} <small>· Nr. {REIHE_NR}</small></span></div>
    <h1>Ein KI-Kodierhelfer für die<br>ICD-10-GM 2026 im Test</h1>
    <p class="subtitle">{UNTERTITEL}</p>
    <div class="autor"><b>{AUTOR}</b> · Master Data Science, Universität Leipzig</div>
  </div>
  <div class="meta"><div><b>Ausgabe</b>{AUSGABE}</div>
    <div><b>Daten</b>ICD-10-GM 2026 (BfArM)</div>
    <div><b>Projekt</b>unabhängiges Studienprojekt</div></div>
</section>"""


def inhalt_seite(f: Fakten, bei: dict) -> str:
    teile = list(dict.fromkeys(teil for _, teil, *_ in KAPITEL))
    fluss = "".join(f"<h3>{TEIL_NR[teil]} {teil}</h3>" + "".join(
        f'<div class="entry"><span class="p">{bei[key]}</span><span class="name">{name}'
        f'<span class="what">{was}</span></span></div>' for key, t, name, was in KAPITEL if t == teil)
        for teil in teile)
    return _rahmen("inhalt", REIHE, "Bericht", f"""
  <h1>Inhalt</h1>
  <div class="toc">{fluss}</div>
  <div class="impressum" style="position: absolute; left: 16mm; right: 16mm; bottom: 20mm">
    <p><b>Über diesen Bericht</b>Ein unabhängiges Studienprojekt im Master Data Science an der Universität
    Leipzig, nicht im Auftrag einer Klinik, Krankenkasse oder Behörde. Ein Prototyp, kein Medizinprodukt.
    Bewertungen und mögliche Fehler liegen beim Autor.</p>
    <p><b>Daten</b>ICD-10-GM 2026, Systematisches und Alphabetisches Verzeichnis, herausgegeben vom BfArM im
    Auftrag des BMG. Codes und Titel unverändert; die vollständige Quellenangabe steht auf
    Seite {bei["technik"]}. Keine Patientendaten.</p>
    <p><b>Stand</b>Version 2026 der ICD-10-GM, Testläufe im Dezember 2026.</p>
    <p><b>Code und Dashboard</b>{REPO}<br>{DASHBOARD}</p>
    <p style="grid-column: 1 / -1"><b>Titelbild und Signet</b>Ausschnitt aus den kodierbaren Codes der
    ICD-10-GM 2026, eigene Darstellung. Signet der Reihe mit den Kreisgrenzen © GeoBasis-DE / BKG (2025),
    dl-de/by-2-0.</p>
    <p style="grid-column: 1 / -1"><b>Zitiervorschlag</b>Knorn, F. (2026): {TITEL}. {UNTERTITEL}.
    Bericht, Leipzig.</p>
  </div>""", 2, bei)


def kurz_seite(f: Fakten, bei: dict) -> str:
    a, h = f.a, f.h
    ka, kh = f.v(a, "KI mit Suche"), f.v(h, "KI mit Suche")
    sa = f.v(a, "Suche nach Buchstabengruppen")

    def befund(gross, unter, titel, text):
        return (f'<div class="finding"><div class="big">{gross}<span>{unter}</span></div>'
                f"<div><h2>{titel}</h2><p>{text}</p></div></div>")
    return _seite("kurz", f"""
  <p class="unter">Schon ein kleines, kostenloses Modell macht die Suche im Katalog besser, und das Gerüst
  ist bereit für mehr</p>
  <p class="lead">Ein Sprachmodell, das nur auf einem Laptop läuft, soll zu Diagnosen in Alltagssprache den
  passenden Code der ICD-10-GM 2026 vorschlagen. Das Modell ist bewusst klein und kostenlos gewählt; es ist ein
  erster Versuch. Gemessen wird an {a["n"] + h["n"]} Testfällen mit bekannter Lösung.</p>
  {befund(f"{pz(ka['top1'])} und {pz(kh['top1'])}", "richtiger Code mit KI und Suche (Alphabet-Einträge und handgeschriebene Zeilen)",
          "Mit Suche hilft schon ein kleines Modell",
          f"Eine Textsuche liefert die 20 besten Codes aus dem Katalog, das Modell wählt daraus. Das trifft öfter "
          f"als die Suche allein ({pz(sa['top1'])}), bei handgeschriebenen Zeilen um {round(100 * (kh['top1'] - f.v(h, 'Suche nach Buchstabengruppen')['top1']))} "
          f"Prozentpunkte. Der Unterschied ist statistisch belastbar, und die Krankheitsgruppe stimmt in "
          f"{pz(ka['d3'])} und {pz(kh['d3'])} der Fälle (Seite {bei['wege']}).")}
  {befund(pz(f.v(a, "KI allein")["top1"]), "richtiger Code, wenn das Modell ohne Suche antwortet",
          "Allein kennt das kleine Modell kaum Codes",
          "Ohne den Katalog rät es fast immer daneben. Die Suche im amtlichen Katalog ist deshalb der "
          "wichtigste Baustein, das Modell ergänzt Sprachverständnis. Ein großes Modell bringt mehr Fachwissen "
          f"mit, und genau dafür ist das Gerüst gebaut (Seite {bei['ausbau']}).")}
  {befund(f"{pz(a['sicherheit']['mittel'])} → {pz(a['sicherheit']['treffer'])}", "angegebene Sicherheit und tatsächliche Trefferquote",
          "Der Selbsteinschätzung ist nicht zu trauen, eine Ampel hilft",
          f"Das Modell hält sich fast immer für sicher und sagt nie „unsicher“. Übernimmt es aber den ersten "
          f"Suchtreffer, stimmt der Code in {pz(a['ampel']['grün']['treffer'])} der Fälle, weicht es davon ab, nur in "
          f"{pz(a['ampel']['gelb']['treffer'])}. Diese einfache Ampel zeigt, wann ein Mensch genauer hinsehen sollte "
          f"(Seite {bei['ampel']}).")}
  {befund(f"{a['n'] + h['n']}", "Testfälle mit bekannter Lösung, dazu ein Gerüst aus Suche und Bewertung",
          "Die Grundlage trägt auch ein stärkeres Modell",
          "Katalog, Testfälle, Suche und Bewertung sind so gebaut, dass sich ein großes Cloud-Modell, ein zweiter "
          "Suchindex für Umgangssprache oder echte Diagnosetexte einsetzen und mit denselben Zahlen messen lassen. "
          f"Die Fehleranalyse zeigt, wo das am meisten bringt (Seite {bei['fehler']}).")}
  <div class="note" style="margin-top: 5mm"><b>Alles zum Nachschauen.</b> Im Dashboard {DASHBOARD} stehen alle
  Kennzahlen mit 95-%-Bereich und alle handgeschriebenen Testfälle mit der Antwort und Begründung der KI.</div>
  """, bei)


def frage_seite(f: Fakten, bei: dict) -> str:
    a, h = f.a, f.h
    return _seite("frage", f"""
  <p class="unter">Über {de(f.n_kodes // 1000 * 1000)} Codes, und den richtigen zu einer Zeile in Alltagssprache zu finden, ist Fachwissen</p>
  {_kacheln([(de(f.n_kodes), "kodierbare Codes in der ICD-10-GM 2026", False),
             (de(f.n_alphabet), "Einträge im Alphabetischen Verzeichnis", False),
             (f"{a['n'] + h['n']}", f"Testfälle, davon {a['n']} aus dem Alphabet und {h['n']} handgeschrieben", True),
             (f"{f.n_dev}", "Übungsfälle, nur zum Einstellen von Suche und Prompt", False)])}
  <div class="cols">
    <h3>Was ICD-Codes sind</h3>
    <p>Jede Diagnose im Krankenhaus bekommt einen Schlüssel aus der ICD-10-GM, der deutschen Fassung der
    Internationalen Klassifikation der Krankheiten. Daran hängen Abrechnung und Statistik. Die Codes bilden
    einen Baum von grob nach fein, etwa E11 für Typ-2-Diabetes und E11.74 für Typ-2-Diabetes mit diabetischem
    Fußsyndrom. In Kliniken übernehmen das eigene Kodierfachkräfte.</p>
    <h3>Der Katalog</h3>
    <p>Das Bundesinstitut für Arzneimittel und Medizinprodukte (BfArM) veröffentlicht den Katalog jedes Jahr neu.
    Die Version 2026 hat {de(f.n_kodes)} kodierbare Codes. Knapp ein Drittel davon ({de(f.n_modifier)}) steht nicht
    ausgeschrieben in der Datei, sondern entsteht erst aus Bausteinen für die vierte und fünfte Stelle. Das
    Einlesen setzt sie mitsamt ihren Regeln zusammen. Zur Probe findet sich jeder der {de(f.n_alphabet_code)} Codes
    aus dem Alphabetischen Verzeichnis danach im Katalog wieder.</p>
    <h3>Die Testfälle</h3>
    <p>Der erste Teil sind {a['n']} Einträge aus dem Alphabetischen Verzeichnis, die so nicht in der Systematik
    stehen, also Synonyme und andere Wortstellungen, je Kapitel 14 Stück. Der zweite Teil sind {h['n']} selbst
    geschriebene Zeilen, wie sie in Arztbriefen stehen könnten, mit Abkürzungen („HWI“), Tippfehlern und
    Umgangssprache. Dazu kommen sechs Zeilen ohne Diagnose, bei denen „unsicher“ die richtige Antwort wäre.</p>
    <h3>Übungsfälle und Testfälle getrennt</h3>
    <p>Weitere {f.n_dev} Alphabet-Einträge dienten nur zum Ausprobieren. Erst als Suche und Prompt feststanden,
    lief der Test, und danach wurde nichts mehr verändert. So können die Ergebnisse nicht auf die Testfälle
    hin geschönt sein.</p>
    <h3>Was gemessen wird</h3>
    <p>Ob der vorgeschlagene Code genau stimmt und ob wenigstens die ersten drei Stellen stimmen, also die
    Krankheitsgruppe. Dazu, wie sicher sich das Modell selbst ist und ob es „unsicher“ sagt, wenn eine Zeile
    keine Diagnose enthält.</p>
  </div>""", bei)


def wege_seite(f: Fakten, bei: dict) -> str:
    a, h = f.a, f.h
    bsp = f.faelle["h22"]
    return _seite("wege", f"""
  <p class="unter">Die Suche findet viel, das Modell wählt daraus besser aus, als die Suche es allein könnte</p>
  <div class="fluss">
    <div class="schritt"><b>Diagnosezeile</b>„{html.escape(bsp['text'])}“</div><i>→</i>
    <div class="schritt"><b>Textsuche im Katalog</b>die 20 Codes, deren Texte am besten passen</div><i>→</i>
    <div class="schritt ki"><b>Sprachmodell wählt</b>einen der 20 Codes mit Begründung oder sagt „unsicher“</div><i>→</i>
    <div class="schritt ziel"><b>{bsp['ki']}</b>Schenkelhalsfraktur, intrakapsulär</div>
  </div>
  <p class="how"><b>So liest man das Bild.</b> Jeder Balken zeigt den Anteil der Testfälle, bei denen der
  vorgeschlagene Code stimmt. Der schwarze Strich markiert den Bereich, in dem der wahre Wert mit 95 %
  Wahrscheinlichkeit liegt; bei den 53 handgeschriebenen Zeilen ist er breit. Grau sind die Vergleichswege,
  blau die KI mit Suche.</p>
  <div class="gruppen">
    <div class="gruppe"><h3>Voller Code · Alphabet ({a['n']})</h3>{_balken(a, 'top1')}</div>
    <div class="gruppe"><h3>Voller Code · handgeschrieben ({h['n']})</h3>{_balken(h, 'top1')}</div>
    <div class="gruppe"><h3>Krankheitsgruppe · Alphabet</h3>{_balken(a, 'd3')}</div>
    <div class="gruppe"><h3>Krankheitsgruppe · handgeschrieben</h3>{_balken(h, 'd3')}</div>
  </div>
  <div class="cols" style="margin-top: 3mm">
    <h3>Mehr als Zufall</h3>
    <p>Verglichen wird auf denselben Fällen. Bei den Alphabet-Einträgen lag {a['vergleich']['nur_ki']}-mal nur die KI
    richtig und {a['vergleich']['nur_suche']}-mal nur die Suche ({pwert(a['vergleich']['p'])}, McNemar-Test), bei den
    handgeschriebenen Zeilen {h['vergleich']['nur_ki']}-mal zu {h['vergleich']['nur_suche']}-mal ({pwert(h['vergleich']['p'])}).</p>
    <h3>Buchstaben statt Wörter</h3>
    <p>Die Suche zerlegt Texte in Gruppen aus drei Buchstaben. So findet sie „Fraktur des Schenkelhalses“ auch
    zu „Schenkelhalsfraktur“ und verzeiht Tippfehler. Nach ganzen Wörtern zu suchen, schneidet deutlich
    schlechter ab.</p>
    <h3>Weniger ist mehr</h3>
    <p>Ein erster Versuch ließ das Modell die Zeile vorher in Fachsprache umschreiben und damit zusätzlich
    suchen. An den Übungsfällen machte das die Kandidaten schlechter, also wurde es verworfen. Mit einem
    stärkeren Modell lohnt ein neuer Anlauf.</p>
  </div>""", bei)


def ampel_seite(f: Fakten, bei: dict) -> str:
    a, h = f.a, f.h

    def sicherheit(q):
        s = q["sicherheit"]
        return "".join(
            f'<div class="bz"><span>{n}</span><div class="bahn"><i class="fuell" style="width:{100 * w}%;background:{c}"></i></div>'
            f'<span class="wert">{pz(w)}</span></div>'
            for n, w, c in [("angegebene Sicherheit", s["mittel"], "var(--grau)"), ("tatsächlich richtig", s["treffer"], "var(--cyan)")])

    def ampel(q):
        g, y = q["ampel"]["grün"], q["ampel"]["gelb"]
        return (f'<div class="ampelbox"><span class="punkt" style="background:var(--gruen)"></span><div><b class="gross">{pz(g["treffer"])} richtig</b>'
                f'KI übernimmt den ersten Suchtreffer, {pz(g["anteil"])} der Fälle</div></div>'
                f'<div class="ampelbox"><span class="punkt" style="background:var(--gelb)"></span><div><b class="gross">{pz(y["treffer"])} richtig</b>'
                f'KI weicht vom ersten Suchtreffer ab, {pz(y["anteil"])} der Fälle</div></div>')
    return _seite("ampel", f"""
  <p class="unter">Das Modell hält sich fast immer für sicher; ob es dem ersten Suchtreffer folgt, sagt viel mehr</p>
  <p class="how"><b>So liest man das Bild.</b> Oben steht, wie sicher sich das Modell im Mittel nennt, und darunter,
  wie oft es tatsächlich richtig liegt. Bei einem ehrlichen Modell wären beide Balken gleich lang. Unten steht die
  Ampel und wie oft der Code bei Grün und bei Gelb stimmt.</p>
  <div class="gruppen">
    <div class="gruppe"><h3>Selbsteinschätzung · Alphabet</h3>{sicherheit(a)}</div>
    <div class="gruppe"><h3>Selbsteinschätzung · handgeschrieben</h3>{sicherheit(h)}</div>
    <div class="gruppe"><h3>Ampel · Alphabet</h3>{ampel(a)}</div>
    <div class="gruppe"><h3>Ampel · handgeschrieben</h3>{ampel(h)}</div>
  </div>
  <div class="cols">
    <h3>Immer sicher, nie unsicher</h3>
    <p>Bei {pz(a['sicherheit']['hoch'])} der Antworten nennt das Modell 90 % oder mehr. „Unsicher“ hat es in keinem
    einzigen Fall gesagt, auch nicht bei den sechs Zeilen ohne Diagnose. Aus „{html.escape(f.faelle['h58']['text'])}“
    wurde so {f.faelle['h58']['ki']}, eine angeborene Fehlbildung des Rückenmarks. Kleine Modelle sind dafür
    bekannt; ob ein großes Modell ehrlicher ist, lässt sich mit demselben Test prüfen.</p>
    <h3>Die Ampel</h3>
    <p>Sie wurde vorher an den Übungsfällen festgelegt (dort {pz(f.dev_ampel[True])} richtig bei Grün und
    {pz(f.dev_ampel[False])} bei Gelb) und erst dann am Test geprüft. Bei den Alphabet-Einträgen trennt sie
    deutlich, bei den handgeschriebenen Zeilen schwächer. Sie braucht keine Rechenzeit, denn sie vergleicht nur
    die Wahl des Modells mit dem ersten Suchtreffer.</p>
    <h3>Was das für den Einsatz heißt</h3>
    <p>Ein Assistent dieser Art ersetzt keine Kodierfachkraft. Er kann ihr aber die Liste sortieren. Grüne
    Vorschläge lassen sich schnell bestätigen, gelbe gehören genauer geprüft. Begründung und Ampel machen sichtbar,
    warum ein Code vorgeschlagen wird, wie es die KI-Verordnung der EU für solche Werkzeuge verlangt.</p>
  </div>""", bei)


def fehler_seite(f: Fakten, bei: dict) -> str:
    a, h = f.a, f.h
    zeilen = "".join(
        f"<tr><td><b>{html.escape(c['text'])}</b></td>"
        f"<td><b>{c['soll'] or 'unsicher'}</b><small>{html.escape(c['soll_t'] or 'keine Diagnose')}</small></td>"
        f"<td><b>{c['ki']}</b><small>{html.escape(c['ki_t'] or '')}</small></td>"
        f"<td>{html.escape(c['kat'] or '')}<small>{html.escape(c['notiz'] or '')}</small></td></tr>"
        for c in (f.faelle[i] for i in BEISPIELE))
    return _seite("fehler", f"""
  <p class="unter">Viele Fehler entstehen schon bei der Suche, der Rest meist bei Details der letzten Stelle</p>
  <p class="how"><b>So liest man das Bild.</b> Jeder Balken teilt alle Testfälle der KI mit Suche nach dem
  Ergebnis auf. Grau heißt, der richtige Code war gar nicht unter den 20 Suchtreffern, das Modell hatte also
  keine Chance.</p>
  <div class="gruppen">
    <div class="gruppe"><h3>Alphabet ({a['n']})</h3>{_stapel(a)}</div>
    <div class="gruppe"><h3>Handgeschrieben ({h['n'] + 6})</h3>{_stapel(h)}</div>
  </div>
  <h3 style="margin-top: 4mm">Beispiele aus den handgeschriebenen Zeilen</h3>
  <table><thead><tr><th style="width: 24%">Zeile</th><th style="width: 26%">Richtig wäre</th>
  <th style="width: 26%">KI mit Suche</th><th>Einordnung</th></tr></thead><tbody>{zeilen}</tbody></table>
  <p class="text">Alle 26 Fehler bei den handgeschriebenen Zeilen wurden einzeln eingeordnet. Zwölf gehen auf die
  Suche zurück, die Abkürzungen und Umgangssprache nicht kennt und dann Wörter mit ähnlichen Buchstaben liefert.
  Zehnmal stimmt die Gruppe, aber das Modell wählt eine Endstelle mit Angaben, die gar nicht in der Zeile stehen.
  Viermal wählt es fachlich falsch, obwohl der richtige Code zur Auswahl stand. Genau diese drei Stellen sind die
  Ansatzpunkte für den Ausbau (Seite {bei['ausbau']}).</p>""", bei)


def ausbau_seite(f: Fakten, bei: dict) -> str:
    return _seite("ausbau", f"""
  <p class="unter">Ein kleiner Versuch mit einem schwachen Modell, aber ein Gerüst, das deutlich mehr trägt</p>
  <p class="lead">Ein kostenloses Modell mit vier Milliarden Parametern auf einem Laptop ohne Grafikkarte ist die
  günstigste denkbare Ausgangslage. Dass es die Suche trotzdem messbar verbessert, ist ein gutes Zeichen. Wichtiger
  ist, was dabei entstanden ist.</p>
  <h3>Was der Versuch als Grundlage liefert</h3>
  <ul class="text">
    <li>den amtlichen Katalog maschinenlesbar in einer Datenbank, mit allen {de(f.n_kodes)} kodierbaren Codes und einer Probe gegen das Alphabet</li>
    <li>{f.a['n'] + f.h['n']} Testfälle mit bekannter Lösung, getrennt in Übungs- und Testteil, dazu eine Fehleranalyse von Hand</li>
    <li>eine schnelle Suche ohne KI als ehrliche Vergleichsgröße</li>
    <li>eine Schnittstelle, hinter der jedes Sprachmodell stehen kann, lokal oder in der Cloud</li>
    <li>eine Bewertung mit 95-%-Bereichen, gepaartem Test, Selbsteinschätzung und Ampel, dazu Dashboard und Bericht aus denselben Tabellen</li>
  </ul>
  <h3 style="margin-top: 4mm">Vier nächste Schritte, jeder mit demselben Test messbar</h3>
  <div class="effekte">
    <div class="effekt"><h2>Ein stärkeres Modell einsetzen</h2><p>Ein großes Cloud-Modell oder ein größeres lokales
    Modell auf einem Server mit Grafikkarte. Es bringt mehr Fachwissen für Abkürzungen und Endstellen mit. Im Code
    ist das eine zusätzliche Klasse, der Test läuft unverändert.</p></div>
    <div class="effekt"><h2>Umgangssprache in die Suche holen</h2><p>Das Alphabetische Verzeichnis kennt rund
    {de(round(f.n_alphabet, -3))} Begriffe wie „Hexenschuss“ oder „Mandelentzündung“. Als zweiter Suchindex würde es
    viele Suchfehler beheben, prüfbar an den handgeschriebenen Zeilen.</p></div>
    <div class="effekt"><h2>Zeilen ohne Diagnose aussortieren</h2><p>Allein ohne Suche erkannte das Modell vier
    der sechs Zeilen ohne Diagnose. Als Vorfilter vor der Suche könnte der Assistent dort „unsicher“ sagen, statt
    einen Code zu erfinden.</p></div>
    <div class="effekt"><h2>Mit echten Texten prüfen</h2><p>Anonymisierte Diagnosezeilen aus einer Klinik,
    Nebendiagnosen und Kodierregeln wie Kreuz und Stern, gemeinsam mit Kodierfachkräften bewertet. Erst dann lässt
    sich sagen, wie viel Arbeit ein Assistent wirklich spart.</p></div>
  </div>
  <div class="note"><b>Datenschutz als Vorteil.</b> Das lokale Modell schickt keine Zeile an fremde Server. Für
  Kliniken, die Patientendaten nicht in die Cloud geben dürfen, ist genau diese Variante die realistische. Der
  Versuch zeigt, wo sie heute steht, und dieselbe Messung zeigt später, wie viel ein größeres Modell im eigenen
  Rechenzentrum dazugewinnt.</div>""", bei)


def technik_seite(f: Fakten, bei: dict) -> str:
    return _seite("technik", f"""
  <p class="unter">Alles läuft lokal und lässt sich mit sechs Befehlen nachrechnen</p>
  <div class="cols" style="margin-top: 2mm">
    <h3>Rechenweg</h3>
    <ul>
      <li>Katalog aus den Original-Dateien des BfArM (ClaML und Alphabet) in eine DuckDB-Datenbank, Bausteine für
      die vierte und fünfte Stelle samt Ausschlussregeln ausmultipliziert</li>
      <li>Testfälle aus dem Alphabet (geschichtet nach Kapitel, Zufallsstart 2026) und von Hand geschrieben</li>
      <li>Suche BM25 über Titel und Inklusiva der Systematik, nie über das Alphabet</li>
      <li>Sprachmodell gemma3:4b über Ollama, Temperatur 0, Antwort im festen JSON-Format; erlaubt sind nur die
      20 Kandidaten oder „unsicher“</li>
      <li>Bewertung mit Wilson-Bereichen, exaktem McNemar-Test, Kalibrierung und Ampel</li>
    </ul>
    <h3>Befehle</h3>
<pre class="befehle">python -m kodierhelfer.katalog
python -m kodierhelfer.testdaten
python -m kodierhelfer.suche
python -m kodierhelfer.assistent --split test
python -m kodierhelfer.bewertung
python -m kodierhelfer.dashboard</pre>
    <h3>Antwortzeit</h3>
    <p>Auf dem Test-Laptop (nur CPU) brauchte die KI mit Suche im Mittel rund {round(f.d['zeit_s'])} Sekunden je Zeile,
    die Suche allein weniger als eine Millisekunde. Das hängt stark vom Gerät ab.</p>
    <h3>Code und Dashboard</h3>
    <p>{REPO}<br>{DASHBOARD}</p>
    <h3>Quelle</h3>
    <p style="font-size: 7.6pt; line-height: 1.5">{html.escape(config.QUELLE)} Titel von Codes, die erst durch die
    vierte oder fünfte Stelle entstehen, sind aus Kategorie und Unterteilung zusammengesetzt.</p>
  </div>""", bei)


SEITEN = {"kurz": kurz_seite, "frage": frage_seite, "wege": wege_seite, "ampel": ampel_seite,
          "fehler": fehler_seite, "ausbau": ausbau_seite, "technik": technik_seite}


def _kleben(seite: str) -> str:
    """Geschützte Leerzeichen, damit keine Zeile mit „%“ beginnt (nur im Text)."""
    def text(m: re.Match) -> str:
        t = m.group()
        t = re.sub(r"(\d) (%|Testfälle|Codes|Fälle|Zeilen|Sekunden|Millisekunde)", "\\1\u00a0\\2", t)
        t = re.sub(r"\b(Seite|von|bis|p) (\d|=|<)", "\\1\u00a0\\2", t)
        return re.sub(r"((?:fynknorn\.de|github\.com)/[\w./-]*[\w/])", r'<span class="url">\1</span>', t)
    return re.sub(r">[^<>]+<", text, seite)


def dokument(f: Fakten) -> str:
    bei = {key: i + 3 for i, (key, *_) in enumerate(KAPITEL)}
    bei["gesamt"] = len(KAPITEL) + 2
    seiten = [deckblatt(f, bei), inhalt_seite(f, bei)] + [SEITEN[key](f, bei) for key, *_ in KAPITEL]
    return (f'<!doctype html><html lang="de"><head><meta charset="utf-8"><title>{TITEL}</title>'
            f"<style>{_schrift_css()}</style>{UEBERLAUF}</head><body>"
            f"{''.join(_kleben(s) for s in seiten)}</body></html>")


def _windows(pfad: Path) -> str:
    return subprocess.run(["wslpath", "-w", str(pfad)], capture_output=True, text=True, check=True).stdout.strip()


def drucken(seite: str, ziel: Path, bildschirm: Path | None = None) -> None:
    """Druckt das HTML mit Chrome (headless). Das HTML liegt neben dem Ziel, wo die Windows-Seite es
    lesen kann; das Ziel sollte deshalb unter /mnt/c liegen. Mit `bildschirm` zusätzlich ein PNG aller Seiten."""
    ziel.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ziel.parent, prefix=".bericht-") as ordner:
        quelle = Path(ordner) / "bericht.html"
        quelle.write_text(seite, encoding="utf-8")
        entwurf = Path(ordner) / "bericht.pdf"
        chrome = [CHROME, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={CHROME_PROFILE}"]
        subprocess.run([*chrome, "--no-pdf-header-footer", f"--print-to-pdf={_windows(entwurf)}", _windows(quelle)],
                       check=True, capture_output=True, timeout=180)
        if not entwurf.exists():
            raise SystemExit("Chrome hat kein PDF geschrieben.")
        shutil.move(entwurf, ziel)
        dom = subprocess.run([*chrome, "--dump-dom", "--virtual-time-budget=5000", _windows(quelle)],
                             capture_output=True, timeout=180).stdout
        teile = dom.decode("utf-8", "replace").split('<section class="page')[1:]
        for nummer, teil in enumerate(teile, start=1):
            ueber = re.match(r'[^>]*data-overflow="(\d+)"', teil)
            if ueber:
                print(f"Seite {nummer} läuft {ueber.group(1)} mm in die Fußzeile.")
        if bildschirm is not None:
            bild = Path(ordner) / "seiten.png"
            subprocess.run([*chrome, "--force-device-scale-factor=1", f"--window-size=840,{len(teile) * 1168 + 30}",
                            f"--screenshot={_windows(bild)}", _windows(quelle)], check=True, capture_output=True,
                           timeout=180)
            shutil.move(bild, bildschirm)
    print(f"{ziel} ({len(teile)} Seiten, {ziel.stat().st_size // 1024} KB)")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Die Ergebnisse als PDF-Bericht drucken")
    parser.add_argument("ziel", type=Path, help="PDF-Datei, am besten unter /mnt/c")
    parser.add_argument("--bildschirm", type=Path, help="zusätzlich ein PNG aller Seiten")
    args = parser.parse_args(argv)
    drucken(dokument(Fakten()), args.ziel, args.bildschirm)


if __name__ == "__main__":
    main()

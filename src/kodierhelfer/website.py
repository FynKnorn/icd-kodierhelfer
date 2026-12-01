"""Bilder und Texte für die Projektseite auf der Portfolio-Website (Reihe „Gesundheit in Daten“).

Die Website liest je Projekt aus results/report/ ein Titelbild (titelbild.jpg), das Signet der Reihe,
die Abbildungen als PNG und koepfe.json mit Dachzeile, Titel, Lesehilfe und Quellen je Abbildung.
Hier entstehen sie aus denselben HTML-Bausteinen wie der Bericht; Chrome (Windows-Seite) fotografiert
sie in doppelter Auflösung ab, danach werden weiße Ränder abgeschnitten.

    python -m kodierhelfer.website
"""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

from kodierhelfer import config
from kodierhelfer.bericht import (CHROME, CHROME_PROFILE, SIGNET, Fakten, _balken, _schrift_css, _stapel,
                                  _windows, deckblatt, pz)

ZIEL = config.RESULTS_DIR / "report"
ARBEIT = Path("/mnt/c/Users/PC/Desktop/Projekte/ICD-Kodierhelfer")   # Chrome braucht einen Windows-Pfad
QUELLE_KURZ = "Daten: ICD-10-GM 2026 (BfArM), eigene Testfälle und Auswertung"


def _html(inhalt: str, breite_mm: int) -> str:
    return (f'<!doctype html><html lang="de"><head><meta charset="utf-8"><style>{_schrift_css()}'
            f"body {{ background: #fff; }} .fig {{ width: {breite_mm}mm; padding: 5mm; }}</style></head>"
            f'<body><div class="fig">{inhalt}</div></body></html>')


def _foto(seite: str, ziel: Path, breite_px: int, hoehe_px: int, skala: float = 2.5) -> None:
    """HTML mit Chrome abfotografieren und weiße Ränder abschneiden."""
    with tempfile.TemporaryDirectory(dir=ARBEIT, prefix=".web-") as ordner:
        quelle, bild = Path(ordner) / "fig.html", Path(ordner) / "fig.png"
        quelle.write_text(seite, encoding="utf-8")
        subprocess.run([CHROME, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={CHROME_PROFILE}",
                        f"--force-device-scale-factor={skala}", f"--window-size={breite_px},{hoehe_px}",
                        f"--screenshot={_windows(bild)}", _windows(quelle)], check=True, capture_output=True, timeout=120)
        im = Image.open(bild).convert("RGB")
    rand = ImageChops.difference(im, Image.new("RGB", im.size, "white")).getbbox()
    luft = int(12 * skala)
    im = im.crop((max(rand[0] - luft, 0), max(rand[1] - luft, 0), min(rand[2] + luft, im.width), min(rand[3] + luft, im.height)))
    im.save(ziel, optimize=True)
    print(f"{ziel.name}: {im.width} × {im.height}")


def bilder() -> None:
    f = Fakten()
    a, h = f.a, f.h
    ZIEL.mkdir(parents=True, exist_ok=True)
    shutil.copy(SIGNET, ZIEL / "signet.png")

    # Titelbild: die Code-Wand vom Deckblatt, ohne Text
    wand = deckblatt(f, {}).split('<div class="balken">')[0].split('<div class="nennung">')[0] + "</div></section>"
    seite = (f'<!doctype html><html><head><meta charset="utf-8"><style>{_schrift_css()} body {{ background: #fbfaf8; }}'
             f" .cover {{ width: 210mm; height: 150mm; padding: 0; overflow: hidden; margin: 0 !important; box-shadow: none !important; }}"
             f" body {{ margin: 0; }}</style></head><body>{wand}</body></html>")
    with tempfile.TemporaryDirectory(dir=ARBEIT, prefix=".web-") as ordner:
        quelle, bild = Path(ordner) / "titel.html", Path(ordner) / "titel.png"
        quelle.write_text(seite, encoding="utf-8")
        subprocess.run([CHROME, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={CHROME_PROFILE}",
                        "--force-device-scale-factor=3", "--window-size=794,567", f"--screenshot={_windows(bild)}",
                        _windows(quelle)], check=True, capture_output=True, timeout=120)
        # Auf der Website ist das Bild klein: enger Ausschnitt um E11.74, damit die Codes lesbar bleiben
        im = Image.open(bild).convert("RGB")
        breite, hoehe = 1700, 1214
        x, y = (im.width - breite) // 2, (im.height - hoehe) // 2
        im.crop((x, y, x + breite, y + hoehe)).save(ZIEL / "titelbild.jpg", quality=90)

    bsp = f.faelle["h22"]
    abbildungen = {
        "ablauf": (f"""<div class="fluss" style="margin: 0">
    <div class="schritt"><b>Diagnosezeile</b>„{bsp['text']}“</div><i>→</i>
    <div class="schritt"><b>Textsuche im Katalog</b>die 20 Codes, deren Texte am besten passen</div><i>→</i>
    <div class="schritt ki"><b>Sprachmodell wählt</b>einen der 20 Codes mit Begründung oder sagt „unsicher“</div><i>→</i>
    <div class="schritt ziel"><b>{bsp['ki']}</b>Schenkelhalsfraktur, intrakapsulär</div></div>""", 190, {
            "dachzeile": "So arbeitet der Kodierhelfer",
            "titel": "Eine Textsuche holt 20 Kandidaten aus dem Katalog, das Sprachmodell wählt einen davon",
            "lesehilfe": "Die Suche läuft nur über den amtlichen Katalog. Das Modell darf ausschließlich einen der 20 "
                         "Kandidaten nennen oder „unsicher“ sagen, erfundene Codes sind technisch ausgeschlossen. "
                         "Das Beispiel ist eine der handgeschriebenen Testzeilen.",
        }),
        "vergleich": (f"""<div class="gruppen" style="margin: 0">
    <div class="gruppe"><h3>Voller Code · Alphabet ({a['n']})</h3>{_balken(a, 'top1')}</div>
    <div class="gruppe"><h3>Voller Code · handgeschrieben ({h['n']})</h3>{_balken(h, 'top1')}</div>
    <div class="gruppe"><h3>Krankheitsgruppe · Alphabet</h3>{_balken(a, 'd3')}</div>
    <div class="gruppe"><h3>Krankheitsgruppe · handgeschrieben</h3>{_balken(h, 'd3')}</div></div>""", 180, {
            "dachzeile": f"Vier Wege zum Code · {a['n'] + h['n']} Testfälle",
            "titel": "Mit Suche trifft schon das kleine Modell öfter als die Suche allein, ohne Suche fast nie",
            "lesehilfe": "Jeder Balken zeigt den Anteil der Testfälle, bei denen der vorgeschlagene Code stimmt; der "
                         "schwarze Strich den Bereich, in dem der wahre Wert mit 95 % Wahrscheinlichkeit liegt. Oben "
                         "der volle Code, unten nur die ersten drei Stellen (Krankheitsgruppe).",
        }),
        "ampel": ("""<div class="gruppen" style="margin: 0">""" + "".join(
            f"""<div class="gruppe"><h3>{name}</h3>
            <div class="bz"><span>angegebene Sicherheit</span><div class="bahn"><i class="fuell" style="width:{100 * q['sicherheit']['mittel']}%"></i></div><span class="wert">{pz(q['sicherheit']['mittel'])}</span></div>
            <div class="bz ki"><span>tatsächlich richtig</span><div class="bahn"><i class="fuell" style="width:{100 * q['sicherheit']['treffer']}%"></i></div><span class="wert">{pz(q['sicherheit']['treffer'])}</span></div>
            <div class="ampelbox" style="margin-top: 3mm"><span class="punkt" style="background:var(--gruen)"></span><div><b class="gross">{pz(q['ampel']['grün']['treffer'])} richtig</b>KI übernimmt den ersten Suchtreffer ({pz(q['ampel']['grün']['anteil'])} der Fälle)</div></div>
            <div class="ampelbox"><span class="punkt" style="background:var(--gelb)"></span><div><b class="gross">{pz(q['ampel']['gelb']['treffer'])} richtig</b>KI weicht vom ersten Suchtreffer ab ({pz(q['ampel']['gelb']['anteil'])} der Fälle)</div></div></div>"""
            for name, q in [("Alphabet", a), ("Handgeschrieben", h)]) + "</div>", 180, {
            "dachzeile": "Selbsteinschätzung und Ampel",
            "titel": "Das Modell hält sich fast immer für sicher, die Ampel zeigt besser, wann ein Mensch hinsehen sollte",
            "lesehilfe": "Oben steht, wie sicher sich das Modell im Mittel nennt, und darunter, wie oft es tatsächlich "
                         "richtig liegt. Bei einem ehrlichen Modell wären beide Balken gleich lang. Darunter die Ampel, "
                         "vorher an Übungsfällen festgelegt: Grün heißt, die KI folgt dem ersten Suchtreffer.",
        }),
        "fehler": (f"""<div class="gruppen" style="margin: 0">
    <div class="gruppe"><h3>Alphabet ({a['n']})</h3>{_stapel(a)}</div>
    <div class="gruppe"><h3>Handgeschrieben ({h['n'] + 6})</h3>{_stapel(h)}</div></div>""", 180, {
            "dachzeile": "Woran es scheitert",
            "titel": "Viele Fehler entstehen schon bei der Suche, der Rest meist bei Details der letzten Stelle",
            "lesehilfe": "Alle Testfälle der KI mit Suche, aufgeteilt nach Ergebnis. Grau heißt, der richtige Code war "
                         "gar nicht unter den 20 Suchtreffern. Genau hier setzt der Ausbau an, etwa mit einem zweiten "
                         "Suchindex für Umgangssprache oder einem stärkeren Modell.",
        }),
    }
    koepfe = {}
    for name, (inhalt, breite, kopf) in abbildungen.items():
        _foto(_html(inhalt, breite), ZIEL / f"{name}.png", int((breite + 10) * 96 / 25.4) + 10, 900)
        koepfe[name] = {**kopf, "quellen": QUELLE_KURZ, "kacheln": []}
    (ZIEL / "koepfe.json").write_text(json.dumps(koepfe, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{ZIEL.relative_to(config.ROOT)}: Titelbild, Signet, {len(abbildungen)} Abbildungen, koepfe.json")


if __name__ == "__main__":
    bilder()

# ICD-Kodierhelfer: Wie gut schlägt eine KI den richtigen Diagnoseschlüssel vor?

Im Krankenhaus bekommt jede Diagnose einen Schlüssel aus der ICD-10-GM, einem Katalog mit über 10.000 Codes. Dieses Projekt baut einen kleinen KI-Assistenten, der zu einer Diagnose in Alltagssprache („Zucker mit Fußgeschwür“) passende Codes vorschlägt und begründet. Vor allem aber misst es, wie gut das gelingt und wann der Assistent lieber „unsicher“ sagen sollte. Die Ergebnisse zeigt ein Qualitäts-Dashboard.

Der erste Versuch nutzt bewusst ein kleines, kostenloses Sprachmodell, das nur auf einem Laptop läuft. Entsprechend bescheiden sind die Ergebnisse. Der eigentliche Ertrag ist das Gerüst aus Testfällen mit bekannter Lösung, Suche im Katalog und Bewertung, in das sich ein stärkeres Modell oder echte Diagnosetexte ohne Umbau einsetzen lassen.

Das Projekt ist ein unabhängiger Prototyp mit öffentlichen Daten. Es verarbeitet keine Patientendaten und ist kein Medizinprodukt. Die KI schlägt vor, ein Mensch entscheidet.

<details>
<summary>English summary</summary>

A small AI assistant that suggests ICD-10-GM codes (the German diagnosis classification used in hospital billing) for diagnoses written in everyday language, with a short justification. The focus is on evaluation: accuracy on 3-character and full codes, calibration of the assistant's confidence, cost per 1,000 requests and latency, compared across a search-only baseline, an LLM alone and an LLM with retrieval (RAG), for a local and a cloud model. Test cases come from the official alphabetical index (synonyms that do not appear verbatim in the classification) plus hand-written diagnosis lines. Results feed a quality dashboard. No patient data, not a medical device. Status: steps 1–5 done in a first version. On the test set, the local model gemma3:4b with retrieval gets the full code right in 42 % (index entries) and 51 % (hand-written lines), against 36 % for search alone and almost 0 % for the model alone; it never abstains. The gain over search alone is significant (paired McNemar test, p = 0.002 and p = 0.02), but the model's stated confidence is useless (95 % claimed, 44 % correct); whether it agrees with the top search hit is a far better warning signal.

</details>

## Fahrplan

1. Daten: ICD-10-GM 2026 (Systematik und Alphabet) vom BfArM laden und in DuckDB aufbereiten ✓
2. Testdatensatz: Einträge aus dem Alphabet, die nicht wörtlich in der Systematik stehen, dazu von Hand geschriebene Diagnosezeilen ✓
3. Grundlinie ohne KI: Textsuche (BM25) über die Systematik ✓
4. KI-Assistent: Suche liefert Kandidaten, ein Sprachmodell wählt und begründet oder sagt „unsicher“ (RAG) ✓ (erste Fassung, lokales Modell)
5. Bewertung: Treffer, Kalibrierung, Kosten und Antwortzeit je Variante, Fehleranalyse von Hand ✓
6. Qualitäts-Dashboard und kurzer Bericht

## Daten

| Was | Quelle | Bedingungen |
|---|---|---|
| ICD-10-GM 2026, Systematik (ClaML/XML) und Alphabetisches Verzeichnis (EDV-Fassung) | [BfArM](https://www.bfarm.de/DE/Kodiersysteme/Services/Downloads/_node.html) | Downloadbedingungen des BfArM: Nutzung frei, Weitergabe nur unverändert und mit Quellenangabe |

Daten liegen nicht im Repo, sondern in `data/`, das Git bis auf den leeren Ordner ignoriert. Der Download verlangt, die Bedingungen des BfArM anzunehmen, deshalb laden Nutzerinnen und Nutzer die Dateien selbst und legen sie nach `data/raw`.

Die Systematik enthält 14.370 kodierbare Codes. Knapp ein Drittel davon (4.521) steht nicht ausgeschrieben in der XML-Datei, sondern entsteht erst aus Bausteinen für die 4. und 5. Stelle, zum Beispiel E11.74 (Typ-2-Diabetes mit diabetischem Fußsyndrom). Das Alphabet hat 89.613 Einträge. Jeder Code, den es nennt, findet sich nach dem Einlesen auch in der Systematik wieder, das dient als Probe.

## Testdatensatz

Der Testdatensatz hat zwei Teile. Der erste sind 357 Einträge aus dem Alphabet, die so nicht in der Systematik stehen, je Kapitel 17 Stück. Davon dienen 3 je Kapitel zum Ausprobieren (dev) und 14 nur der Bewertung (test). Der zweite Teil sind 59 selbst geschriebene Diagnosezeilen mit Abkürzungen, Tippfehlern und Umgangssprache ([references/testfaelle_hand.csv](references/testfaelle_hand.csv)). Sechs davon enthalten gar keine Diagnose, dort ist „unsicher“ die richtige Antwort. Die Suche durchsucht später nur die Systematik, damit die Lösung nicht schon im Suchindex steht.

## Erste Ergebnisse

Die Textsuche ohne KI (BM25 über Buchstaben-Dreiergruppen) findet bei Einträgen aus dem Alphabet in 36 % der Fälle den richtigen Code auf Platz 1 und in 66 % unter den ersten 20. Bei den handgeschriebenen Zeilen sind es 36 % und 74 %. Suchen nach ganzen Wörtern schneidet deutlich schlechter ab (23 % und 41 %), weil deutsche Komposita und Tippfehler dann ins Leere laufen. Die meisten Fehlschläge sind Bedeutungsfragen. „Gehirneiterung“ heißt im Katalog „intrakranieller Abszess“, die Suche landet bei „Gehirnerschütterung“. Hier soll die KI helfen.

Die KI läuft bisher als kleines lokales Modell (gemma3:4b über Ollama, nur CPU; auf dem Test-Laptop rund 25 Sekunden je Fall, was stark vom Gerät abhängt), sodass keine Daten den Rechner verlassen. Aus eigenem Wissen kennt es kaum Codes (1 % richtig bei Alphabet-Einträgen). Darf es aus den 20 besten Suchtreffern wählen, steigt die Trefferquote gegenüber der Suche allein von 36 auf 42 % bei Alphabet-Einträgen und von 36 auf 51 % bei handgeschriebenen Zeilen. Bei den ersten drei Stellen sind es 59 und 70 %. „Unsicher“ sagt es nie, auch nicht bei Zeilen ohne Diagnose. Aus „Rückruf erbeten“ wird so eine Fehlbildung des Rückenmarks und aus „OSG-Distorsion“ eine Hodentorsion. Ein erster Versuch, das Modell die Diagnose vor der Suche in Fachsprache umschreiben zu lassen, hat die Suche verschlechtert und wurde verworfen.

## Bewertung

Der Vorsprung der KI mit Suche gegenüber der Suche allein ist kein Zufall. Auf denselben Fällen lag bei den Alphabet-Einträgen 23-mal nur die KI richtig und 6-mal nur die Suche (McNemar-Test, p = 0,002), bei den handgeschriebenen Zeilen 9-mal zu 1-mal (p = 0,02). Die Intervalle sind bei 53 Handfällen allerdings breit (51 %, 95-%-Intervall 38–64 %).

Der eigenen Sicherheitsangabe des Modells kann man nicht trauen. Es nennt fast immer 0,9 oder mehr, liegt dann aber nur in 44 % der Fälle richtig. Ein besseres Warnsignal ist eine einfache Ampel, die auf dem dev-Teil festgelegt und am Testteil geprüft wurde. Wählt die KI den ersten Suchtreffer (grün), stimmt der Code bei Alphabet-Einträgen in 58 % der Fälle. Weicht sie davon ab (gelb), nur in 19 %. Bei den handgeschriebenen Zeilen ist der Abstand kleiner (56 zu 43 %).

Die 26 Fehler bei den handgeschriebenen Zeilen wurden einzeln eingeordnet ([references/fehleranalyse_hand.csv](references/fehleranalyse_hand.csv)). Zwölf gehen auf die Suche zurück, die Abkürzungen („HWI“, „OSG“) und Umgangssprache („Hexenschuß“, „Mandelentzündung“) nicht kennt und dann Wörter mit ähnlichen Buchstaben liefert. Zehnmal stimmt die Gruppe, aber das Modell wählt eine Endstelle mit Angaben, die nicht in der Zeile stehen. Viermal wählt es fachlich falsch, obwohl der richtige Code zur Auswahl stand.

## Ausbau

Jeder dieser Schritte lässt sich mit denselben Testfällen und derselben Bewertung messen.

- **Ein stärkeres Modell einsetzen.** Das kann ein großes Cloud-Modell sein oder ein größeres lokales Modell auf einem Server mit Grafikkarte. In [modelle.py](src/kodierhelfer/modelle.py) ist das eine zusätzliche Klasse mit derselben Schnittstelle.
- **Umgangssprache in die Suche holen.** Das Alphabetische Verzeichnis kennt rund 89.000 Begriffe wie „Hexenschuss“. Als zweiter Suchindex würde es viele Suchfehler beheben. Prüfen lässt sich das an den handgeschriebenen Zeilen, weil die Alphabet-Testfälle sonst schon im Index stünden.
- **Zeilen ohne Diagnose aussortieren.** Die KI allein erkannte 4 von 6 solcher Zeilen. Als Vorfilter könnte der Assistent dann „unsicher“ sagen.
- **Mit echten Texten prüfen.** Dazu gehören anonymisierte Diagnosezeilen aus einer Klinik, Nebendiagnosen und Kodierregeln wie Kreuz und Stern, gemeinsam mit Kodierfachkräften bewertet.

## Nachbauen

```bash
conda env create -f environment.yml
conda activate icd-kodierhelfer
pip install -e .
python -m kodierhelfer.katalog   # Systematik und Alphabet aus data/raw nach data/interim/icd.duckdb
python -m kodierhelfer.testdaten  # Testdatensatz als Tabelle testfaelle in derselben Datenbank
python -m kodierhelfer.suche      # Grundlinie ohne KI, schreibt die Tabelle ergebnisse und zeigt die Trefferquoten
ollama serve &                   # lokales Modell (einmalig: ollama pull gemma3:4b)
python -m kodierhelfer.assistent --split test   # KI ohne und mit Suche, rund 35 s je Fall
python -m kodierhelfer.bewertung # Intervalle, Test, Kalibrierung, Ampel, Fehlerarten → results/tables
```

## Aufbau

Die Ordner folgen [Cookiecutter Data Science](https://cookiecutter-data-science.drivendata.org/).

| Ordner | Inhalt |
|---|---|
| `src/` | Python-Paket |
| `notebooks/` | Jupyter-Notebooks zum Erkunden |
| `data/` | Daten (nicht im Repo) |
| `references/` | Selbst geschriebene Testfälle |
| `results/` | Abbildungen und Tabellen |

## Lizenz und Quellen

Der Code steht unter der MIT-Lizenz ([LICENSE](LICENSE)). Die ICD-10-GM 2026 gibt das Bundesinstitut für Arzneimittel und Medizinprodukte (BfArM) im Auftrag des Bundesministeriums für Gesundheit heraus. Sie ist nicht im Repo und wird nach den Downloadbedingungen des BfArM selbst geladen. Die vollständige Quellenangabe steht in [config.py](src/kodierhelfer/config.py). Das Signet der Reihe zeigt die Kreisgrenzen © GeoBasis-DE / BKG (2025), Datenlizenz Deutschland – Namensnennung – Version 2.0. Die Schrift Inter steht unter der SIL Open Font License.

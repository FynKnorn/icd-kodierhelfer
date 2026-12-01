# ICD-Kodierhelfer: Wie gut schlägt eine KI den richtigen Diagnoseschlüssel vor?

Im Krankenhaus bekommt jede Diagnose einen Schlüssel aus der ICD-10-GM, einem Katalog mit über 10.000 Codes. Dieses Projekt baut einen kleinen KI-Assistenten, der zu einer Diagnose in Alltagssprache („Zucker mit Fußgeschwür“) passende Codes vorschlägt und begründet. Vor allem aber misst es, wie gut, wie teuer und wie schnell das ist, und wann der Assistent lieber „unsicher“ sagen sollte. Die Ergebnisse zeigt ein Qualitäts-Dashboard.

Das Projekt ist ein unabhängiger Prototyp mit öffentlichen Daten. Es verarbeitet keine Patientendaten und ist kein Medizinprodukt: Die KI schlägt vor, ein Mensch entscheidet.

<details>
<summary>English summary</summary>

A small AI assistant that suggests ICD-10-GM codes (the German diagnosis classification used in hospital billing) for diagnoses written in everyday language, with a short justification. The focus is on evaluation: accuracy on 3-character and full codes, calibration of the assistant's confidence, cost per 1,000 requests and latency, compared across a search-only baseline, an LLM alone and an LLM with retrieval (RAG), for a local and a cloud model. Test cases come from the official alphabetical index (synonyms that do not appear verbatim in the classification) plus hand-written diagnosis lines. Results feed a quality dashboard. No patient data, not a medical device. Status: steps 1–4 done in a first version. On the test set, the local model gemma3:4b with retrieval gets the full code right in 42 % (index entries) and 51 % (hand-written lines), against 36 % for search alone and almost 0 % for the model alone; it never abstains.

</details>

## Fahrplan

1. Daten: ICD-10-GM 2026 (Systematik und Alphabet) vom BfArM laden und in DuckDB aufbereiten ✓
2. Testdatensatz: Einträge aus dem Alphabet, die nicht wörtlich in der Systematik stehen, dazu von Hand geschriebene Diagnosezeilen ✓
3. Grundlinie ohne KI: Textsuche (BM25) über die Systematik ✓
4. KI-Assistent: Suche liefert Kandidaten, ein Sprachmodell wählt und begründet oder sagt „unsicher“ (RAG) ✓ (erste Fassung, lokales Modell)
5. Bewertung: Treffer, Kalibrierung, Kosten und Antwortzeit je Variante, Fehleranalyse von Hand
6. Qualitäts-Dashboard und kurzer Bericht

## Daten

| Was | Quelle | Bedingungen |
|---|---|---|
| ICD-10-GM 2026, Systematik (ClaML/XML) und Alphabetisches Verzeichnis (EDV-Fassung) | [BfArM](https://www.bfarm.de/DE/Kodiersysteme/Services/Downloads/_node.html) | Downloadbedingungen des BfArM: Nutzung frei, Weitergabe nur unverändert und mit Quellenangabe |

Daten liegen nicht im Repo, sondern in `data/`, das Git bis auf den leeren Ordner ignoriert. Der Download verlangt, die Bedingungen des BfArM anzunehmen, deshalb laden Nutzerinnen und Nutzer die Dateien selbst und legen sie nach `data/raw`.

Die Systematik enthält 14.370 kodierbare Codes. Gut ein Drittel davon (4.521) steht nicht ausgeschrieben in der XML-Datei, sondern entsteht erst aus Bausteinen für die 4. und 5. Stelle, zum Beispiel E11.74 (Typ-2-Diabetes mit diabetischem Fußsyndrom). Das Alphabet hat 89.613 Einträge. Jeder Code, den es nennt, findet sich nach dem Einlesen auch in der Systematik wieder, das dient als Probe.

## Testdatensatz

Der Testdatensatz hat zwei Teile. Der erste sind 357 Einträge aus dem Alphabet, die so nicht in der Systematik stehen, je Kapitel 17 Stück. Davon dienen 3 je Kapitel zum Ausprobieren (dev) und 14 nur der Bewertung (test). Der zweite Teil sind 59 selbst geschriebene Diagnosezeilen mit Abkürzungen, Tippfehlern und Umgangssprache ([references/testfaelle_hand.csv](references/testfaelle_hand.csv)). Sechs davon enthalten gar keine Diagnose, dort ist „unsicher“ die richtige Antwort. Die Suche durchsucht später nur die Systematik, damit die Lösung nicht schon im Suchindex steht.

## Erste Ergebnisse

Die Textsuche ohne KI (BM25 über Buchstaben-Dreiergruppen) findet bei Einträgen aus dem Alphabet in 36 % der Fälle den richtigen Code auf Platz 1 und in 66 % unter den ersten 20. Bei den handgeschriebenen Zeilen sind es 36 % und 74 %. Suchen nach ganzen Wörtern schneidet deutlich schlechter ab (23 % und 41 %), weil deutsche Komposita und Tippfehler dann ins Leere laufen. Die meisten Fehlschläge sind Bedeutungsfragen. „Gehirneiterung“ heißt im Katalog „intrakranieller Abszess“, die Suche landet bei „Gehirnerschütterung“. Hier soll die KI helfen.

Die KI läuft bisher als kleines lokales Modell (gemma3:4b über Ollama, nur CPU, rund 25 Sekunden je Fall), sodass keine Daten den Rechner verlassen. Aus eigenem Wissen kennt es kaum Codes (1 % richtig bei Alphabet-Einträgen). Darf es aus den 20 besten Suchtreffern wählen, steigt die Trefferquote gegenüber der Suche allein von 36 auf 42 % bei Alphabet-Einträgen und von 36 auf 51 % bei handgeschriebenen Zeilen. Bei den ersten drei Stellen sind es 59 und 70 %. „Unsicher“ sagt es nie, auch nicht bei Zeilen ohne Diagnose. Aus „Rückruf erbeten“ wird so eine Fehlbildung des Rückenmarks und aus „OSG-Distorsion“ eine Hodentorsion. Ein erster Versuch, das Modell die Diagnose vor der Suche in Fachsprache umschreiben zu lassen, hat die Suche verschlechtert und wurde verworfen.

## Nachbauen

```bash
conda env create -f environment.yml
conda activate icd-kodierhelfer
pip install -e .
python -m kodierhelfer.katalog   # Systematik und Alphabet aus data/raw nach data/interim/icd.duckdb
python -m kodierhelfer.testdaten  # Testdatensatz als Tabelle testfaelle in derselben Datenbank
python -m kodierhelfer.suche      # Grundlinie ohne KI, schreibt die Tabelle ergebnisse und zeigt die Trefferquoten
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

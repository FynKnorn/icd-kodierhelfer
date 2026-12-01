"""Pfade und feste Einstellungen an einer Stelle."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"          # unverändert vom BfArM geladen (ZIPs, nie entpackt abgelegt)
INTERIM_DIR = DATA_DIR / "interim"  # Zwischenstände, z. B. die DuckDB-Datenbank
DB_PATH = INTERIM_DIR / "icd.duckdb"
RESULTS_DIR = ROOT / "results"

# ICD-10-GM 2026 vom BfArM (https://www.bfarm.de/DE/Kodiersysteme/Services/Downloads/_node.html).
# Der Download verlangt, die Downloadbedingungen anzunehmen; die Dateien liegen deshalb nicht im Repo.
SYSTEMATIK_ZIP = RAW_DIR / "icd10gm2026syst-claml.zip"
SYSTEMATIK_XML = "Klassifikationsdateien/icd10gm2026syst_claml_20250912.xml"
ALPHABET_ZIP = RAW_DIR / "icd10gm2026alpha-txt.zip"
ALPHABET_TXT = "icd10gm2026alpha_edvtxt_20250926.txt"

# Quellenangabe nach § 63 UrhG, gekürzt aus dem Anhang der Downloadbedingungen (Stand 1.8.2025)
QUELLE = ("ICD-10-GM Version 2026, Systematisches und Alphabetisches Verzeichnis. Herausgegeben vom "
          "Bundesinstitut für Arzneimittel und Medizinprodukte (BfArM) im Auftrag des Bundesministeriums "
          "für Gesundheit (BMG); die Erstellung erfolgt unter Verwendung der maschinenlesbaren Fassung des "
          "BfArM. Die Systematik beruht auf der ICD-10 der WHO (© Weltgesundheitsorganisation 1992) und der "
          "australischen ICD-10-AM, First Edition (© Commonwealth of Australia 1998); für die Übersetzung "
          "ist allein das BfArM verantwortlich. Das Alphabetische Verzeichnis entstand auf Basis des "
          "Diagnosenthesaurus des Zentralinstituts für die kassenärztliche Versorgung (Zi).")

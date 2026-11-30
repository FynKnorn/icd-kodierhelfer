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

QUELLE = ("ICD-10-GM Version 2026, Bundesinstitut für Arzneimittel und Medizinprodukte (BfArM) "
          "im Auftrag des Bundesministeriums für Gesundheit (BMG)")

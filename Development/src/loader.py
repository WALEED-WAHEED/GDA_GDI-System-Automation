"""
loader.py — CSV ingestion and field mapping for the GDA Scoring Engine.

Reads companies.csv, normalises column names, and returns a list of dicts
that the rest of the pipeline can consume.
"""

import csv
import os
from pathlib import Path

# Canonical column names used throughout the pipeline.
# Keys = what we call them internally; values = what the CSV may call them.
COLUMN_MAP = {
    "Company": "Company",
    "Technology_Class": "Technology Class",
    "Technology": "Technology",
    "Water_Impact": "Water Impact",
    "Deployment_Evidence": "Deployment Evidence",
    "System_Requirements": "System Requirements",
    "Operational_Complexity": "Operational Complexity",
    "Economic_Model": "Economic Model",
    "Arid_Climate_Proof": "Arid Climate Proof",
    "Evidence_Quality": "Evidence Quality",
    "Key_Risks": "Key Risks",
    "GCC_Relevance": "GCC Relevance",
    "Directness": "Directness",
    "Irrigation_Leverage_Raw": "Irrigation Leverage",
}


def load_companies(csv_path: str | Path) -> list[dict]:
    """
    Load companies.csv and return a list of normalised company dicts.

    Duplicate rows (same Company name AND same Technology Class) are removed;
    the last-seen record wins so that filled-in rows beat blank header rows.
    """
    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV not found: {csv_path}")

    raw_rows: list[dict] = []
    with open(csv_path, encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            raw_rows.append(row)

    companies: dict[str, dict] = {}  # key = company name (lowered)

    for row in raw_rows:
        normalised: dict = {}
        for internal_key, csv_col in COLUMN_MAP.items():
            normalised[internal_key] = _clean(row.get(csv_col, ""))

        # Also carry a few ancillary columns for display / debugging
        normalised["Country"] = _clean(row.get("Country", ""))
        normalised["Tech_Summary"] = _clean(row.get("Tech Summary", ""))
        normalised["GCC_Relevance_Full"] = _clean(row.get("GCC Relevance", ""))

        name = normalised["Company"]
        if not name:
            continue  # skip blank rows

        # De-duplicate: prefer rows with more content (Technology filled)
        key = name.lower().strip()
        existing = companies.get(key)
        if existing is None or (
            not existing["Technology"] and normalised["Technology"]
        ):
            companies[key] = normalised

    result = list(companies.values())

    # Remove obviously duplicate/test entries
    result = [r for r in result if "duplicate entry" not in r.get("Technology", "").lower()]

    return result


def _clean(value) -> str:
    """Strip whitespace and normalise None/empty values."""
    if value is None:
        return ""
    return str(value).strip()

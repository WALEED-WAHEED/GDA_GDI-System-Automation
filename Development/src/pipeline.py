"""
pipeline.py — End-to-end research + scoring pipeline (Week 2).

Bridges the AI research agent output into the Week 1 scoring engine.

Usage (via main.py):
  python main.py --mode research --company "SupPlant" --website "https://supplant.me"
  python main.py --mode batch --input data/new_companies.txt
"""

import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from src.research_agent import research_company
from src.scorer import score_company

RESULTS_DIR = Path("results/new_company_results")
LOG_PATH = Path("results/pipeline_log.txt")


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _log(message: str) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as fh:
        fh.write(f"[{datetime.now().isoformat(timespec='seconds')}] {message}\n")


def _profile_to_scorer_input(profile: dict) -> dict:
    """
    Map research agent output fields → scorer.py internal field names
    (matching the canonical keys defined in loader.py's COLUMN_MAP).
    """
    return {
        "Company":                  profile.get("Company", ""),
        "Technology_Class":         profile.get("Technology_Class", ""),
        "Technology":               profile.get("Technology", ""),
        "Water_Impact":             profile.get("Water_Impact", ""),
        "Deployment_Evidence":      profile.get("Deployment_Evidence", ""),
        "System_Requirements":      profile.get("System_Requirements", ""),
        "Operational_Complexity":   profile.get("Operational_Complexity", ""),
        "Economic_Model":           profile.get("Economic_Model", ""),
        "Arid_Climate_Proof":       profile.get("Arid_Climate_Proof", ""),
        "Evidence_Quality":         profile.get("Evidence_Quality", ""),
        "Key_Risks":                profile.get("Key_Risks", ""),
        "GCC_Relevance":            profile.get("GCC_Relevance", ""),
        "Directness":               profile.get("Directness", ""),
        "Irrigation_Leverage_Raw":  "",
        "Country":                  "",
        "Tech_Summary":             "",
        "GCC_Relevance_Full":       profile.get("GCC_Relevance", ""),
    }


def _wrap(text: str, width: int) -> str:
    """Truncate long strings for terminal display."""
    if len(text) <= width:
        return text
    return text[:width - 3] + "..."


def _safe_filename(name: str) -> str:
    return re.sub(r"[^\w\-_]", "_", name)


# ─────────────────────────────────────────────────────────────────────────────
# Terminal report for a single company
# ─────────────────────────────────────────────────────────────────────────────

def _print_result(company_name: str, profile: dict, result: dict, warnings: list[str]) -> None:
    divider = "=" * 72
    thin = "-" * 72

    print(f"\n{divider}")
    print(
        f"  DONE.  {company_name}"
        f"  -->  Final Score: {result['Final_Score']:.2f}"
        f"  |  Tier: {result['Tier']}"
    )
    print(divider)

    # Research profile
    print("\n  RESEARCH PROFILE")
    print(thin)
    profile_rows = [
        ("Technology Class",      profile.get("Technology_Class", "")),
        ("Technology",            profile.get("Technology", "")),
        ("Water Impact",          profile.get("Water_Impact", "")),
        ("Deployment Evidence",   profile.get("Deployment_Evidence", "")),
        ("Arid Climate Proof",    profile.get("Arid_Climate_Proof", "")),
        ("Evidence Quality",      profile.get("Evidence_Quality", "")),
        ("Operational Complexity",profile.get("Operational_Complexity", "")),
        ("Economic Model",        profile.get("Economic_Model", "")),
        ("GCC Relevance",         profile.get("GCC_Relevance", "")),
        ("Key Risks",             profile.get("Key_Risks", "")),
        ("Directness",            profile.get("Directness", "")),
    ]
    for label, value in profile_rows:
        print(f"  {label:<25}  {_wrap(str(value), 48)}")

    sources = profile.get("Research_Sources", [])
    print(f"\n  Sources ({len(sources)} found):")
    for s in sources[:6]:
        if isinstance(s, dict):
            title = _wrap(s.get("title", ""), 45)
            url   = _wrap(s.get("url", ""), 60)
            print(f"    - {title}")
            print(f"      {url}")
        else:
            print(f"    - {_wrap(str(s), 70)}")

    # Scoring breakdown
    print(f"\n  SCORING BREAKDOWN")
    print(thin)
    print(f"  {'Factor':<25}  {'Score':>5}  {'Weight':>7}")
    print(f"  {'-'*42}")

    factors = [
        ("Water Reduction",       result.get("Water_Score"),      "30%"),
        ("Deployment Evidence",   result.get("Deploy_Score"),     "25%"),
        ("Arid Climate Proof",    result.get("Arid_Score"),       "20%"),
        ("Operational Complexity",result.get("Complexity_Score"), "10%"),
        ("Economic Model",        result.get("Economic_Score"),   " 5%"),
        ("GCC Readiness",         result.get("GCC_Score"),        "10%"),
    ]
    for label, score, weight in factors:
        print(f"  {label:<25}  {score:>5}  {weight:>7}")

    print(f"  {thin[:42]}")
    print(f"  {'Weighted Score':<25}  {result.get('Weighted_Score', 0):>5.4f}")
    print(f"  {'Directness Multiplier':<25}  {result.get('Directness_Multiplier', 0):>5.2f}")
    print(f"  {'Evidence Multiplier':<25}  {result.get('Evidence_Multiplier', 0):>5.2f}")
    print(f"  {'Stage 1 Gate':<25}  {result.get('Stage1_Result', ''):>5}")
    print(thin)
    print(
        f"  {'FINAL SCORE':<25}  {result.get('Final_Score', 0):>5.4f}"
        f"  -->  {result.get('Tier', '')}"
    )

    # Confidence indicator
    if warnings:
        print(f"\n  WARNINGS ({len(warnings)}):")
        for w in warnings:
            print(f"  !  {w}")

    print(f"\n{divider}\n")


# ─────────────────────────────────────────────────────────────────────────────
# Mode 2 — Single company research + score
# ─────────────────────────────────────────────────────────────────────────────

def run_single(
    company_name: str,
    website: str = "",
    linkedin: str = "",
    force_refresh: bool = False,
) -> dict:
    """
    Research a single company and run it through the scoring engine.
    Streams progress to terminal. Returns the full result dict.
    """
    print(f"\n  Searching for {company_name}...")
    _log(f"START  research: {company_name}")

    profile, warnings = research_company(
        company_name,
        website=website,
        linkedin=linkedin,
        force_refresh=force_refresh,
    )

    print(f"  Building evidence profile...")
    scorer_input = _profile_to_scorer_input(profile)

    print(f"  Calculating scores...")
    result = score_company(scorer_input)

    # Attach research metadata
    result["Research_Sources"]  = profile.get("Research_Sources", [])
    result["Research_Warnings"] = warnings

    # Persist per-company result
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS_DIR / f"{_safe_filename(company_name)}.json"
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(
            {"profile": profile, "scores": result, "warnings": warnings},
            fh, indent=2,
        )

    _print_result(company_name, profile, result, warnings)
    _log(
        f"DONE   research: {company_name}  |  "
        f"Score={result['Final_Score']:.4f}  |  Tier={result['Tier']}"
    )

    return result


# ─────────────────────────────────────────────────────────────────────────────
# Mode 3 — Batch research from text file
# ─────────────────────────────────────────────────────────────────────────────

def run_batch(input_path: Path, delay_seconds: float = 2.0) -> list[dict]:
    """
    Process companies from a text file.
    Each line: "Company Name" or "Company Name, https://website.com"
    Lines starting with # are ignored.
    """
    if not input_path.exists():
        raise FileNotFoundError(f"Batch input file not found: {input_path}")

    lines = input_path.read_text(encoding="utf-8").splitlines()
    entries: list[tuple[str, str]] = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split(",", 1)]
        company = parts[0]
        website = parts[1] if len(parts) > 1 else ""
        entries.append((company, website))

    print(f"\n  Batch mode: {len(entries)} companies queued")
    _log(f"BATCH  START: {len(entries)} companies")

    results: list[dict] = []
    for i, (company, website) in enumerate(entries, 1):
        print(f"\n  [{i}/{len(entries)}] {company}")
        try:
            result = run_single(company, website=website)
            results.append(result)
        except Exception as e:
            print(f"  ERROR: {company} — {e}")
            _log(f"ERROR  {company}: {e}")

        if i < len(entries):
            time.sleep(delay_seconds)

    # Batch summary
    tier1 = [r for r in results if r.get("Tier") == "Tier 1"]
    tier2 = [r for r in results if r.get("Tier") == "Tier 2"]
    arch  = [r for r in results if r.get("Tier") == "Archive"]

    print(f"\n{'=' * 72}")
    print(f"  BATCH COMPLETE  —  {len(results)}/{len(entries)} companies processed")
    print(f"  Tier 1: {len(tier1)}  |  Tier 2: {len(tier2)}  |  Archive: {len(arch)}")
    print(f"{'=' * 72}\n")

    _log(f"BATCH  DONE: {len(results)}/{len(entries)} | T1={len(tier1)} T2={len(tier2)} Arch={len(arch)}")
    return results

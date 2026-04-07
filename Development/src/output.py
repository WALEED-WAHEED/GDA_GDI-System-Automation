"""
output.py - Generates the scored output CSV, JSON summary, and terminal report.
"""

import csv
import json
import sys
import io
from pathlib import Path
from datetime import datetime

# Ensure stdout can handle ASCII output on Windows
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf-8-sig"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# Column order for the output CSV (as specified in the brief)
OUTPUT_COLUMNS = [
    "Company",
    "Technology_Class",
    "Irrigation_Leverage",
    "Stage1_Result",
    "Water_Score",
    "Deploy_Score",
    "Arid_Score",
    "Complexity_Score",
    "Economic_Score",
    "GCC_Score",
    "Weighted_Score",
    "Directness_Multiplier",
    "Evidence_Multiplier",
    "Final_Score",
    "Tier",
]

# Validation benchmarks from the brief
VALIDATION_BENCHMARKS = [
    {"company": "SupPlant",           "min_tier": "Tier 2", "expected_score": 4.19},
    {"company": "Desert Control",     "min_tier": "Tier 2", "expected_score": 4.10},
    {"company": "Rivulis Irrigation", "min_tier": "Tier 2", "expected_score": 3.95},
    {"company": "Netafim GrowSphere", "min_tier": "Tier 2", "expected_score": 3.66},
    {"company": "Kilimo",             "min_tier": "Tier 2", "expected_score": 3.56},
    {"company": "Talgil",             "min_tier": "Tier 2", "expected_score": 3.53},
]


def save_csv(results: list[dict], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=OUTPUT_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(sorted(results, key=lambda r: r["Final_Score"], reverse=True))


def save_tier_summary(results: list[dict], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tier1 = [r for r in results if r["Tier"] == "Tier 1"]
    tier2 = [r for r in results if r["Tier"] == "Tier 2"]
    archive = [r for r in results if r["Tier"] == "Archive"]

    def _fmt(rows):
        return [
            {
                "Company": r["Company"],
                "Technology_Class": r["Technology_Class"],
                "Irrigation_Leverage": r["Irrigation_Leverage"],
                "Final_Score": r["Final_Score"],
                "Stage1_Result": r["Stage1_Result"],
            }
            for r in sorted(rows, key=lambda x: x["Final_Score"], reverse=True)
        ]

    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "totals": {
            "scored": len(results),
            "tier1": len(tier1),
            "tier2": len(tier2),
            "archive": len(archive),
        },
        "Tier_1": _fmt(tier1),
        "Tier_2": _fmt(tier2),
        "Archive": _fmt(archive),
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)


def validate_results(results: list[dict]) -> list[str]:
    """Check benchmarks and return warning strings (empty list = all OK)."""
    warnings = []
    by_name = {r["Company"].lower().strip(): r for r in results}

    def find(name):
        key = name.lower().strip()
        if key in by_name:
            return by_name[key]
        for k, v in by_name.items():
            if key in k or k in key:
                return v
        return None

    for bm in VALIDATION_BENCHMARKS:
        r = find(bm["company"])
        if r is None:
            warnings.append(f"BENCHMARK '{bm['company']}' -- NOT FOUND in results")
            continue

        score = r["Final_Score"]
        tier = r["Tier"]
        expected = bm["expected_score"]
        min_tier = bm["min_tier"]
        delta = abs(score - expected)

        tier_ok = (tier in ("Tier 1", "Tier 2")) if min_tier == "Tier 2" else (tier == "Tier 1")
        score_ok = delta <= 0.60

        if not tier_ok or not score_ok:
            warnings.append(
                f"BENCHMARK '{bm['company']}' -- Expected ~{expected} ({min_tier}), "
                f"got {score:.4f} ({tier})  [delta={delta:.4f}]"
            )

    return warnings


def print_terminal_report(results: list[dict]) -> None:
    """Print a clean, client-readable terminal report."""
    tier1 = sorted(
        [r for r in results if r["Tier"] == "Tier 1"],
        key=lambda x: x["Final_Score"], reverse=True
    )
    tier2 = sorted(
        [r for r in results if r["Tier"] == "Tier 2"],
        key=lambda x: x["Final_Score"], reverse=True
    )
    archive = sorted(
        [r for r in results if r["Tier"] == "Archive"],
        key=lambda x: x["Final_Score"], reverse=True
    )

    divider = "=" * 72
    thin = "-" * 72

    print()
    print(divider)
    print("  GDA SCORING ENGINE - V4 IRRIGATION TECHNOLOGY ASSESSMENT")
    print(f"  Generated: {datetime.now().strftime('%d %B %Y, %H:%M')}")
    print(divider)

    print(f"\n  SUMMARY: {len(results)} companies scored")
    print(f"  Tier 1 (Immediate Outreach):  {len(tier1):3d} companies  [Final Score >= 4.20]")
    print(f"  Tier 2 (Deeper Research):     {len(tier2):3d} companies  [Final Score 3.50-4.19]")
    print(f"  Archive (Low Priority):        {len(archive):3d} companies  [Final Score < 3.50]")

    # --- Tier 1 ---
    print(f"\n{divider}")
    print("  TIER 1 -- IMMEDIATE OUTREACH + DECISION PACK")
    print(f"  Final Score >= 4.20  |  {len(tier1)} companies")
    print(divider)
    if tier1:
        _print_table(tier1)
    else:
        print("  (no companies reached Tier 1 threshold)")

    # --- Tier 2 ---
    print(f"\n{divider}")
    print("  TIER 2 -- DEEPER RESEARCH RECOMMENDED")
    print(f"  Final Score 3.50-4.19  |  {len(tier2)} companies")
    print(divider)
    if tier2:
        _print_table(tier2)
    else:
        print("  (no companies in Tier 2)")

    # --- Archive ---
    print(f"\n{divider}")
    print("  ARCHIVE -- LOW PRIORITY")
    print(f"  Final Score < 3.50  |  {len(archive)} companies")
    print(thin)
    if archive:
        for i, r in enumerate(archive, 1):
            print(f"  {i:2d}. {r['Company']:<35s}  Score: {r['Final_Score']:.2f}  [{r['Stage1_Result']}]")

    # --- Validation ---
    warnings = validate_results(results)
    print(f"\n{divider}")
    print("  VALIDATION CHECK (V4 Benchmark Companies)")
    print(divider)

    check_names = [bm["company"].lower() for bm in VALIDATION_BENCHMARKS]
    by_name = {r["Company"].lower(): r for r in results}
    for k, v in {**by_name}.items():
        for cn in check_names:
            if cn in k or k in cn:
                by_name[cn] = v

    for bm in VALIDATION_BENCHMARKS:
        r = by_name.get(bm["company"].lower())
        if r:
            delta = r["Final_Score"] - bm["expected_score"]
            flag = "OK  " if abs(delta) <= 0.60 else "WARN"
            print(
                f"  [{flag}] {bm['company']:<30s}  "
                f"Expected ~{bm['expected_score']:.2f}  "
                f"Got {r['Final_Score']:.4f}  ({r['Tier']})"
            )
        else:
            print(f"  [MISS] {bm['company']:<30s}  Not found in results")

    if warnings:
        print(f"\n  WARN: {len(warnings)} benchmark warning(s) -- review scoring logic if delta > 0.60")
    else:
        print("\n  OK: All benchmarks within tolerance")

    print(f"\n{divider}\n")


def _print_table(rows: list[dict]) -> None:
    hdr = (
        f"  {'#':>3}  {'Company':<32}  {'Class':<14}  "
        f"{'Lev'}  {'Stage1':<10}  {'Score':>6}  {'Tier'}"
    )
    print(hdr)
    print("  " + "-" * 68)
    for i, r in enumerate(rows, 1):
        print(
            f"  {i:3d}. {r['Company'][:31]:<31}  "
            f"{r['Technology_Class'][:13]:<13}  "
            f"  {r['Irrigation_Leverage']}  "
            f"{r['Stage1_Result']:<10}  "
            f"{r['Final_Score']:6.4f}  "
            f"{r['Tier']}"
        )

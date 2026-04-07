"""
main.py — GDA Scoring Engine orchestrator.

MODES:
  python main.py --mode score   [--input data/companies.csv] [--no-ai]
  python main.py --mode research --company "SupPlant" [--website https://...] [--linkedin https://...]
  python main.py --mode batch   --input data/new_companies.txt

  (Omitting --mode defaults to score mode for backwards-compatibility.)
"""

import argparse
import sys
import os
from pathlib import Path

# ── Load .env before anything else ──────────────────────────────────────────
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
except ImportError:
    pass  # python-dotenv not installed — rely on system env vars

# ── src/ on path ─────────────────────────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).parent))


# ─────────────────────────────────────────────────────────────────────────────
# Mode 1 — Score existing CSV database (Week 1)
# ─────────────────────────────────────────────────────────────────────────────

def run_score_mode(csv_path: Path) -> None:
    from src.loader import load_companies
    from src.scorer import score_company
    from src.output import save_csv, save_tier_summary, print_terminal_report, validate_results

    print(f"\nLoading companies from: {csv_path}")
    companies = load_companies(csv_path)
    print(f"  >> {len(companies)} companies loaded (after deduplication)")

    print("\nRunning scoring pipeline...")
    results: list[dict] = []
    for i, company in enumerate(companies, 1):
        name = company.get("Company", f"Row {i}")
        sys.stdout.write(f"\r  Scoring {i}/{len(companies)}: {name[:45]:<45}")
        sys.stdout.flush()
        results.append(score_company(company))

    print(f"\r  OK  Scored {len(results)} companies{' ' * 40}")

    out_csv  = Path("results/scored_output.csv")
    out_json = Path("results/tier_summary.json")
    save_csv(results, out_csv)
    save_tier_summary(results, out_json)
    print(f"\nResults saved:\n  {out_csv}\n  {out_json}")

    print_terminal_report(results)

    warnings = validate_results(results)
    if warnings:
        print("WARN  VALIDATION WARNINGS:")
        for w in warnings:
            print(f"   {w}")
        sys.exit(1)
    else:
        print("OK  Validation passed — all benchmarks within tolerance\n")


# ─────────────────────────────────────────────────────────────────────────────
# Mode 2 — Research + score a single new company (Week 2)
# ─────────────────────────────────────────────────────────────────────────────

def run_research_mode(company: str, website: str, linkedin: str, force_refresh: bool) -> None:
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENAI_API_KEY")):
        print(
            "\nERROR: No API key found.\n"
            "Set ANTHROPIC_API_KEY and/or OPENAI_API_KEY in your .env file.\n"
            "Research mode requires at least one active API key.\n"
        )
        sys.exit(1)

    from src.pipeline import run_single
    run_single(company, website=website, linkedin=linkedin, force_refresh=force_refresh)


# ─────────────────────────────────────────────────────────────────────────────
# Mode 3 — Batch research from text file (Week 2)
# ─────────────────────────────────────────────────────────────────────────────

def run_batch_mode(input_path: Path) -> None:
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENAI_API_KEY")):
        print(
            "\nERROR: No API key found.\n"
            "Set ANTHROPIC_API_KEY and/or OPENAI_API_KEY in your .env file.\n"
            "Batch mode requires at least one active API key.\n"
        )
        sys.exit(1)

    from src.pipeline import run_batch
    run_batch(input_path)


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="GDA Scoring Engine — V4 Irrigation Technology Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --mode score
  python main.py --mode score --input data/companies.csv
  python main.py --mode research --company "SupPlant" --website "https://supplant.me"
  python main.py --mode batch --input data/new_companies.txt
        """,
    )
    parser.add_argument(
        "--mode",
        choices=["score", "research", "batch"],
        default="score",
        help="Pipeline mode (default: score)",
    )
    # Score mode
    parser.add_argument(
        "--input", "--csv",
        default="data/companies.csv",
        help="Input CSV (score mode) or .txt file (batch mode)",
    )
    parser.add_argument(
        "--no-ai",
        action="store_true",
        help="Disable AI classification fallback in score mode (rules-only)",
    )
    # Research mode
    parser.add_argument(
        "--company",
        default="",
        help="Company name to research (research mode)",
    )
    parser.add_argument(
        "--website",
        default="",
        help="Company website URL (optional, research mode)",
    )
    parser.add_argument(
        "--linkedin",
        default="",
        help="Company LinkedIn URL (optional, research mode)",
    )
    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="Bypass research cache and re-fetch (research/batch mode)",
    )

    args = parser.parse_args()

    if args.mode == "score":
        run_score_mode(Path(args.input))

    elif args.mode == "research":
        if not args.company:
            parser.error("--company is required for research mode")
        run_research_mode(
            company=args.company,
            website=args.website,
            linkedin=args.linkedin,
            force_refresh=args.force_refresh,
        )

    elif args.mode == "batch":
        run_batch_mode(Path(args.input))


if __name__ == "__main__":
    main()

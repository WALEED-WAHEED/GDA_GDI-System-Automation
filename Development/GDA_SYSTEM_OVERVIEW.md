# GDA Scoring Engine — Full System Overview

**GDA = Governed Decision Architecture**
A technology scouting automation system built for a GCC-based agrifood operator to evaluate and rank global irrigation technologies using a structured, AI-assisted scoring pipeline.

---

## Table of Contents

1. [What Problem Does This Solve](#1-what-problem-does-this-solve)
2. [Week 1 — What Was Built](#2-week-1--what-was-built)
3. [Week 2 — What Was Added](#3-week-2--what-was-added)
4. [Complete File Structure](#4-complete-file-structure)
5. [What Each File Does](#5-what-each-file-does)
6. [The Scoring Framework (V4)](#6-the-scoring-framework-v4)
7. [Setup Instructions](#7-setup-instructions)
8. [How to Run — All Three Modes](#8-how-to-run--all-three-modes)
9. [API Key Fallback Chain](#9-api-key-fallback-chain)
10. [Results & Output Files](#10-results--output-files)

---

## 1. What Problem Does This Solve

The client (a GCC-based agrifood operator) manually evaluated 74 global irrigation technology companies by:
- Researching each company against a 15-rule evidence protocol
- Building structured profiles in Airtable (exported to CSV)
- Scoring them against a weighted framework in ChatGPT

This process was entirely manual, inconsistent, and not repeatable. Every new company required hours of manual research and judgement.

**This system automates the entire process end to end.** Given any company name, it can now:
1. Research the company from scratch using live web search (AI agent)
2. Build a structured evidence profile following the same 15-rule protocol
3. Score the company against the V4 weighted framework
4. Output a ranked result with tier classification in seconds

---

## 2. Week 1 — What Was Built

### Goal
Take the existing 74-company dataset (already researched and in CSV) and run it through an automated scoring pipeline that produces a ranked, tiered output table — replicating what was previously done manually in ChatGPT.

### What Was Delivered

**A fully automated scoring pipeline** that reads the CSV and scores every company through three stages:

#### Stage 0 — Irrigation Leverage Classification
Each company is assigned a leverage score (1–5) based on how directly it influences irrigation water use:
- `5` = Direct irrigation control (automated valves, control systems)
- `4` = Strong optimisation (plant sensors, closed-loop systems)
- `3` = Irrigation decision support (satellite scheduling platforms)
- `2` = Monitoring only (soil moisture sensors without decisions)
- `1` = Indirect agriculture technology (robotics, crop analytics)

This is derived from Technology Class + Technology description keywords. No manual input needed.

#### Stage 1 — Hard Elimination Gates
Every company is tested against 5 gates. Failure means Watchlist or Eliminate — the company is flagged and scored zero or deprioritised:

| Gate | Rule | How Checked |
|---|---|---|
| 1 | Must have confirmed commercial deployments | Deployment Evidence field |
| 2 | Must have arid/semi-arid climate deployments | Arid Climate Proof field |
| 3 | Irrigation Leverage must be ≥ 3 | Computed in Stage 0 |
| 4 | Deployable across ≥ 1,000 ha systems | Inferred from Operational Complexity |
| 5 | ≥ 3 years commercial operation | Inferred from Deployment Evidence text |

Result per company: `Pass` / `Watchlist` / `Eliminate`

#### Stage 2 — Weighted Scoring
Six factors are scored 1–5 and combined with weights:

| Factor | Weight | Source Field |
|---|---|---|
| Water Reduction Potential | 30% | Water Impact |
| Deployment Evidence | 25% | Deployment Evidence |
| Arid Climate Proof | 20% | Arid Climate Proof |
| Operational Complexity | 10% | Operational Complexity |
| Economic Model | 5% | Economic Model |
| GCC Deployment Readiness | 10% | Arid Proof + GCC Relevance combined |

Then two multipliers are applied:

- **Directness Multiplier** — Control/Infrastructure = ×1.0, Decision support = ×0.9, Indirect = ×0.7
- **Evidence Multiplier** — Case Study = ×1.0, Independent Trial = ×0.95, Vendor Claim = ×0.85, Unverified = ×0.70

**Final Score = Weighted Score × Directness Multiplier × Evidence Multiplier**

#### Tier Classification
| Tier | Score Range | Action |
|---|---|---|
| Tier 1 | ≥ 4.20 | Immediate outreach + decision pack |
| Tier 2 | 3.50 – 4.19 | Deeper research recommended |
| Archive | < 3.50 | Low priority |

#### Text-to-Score Classification
Many fields in the CSV are free text (e.g. "Onions and potatoes; Flevoland, Netherlands (150 ha case)"). The classifier converts these to numbers 1–5 using:
1. **Rules-based regex first** — keyword matching, percentage extraction, geography detection
2. **Anthropic Claude (fallback)** — for ambiguous text, asks the API to return just a number
3. **OpenAI GPT-4o Mini (fallback)** — if Anthropic is unavailable
4. **Default = 2** — if no API is available (rules-only mode)

All AI classification results are cached so the API is never called twice for the same value.

#### Week 1 Results (on 72 companies)
- **Tier 1:** 0 companies (none crossed 4.20)
- **Tier 2:** 7 companies — Desert Control, SupPlant, Manna Irrigation, Netafim GrowSphere, Talgil, Kilimo, Rivulis Irrigation
- **Archive:** 65 companies (including 15 fully Eliminated)
- All 6 benchmark companies validated within ±0.60 of expected manual scores

---

## 3. Week 2 — What Was Added

### Goal
Add an AI Research Agent that can take any new company name and automatically research it from scratch, build the structured evidence profile, and feed it through the existing Week 1 scoring engine — without any manual input.

### What Was Delivered

**A full end-to-end research + scoring pipeline** with three modes.

#### The AI Research Agent
Uses the Anthropic API with built-in web search (or OpenAI as fallback) to:
1. Search the company website, product pages, and case studies
2. Find external media, research papers, and partner announcements
3. Search specifically for arid/desert climate deployment evidence
4. Build a complete 14-field structured profile following the same 15-rule protocol used manually

The agent runs a multi-turn agentic loop (up to 12 web search iterations per company) until it has enough evidence to produce a full profile.

#### The 15-Rule Research Protocol (Enforced by the Agent)
The same protocol the client previously applied manually is now enforced programmatically:

- Every factual claim must cite a source URL + page title
- Arid climate proof requires a named geography (Israel, California, Australia, Chile, MENA/GCC) — no inference allowed
- If information cannot be verified from a source, it must be written as "Unverified" — no guessing
- Technology description must be 20–40 words, factual, no marketing language
- Minimum 2 independent sources required — otherwise Evidence Quality = Vendor Claim
- Evidence Quality hierarchy: Case Study > Independent Trial > Vendor Claim > Unverified

#### Quality Control Checks (Automatic)
After every research run, 4 QC checks are applied:

1. **Unverified Threshold** — if >5 of 11 fields are Unverified, a warning is raised: "Research incomplete. Consider manual verification."
2. **Arid Inference Block** — if Arid Climate Proof contains only generic phrases ("water saving", "efficient") without a named geography, it is overridden to "Unverified"
3. **Source Count Validation** — if fewer than 2 distinct source domains are found, Evidence Quality is forced to "Vendor Claim"
4. **Tech Description Length** — if Technology field is outside 20–40 words, a warning is logged

#### Research Cache
Every company researched is saved to `data/research_cache.json`. Re-running the same company skips the API call entirely and uses the cached profile. This avoids duplicate API costs and ensures consistent results across runs. Use `--force-refresh` to bypass.

#### New Pipeline Modes
Two new modes added to `main.py`:

- **Research Mode** — research and score a single company on demand
- **Batch Mode** — process a list of companies from a text file with a 2-second delay between calls

All results are saved per-company to `results/new_company_results/` and logged to `results/pipeline_log.txt`.

---

## 4. Complete File Structure

```
Development/
│
├── .env                            ← API keys (Anthropic + OpenAI)
├── .venv/                          ← Python virtual environment (local)
│
├── main.py                         ← Entry point — all three pipeline modes
├── requirements.txt                ← Python dependencies
│
├── data/
│   ├── companies.csv               ← Input: 72-company dataset (Week 1)
│   ├── new_companies.txt           ← Batch input: one company per line (Week 2)
│   └── research_cache.json         ← Cache: AI research results (auto-generated)
│
├── src/
│   ├── __init__.py
│   ├── loader.py                   ← CSV ingestion + field normalisation
│   ├── classifier.py               ← Text → numeric score (rules + AI fallback)
│   ├── scorer.py                   ← Stage 0 / 1 / 2 scoring logic + multipliers
│   ├── output.py                   ← CSV export, JSON summary, terminal report
│   ├── research_agent.py           ← AI web search agent (Week 2)
│   └── pipeline.py                 ← End-to-end research → score orchestrator (Week 2)
│
└── results/
    ├── scored_output.csv           ← Full ranked output (all 72 companies)
    ├── tier_summary.json           ← Tier 1 / Tier 2 / Archive breakdown
    ├── ai_cache.json               ← Cached AI field classifications (auto-generated)
    ├── pipeline_log.txt            ← Timestamped log of all research runs
    └── new_company_results/
        └── [CompanyName].json      ← Per-company: profile + scores + warnings
```

---

## 5. What Each File Does

### `main.py` — Entry Point
The orchestrator that routes between three modes based on the `--mode` argument.
- Loads environment variables from `.env` at startup
- Validates that a required API key is present for research/batch modes
- Delegates to the correct module for each mode
- Has no scoring or research logic of its own — purely wires things together

### `src/loader.py` — CSV Ingestion
Reads `companies.csv` and normalises every row into a consistent internal format.
- Maps 31 CSV column names to 14 internal field names (handles variations in column headers)
- Deduplicates companies by name — if the same company appears twice, the row with more content wins
- Strips whitespace, handles blank rows
- Returns a clean list of dicts ready for the scorer

### `src/classifier.py` — Text → Score Conversion
The intelligence layer that converts free-text field values into numeric scores 1–5.
- Six individual classifier functions, one per scoring factor
- Each classifier applies regex and keyword rules first (deterministic, no API cost)
- If the text is ambiguous, calls the Anthropic API, then OpenAI as fallback
- Applies cross-field signal adjustments (e.g. if Deployment Evidence says "globally" and Arid Proof confirms Israel, GCC Score is upgraded)
- All AI results are cached in `results/ai_cache.json` — no duplicate API calls

### `src/scorer.py` — Scoring Pipeline
Runs the complete three-stage scoring pipeline for a single company dict.
- **Stage 0:** Computes Irrigation Leverage (1–5) from Technology Class + keyword rules
- **Stage 1:** Evaluates all 5 elimination gates and returns Pass/Watchlist/Eliminate
- **Stage 2:** Calls classifier.py for numeric scores, applies weights, directness multiplier, evidence multiplier, and computes Final Score
- Assigns Tier (Tier 1 / Tier 2 / Archive)
- Eliminated companies are forced to Final Score = 0

### `src/output.py` — Results & Reporting
Handles all output generation for Mode 1 (score mode).
- `save_csv()` — writes ranked `scored_output.csv` with all 15 output columns
- `save_tier_summary()` — writes `tier_summary.json` with tier breakdown
- `print_terminal_report()` — prints the full formatted client-readable report to terminal
- `validate_results()` — checks 6 benchmark companies against expected scores; exits with error if any benchmark deviates by more than ±0.60

### `src/research_agent.py` — AI Web Search Agent (Week 2)
The AI research engine. Given a company name, performs live web research and produces a structured 14-field evidence profile.
- Primary: Anthropic `claude-sonnet-4-20250514` with `web_search_20250305` tool
  - Runs a multi-turn agentic loop (up to 12 iterations) until the model calls `end_turn`
- Fallback: OpenAI `gpt-4o` with `web_search_preview` tool (Responses API)
  - Single call — OpenAI handles the loop internally
- Parses the JSON profile from the model's response
- Runs 4 QC validation checks and may override fields or add warnings
- Caches all results in `data/research_cache.json` to avoid re-calling the API

### `src/pipeline.py` — Research → Score Bridge (Week 2)
Connects the research agent output to the scoring engine.
- `run_single()` — streams progress to terminal, calls research agent, maps profile fields to scorer input format, runs scorer, prints formatted result, saves per-company JSON
- `run_batch()` — reads `new_companies.txt`, calls `run_single()` for each company with a 2-second delay, prints batch summary
- Writes to `results/pipeline_log.txt` with timestamps for every run

---

## 6. The Scoring Framework (V4)

### Score Formula

```
Weighted_Score = (Water × 0.30) + (Deploy × 0.25) + (Arid × 0.20)
              + (Complexity × 0.10) + (Economic × 0.05) + (GCC × 0.10)

Final_Score = Weighted_Score × Directness_Multiplier × Evidence_Multiplier
```

### Directness Multiplier
| Technology Type | Multiplier |
|---|---|
| Direct irrigation technology (Control / Infrastructure) | × 1.0 |
| Irrigation decision support (Decision class) | × 0.9 |
| Indirect agriculture technology (robotics, analytics) | × 0.7 |

### Evidence Multiplier
| Evidence Quality | Multiplier |
|---|---|
| Case Study (documented commercial deployment) | × 1.0 |
| Independent Trial (university / third-party validation) | × 0.95 |
| Vendor Claim (company website only) | × 0.85 |
| Unverified (no credible evidence found) | × 0.70 |

### Known Benchmark Results (from prior manual scoring)
| Company | Expected Score | Expected Tier |
|---|---|---|
| SupPlant | ~4.19 | Tier 2 |
| Desert Control | ~4.10 | Tier 2 |
| Rivulis Irrigation | ~3.95 | Tier 2 |
| Netafim GrowSphere | ~3.66 | Tier 2 |
| Kilimo | ~3.56 | Tier 2 |
| Talgil | ~3.53 | Tier 2 |

The system validates against all 6 benchmarks on every run. An alert is raised if any score deviates by more than ±0.60.

---

## 7. Setup Instructions

### Prerequisites
- Python 3.10 or later
- An Anthropic API key and/or an OpenAI API key

### Step 1 — Create the virtual environment

Run this once from the `Development/` folder:

```bash
python -m venv .venv
```

### Step 2 — Activate the virtual environment

**Windows (Command Prompt):**
```cmd
.venv\Scripts\activate
```

**Windows (PowerShell):**
```powershell
.venv\Scripts\Activate.ps1
```

**Mac / Linux:**
```bash
source .venv/bin/activate
```

### Step 3 — Install dependencies

```bash
pip install -r requirements.txt
```

This installs: `anthropic`, `openai`, `python-dotenv`

### Step 4 — Configure API keys

Open the `.env` file in the project root and paste your keys:

```env
ANTHROPIC_API_KEY=sk-ant-your-key-here
OPENAI_API_KEY=sk-proj-your-key-here
```

Both keys are optional — the system uses Anthropic first and falls back to OpenAI. If only one key is provided, that key is used for everything.

For **Mode 1 (score existing database):** No API key is required unless a field is ambiguous and needs AI classification. Even then, the system falls back to a default score if no key is available.

For **Mode 2 and 3 (research new companies):** At least one API key is required.

---

## 8. How to Run — All Three Modes

> All commands are run from the `Development/` folder with the virtual environment active.

---

### Mode 1 — Score the existing 72-company database

```bash
python main.py --mode score
```

**Optional:**
```bash
python main.py --mode score --input data/companies.csv
```

**What happens:**
1. Loads and deduplicates all companies from the CSV
2. Scores every company through Stage 0 → 1 → 2
3. Prints a full terminal report (Tier 1, Tier 2, Archive, Validation Check)
4. Saves `results/scored_output.csv` and `results/tier_summary.json`
5. Validates against 6 benchmark companies and exits with error if tolerance is exceeded

**Time:** ~3 seconds for 72 companies (no API calls needed)

---

### Mode 2 — Research and score a single new company

```bash
python main.py --mode research --company "Company Name"
```

**With website (recommended for better results):**
```bash
python main.py --mode research --company "SupPlant" --website "https://supplant.me"
```

**With LinkedIn too:**
```bash
python main.py --mode research --company "SupPlant" --website "https://supplant.me" --linkedin "https://linkedin.com/company/supplant"
```

**Force re-research (bypass cache):**
```bash
python main.py --mode research --company "SupPlant" --force-refresh
```

**What happens:**
1. Checks `data/research_cache.json` — if the company was already researched, uses cached result (no API call)
2. If not cached: calls the AI agent to perform 3–4 web searches about the company
3. Parses the 14-field JSON profile from the model response
4. Runs 4 QC validation checks — may override fields or add warnings
5. Saves research profile to cache
6. Maps profile fields → scorer input format
7. Runs through Stage 0 → 1 → 2 scoring
8. Prints:
   - Full research profile (all 11 evidence fields + sources found)
   - Scoring breakdown (all 6 factors with scores and weights)
   - Multipliers applied (Directness + Evidence)
   - Final Score and Tier
   - Any QC warnings
9. Saves full result to `results/new_company_results/CompanyName.json`
10. Appends a timestamped entry to `results/pipeline_log.txt`

**Time:** 15–60 seconds per company (depends on API and web search speed)

---

### Mode 3 — Batch research multiple new companies

First, create or edit `data/new_companies.txt`:

```
# One company per line. Website is optional.
SupPlant, https://supplant.me
WaterBee, https://waterbee.com
New Company Name
Another Company, https://theirsite.com
```

Lines starting with `#` are treated as comments and skipped.

Then run:

```bash
python main.py --mode batch --input data/new_companies.txt
```

**What happens:**
- Reads all company entries from the file
- Runs Mode 2 (research + score) for each company in sequence
- Waits 2 seconds between companies to avoid rate limiting
- Prints progress as each company completes
- Prints a final batch summary (Tier 1 / Tier 2 / Archive counts)

**Time:** ~30–90 seconds per company, depending on API speed

---

## 9. API Key Fallback Chain

The system uses a strict priority order for all AI calls:

```
1. Anthropic API (claude-sonnet-4-20250514)
        ↓  if key missing or call fails
2. OpenAI API (gpt-4o / gpt-4o-mini)
        ↓  if key missing or call fails
3. Rules-only default (score = 2, or rules-based score)
```

This applies in two separate places:

| Where | Anthropic Model | OpenAI Model | Used For |
|---|---|---|---|
| `classifier.py` | claude-sonnet-4-20250514 | gpt-4o-mini | Scoring ambiguous text fields (1–5 integers) |
| `research_agent.py` | claude-sonnet-4-20250514 + web_search | gpt-4o + web_search_preview | Full company research (web search + profile generation) |

All AI classification results in `classifier.py` are cached in `results/ai_cache.json`.
All research results in `research_agent.py` are cached in `data/research_cache.json`.

---

## 10. Results & Output Files

| File | Generated By | Contents |
|---|---|---|
| `results/scored_output.csv` | Mode 1 | All 72 companies ranked by Final Score, with all 15 output columns |
| `results/tier_summary.json` | Mode 1 | Tier breakdown with company names, scores, and metadata |
| `results/ai_cache.json` | Mode 1 (if AI classification triggered) | Cached AI field classification results — prevents duplicate API calls |
| `results/pipeline_log.txt` | Mode 2 & 3 | Timestamped log of every research run with final score and tier |
| `results/new_company_results/*.json` | Mode 2 & 3 | Per-company file with full research profile, all scores, and QC warnings |
| `data/research_cache.json` | Mode 2 & 3 | Cached AI research profiles — re-running the same company uses this |

### CSV Output Columns (`scored_output.csv`)

| Column | Description |
|---|---|
| Company | Company name |
| Technology_Class | Decision / Measurement / Control / Infrastructure |
| Irrigation_Leverage | 1–5 (how directly it influences irrigation) |
| Stage1_Result | Pass / Watchlist / Eliminate |
| Water_Score | 1–5 |
| Deploy_Score | 1–5 |
| Arid_Score | 1–5 |
| Complexity_Score | 1–5 |
| Economic_Score | 1–5 |
| GCC_Score | 1–5 |
| Weighted_Score | Weighted sum before multipliers |
| Directness_Multiplier | 0.7 / 0.9 / 1.0 |
| Evidence_Multiplier | 0.70 / 0.85 / 0.95 / 1.00 |
| Final_Score | The final ranking score |
| Tier | Tier 1 / Tier 2 / Archive |

---

*Built for a GCC agrifood operator as part of a 2-week technology scouting automation sprint.*
*Week 1: Automated scoring of existing dataset. Week 2: AI-powered research agent for new companies.*

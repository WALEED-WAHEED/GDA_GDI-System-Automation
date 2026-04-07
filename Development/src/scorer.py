"""
scorer.py — Full GDA V4 scoring pipeline.

Stage 0 : Irrigation Leverage (1–5 label)
Stage 1 : Hard Elimination Gates  → Pass / Watchlist / Eliminate
Stage 2 : Weighted scoring (6 factors) + multipliers → Final Score + Tier
"""

import re
from src.classifier import classify_all_fields


# ---------------------------------------------------------------------------
# STAGE 0 — Irrigation Leverage
# ---------------------------------------------------------------------------

def compute_irrigation_leverage(company: dict) -> int:
    """
    5 = Direct irrigation control/delivery (automated valves, control systems)
    4 = Strong irrigation optimisation (plant sensors, closed-loop systems)
    3 = Irrigation decision support (satellite scheduling platforms)
    2 = Monitoring only (soil moisture monitoring without decision layer)
    1 = Indirect agriculture technology (robotics, crop analytics)
    """
    # Use pre-populated value from CSV if available and valid
    raw = company.get("Irrigation_Leverage_Raw", "").strip()
    if raw and raw.isdigit():
        val = int(raw)
        if 1 <= val <= 5:
            return val

    tech_class = company.get("Technology_Class", "").lower().strip()
    technology = company.get("Technology", "").lower()
    directness = company.get("Directness", "").lower()

    # Control → direct irrigation control
    if tech_class == "control":
        return 5

    # Infrastructure → direct irrigation delivery
    if tech_class == "infrastructure":
        # Filtration is enabler, not direct controller
        if any(k in technology for k in ["filtr", "filtration", "screen", "disc"]):
            return 3
        return 5

    # Measurement — distinguish decision-linked vs. monitoring-only
    if tech_class == "measurement":
        decision_linked = any(k in technology for k in [
            "scheduling", "decision", "recommendation", "prescri",
            "closed-loop", "automated", "automat",
        ])
        if decision_linked:
            return 4
        return 2

    # Decision class
    if tech_class == "decision" or "decision" in tech_class or "recommendation" in tech_class or "scheduling" in tech_class:
        return 3

    # Directness field hints
    if "direct irrigation" in directness or "control" in directness:
        return 5
    if "decision support" in directness:
        return 3
    if "indirect" in directness:
        return 1

    # Keyword fallback on technology description
    if any(k in technology for k in ["controller", "valve", "drip", "sprinkler", "emitter", "pivot"]):
        return 5
    if any(k in technology for k in ["soil moisture", "sensor", "probe", "tensiom"]):
        return 2
    if any(k in technology for k in ["satellite", "analytics", "ai platform", "decision"]):
        return 3
    if any(k in technology for k in ["robot", "harvest", "crop analytic", "yield"]):
        return 1

    return 2  # conservative default


# ---------------------------------------------------------------------------
# STAGE 1 — Hard Elimination Gates
# ---------------------------------------------------------------------------

def _gate_deployment(company: dict) -> bool:
    """Gate 1: Must have confirmed commercial deployments (not pilots only)."""
    ev = company.get("Deployment_Evidence", "").lower()
    eq = company.get("Evidence_Quality", "").lower()

    if eq == "unverified" or ev.strip().startswith("unverified"):
        return False

    # Pilot-only red flags
    pilot_only = ["pilot only", "no commercial", "no confirmed", "research only"]
    if any(k in ev for k in pilot_only):
        return False

    return True


def _gate_arid(company: dict) -> bool:
    """Gate 2: Must have deployment/trials in arid/semi-arid regions."""
    arid = company.get("Arid_Climate_Proof", "").lower()
    if arid.strip().startswith("unverified") or arid.strip() == "":
        return False
    return True


def _gate_irrigation_relevance(leverage: int) -> bool:
    """Gate 3: Irrigation Leverage ≥ 3."""
    return leverage >= 3


def _gate_scalability(company: dict) -> bool:
    """
    Gate 4: Deployable across ≥1,000 ha farming systems.
    Infer from Operational Complexity + Technology description.
    """
    complexity = company.get("Operational_Complexity", "").lower()
    technology = company.get("Technology", "").lower()

    # Highly complex bespoke systems may not scale
    if "bespoke" in technology or "custom installation" in technology:
        return False

    # Heavy infrastructure with no mention of scalability
    if "high" in complexity and not any(k in technology for k in ["global", "large", "1000", "hectare"]):
        return True  # give benefit of doubt unless clearly tiny

    return True


def _gate_commercial_maturity(company: dict) -> bool:
    """
    Gate 5: ≥3 years commercial operation.
    Infer from Deployment Evidence depth and company presence.
    """
    ev = company.get("Deployment_Evidence", "").lower()
    eq = company.get("Evidence_Quality", "").lower()

    # Unverified = likely not mature
    if eq == "unverified":
        return False

    # Look for temporal signals
    year_refs = re.findall(r"\b(19|20)\d{2}\b", ev)
    if year_refs:
        earliest = min(int(y) for y in year_refs)
        if 2025 - earliest >= 3:
            return True

    # Long-established signals
    maturity_signals = [
        "established", "long-standing", "founded", "decades",
        "global", "worldwide", "multi-country", "since 19", "since 20",
        "market leader", "leader in",
    ]
    if any(k in ev for k in maturity_signals):
        return True

    # Case studies imply maturity
    if eq == "case study":
        return True

    if eq in ("independent trial",):
        return True

    # Text length heuristic — detailed evidence usually means mature
    if len(ev.strip()) > 100:
        return True

    return False


def compute_stage1(company: dict, leverage: int) -> str:
    """
    Returns "Pass", "Watchlist", or "Eliminate".

    Hard fails on Gates 1, 2, 3 → Eliminate (or Watchlist if borderline).
    Soft fails on Gates 4, 5 → Watchlist.
    """
    g1 = _gate_deployment(company)
    g2 = _gate_arid(company)
    g3 = _gate_irrigation_relevance(leverage)
    g4 = _gate_scalability(company)
    g5 = _gate_commercial_maturity(company)

    hard_fails = [not g1, not g2, not g3]
    soft_fails = [not g4, not g5]

    n_hard = sum(hard_fails)
    n_soft = sum(soft_fails)

    if n_hard == 0 and n_soft == 0:
        return "Pass"
    elif n_hard >= 2:
        return "Eliminate"
    elif n_hard == 1 and n_soft >= 1:
        return "Eliminate"
    elif n_hard == 1:
        return "Watchlist"
    else:  # only soft fails
        return "Watchlist"


# ---------------------------------------------------------------------------
# STAGE 2 — Weighted Scoring + Multipliers
# ---------------------------------------------------------------------------

WEIGHTS = {
    "Water_Score": 0.30,
    "Deploy_Score": 0.25,
    "Arid_Score": 0.20,
    "Complexity_Score": 0.10,
    "Economic_Score": 0.05,
    "GCC_Score": 0.10,
}

EVIDENCE_MULTIPLIERS = {
    "case study": 1.00,
    "independent trial": 0.95,
    "vendor claim": 0.85,
    "unverified": 0.70,
}

DIRECTNESS_MULTIPLIERS = {
    "direct": 1.00,   # Control / Infrastructure (leverage ≥ 4 or class = control/infrastructure)
    "decision": 0.90, # Decision support
    "indirect": 0.70, # Indirect ag tech
}


def compute_directness_multiplier(company: dict, leverage: int) -> tuple[float, str]:
    """Returns (multiplier, label)."""
    tech_class = company.get("Technology_Class", "").lower()
    directness_field = company.get("Directness", "").lower()

    if tech_class in ("control", "infrastructure"):
        return 1.00, "Direct irrigation technology"

    if "direct irrigation" in directness_field and "decision" not in directness_field:
        return 1.00, "Direct irrigation technology"

    if leverage >= 4:
        return 1.00, "Direct irrigation technology"

    if tech_class == "decision" or "decision support" in directness_field or "recommendation" in tech_class or "scheduling" in tech_class:
        return 0.90, "Irrigation decision support"

    if leverage == 3:
        return 0.90, "Irrigation decision support"

    if leverage <= 1 or "indirect" in directness_field or "robot" in tech_class:
        return 0.70, "Indirect agriculture technology"

    # Measurement with no decision layer
    if tech_class == "measurement":
        return 0.90, "Irrigation decision support"

    return 0.90, "Irrigation decision support"


def compute_evidence_multiplier(company: dict) -> float:
    eq = company.get("Evidence_Quality", "").lower().strip()
    for key, mult in EVIDENCE_MULTIPLIERS.items():
        if key in eq:
            return mult
    return 0.85  # default: treat unknown as vendor claim


def compute_weighted_score(factor_scores: dict) -> float:
    return sum(factor_scores[f] * w for f, w in WEIGHTS.items())


def score_company(company: dict) -> dict:
    """
    Run the full pipeline for a single company.
    Returns a result dict with all computed values.
    """
    result = {
        "Company": company["Company"],
        "Technology_Class": company.get("Technology_Class", ""),
        "Country": company.get("Country", ""),
    }

    # Stage 0
    leverage = compute_irrigation_leverage(company)
    result["Irrigation_Leverage"] = leverage

    # Stage 1
    stage1 = compute_stage1(company, leverage)
    result["Stage1_Result"] = stage1

    # Stage 2 — classify text fields → numeric scores
    if stage1 == "Eliminate":
        # Still score, but will note Eliminate
        pass

    factor_scores = classify_all_fields(company)
    result.update(factor_scores)

    # Weighted score
    weighted = compute_weighted_score(factor_scores)
    result["Weighted_Score"] = round(weighted, 4)

    # Multipliers
    dir_mult, dir_label = compute_directness_multiplier(company, leverage)
    ev_mult = compute_evidence_multiplier(company)
    result["Directness_Multiplier"] = dir_mult
    result["Directness_Label"] = dir_label
    result["Evidence_Multiplier"] = ev_mult

    # Final score
    final = weighted * dir_mult * ev_mult
    if stage1 == "Eliminate":
        final = 0.0
    result["Final_Score"] = round(final, 4)

    # Tier
    if stage1 == "Eliminate":
        result["Tier"] = "Archive"
    elif final >= 4.2:
        result["Tier"] = "Tier 1"
    elif final >= 3.5:
        result["Tier"] = "Tier 2"
    else:
        result["Tier"] = "Archive"

    return result

"""
classifier.py — Derives numeric scores (1–5) from free-text field values.

Strategy:
  1. Rules-based classification first (fast, deterministic, free).
  2. If confidence is low (ambiguous text), fall back to Claude API.
  3. All AI results are cached in results/ai_cache.json so re-runs are free.
"""

import json
import os
import re
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Cache setup
# ---------------------------------------------------------------------------
_CACHE_PATH = Path(__file__).parent.parent / "results" / "ai_cache.json"
_cache: dict[str, int] = {}
_cache_dirty = False


def _load_cache() -> None:
    global _cache
    if _CACHE_PATH.exists():
        with open(_CACHE_PATH, encoding="utf-8") as fh:
            _cache = json.load(fh)


def _save_cache() -> None:
    if _cache_dirty:
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(_CACHE_PATH, "w", encoding="utf-8") as fh:
            json.dump(_cache, fh, indent=2)


def _cache_key(field_name: str, value: str) -> str:
    return f"{field_name}::{value[:200]}"


# ---------------------------------------------------------------------------
# AI fallback
# ---------------------------------------------------------------------------

def _build_prompt(field_name: str, value: str, rubric: str) -> str:
    return (
        f"You are classifying irrigation technology data for a GCC deployment assessment.\n\n"
        f"Field: {field_name}\n"
        f"Value: {value}\n\n"
        f"Scoring rubric:\n{rubric}\n\n"
        f"Return ONLY a single integer (1, 2, 3, 4, or 5). No explanation."
    )


def _try_anthropic(prompt: str) -> int:
    import anthropic
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=10,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = response.content[0].text.strip()
    return int(re.search(r"[1-5]", raw).group())


def _try_openai(prompt: str) -> int:
    import openai
    client = openai.OpenAI()  # reads OPENAI_API_KEY from env
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        max_tokens=10,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = response.choices[0].message.content.strip()
    return int(re.search(r"[1-5]", raw).group())


def _classify_with_ai(field_name: str, value: str, rubric: str) -> int:
    """Classify a field value using AI. Tries Anthropic → OpenAI → rules default (2)."""
    global _cache_dirty
    key = _cache_key(field_name, value)
    if key in _cache:
        return _cache[key]

    prompt = _build_prompt(field_name, value, rubric)
    score: Optional[int] = None

    # 1. Try Anthropic
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            score = _try_anthropic(prompt)
            print(f"  [AI] Anthropic classified {field_name}")
        except Exception as e:
            print(f"  [AI] Anthropic failed for {field_name}: {e}")

    # 2. Try OpenAI as fallback
    if score is None and os.environ.get("OPENAI_API_KEY"):
        try:
            score = _try_openai(prompt)
            print(f"  [AI] OpenAI classified {field_name}")
        except Exception as e:
            print(f"  [AI] OpenAI failed for {field_name}: {e}")

    # 3. Rules-only default
    if score is None:
        print(f"  [AI] No API available for {field_name} — defaulting to 2")
        score = 2

    _cache[key] = score
    _cache_dirty = True
    return score


# ---------------------------------------------------------------------------
# Individual field classifiers
# ---------------------------------------------------------------------------

def classify_water_impact(text: str, tech_class: str = "") -> int:
    """
    1 = No clear irrigation impact
    2 = Indirect efficiency improvement / Unverified
    3 = Improves irrigation decisions but savings unclear
    4 = Documented 10-25% irrigation reduction
    5 = Documented >25% water reduction OR transformative irrigation technology

    Derive from: Water Impact field
    """
    t = text.lower()
    tc = tech_class.lower()

    # Hard unverified with no other content
    if _is_strictly_unverified(t):
        # Infrastructure drip/emitter companies get a floor of 3 even unverified
        # because drip irrigation is an industry-proven water saver
        if tc == "infrastructure":
            return 3
        return 2

    # Look for explicit percentage figures
    pct_matches = re.findall(r"(\d+)\s*[%\%]|(\d+)\s*[\-\u2013\u2014]+\s*(\d+)\s*[%\%]", t)
    percentages: list[int] = []
    for m in re.findall(r"(\d+)\s*[\-\u2013\u2014]+\s*(\d+)\s*%|(\d+)\s*%", t):
        if m[0] and m[1]:
            percentages.extend([int(m[0]), int(m[1])])
        elif m[2]:
            percentages.append(int(m[2]))

    if percentages:
        max_pct = max(percentages)
        if max_pct > 25:
            return 5
        elif max_pct >= 10:
            return 4
        else:
            return 3

    # Keyword signals for strong savings (>25% or transformative)
    strong_savings = [
        "35-50%", "35\u201350%", "30%", "40%", "50%",
        "significant water saving", "major reduction", "transformative",
        ">25%", "over 25%", "more than 25%",
        "35%", "substantial water",
    ]
    if any(k in t for k in strong_savings):
        return 5

    # Automated control systems and optimisation → documented-style claims (4)
    # Control-class companies with automation typically achieve 10-25% savings
    automated_control = [
        "automated irrigation control", "automates irrigation",
        "automation of irrigation", "automated valve",
        "closes the loop", "closed-loop irrigation",
    ]
    if any(k in t for k in automated_control):
        return 4

    # Optimisation / efficiency signals with quantification context (3-4)
    quant_medium = [
        "10-25%", "10\u201325%", "15%", "13%", "20%",
        "up to 25%", "up to 20%", "up to 30%",
        "reduce irrigation by", "reduction in irrigation",
        "saves water by",
    ]
    if any(k in t for k in quant_medium):
        return 4

    # Medium savings — improves decisions or efficiency without clear quantification
    medium_savings = [
        "water saving", "water reduction", "irrigation reduction",
        "reduced water", "saves water", "water efficiency",
        "improve irrigation", "improves irrigation",
        "irrigation efficiency", "irrigation optimiz", "irrigation optimis",
        "optimised irrigation", "optimized irrigation",
        "irrigation decision", "irrigation scheduling",
        "efficient irrigation", "precision irrigation",
        "reduce water use", "reduce water consumption",
    ]
    if any(k in t for k in medium_savings):
        # Control/Decision class with efficiency mention → 4 (they deliver more than just decisions)
        if tc in ("control",) and any(k in t for k in ["optimiz", "optimis", "efficiency", "scheduling"]):
            return 4
        return 3

    # Indirect / enabler
    indirect = [
        "improves reliability", "filtration", "reduces runoff",
        "water productivity", "energy saving", "labour saving",
        "cost saving",
    ]
    if any(k in t for k in indirect):
        return 2

    # Infrastructure companies get a floor of 3 (drip/emitter = proven efficiency)
    if tc == "infrastructure":
        return 3

    return 2


def classify_deployment_evidence(text: str) -> int:
    """
    1 = No confirmed commercial deployment
    2 = Limited pilots or early deployments
    3 = Commercial deployments on several farms
    4 = Deployment across multiple regions/crop systems
    5 = Large-scale commercial adoption (multi-country or major growers)
    """
    t = text.lower()

    if _is_strictly_unverified(t):
        return 1

    # Strong signals for large scale (5)
    large_scale = [
        "multi-country", "multiple country", "global deployment", "globally",
        "worldwide", "80 countries", "100 countries", "50 countries",
        "large-scale commercial", "major growers", "thousands of",
        "millions of", "market leader",
        "global commercial", "commercial adoption",
    ]
    if any(k in t for k in large_scale):
        return 5

    # "global" as standalone with commercial/deployment context
    if re.search(r"\bglobal\b", t) and any(k in t for k in ["commercial", "deployment", "farms", "operations"]):
        return 4

    # Multiple regions / crops (4)
    region_signals = [
        "australia", "california", "israel", "europe", "latin america",
        "north america", "south america", "middle east", "africa",
        "usa", "united states", "chile", "spain", "france",
        "multiple region", "multiple country", "several country", "several region",
        "across crops", "multiple crop", "various crop",
    ]
    region_count = sum(1 for k in region_signals if k in t)
    if region_count >= 2:
        return 4

    # Specific large commercial projects (3)
    # Look for hectare amounts (≥200 ha suggests commercial scale)
    ha_matches = re.findall(r"(\d[\d,]+)\s*h(?:a|ectare)", t)
    if ha_matches:
        max_ha = max(int(h.replace(",", "")) for h in ha_matches)
        if max_ha >= 500:
            return 4
        elif max_ha >= 100:
            return 3

    # Named projects + specific country → commercial (3)
    commercial_signals = [
        "commercial farm", "commercial deployment", "commercial operation",
        "commercial install", "several farm", "multiple farm",
        "case study", "case studies",
        "monitored over 20", "deployed in",  # timeframes signal commercial phase
        "kibbutz", "plantation", "orchard conversion",
    ]
    if any(k in t for k in commercial_signals):
        return 3

    # Pilots / early / research (2)
    pilot = [
        "pilot", "trial", "early deployment", "limited deployment",
        "research institution", "testimonial", "limited pilots",
    ]
    if any(k in t for k in pilot):
        return 2

    # Has meaningful text (not empty / not just unverified)
    if len(t.strip()) > 80:
        return 2

    return 1


def classify_arid_climate(text: str) -> int:
    """
    1 = No evidence in water-scarce environments / Unverified
    2 = Temperate deployments only
    3 = Mediterranean climate deployments
    4 = Proven in arid/semi-arid agriculture (Israel, California, Australia)
    5 = Proven in desert agriculture or GCC-like conditions
    """
    t = text.lower()

    if _is_strictly_unverified(t):
        return 1

    # GCC / desert level (5)
    gcc_desert = [
        "uae", "saudi", "qatar", "kuwait", "oman", "bahrain", "gcc",
        "desert", "gulf state", "mena region",
        "abu dhabi", "dubai", "riyadh",
    ]
    if any(k in t for k in gcc_desert):
        return 5

    # Proven arid (4)
    arid_proven = [
        "israel", "california", "australia", "semi-arid", "arid climate",
        "south africa", "spain", "morocco", "chile", "peru",
        "central valley", "negev", "jordan valley",
        "water-stressed", "water stressed", "arid condition",
        "maipo",  # Chile's semi-arid wine/almond region
    ]
    if any(k in t for k in arid_proven):
        return 4

    # Mediterranean (3)
    med = [
        "mediterranean", "italy", "greece", "portugal", "turkey",
        "south australia", "western australia",
    ]
    if any(k in t for k in med):
        return 3

    # Temperate (2)
    temperate = [
        "netherlands", "france", "germany", "uk ", "england", "belgium",
        "denmark", "europe", "canada", "temperate",
        "flevoland", "north america",
    ]
    if any(k in t for k in temperate):
        return 2

    if len(t.strip()) > 30:
        return 2

    return 1


def classify_operational_complexity(text: str) -> int:
    """
    5 = Low / Software only
    4 = Low-Moderate / Sensors or light infrastructure
    3 = Moderate hardware integration
    2 = Heavy hardware deployment / High complexity
    1 = Major infrastructure change required
    """
    t = text.lower()

    # Explicit level phrases first (most reliable)
    if re.search(r"\blow[\s\-\u2013]*moderate\b", t):
        return 4
    if re.search(r"\bmoderate[\s\-\u2013]*high\b", t):
        return 2
    if re.search(r"\bhigh\b", t):
        return 2
    if re.search(r"\bmoderate\b", t):
        return 3
    if re.search(r"\blow\b", t):
        return 5

    # Keyword signals
    if any(k in t for k in ["saas", "software only", "no hardware", "cloud platform"]):
        return 5
    if any(k in t for k in ["sensor", "light hardware", "minimal hardware", "probe"]):
        return 4
    if any(k in t for k in ["major infrastructure", "heavy hardware", "significant install", "capex"]):
        return 2

    return 3


def classify_economic_model(text: str) -> int:
    """
    1 = High CAPEX infrastructure project
    2 = Significant hardware + installation
    3 = Hardware + software subscription
    4 = Subscription + light hardware
    5 = Pure SaaS / data platform
    """
    t = text.lower()

    if _is_strictly_unverified(t):
        return 3  # neutral default

    # Pure SaaS (5) — subscription with no hardware
    saas_terms = ["saas subscription", "annual subscription", "data platform", "saas platform subscription"]
    if any(k in t for k in saas_terms) and "hardware" not in t:
        return 5
    if t.strip() in ("saas subscription", "annual subscription"):
        return 5

    # SaaS + optional hardware (4-5)
    if "saas" in t and "optional" in t:
        return 4
    if "subscription" in t and "optional" in t:
        return 4
    if "saas" in t and "sensor" not in t and "hardware" not in t:
        return 5
    if "subscription" in t and ("sensor hardware" in t or "light" in t):
        return 4
    if "saas" in t and "hardware" in t:
        return 3
    if "subscription" in t and "hardware" in t:
        return 3

    # Standalone SaaS mention
    if "saas" in t:
        return 4

    # Hardware CAPEX projects (1-2)
    # CAPEX with bundled digital/services layer → 2 (not pure 1)
    is_capex = any(k in t for k in ["turnkey", "capex"])
    has_digital = any(k in t for k in ["digital", "service", "software", "platform", "saas"])
    if is_capex and has_digital:
        return 2
    if is_capex or "project-based" in t:
        return 1
    if "hardware sales" in t and "subscription" not in t:
        return 2
    if "hardware" in t and "installation" in t and "subscription" not in t:
        return 2
    if "hardware" in t and "subscription" not in t:
        return 2

    return 3


def classify_gcc_readiness(arid_text: str, gcc_relevance_text: str) -> int:
    """
    Combines Arid Climate Proof + GCC Relevance into a 1-5 score.
    5 = Proven in GCC or desert / widely used in arid globally
    4 = Proven in arid agriculture (Israel, California etc.)
    3 = Mediterranean / semi-arid with High GCC relevance
    2 = Temperate with Medium relevance
    1 = No suitability evidence
    """
    combined = (arid_text + " " + gcc_relevance_text).lower()
    gcc_rel = gcc_relevance_text.lower().strip()

    # GCC proven (5) — direct GCC/desert references
    if any(k in combined for k in ["uae", "saudi", "qatar", "kuwait", "oman", "gcc",
                                    "desert agriculture", "abu dhabi", "dubai", "riyadh"]):
        return 5

    # Widely used in arid regions (5) — strong arid marker from GCC Relevance field
    if "widely used in arid" in combined or "proven in arid" in combined:
        return 5

    # Strong arid proof with High GCC relevance (4-5)
    has_arid_proof = any(k in combined for k in [
        "israel", "california", "australia", "semi-arid", "arid",
        "chile", "south africa", "spain", "morocco", "negev",
    ])

    if has_arid_proof:
        # High GCC relevance + proven arid → Israeli/arid tech that often deploys to GCC
        if gcc_rel.startswith("high"):
            return 4
        return 4

    # Mediterranean
    if any(k in combined for k in ["mediterranean", "spain", "italy", "morocco"]):
        return 3

    # GCC relevance helps without arid proof
    if gcc_rel.startswith("high"):
        return 3
    if gcc_rel.startswith("medium"):
        return 2

    return 1


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_strictly_unverified(text: str) -> bool:
    """Return True only when the field is JUST 'Unverified' with no other content."""
    t = text.lower().strip()
    # Remove common source citation patterns before checking
    t_clean = re.sub(r"source:.*", "", t).strip()
    # Check if the meaningful content starts with 'unverified'
    return t_clean.startswith("unverified") and len(t_clean) < 60


# ---------------------------------------------------------------------------
# Public entry point used by scorer.py
# ---------------------------------------------------------------------------

def classify_all_fields(company: dict, use_ai_fallback: bool = True) -> dict:
    """
    Given a normalised company dict (from loader.py), return a dict with
    all numeric scores for Stage 2.

    Cross-field signals are applied after individual field classification
    to handle cases where one field's text informs another field's score.
    """
    scores: dict = {}
    tc = company.get("Technology_Class", "")
    gcc_rel = company.get("GCC_Relevance", "").lower()
    arid_text = company.get("Arid_Climate_Proof", "").lower()
    deploy_text = company.get("Deployment_Evidence", "").lower()
    eq = company.get("Evidence_Quality", "").lower()

    scores["Water_Score"] = classify_water_impact(
        company.get("Water_Impact", ""), tech_class=tc
    )
    scores["Deploy_Score"] = classify_deployment_evidence(
        company.get("Deployment_Evidence", "")
    )
    scores["Arid_Score"] = classify_arid_climate(
        company.get("Arid_Climate_Proof", "")
    )
    scores["Complexity_Score"] = classify_operational_complexity(
        company.get("Operational_Complexity", "")
    )
    scores["Economic_Score"] = classify_economic_model(
        company.get("Economic_Model", "")
    )
    scores["GCC_Score"] = classify_gcc_readiness(
        company.get("Arid_Climate_Proof", ""),
        company.get("GCC_Relevance", ""),
    )

    # -----------------------------------------------------------------------
    # CROSS-FIELD SIGNAL ADJUSTMENTS
    # These resolve cases where one field strongly implies another's score.
    # -----------------------------------------------------------------------

    # 1. If GCC Relevance says "widely used in arid" the company has broad
    #    arid deployment — ensure Deploy >= 4 (multiple regions implied).
    if "widely used in arid" in gcc_rel and scores["Deploy_Score"] < 4:
        scores["Deploy_Score"] = 4

    # 2. If deployment text says "globally" AND arid proof mentions Israel/arid
    #    AND GCC Relevance is High → the company operates at scale in arid GCC
    #    contexts → GCC = 5.
    if (
        "globally" in deploy_text
        and any(k in arid_text for k in ["israel", "arid", "semi-arid"])
        and gcc_rel.startswith("high")
    ):
        scores["GCC_Score"] = 5

    # 3. For Control-class companies with no quantified water evidence,
    #    ensure Water >= 3 (control systems provably influence irrigation).
    if tc.lower() == "control" and scores["Water_Score"] < 3:
        scores["Water_Score"] = 3

    return scores


# Initialise cache on import
_load_cache()

import atexit
atexit.register(_save_cache)

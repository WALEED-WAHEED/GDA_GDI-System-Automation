"""
research_agent.py — AI-powered company research using Anthropic web search.

Given a company name (+ optional website/LinkedIn), produces a structured
evidence profile compatible with the Week 1 scoring engine.

Research uses ONLY the Anthropic API with the built-in web_search tool.
"""

import json
import os
import re
import atexit
from pathlib import Path

RESEARCH_CACHE_PATH = Path(__file__).parent.parent / "data" / "research_cache.json"
_research_cache: dict = {}
_cache_dirty = False


def _load_research_cache() -> None:
    global _research_cache
    if RESEARCH_CACHE_PATH.exists():
        with open(RESEARCH_CACHE_PATH, encoding="utf-8") as fh:
            _research_cache = json.load(fh)


def _save_research_cache() -> None:
    if _cache_dirty:
        RESEARCH_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(RESEARCH_CACHE_PATH, "w", encoding="utf-8") as fh:
            json.dump(_research_cache, fh, indent=2)


# ─────────────────────────────────────────────────────────────────────────────
# System prompt — 15-rule research protocol
# ─────────────────────────────────────────────────────────────────────────────

RESEARCH_SYSTEM_PROMPT = """You are a technology research analyst for a GCC agrifood operator evaluating irrigation technologies.

Your job is to research a company and produce a structured evidence profile following a strict 15-rule protocol.

CRITICAL RULES (apply to every field):
1. Never infer — if information cannot be verified from a source, write "Unverified"
2. Every claim must cite a specific source: URL — Page Title (not generic homepages)
3. Arid climate proof requires named geography: Israel, California Central Valley, Australia (Murray-Darling/desert), Chile, Mediterranean, or MENA/GCC only
4. Technology description must be 20-40 words, factual, no marketing language
5. Evidence Quality: Case Study > Independent Trial > Vendor Claim > Unverified

Technology_Class must be exactly one of:
  "Decision"        = irrigation scheduling / recommendation systems
  "Measurement"     = sensors, monitoring systems
  "Control"         = automated irrigation operation / valve control
  "Infrastructure"  = irrigation hardware systems (drip, pivot, emitters)

Operational_Complexity must be exactly one of: Low | Low-Moderate | Moderate | High

Evidence_Quality must be exactly one of:
  "Case Study"       = documented commercial deployment with named location
  "Independent Trial" = university or third-party research validation
  "Vendor Claim"     = vendor website only, no external validation
  "Unverified"       = no credible evidence found

Directness must be exactly one of:
  "Direct irrigation technology"
  "Irrigation decision support"
  "Indirect agriculture technology"

GCC_Relevance format: "High / Medium / Low - [10 word explanation]"

You will use web search to find information. Search at least 3-4 times per company:
  1. Company website (homepage + case studies / deployment pages)
  2. External media or research validation
  3. Specific deployment evidence
  4. Arid / desert agriculture evidence

Return ONLY a valid JSON object with these exact fields (no markdown, no explanation):
{
  "Company": "",
  "Technology_Class": "",
  "Technology": "",
  "Water_Impact": "",
  "Deployment_Evidence": "",
  "System_Requirements": "",
  "Operational_Complexity": "",
  "Economic_Model": "",
  "Arid_Climate_Proof": "",
  "Evidence_Quality": "",
  "Key_Risks": "",
  "GCC_Relevance": "",
  "Directness": "",
  "Research_Sources": []
}"""

REQUIRED_FIELDS = [
    "Company", "Technology_Class", "Technology", "Water_Impact",
    "Deployment_Evidence", "System_Requirements", "Operational_Complexity",
    "Economic_Model", "Arid_Climate_Proof", "Evidence_Quality",
    "Key_Risks", "GCC_Relevance", "Directness", "Research_Sources",
]

# The 11 fields checked for unverified threshold (Rule 12)
VERIFIABLE_FIELDS = [
    "Water_Impact", "Deployment_Evidence", "Arid_Climate_Proof",
    "Evidence_Quality", "Key_Risks", "GCC_Relevance", "Directness",
    "System_Requirements", "Operational_Complexity", "Economic_Model", "Technology",
]

ARID_VALID_GEOGRAPHIES = [
    "israel", "california", "australia", "chile", "mediterranean",
    "mena", "gcc", "uae", "saudi", "qatar", "kuwait", "oman", "bahrain",
    "morocco", "jordan", "negev", "central valley", "semi-arid", "desert",
    "south africa", "spain", "peru", "maipo",
]

ARID_INFERENCE_ONLY_PHRASES = [
    "water saving", "efficient", "reduces water", "drip irrigation",
]


# ─────────────────────────────────────────────────────────────────────────────
# Agentic loop — Anthropic web search (primary)
# ─────────────────────────────────────────────────────────────────────────────

def _build_user_message(company_name: str, website: str, linkedin: str) -> str:
    return (
        f"Research this irrigation/water-efficiency technology company and produce a structured profile.\n\n"
        f"Company: {company_name}\n"
        f"Website: {website if website else 'Unknown — search for it'}\n"
        f"LinkedIn: {linkedin if linkedin else 'Unknown'}\n\n"
        f"Follow the 15-rule protocol exactly. Use web search to find:\n"
        f"1. What the technology does (their website, product pages)\n"
        f"2. Water savings evidence (case studies, trial results, deployment pages)\n"
        f"3. Deployment evidence (specific farms, crops, geographies)\n"
        f"4. Arid climate proof (Israel, California, Australia, Chile, MENA only)\n"
        f"5. External validation (media coverage, research papers, partner announcements)\n\n"
        f"Remember: mark any unverifiable claim as \"Unverified\". Do not infer."
    )


def _run_anthropic_agent(company_name: str, website: str, linkedin: str) -> str:
    """
    Research via Anthropic claude-sonnet with web_search tool.
    Implements a proper agentic loop for multi-turn tool use.
    """
    import anthropic
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env

    messages = [{"role": "user", "content": _build_user_message(company_name, website, linkedin)}]
    final_text = ""
    max_iterations = 12

    for _ in range(max_iterations):
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=4000,
            tools=[{"type": "web_search_20250305", "name": "web_search"}],
            system=RESEARCH_SYSTEM_PROMPT,
            messages=messages,
        )

        for block in response.content:
            if hasattr(block, "type") and block.type == "text":
                final_text = block.text

        if response.stop_reason == "end_turn":
            break

        if response.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": response.content})
            tool_results = []
            for block in response.content:
                if hasattr(block, "type") and block.type == "tool_use":
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": "",
                    })
            if tool_results:
                messages.append({"role": "user", "content": tool_results})
        else:
            break

    return final_text


# ─────────────────────────────────────────────────────────────────────────────
# OpenAI web search fallback (Responses API)
# ─────────────────────────────────────────────────────────────────────────────

# OpenAI system prompt — same rules, slightly adapted formatting
_OPENAI_SYSTEM_PROMPT = RESEARCH_SYSTEM_PROMPT  # reuse identical instructions


def _run_openai_agent(company_name: str, website: str, linkedin: str) -> str:
    """
    Research via OpenAI gpt-4o with web_search_preview tool (Responses API).
    Used as fallback when Anthropic API is unavailable.
    """
    from openai import OpenAI
    client = OpenAI()  # reads OPENAI_API_KEY from env

    response = client.responses.create(
        model="gpt-4o",
        tools=[{"type": "web_search_preview"}],
        instructions=_OPENAI_SYSTEM_PROMPT,
        input=_build_user_message(company_name, website, linkedin),
    )

    # Extract plain text from the response output
    return response.output_text


def _run_research_agent(company_name: str, website: str, linkedin: str) -> str:
    """
    Try Anthropic first, fall back to OpenAI, raise if both unavailable.
    """
    # 1. Anthropic (primary)
    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            print("    [API] Using Anthropic web search...")
            return _run_anthropic_agent(company_name, website, linkedin)
        except Exception as e:
            print(f"    [API] Anthropic failed: {e}")

    # 2. OpenAI (fallback)
    if os.environ.get("OPENAI_API_KEY"):
        try:
            print("    [API] Falling back to OpenAI web search...")
            return _run_openai_agent(company_name, website, linkedin)
        except Exception as e:
            print(f"    [API] OpenAI failed: {e}")

    raise RuntimeError(
        "No API available for research. Set ANTHROPIC_API_KEY or OPENAI_API_KEY in your .env file."
    )


# ─────────────────────────────────────────────────────────────────────────────
# Parsing + Quality Control
# ─────────────────────────────────────────────────────────────────────────────

def _parse_profile(raw_text: str, company_name: str) -> dict:
    """Extract and normalise the JSON profile from the agent's response."""
    json_match = re.search(r'\{[\s\S]*\}', raw_text)
    if not json_match:
        raise ValueError(f"No JSON found in agent response for '{company_name}'")

    profile = json.loads(json_match.group())

    # Ensure all required fields exist
    for field in REQUIRED_FIELDS:
        if field not in profile:
            profile[field] = "Unverified"

    if not profile.get("Company"):
        profile["Company"] = company_name

    if not isinstance(profile.get("Research_Sources"), list):
        profile["Research_Sources"] = []

    return profile


def _validate_profile(profile: dict) -> list[str]:
    """
    Run all 4 quality control checks.
    Returns list of warning strings. May mutate profile to fix QC violations.
    """
    warnings = []

    # QC 1 — Unverified threshold (>5 of 11 verifiable fields)
    unverified_count = sum(
        1 for f in VERIFIABLE_FIELDS
        if str(profile.get(f, "")).strip().lower().startswith("unverified")
    )
    if unverified_count > 5:
        warnings.append(
            f"WARNING: Research incomplete ({unverified_count}/11 fields Unverified). "
            "Consider manual verification before using this score."
        )

    # QC 2 — Arid inference check (must have named geography, not just generic phrases)
    arid = str(profile.get("Arid_Climate_Proof", "")).lower()
    if not arid.startswith("unverified"):
        has_geography = any(g in arid for g in ARID_VALID_GEOGRAPHIES)
        only_inference = (
            not has_geography
            and any(p in arid for p in ARID_INFERENCE_ONLY_PHRASES)
        )
        if only_inference:
            profile["Arid_Climate_Proof"] = "Unverified"
            warnings.append(
                "QC: Arid_Climate_Proof contained no named geography — overridden to 'Unverified'"
            )

    # QC 3 — Source count (≥2 distinct domains required)
    sources = profile.get("Research_Sources", [])
    domains: set[str] = set()
    for s in sources:
        url = s.get("url", "") if isinstance(s, dict) else str(s)
        m = re.search(r"https?://(?:www\.)?([^/]+)", url)
        if m:
            domains.add(m.group(1))

    if len(domains) < 2:
        profile["Evidence_Quality"] = "Vendor Claim"
        warnings.append(
            f"QC: Only {len(domains)} source domain(s) found — "
            "Evidence_Quality overridden to 'Vendor Claim'"
        )

    # QC 4 — Technology description word count (20–40 words)
    tech_words = len(str(profile.get("Technology", "")).split())
    if tech_words < 20 or tech_words > 40:
        warnings.append(
            f"QC: Technology description is {tech_words} words (expected 20-40)"
        )

    return warnings


# ─────────────────────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────────────────────

def research_company(
    company_name: str,
    website: str = "",
    linkedin: str = "",
    force_refresh: bool = False,
) -> tuple[dict, list[str]]:
    """
    Research a company and return (profile_dict, warnings_list).

    Checks the cache first. Pass force_refresh=True to bypass the cache
    and re-call the Anthropic API.
    """
    global _cache_dirty
    cache_key = company_name.lower().strip()

    if not force_refresh and cache_key in _research_cache:
        cached = _research_cache[cache_key]
        return cached["profile"], cached.get("warnings", [])

    raw_text = _run_research_agent(company_name, website, linkedin)
    profile = _parse_profile(raw_text, company_name)
    warnings = _validate_profile(profile)

    _research_cache[cache_key] = {"profile": profile, "warnings": warnings}
    _cache_dirty = True
    _save_research_cache()

    return profile, warnings


# Initialise cache on import; auto-save on exit
_load_research_cache()
atexit.register(_save_research_cache)

"""
src/analysis/gap_analyzer.py
Compares resume against market analysis to produce a triaged gap report.
"""
from __future__ import annotations

import json
from pathlib import Path

from src.shared.llm import chat, structured_chat
from src.shared.logger import get_logger
from src.shared.schema import GapAnalysis, Resume

log = get_logger(__name__)

GAP_ANALYSIS_PROMPT = """\
You are a senior career coach specializing in tech job searches.

You have:
1. A candidate's structured resume data
2. A market analysis report showing what employers are currently looking for

Your task is to perform a thorough gap analysis.

## Instructions

**Strengths:** Identify skills and qualifications the candidate has that appear frequently
in the market analysis. Be specific — reference actual skills from both sources.

**Gaps:** For each gap, assign a triage level and a SPECIFIC, ACTIONABLE step:
- quick_win: Wording/framing issues (skill exists but isn't visible on resume)
- short_term: Can fix in days–weeks (tutorial, small project, free cert)
- medium_term: Weeks–months (learn framework, build portfolio project, contribute to OSS)
- long_term: Months–years (degree, years of experience in a new area)

BAD example: "Learn AWS"
GOOD example: "Complete AWS Cloud Practitioner certification — free tier + ~20 hours study on A Cloud Guru"

**Unique Value:** What does this candidate bring that isn't commonly listed but differentiates them?

**Overall Market Fit:** Write 2 paragraphs assessing how well this candidate fits
the current market. Be honest but encouraging.

---

RESUME DATA:
{resume_json}

MARKET ANALYSIS REPORT:
{market_report}
"""

GAP_REPORT_PROMPT = """\
You are a senior career coach. Write a clear, actionable gap analysis report in Markdown
for a job seeker based on the structured gap analysis data below.

Format it as follows:

# Resume Gap Analysis Report

## ✅ Your Strengths
[List each strength with a brief note on why it matters in this market]

## 🎯 Gaps by Priority

### ⚡ Quick Wins (do these first — just resume/wording changes)
[Each gap with specific action]

### 📅 Short-Term (days to weeks)
[Each gap with specific action and resources]

### 🗓️ Medium-Term (weeks to months)
[Each gap with specific action]

### 🔭 Long-Term (months to years)
[Each gap with specific action — be realistic]

## 💎 Your Unique Value
[Things that differentiate this candidate]

## 📊 Overall Market Fit
[The overall_market_fit text from gap analysis]

---
GAP ANALYSIS DATA:
{gap_json}
"""


async def run_gap_analysis(
    resume: Resume,
    market_report_path: Path,
    output_json_path: Path,
    output_report_path: Path,
    *,
    force: bool = False,
) -> tuple[GapAnalysis, str]:
    """
    Compare resume against market analysis, produce structured gap data + Markdown report.
    Returns (GapAnalysis, report_markdown).
    """
    if output_json_path.exists() and output_report_path.exists() and not force:
        log.debug("Gap analysis already exists — loading from disk")
        gap = GapAnalysis.model_validate_json(output_json_path.read_text())
        report = output_report_path.read_text()
        return gap, report

    market_report = market_report_path.read_text()
    resume_json = json.dumps(resume.model_dump(), indent=2)

    log.debug("Running structured gap analysis...")

    # ── Step 1: Structured gap extraction ─────────────────────────────────────
    gap = await structured_chat(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a career coach performing a thorough, specific gap analysis. "
                    "Be concrete and actionable. Avoid generic advice. Respond with JSON only."
                ),
            },
            {
                "role": "user",
                "content": GAP_ANALYSIS_PROMPT.format(
                    resume_json=resume_json,
                    market_report=market_report,
                ),
            },
        ],
        schema=GapAnalysis,
        max_tokens=6000,
    )

    log.debug(
        f"Gap analysis: {len(gap.strengths)} strengths, "
        f"{len(gap.gaps)} gaps, "
        f"{len(gap.unique_value)} unique value items"
    )

    # ── Step 2: Markdown report ────────────────────────────────────────────────
    log.debug("Generating Markdown gap report...")
    report = await chat(
        messages=[
            {
                "role": "system",
                "content": "You are a career coach. Write clear, encouraging, actionable Markdown.",
            },
            {
                "role": "user",
                "content": GAP_REPORT_PROMPT.format(
                    gap_json=gap.model_dump_json(indent=2)
                ),
            },
        ],
        max_tokens=4000,
        temperature=0.3,
    )

    # ── Save ──────────────────────────────────────────────────────────────────
    output_json_path.parent.mkdir(parents=True, exist_ok=True)
    output_json_path.write_text(gap.model_dump_json(indent=2))
    output_report_path.parent.mkdir(parents=True, exist_ok=True)
    output_report_path.write_text(report)

    log.debug(f"Gap analysis JSON saved → {output_json_path}")
    log.debug(f"Gap report saved → {output_report_path}")

    return gap, report
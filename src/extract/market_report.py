"""
src/extract/market_report.py
Aggregates all extracted job postings and generates a market analysis report.
"""
from __future__ import annotations

import json
from pathlib import Path

from src.shared.llm import chat
from src.shared.logger import get_logger
from src.shared.schema import JobPosting

log = get_logger(__name__)

REPORT_PROMPT = """\
You are a senior career coach and labour market analyst.

You have been given structured data extracted from {n} real job postings in the same domain.
Analyze these postings and write a thorough market analysis report in Markdown.

Your report must include:

## 1. Overview
- Number of postings analyzed, companies, locations
- General role/domain description

## 2. Most In-Demand Skills
- Top required hard skills (ranked by frequency)
- Top preferred skills
- Emerging or notable technologies

## 3. Experience & Seniority Trends
- Typical years of experience required
- Seniority distribution across postings

## 4. Education & Certifications
- Common education requirements
- Certifications mentioned

## 5. Compensation
- Salary ranges where available
- Notes on postings that didn't disclose salary

## 6. Role Patterns & Responsibilities
- Common responsibilities across postings
- Any interesting variations or specializations

## 7. Company & Culture Signals
- Industry/company type patterns
- Culture signals from research

## 8. Key Trends & Observations
- 3-5 notable observations a job seeker should know

Be specific and cite patterns you see (e.g., "6 of 8 postings required Docker").
Write for a job seeker who will use this report to guide their preparation.

---

JOB POSTING DATA:
{postings_json}
"""


async def generate_market_report(
    postings: list[JobPosting],
    output_path: Path,
) -> str:
    """
    Generate a Markdown market analysis report from extracted postings.
    Saves to disk and returns the Markdown string.
    """
    log.debug(f"Generating market report from {len(postings)} postings")

    # Serialize postings — drop company_research to save tokens, summarise key fields
    slim = [
        {
            "job_title": p.job_title,
            "company": p.company_name,
            "location": p.location,
            "remote_status": p.remote_status,
            "required_skills": p.required_skills,
            "preferred_skills": p.preferred_skills,
            "experience_years_min": p.experience_years_min,
            "experience_years_max": p.experience_years_max,
            "seniority_level": p.seniority_level,
            "education_requirements": p.education_requirements,
            "salary": p.salary.model_dump() if p.salary else None,
            "key_responsibilities": p.key_responsibilities[:5],  # first 5 to save tokens
            "company_research_snippet": (
                p.company_research[:300] if p.company_research else None
            ),
        }
        for p in postings
    ]

    prompt = REPORT_PROMPT.format(
        n=len(postings),
        postings_json=json.dumps(slim, indent=2),
    )

    report = await chat(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an expert career coach. Write clear, insightful, "
                    "actionable Markdown reports. Do not use filler phrases."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        max_tokens=6000,
        temperature=0.3,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(report)
    log.debug(f"Market report saved → {output_path} ({len(report):,} chars)")

    return report
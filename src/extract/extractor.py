"""
src/extract/extractor.py
Extracts structured data from a single job posting PDF.
Performs company research via Tavily search.
"""
from __future__ import annotations

import json
from pathlib import Path

from src.shared.llm import structured_chat
from src.shared.logger import get_logger
from src.shared.pdf import extract_text
from src.shared.schema import JobPosting
from src.shared.search import SearchTool

log = get_logger(__name__)


async def extract_posting(
    pdf_path: Path,
    output_path: Path,
    search_tool: SearchTool,
    *,
    force: bool = False,
) -> JobPosting | None:
    """
    Extract structured data from a job posting PDF.

    Skips extraction if the output JSON already exists (idempotent).
    Company research is performed via Tavily web search.

    Args:
        pdf_path:    Path to the raw PDF.
        output_path: Where to save the resulting JSON.
        search_tool: Shared SearchTool instance (respects call-count limit).
        force:       Re-extract even if output already exists.

    Returns:
        Extracted JobPosting, or None if extraction failed.
    """
    # ── Idempotency check ─────────────────────────────────────────────────────
    if output_path.exists() and not force:
        log.debug(f"Skipping {pdf_path.name} — already extracted ({output_path.name})")
        return JobPosting.model_validate_json(output_path.read_text())

    log.debug(f"Extracting posting: {pdf_path.name}")

    # ── 1. PDF → plain text ───────────────────────────────────────────────────
    text = extract_text(pdf_path)
    if not text:
        log.warning(f"Could not extract text from {pdf_path.name}. Skipping.")
        return None

    # Truncate to ~12 000 chars to stay within context limits
    if len(text) > 12_000:
        log.debug(f"Truncating {pdf_path.name} from {len(text):,} to 12,000 chars")
        text = text[:12_000]

    # ── 2. Structured LLM extraction ──────────────────────────────────────────
    try:
        posting: JobPosting = await structured_chat(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an expert recruiter parsing job postings. "
                        "Extract every field precisely from the text provided. "
                        "Never invent or hallucinate information. "
                        "If a field is not present in the posting, use null or an empty list. "
                        "For remote_status choose exactly one of: onsite, hybrid, remote, not_specified. "
                        "For seniority_level choose exactly one of: intern, coop, coop_intern, junior, mid, senior, lead, staff, principal, not_specified. "
                        "Use the job title as the primary signal: if the title says 'Intern' use intern; if it says 'Co-op' use coop. "
                        "Use coop_intern only if the title or the specific role description explicitly names both (e.g. 'Intern/Co-op'). "
                        "Ignore incidental co-op mentions in generic boilerplate (e.g. company-wide policy text about interns/co-ops). "
                        "Never use junior for intern or co-op roles. "
                        "If the seniority level is not explicitly stated in the job title or description, use not_specified — do not infer it."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Extract structured data from this job posting:\n\n{text}",
                },
            ],
            schema=JobPosting,
        )
    except Exception as exc:
        log.warning(f"Structured extraction failed for {pdf_path.name}: {exc}")
        return None

    log.debug(
        f"Extracted {len(posting.required_skills)} required skills, "
        f"{len(posting.preferred_skills)} preferred skills"
    )

    # Derive intern/coop seniority from the title — more reliable than LLM inference
    title_lower = posting.job_title.lower()
    title_has_intern = "intern" in title_lower
    title_has_coop = "co-op" in title_lower or "coop" in title_lower
    if title_has_intern or title_has_coop:
        correct = "coop_intern" if (title_has_intern and title_has_coop) else ("intern" if title_has_intern else "coop")
        if posting.seniority_level != correct:
            log.debug(f"Correcting seniority {posting.seniority_level!r} → {correct!r} from title")
            posting = posting.model_copy(update={"seniority_level": correct})
    log.debug(
        f"Salary field: "
        f"{'found — ' + (posting.salary.raw or '') if posting.salary else 'not found in posting'}"
    )

    # ── 3. Company research via web search ────────────────────────────────────
    company_context = await _research_company(posting.company_name, text[:500], search_tool)
    posting = posting.model_copy(update={"company_research": company_context})

    # ── 4. Persist to disk ────────────────────────────────────────────────────
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(posting.model_dump_json(indent=2))
    log.debug(f"Saved → {output_path}")

    return posting


async def _research_company(
    company_name: str,
    posting_snippet: str,
    search_tool: SearchTool,
) -> str:
    """
    Let the LLM decide what to search for, then produce a research summary.

    The LLM autonomously chooses queries based on the company name and posting
    content, using the web_search tool as many times as it needs (up to the
    search_tool call limit). Degrades gracefully on failure.
    """
    from src.shared.llm import research_chat

    try:
        summary = await research_chat(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a research assistant helping a job applicant evaluate a company. "
                        "Use the web_search tool to find out: company size and industry, what the "
                        "company does, recent news or developments, and culture signals (Glassdoor "
                        "reviews, engineering blogs, social media). "
                        "When you have enough information, write a 200-300 word summary covering "
                        "these topics. Be factual and concise — focus on what a job applicant needs to know."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Research '{company_name}' for a job application. "
                        f"Context from the posting: {posting_snippet}"
                    ),
                },
            ],
            search_tool=search_tool,
        )
        return summary or "Company research unavailable — no summary produced."
    except Exception as exc:
        log.warning(f"Company research failed for '{company_name}': {exc}")
        return "Company research unavailable."
"""
src/advisor/advisor.py
Phase 3 — Application Advisor engine.

Given a new job posting, loads Phase 1 & 2 context and produces a full
ApplicationReport covering: fit assessment, resume adaptation, cover letter
guidance, interview prep, and optional extras (cover letter draft,
resume rewrite, conversation mode).
"""
from __future__ import annotations

import json
from pathlib import Path

from src.shared.llm import chat, structured_chat
from src.shared.logger import get_logger
from src.shared.schema import (
    ApplicationReport,
    FitAssessment,
    GapAnalysis,
    JobPosting,
    Resume,
)
from src.shared.search import SearchTool

log = get_logger(__name__)

# ── Score → recommendation mapping ───────────────────────────────────────────
# System designed to encourage applying. "Don't apply" is never the answer
# for a reasonable match.
_SCORE_MAP = [
    (80, "strong_apply",  "Strong Fit — Apply Now"),
    (50, "apply",         "Good Fit — Apply and Highlight Your Strengths"),
    (30, "stretch_apply", "Stretch Role — Worth Applying If It Excites You"),
    (0,  "growth_target", "Growth Target — Consider Applying to Build Toward This"),
]


def _score_to_recommendation(score: int) -> tuple[str, str]:
    for threshold, key, label in _SCORE_MAP:
        if score >= threshold:
            return key, label
    return "growth_target", "Growth Target"


# ── Prompts ───────────────────────────────────────────────────────────────────

_FIT_PROMPT = """\
You are a career coach helping a candidate assess their fit for a job.

Your scoring philosophy: ENCOURAGE applying. Most job postings describe an ideal
candidate, not a minimum bar. Candidates often undersell themselves. Your score
should reflect realistic fit, not perfection.

Score ranges:
- 80-100: Strong fit, candidate clearly meets core requirements
- 50-79:  Good fit, meets most core requirements, some gaps are acceptable
- 30-49:  Stretch, candidate is growing into this role — worth applying
- 0-29:   Significant gaps — frame as a growth target, not a rejection

For each required skill: mark match (have it), gap (don't have it), or partial.
For each preferred skill: same.

Be specific in scoring_breakdown. Show your math:
e.g. "6/8 required skills matched (75%), experience meets requirement,
education meets requirement — overall 78%"

---
JOB POSTING:
{posting_json}

CANDIDATE RESUME:
{resume_json}

MARKET CONTEXT (for calibration):
{market_report}

KNOWN GAPS (from prior analysis):
{gap_json}
"""

_RESUME_ADAPT_PROMPT = """\
You are an ATS and resume expert. Give specific, concrete resume adaptation advice
for this exact posting. NOT generic advice.

Good: "Move Python to the top of your skills list — it's the first required skill listed"
Bad:  "Highlight relevant skills"

Good: "Reframe your 'API development' bullet at CompanyX to say 'designed RESTful APIs
       serving 50k daily users' — matches their 'high-traffic systems' requirement"
Bad:  "Quantify your achievements"

Give:
- priority_changes: Top 3-5 highest-impact changes, most important first
- keyword_additions: ATS keywords from the posting missing from the resume
- reframing_suggestions: Existing experience to reframe for this role

---
POSTING:
{posting_json}

RESUME:
{resume_json}

FIT ASSESSMENT:
{fit_json}
"""

_COVER_LETTER_PROMPT = """\
You are a cover letter strategist. Give targeted guidance for this specific role.

Cover company-specific angles using the research provided.
Address gaps proactively without over-explaining them.
The opening_hook should be specific and memorable — not "I am writing to apply for..."

---
POSTING:
{posting_json}

RESUME:
{resume_json}

COMPANY RESEARCH:
{company_research}

FIT ASSESSMENT:
{fit_json}
"""

_INTERVIEW_PREP_PROMPT = """\
You are an interview coach. Based on the posting and the candidate's background,
generate targeted interview prep.

likely_questions: Mix of technical, behavioural, and role-specific questions
  this candidate is likely to face given their background vs. the posting.
skills_to_brush_up: Specific technologies or concepts to review — be precise
  (e.g. "React hooks — specifically useCallback and useMemo" not just "React").
company_research_topics: Specific things to look up about this company before the interview.
talking_points: How the candidate's actual experience maps to specific posting requirements.

---
POSTING:
{posting_json}

RESUME:
{resume_json}

FIT ASSESSMENT:
{fit_json}

COMPANY RESEARCH:
{company_research}
"""

_COVER_LETTER_DRAFT_PROMPT = """\
You are an expert cover letter writer. Write a complete, professional cover letter
for this candidate applying to this role. 

Requirements:
- Sound like a real, thoughtful human wrote it — not a template
- Reference specific things from the job posting and company research
- Connect the candidate's real experience to the role's needs
- Address gaps briefly and confidently, without dwelling on them
- Length: 3-4 paragraphs (~300-350 words)
- Tone for variant 1: {tone_1}
- Do NOT use filler phrases like "I am passionate about" or "I would be thrilled"

Write TWO variants separated by the delimiter: ---VARIANT2---

Variant 1 tone: {tone_1}
Variant 2 tone: {tone_2}

---
CANDIDATE: {candidate_name}
POSTING: {job_title} at {company_name}

POSTING DETAILS:
{posting_json}

CANDIDATE RESUME:
{resume_json}

COMPANY RESEARCH:
{company_research}

FIT ASSESSMENT SUMMARY:
{fit_summary}

COVER LETTER GUIDANCE:
{cl_guidance}
"""

_RESUME_REWRITE_PROMPT = """\
You are an expert resume writer and ATS specialist.

Rewrite the candidate's resume SKILLS section and the most relevant 1-2 WORK EXPERIENCE
bullet groups to better target this specific posting.

Rules:
- Reframe and emphasise, NEVER fabricate experience or skills
- Reorder skills to put the most relevant ones first
- Adjust wording to match the posting's language where honest
- Quantify achievements where the original supports it

Respond with two sections:
1. REWRITTEN CONTENT — the actual revised text in Markdown
2. CHANGELOG — a bullet list of every change made and WHY (be specific)

---
POSTING:
{posting_json}

ORIGINAL RESUME:
{resume_json}

KEY GAPS TO ADDRESS:
{gaps_to_address}
"""


async def generate_application_report(
    posting: JobPosting,
    resume: Resume,
    gap_analysis: GapAnalysis,
    market_report: str,
    *,
    include_cover_letter: bool = True,
    include_resume_rewrite: bool = True,
) -> ApplicationReport:
    """
    Generate a full ApplicationReport for the given posting + candidate context.
    Runs fit scoring, resume adaptation, cover letter guidance, interview prep,
    and optional extras in a logical pipeline.
    """
    posting_json = posting.model_dump_json(indent=2)
    resume_json = resume.model_dump_json(indent=2)
    gap_json = gap_analysis.model_dump_json(indent=2)
    company_research = posting.company_research or "No company research available."

    # ── Step 1: Fit assessment ─────────────────────────────────────────────────
    log.debug("Fit scoring: starting assessment...")
    fit: FitAssessment = await structured_chat(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a career coach doing a detailed fit assessment. "
                    "Be encouraging but honest. Show your reasoning clearly. "
                    "Never tell a reasonable candidate not to apply. Respond with JSON only."
                ),
            },
            {
                "role": "user",
                "content": _FIT_PROMPT.format(
                    posting_json=posting_json,
                    resume_json=resume_json,
                    market_report=market_report[:3000],  # trim for token budget
                    gap_json=gap_json,
                ),
            },
        ],
        schema=FitAssessment,
        max_tokens=3000,
    )

    # Apply recommendation label from our mapping (overrides LLM's label)
    rec_key, rec_label = _score_to_recommendation(fit.score_pct)
    fit = fit.model_copy(update={
        "recommendation": rec_key,
        "recommendation_label": rec_label,
    })

    log.debug(f"Fit scoring: {fit.score_pct}% — {rec_label}")
    log.debug(f"Fit scoring: {fit.scoring_breakdown}")

    fit_json = fit.model_dump_json(indent=2)

    # ── Step 2: Resume adaptation ──────────────────────────────────────────────
    log.debug("Generating resume adaptation suggestions...")
    from src.shared.schema import ResumeAdaptation
    resume_adapt: ResumeAdaptation = await structured_chat(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an ATS specialist and resume coach. "
                    "Give specific, concrete, actionable advice. No generic tips. "
                    "Respond with JSON only."
                ),
            },
            {
                "role": "user",
                "content": _RESUME_ADAPT_PROMPT.format(
                    posting_json=posting_json,
                    resume_json=resume_json,
                    fit_json=fit_json,
                ),
            },
        ],
        schema=ResumeAdaptation,
        max_tokens=2000,
    )

    # ── Step 3: Cover letter guidance ─────────────────────────────────────────
    log.debug("Generating cover letter guidance...")
    from src.shared.schema import CoverLetterGuidance
    cl_guidance: CoverLetterGuidance = await structured_chat(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a cover letter strategist. Give targeted, specific advice "
                    "for this exact company and role. Respond with JSON only."
                ),
            },
            {
                "role": "user",
                "content": _COVER_LETTER_PROMPT.format(
                    posting_json=posting_json,
                    resume_json=resume_json,
                    company_research=company_research,
                    fit_json=fit_json,
                ),
            },
        ],
        schema=CoverLetterGuidance,
        max_tokens=2000,
    )

    # ── Step 4: Interview prep ─────────────────────────────────────────────────
    log.debug("Generating interview prep...")
    from src.shared.schema import InterviewPrep
    interview_prep: InterviewPrep = await structured_chat(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an interview coach. Give targeted, role-specific prep. "
                    "Respond with JSON only."
                ),
            },
            {
                "role": "user",
                "content": _INTERVIEW_PREP_PROMPT.format(
                    posting_json=posting_json,
                    resume_json=resume_json,
                    fit_json=fit_json,
                    company_research=company_research,
                ),
            },
        ],
        schema=InterviewPrep,
        max_tokens=2000,
    )

    # ── Extra 1: Cover letter draft ────────────────────────────────────────────
    cover_letter_draft = None
    cover_letter_variant = None
    if include_cover_letter:
        log.debug("Generating cover letter drafts (Extra 1)...")
        candidate_name = resume.full_name or "the candidate"
        raw_letters = await chat(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an expert cover letter writer. "
                        "Write authentic, specific, non-generic cover letters."
                    ),
                },
                {
                    "role": "user",
                    "content": _COVER_LETTER_DRAFT_PROMPT.format(
                        candidate_name=candidate_name,
                        job_title=posting.job_title,
                        company_name=posting.company_name,
                        posting_json=posting_json[:2000],
                        resume_json=resume_json[:2000],
                        company_research=company_research[:1000],
                        fit_summary=fit.summary,
                        cl_guidance=cl_guidance.model_dump_json(indent=2),
                        tone_1="professional and confident",
                        tone_2="warm and conversational",
                    ),
                },
            ],
            max_tokens=2000,
            temperature=0.5,
        )
        if "---VARIANT2---" in raw_letters:
            parts = raw_letters.split("---VARIANT2---", 1)
            cover_letter_draft = parts[0].strip()
            cover_letter_variant = parts[1].strip()
        else:
            cover_letter_draft = raw_letters.strip()

    # ── Extra 2: Resume rewrite ────────────────────────────────────────────────
    resume_rewrite = None
    resume_rewrite_changelog = None
    if include_resume_rewrite:
        log.debug("Generating resume rewrite (Extra 2)...")
        quick_wins = [
            g.skill_or_area for g in gap_analysis.gaps
            if g.level == "quick_win"
        ]
        raw_rewrite = await chat(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an expert resume writer. "
                        "Reframe and emphasise — never fabricate. "
                        "Clearly separate REWRITTEN CONTENT from CHANGELOG."
                    ),
                },
                {
                    "role": "user",
                    "content": _RESUME_REWRITE_PROMPT.format(
                        posting_json=posting_json[:2000],
                        resume_json=resume_json[:2000],
                        gaps_to_address=json.dumps(quick_wins, indent=2),
                    ),
                },
            ],
            max_tokens=2500,
            temperature=0.3,
        )
        if "CHANGELOG" in raw_rewrite:
            parts = raw_rewrite.split("CHANGELOG", 1)
            resume_rewrite = parts[0].replace("REWRITTEN CONTENT", "").strip()
            resume_rewrite_changelog = ("CHANGELOG" + parts[1]).strip()
        else:
            resume_rewrite = raw_rewrite.strip()

    # ── Assemble final report ─────────────────────────────────────────────────
    return ApplicationReport(
        job_title=posting.job_title,
        company_name=posting.company_name,
        fit_assessment=fit,
        resume_adaptation=resume_adapt,
        cover_letter_guidance=cl_guidance,
        interview_prep=interview_prep,
        cover_letter_draft=cover_letter_draft,
        cover_letter_variant=cover_letter_variant,
        resume_rewrite=resume_rewrite,
        resume_rewrite_changelog=resume_rewrite_changelog,
    )
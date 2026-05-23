"""
src/advisor/conversation.py
Extra 4: Conversation Mode — interactive follow-up Q&A after report generation.
Maintains full context (posting, resume, market analysis, generated report).
"""
from __future__ import annotations

from src.shared.llm import chat
from src.shared.logger import get_logger
from src.shared.schema import ApplicationReport, GapAnalysis, JobPosting, Resume

log = get_logger(__name__)

_SYSTEM_PROMPT = """\
You are an expert career coach who has just generated a detailed application report
for a job candidate. You have full context about:
- The job posting they're applying to
- Their resume and background
- A market analysis of similar roles
- A gap analysis of their profile vs. the market
- The full application report you generated (fit score, resume tips, cover letter guidance, interview prep)

Answer follow-up questions thoughtfully and specifically. Reference the actual data
in the context. If asked "why did you score X", explain your reasoning using the
specific skills and requirements. If asked hypotheticals ("what if I got cert Y"),
reason through the impact clearly.

Be encouraging but honest. Your goal is to help the candidate feel prepared and
confident to apply.

---
CONTEXT:

## Job Posting
{posting_summary}

## Candidate Resume Summary
{resume_summary}

## Application Report Summary
Fit Score: {score_pct}% — {rec_label}
Summary: {fit_summary}
Key gaps: {key_gaps}
Key strengths: {key_strengths}

## Gap Analysis
{gap_summary}

## Market Context (excerpt)
{market_excerpt}
"""


class ConversationSession:
    """
    Maintains conversation history for an interactive post-report Q&A session.
    """

    def __init__(
        self,
        report: ApplicationReport,
        posting: JobPosting,
        resume: Resume,
        gap_analysis: GapAnalysis,
        market_report: str,
    ) -> None:
        self._system = _SYSTEM_PROMPT.format(
            posting_summary=_summarize_posting(posting),
            resume_summary=_summarize_resume(resume),
            score_pct=report.fit_assessment.score_pct,
            rec_label=report.fit_assessment.recommendation_label,
            fit_summary=report.fit_assessment.summary,
            key_gaps=_summarize_gaps(report),
            key_strengths=_summarize_strengths(report),
            gap_summary=_trim(gap_analysis.overall_market_fit, 500),
            market_excerpt=_trim(market_report, 800),
        )
        self._history: list[dict] = []

    async def ask(self, question: str) -> str:
        """Send a question, get a response. History is maintained across calls."""
        self._history.append({"role": "user", "content": question})

        messages = [
            {"role": "system", "content": self._system},
            *self._history,
        ]

        log.debug(f"Conversation turn {len(self._history)}: {question[:80]}...")

        response = await chat(
            messages=messages,
            temperature=0.4,
            max_tokens=1500,
        )

        self._history.append({"role": "assistant", "content": response})
        return response

    def reset(self) -> None:
        """Clear conversation history."""
        self._history.clear()


def _trim(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "…"


def _summarize_posting(posting: JobPosting) -> str:
    req = ", ".join(posting.required_skills[:8]) or "None listed"
    pref = ", ".join(posting.preferred_skills[:5]) or "None listed"
    exp = (
        f"{posting.experience_years_min}+ years"
        if posting.experience_years_min is not None
        else "Not specified"
    )
    return (
        f"{posting.job_title} at {posting.company_name} ({posting.location})\n"
        f"Remote: {posting.remote_status}\n"
        f"Required: {req}\n"
        f"Preferred: {pref}\n"
        f"Experience: {exp}"
    )


def _summarize_resume(resume: Resume) -> str:
    skills = ", ".join(resume.hard_skills[:10]) or "None listed"
    roles = ", ".join(e.role for e in resume.work_experience[:3]) or "None listed"
    return (
        f"Skills: {skills}\n"
        f"Experience: ~{resume.total_experience_years}yr\n"
        f"Roles: {roles}"
    )


def _summarize_gaps(report: ApplicationReport) -> str:
    gaps = [
        s.skill for s in report.fit_assessment.required_skills_matched
        if s.status == "gap"
    ]
    return _trim(", ".join(gaps) or "No major required skill gaps", 300)


def _summarize_strengths(report: ApplicationReport) -> str:
    strengths = [
        s.skill for s in report.fit_assessment.required_skills_matched
        if s.status == "match"
    ]
    return _trim(", ".join(strengths) or "No major required skill matches", 300)

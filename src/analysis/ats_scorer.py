"""
src/analysis/ats_scorer.py
Simulates real-world ATS (Applicant Tracking System) keyword scoring.

Real ATS platforms are primarily keyword matchers, not semantic reasoners.
This module faithfully models that behaviour: deterministic keyword matching
drives the core score, with LLM used only for edge-case semantic equivalences
and copy-paste optimization recommendations.

Usage:
    python -m src.analysis.ats_scorer <posting_json> [OPTIONS]

Options:
    --resume PATH     Extracted resume JSON  [default: data/resume/resume.json]
    --out PATH        Save ATSScore JSON to this path
    --report PATH     Save Markdown ATS report to this path
    --verbose / -v    Enable debug logging
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.shared.logger import get_logger
from src.shared.schema import (
    ATSScore,
    EducationMatch,
    JobPosting,
    KeywordMatch,
    Resume,
    SemanticMatch,
)

log = get_logger(__name__)
console = Console()
app = typer.Typer(help="ATS Scorer: simulate ATS keyword matching against a job posting")

# ── Alias table ───────────────────────────────────────────────────────────────
# Maps canonical skill name → common abbreviations/variants (all lowercase).
# Checked in both directions so "JS" in a job posting matches "JavaScript" in
# a resume, and "JavaScript" in a job posting matches "JS" in a resume.

_ALIASES: dict[str, list[str]] = {
    "javascript": ["js", "java script"],
    "typescript": ["ts"],
    "postgresql": ["postgres", "psql", "pg"],
    "kubernetes": ["k8s"],
    "elasticsearch": ["elastic", "es"],
    "node.js": ["node", "nodejs"],
    "react.js": ["react", "reactjs"],
    "vue.js": ["vue", "vuejs"],
    "next.js": ["next", "nextjs"],
    "amazon web services": ["aws"],
    "google cloud platform": ["gcp", "google cloud"],
    "microsoft azure": ["azure"],
    "spring boot": ["spring", "spring framework", "spring frameworks"],
    "ci/cd": ["continuous integration", "continuous deployment", "cicd"],
    "machine learning": ["ml"],
    "artificial intelligence": ["ai"],
    "natural language processing": ["nlp"],
    "graphql": ["graph ql"],
    "rest api": ["rest apis", "restful", "rest"],
    "c#": ["csharp", "c sharp"],
    "c++": ["cpp"],
}

# Reverse map: alias → canonical key
_REVERSE_ALIASES: dict[str, str] = {
    alias: canonical
    for canonical, aliases in _ALIASES.items()
    for alias in aliases
}


# ── Corpus builder ────────────────────────────────────────────────────────────

def build_resume_corpus(resume: Resume) -> tuple[str, dict[str, list[str]]]:
    """
    Build a lowercase text corpus from all resume fields plus a section map.

    Returns:
        corpus:      Flat lowercase string for fast substring search.
        section_map: Maps section name → list of lowercase terms in that section.
                     Used to report WHERE a keyword was found.
    """
    section_map: dict[str, list[str]] = {
        "skills": [],
        "keywords": [],
        "experience": [],
        "projects": [],
        "certifications": [],
    }

    section_map["skills"].extend(s.lower() for s in resume.hard_skills)
    section_map["skills"].extend(s.lower() for s in resume.soft_skills)
    section_map["keywords"].extend(s.lower() for s in resume.keywords)

    for exp in resume.work_experience:
        section_map["experience"].append(exp.role.lower())
        section_map["experience"].extend(r.lower() for r in exp.responsibilities)
        section_map["experience"].extend(a.lower() for a in exp.achievements)

    for proj in resume.projects:
        section_map["projects"].append(proj.name.lower())
        section_map["projects"].append(proj.description.lower())
        section_map["projects"].extend(t.lower() for t in proj.technologies)

    for cert in resume.certifications:
        section_map["certifications"].append(cert.name.lower())

    all_terms: list[str] = []
    for terms in section_map.values():
        all_terms.extend(terms)

    corpus = " ".join(all_terms)
    return corpus, section_map


# ── Keyword matcher ───────────────────────────────────────────────────────────

def match_keyword(
    keyword: str,
    corpus: str,
    section_map: dict[str, list[str]],
) -> tuple[bool, list[str]]:
    """
    Deterministic check: does this keyword (or a known alias) appear in the corpus?

    Returns:
        found:     True if exact keyword or any alias was found.
        locations: Which sections it was found in (e.g. ["skills", "experience"]).
    """
    kw = keyword.strip().lower()

    # Build the set of terms to search (keyword + all aliases in both directions)
    candidates: set[str] = {kw}
    if kw in _ALIASES:
        candidates.update(_ALIASES[kw])
    if kw in _REVERSE_ALIASES:
        candidates.add(_REVERSE_ALIASES[kw])
        # Also add the aliases of the canonical form
        canonical = _REVERSE_ALIASES[kw]
        candidates.update(_ALIASES.get(canonical, []))

    log.debug(f"Matching '{keyword}' — candidates: {candidates}")

    found = any(c in corpus for c in candidates)

    locations: list[str] = []
    for section, terms in section_map.items():
        section_text = " ".join(terms)
        if any(c in section_text for c in candidates):
            locations.append(section)

    if not locations:
        locations = ["not_found"]

    return found, locations


# ── Synchronous scoring helpers ───────────────────────────────────────────────

def _score_experience(resume: Resume, posting: JobPosting) -> tuple[int, str]:
    if posting.experience_years_min is None:
        return 100, "No experience requirement specified"
    candidate = resume.total_experience_years or 0.0
    req = posting.experience_years_min
    if candidate >= req:
        return 100, f"{candidate:.1f}yr meets {req}yr requirement"
    elif candidate >= req - 1:
        return 70, f"{candidate:.1f}yr is within 1yr of {req}yr requirement"
    else:
        return 0, f"{candidate:.1f}yr falls short of {req}yr requirement"


def _score_sections(resume: Resume) -> tuple[int, str]:
    checks = {
        "skills section": len(resume.hard_skills) > 0,
        "work experience": len(resume.work_experience) > 0,
        "education": len(resume.education) > 0,
        "contact info": bool(resume.full_name or resume.email),
    }
    present = sum(checks.values())
    missing = [k for k, v in checks.items() if not v]
    notes = f"{present}/4 sections present" + (
        f" — missing: {', '.join(missing)}" if missing else ""
    )
    return round((present / 4) * 100), notes


def _compute_match_score(matches: list[KeywordMatch]) -> int:
    """% of skills found (including semantic matches), 0-100. Returns 100 if no skills listed."""
    if not matches:
        return 100
    found = sum(1 for m in matches if m.found)
    return round((found / len(matches)) * 100)


def _verdict(total: int) -> tuple[str, str]:
    if total >= 75:
        return "PASS", "Likely passes most ATS filters (≥75%)"
    elif total >= 50:
        return "REVIEW", "May pass ATS, but will likely be reviewed manually by a recruiter (50–74%)"
    else:
        return "REJECT", "Likely filtered out by ATS before human review (<50%)"


# ── Async LLM helpers ─────────────────────────────────────────────────────────

async def semantic_upgrade(
    unmatched: list[str],
    resume_skills: list[str],
    resume_keywords: list[str],
) -> dict[str, str]:
    """
    Ask the LLM to identify clear semantic equivalences for skills that failed
    exact and alias matching.

    Returns a mapping {job_skill: resume_term_that_matches}.
    Only certain equivalences (e.g. "Postgres" = "PostgreSQL") are returned,
    not vague similarities.
    """
    if not unmatched:
        return {}

    from src.shared.llm import structured_chat

    all_resume_skills = resume_skills + resume_keywords
    log.debug(f"Semantic upgrade: checking {len(unmatched)} unmatched skills against {len(all_resume_skills)} resume terms")

    try:
        result = await structured_chat(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an ATS specialist identifying semantic equivalences between "
                        "job skill requirements and resume skill entries. "
                        "Only match when you are CERTAIN they refer to the same technology "
                        "under a different name or abbreviation "
                        "(e.g. 'Postgres' = 'PostgreSQL', 'JS' = 'JavaScript'). "
                        "Do NOT match vague similarities "
                        "(do NOT match 'AWS' to 'Azure' just because both are cloud providers). "
                        "Return only skills where a clear equivalence exists."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"JOB SKILLS NOT FOUND IN RESUME (by exact match): {unmatched}\n\n"
                        f"RESUME SKILLS AND KEYWORDS: {all_resume_skills}\n\n"
                        "Return a JSON mapping of job_skill -> resume_term for each clear equivalence."
                    ),
                },
            ],
            schema=SemanticMatch,
            temperature=0.0,
            max_tokens=512,
        )
        log.debug(f"Semantic matches found: {result.matches}")
        return result.matches
    except Exception as exc:
        log.warning(f"Semantic upgrade failed: {exc}")
        return {}


async def score_education(resume: Resume, posting: JobPosting) -> tuple[int, str]:
    """LLM-assisted education requirement check. Returns (score, explanation)."""
    if not posting.education_requirements:
        return 100, "No education requirement specified"

    from src.shared.llm import structured_chat

    edu_summary = "; ".join(
        f"{e.degree or 'Degree'} in {e.field_of_study or 'unknown'} from {e.institution}"
        for e in resume.education
    ) or "No education listed"

    log.debug(f"Education check: requirement='{posting.education_requirements}' candidate='{edu_summary}'")

    try:
        result = await structured_chat(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an ATS evaluating whether a candidate's education meets a job "
                        "requirement. Be strict but fair — if the candidate meets or exceeds "
                        "the requirement, return meets=true."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"JOB EDUCATION REQUIREMENT: {posting.education_requirements}\n\n"
                        f"CANDIDATE EDUCATION: {edu_summary}\n\n"
                        "Does the candidate's education meet or exceed the requirement?"
                    ),
                },
            ],
            schema=EducationMatch,
            temperature=0.0,
            max_tokens=256,
        )
        score = 100 if result.meets else 0
        log.debug(f"Education score: {score} — {result.notes}")
        return score, result.notes
    except Exception as exc:
        log.warning(f"Education check failed: {exc}")
        return 50, "Education check unavailable — scored neutral (50)"


async def get_keyword_additions(
    missing: list[str],
    resume: Resume,
    posting: JobPosting,
) -> list[str]:
    """
    Generate 5-10 copy-pasteable phrases the candidate can add verbatim to
    their resume to pick up ATS keyword matches for the missing skills.
    """
    if not missing:
        return []

    from src.shared.llm import structured_chat

    class _KWAdd(BaseModel):  # noqa: N801  (inline schema, single use)
        additions: list[str]

    existing = resume.hard_skills + resume.keywords

    try:
        result = await structured_chat(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an ATS optimization expert helping a job seeker improve their "
                        "resume's keyword match rate. Generate specific, copy-pasteable bullet "
                        "points or skill entries the candidate can add verbatim to their resume."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"JOB: {posting.job_title} at {posting.company_name}\n"
                        f"MISSING KEYWORDS: {missing}\n"
                        f"CANDIDATE'S EXISTING SKILLS: {existing}\n\n"
                        "Generate 5-10 short, specific, copy-pasteable phrases or skill entries "
                        "the candidate can add to their resume to pick up these keywords naturally. "
                        "Each phrase should incorporate one or more missing keywords in a way that "
                        "a human recruiter would also find believable given the candidate's background. "
                        "Return as a JSON list of strings."
                    ),
                },
            ],
            schema=_KWAdd,
            temperature=0.3,
            max_tokens=800,
        )
        return result.additions
    except Exception as exc:
        log.warning(f"Keyword additions generation failed: {exc}")
        return []


# ── Main scoring orchestrator ─────────────────────────────────────────────────

async def score_resume_ats(resume: Resume, posting: JobPosting) -> ATSScore:
    """
    Score a resume against a job posting using ATS-style keyword matching.

    Scoring weights:
      Required skills  50%   (deterministic + semantic)
      Preferred skills 20%   (deterministic + semantic)
      Experience years 15%   (deterministic comparison)
      Education        10%   (LLM-assisted check)
      Section presence  5%   (deterministic)

    LLM is used for:
      - Semantic equivalence mapping (unmatched skills only)
      - Education requirement check
      - Keyword addition recommendations
      - Plain-language ATS summary
    """
    log.debug(f"ATS scoring: {posting.job_title} @ {posting.company_name}")
    log.debug(f"  Required skills: {len(posting.required_skills)}")
    log.debug(f"  Preferred skills: {len(posting.preferred_skills)}")

    # ── Step 1: Build corpus ──────────────────────────────────────────────────
    corpus, section_map = build_resume_corpus(resume)
    log.debug(f"Resume corpus: {len(corpus)} chars, sections: {list(section_map.keys())}")

    # ── Step 2: Deterministic keyword matching ────────────────────────────────
    required_matches: list[KeywordMatch] = []
    for skill in posting.required_skills:
        found, locs = match_keyword(skill, corpus, section_map)
        required_matches.append(KeywordMatch(
            keyword=skill,
            found=found,
            locations=locs,
            matched_term=skill if found else None,
        ))

    preferred_matches: list[KeywordMatch] = []
    for skill in posting.preferred_skills:
        found, locs = match_keyword(skill, corpus, section_map)
        preferred_matches.append(KeywordMatch(
            keyword=skill,
            found=found,
            locations=locs,
            matched_term=skill if found else None,
        ))

    required_unmatched = [m.keyword for m in required_matches if not m.found]
    preferred_unmatched = [m.keyword for m in preferred_matches if not m.found]

    log.debug(
        f"Deterministic matching: {sum(m.found for m in required_matches)}/{len(required_matches)} "
        f"required, {sum(m.found for m in preferred_matches)}/{len(preferred_matches)} preferred"
    )

    # ── Step 3: Synchronous scores ────────────────────────────────────────────
    exp_score, exp_notes = _score_experience(resume, posting)
    sec_score, sec_notes = _score_sections(resume)
    log.debug(f"Experience score: {exp_score} — {exp_notes}")
    log.debug(f"Sections score:   {sec_score} — {sec_notes}")

    # ── Step 4: Parallel LLM calls ────────────────────────────────────────────
    # semantic_upgrade for required + preferred unmatched, and education check
    sem_req, sem_pref, (edu_score, edu_notes) = await asyncio.gather(
        semantic_upgrade(required_unmatched, resume.hard_skills, resume.keywords),
        semantic_upgrade(preferred_unmatched, resume.hard_skills, resume.keywords),
        score_education(resume, posting),
    )

    log.debug(f"Education score: {edu_score} — {edu_notes}")

    # ── Step 5: Apply semantic upgrades ──────────────────────────────────────
    for m in required_matches:
        if not m.found and m.keyword in sem_req:
            m.found = True
            m.semantic_match = True
            m.matched_term = sem_req[m.keyword]
            m.locations = ["semantic_match"]
            log.debug(f"  Semantic match: '{m.keyword}' ≈ '{m.matched_term}'")

    for m in preferred_matches:
        if not m.found and m.keyword in sem_pref:
            m.found = True
            m.semantic_match = True
            m.matched_term = sem_pref[m.keyword]
            m.locations = ["semantic_match"]

    # ── Step 6: Compute component scores ─────────────────────────────────────
    req_score = _compute_match_score(required_matches)
    pref_score = _compute_match_score(preferred_matches)

    log.debug(
        f"After semantic upgrade: required={req_score}%, preferred={pref_score}%"
    )

    # ── Step 7: Weighted total ────────────────────────────────────────────────
    total = round(
        req_score * 0.50
        + pref_score * 0.20
        + exp_score * 0.15
        + edu_score * 0.10
        + sec_score * 0.05
    )

    verdict, verdict_explanation = _verdict(total)

    log.debug(
        f"Fit scoring: {req_score}% required * 0.50 = {req_score * 0.50:.1f}"
    )
    log.debug(
        f"Fit scoring: {pref_score}% preferred * 0.20 = {pref_score * 0.20:.1f}"
    )
    log.debug(
        f"Fit scoring: {exp_score}% experience * 0.15 = {exp_score * 0.15:.1f}"
    )
    log.debug(
        f"Fit scoring: {edu_score}% education * 0.10 = {edu_score * 0.10:.1f}"
    )
    log.debug(
        f"Fit scoring: {sec_score}% sections * 0.05 = {sec_score * 0.05:.1f}"
    )
    log.debug(f"Overall ATS score: {total}% — {verdict}")

    # ── Step 8: Missing keywords & additions ──────────────────────────────────
    missing_keywords = [m.keyword for m in required_matches if not m.found]
    keyword_additions = await get_keyword_additions(missing_keywords, resume, posting)

    # ── Step 9: Plain-language summary ────────────────────────────────────────
    from src.shared.llm import chat

    matched_req = sum(1 for m in required_matches if m.found)
    try:
        ats_summary = await chat(
            messages=[
                {
                    "role": "system",
                    "content": "You are an ATS advisor. Write a 2-3 sentence plain-language summary. Be direct and actionable.",
                },
                {
                    "role": "user",
                    "content": (
                        f"ATS results for {posting.job_title} at {posting.company_name}:\n"
                        f"- Total score: {total}/100 ({verdict})\n"
                        f"- Required skills matched: {matched_req}/{len(required_matches)}\n"
                        f"- Missing required keywords: {missing_keywords[:5]}\n\n"
                        "Summarise in 2-3 sentences. Mention the most important missing keywords."
                    ),
                },
            ],
            max_tokens=200,
            temperature=0.2,
        )
    except Exception as exc:
        log.warning(f"ATS summary generation failed: {exc}")
        ats_summary = (
            f"ATS Score: {total}/100 — {verdict_explanation}. "
            f"{matched_req}/{len(required_matches)} required skills matched. "
            + (f"Key missing keywords: {', '.join(missing_keywords[:3])}." if missing_keywords else "All required keywords found.")
        )

    return ATSScore(
        required_skills_score=req_score,
        preferred_skills_score=pref_score,
        experience_score=exp_score,
        education_score=edu_score,
        sections_score=sec_score,
        total_score=total,
        verdict=verdict,
        verdict_explanation=verdict_explanation,
        required_skills_breakdown=required_matches,
        preferred_skills_breakdown=preferred_matches,
        missing_keywords=missing_keywords,
        keyword_additions=keyword_additions,
        ats_summary=ats_summary,
    )


# ── Rich display helpers ──────────────────────────────────────────────────────

def _display_keyword_table(score: ATSScore) -> None:
    """Print a Rich table showing required and preferred skill match status."""
    table = Table(title="ATS Keyword Match", show_lines=True)
    table.add_column("Keyword", style="bold")
    table.add_column("Type")
    table.add_column("Status")
    table.add_column("Found In")

    def _status(m: KeywordMatch) -> str:
        if not m.found:
            return "[red]✗ missing[/red]"
        if m.semantic_match:
            return f"[yellow]~ semantic ({m.matched_term})[/yellow]"
        return "[green]✓ matched[/green]"

    for m in score.required_skills_breakdown:
        table.add_row(m.keyword, "[bold]required[/bold]", _status(m), ", ".join(m.locations))

    if score.preferred_skills_breakdown:
        table.add_section()
        for m in score.preferred_skills_breakdown:
            table.add_row(m.keyword, "preferred", _status(m), ", ".join(m.locations))

    console.print(table)


def _display_score_panel(score: ATSScore, posting: JobPosting) -> None:
    """Print a Rich panel with the full score breakdown and verdict."""
    verdict_color = {"PASS": "green", "REVIEW": "yellow", "REJECT": "red"}.get(score.verdict, "white")

    lines = [
        f"[{verdict_color}][bold]{score.total_score}/100 — {score.verdict}[/bold][/{verdict_color}]",
        f"[dim]{score.verdict_explanation}[/dim]",
        "",
        f"  Required skills:  [bold]{score.required_skills_score:>3}/100[/bold]  (weight 50%)",
        f"  Preferred skills: [bold]{score.preferred_skills_score:>3}/100[/bold]  (weight 20%)",
        f"  Experience years: [bold]{score.experience_score:>3}/100[/bold]  (weight 15%)",
        f"  Education:        [bold]{score.education_score:>3}/100[/bold]  (weight 10%)",
        f"  Section presence: [bold]{score.sections_score:>3}/100[/bold]  (weight  5%)",
    ]

    if score.missing_keywords:
        lines += ["", f"  [red]Missing:[/red] {', '.join(score.missing_keywords[:6])}"]
    else:
        lines += ["", "  [green]All required keywords found![/green]"]

    console.print(
        Panel(
            "\n".join(lines),
            title=f"[bold]ATS Score: {posting.job_title} @ {posting.company_name}[/bold]",
            expand=False,
        )
    )

    if score.ats_summary:
        console.print(f"\n[dim]{score.ats_summary}[/dim]")


def _render_markdown_report(score: ATSScore, posting: JobPosting, resume: Resume) -> str:
    """Generate a Markdown ATS report."""
    lines: list[str] = [
        f"# ATS Score Report",
        f"",
        f"**Job:** {posting.job_title} at {posting.company_name}",
        f"**Candidate:** {resume.full_name or 'Unknown'}",
        f"**Total Score:** {score.total_score}/100 — **{score.verdict}**",
        f"",
        f"> {score.verdict_explanation}",
        f"",
        f"---",
        f"",
        f"## Score Breakdown",
        f"",
        f"| Component | Score | Weight |",
        f"|-----------|-------|--------|",
        f"| Required Skills | {score.required_skills_score}/100 | 50% |",
        f"| Preferred Skills | {score.preferred_skills_score}/100 | 20% |",
        f"| Experience | {score.experience_score}/100 | 15% |",
        f"| Education | {score.education_score}/100 | 10% |",
        f"| Section Completeness | {score.sections_score}/100 | 5% |",
        f"| **Total** | **{score.total_score}/100** | |",
        f"",
        f"---",
        f"",
        f"## Required Skills",
        f"",
        f"| Keyword | Status | Found In |",
        f"|---------|--------|----------|",
    ]

    for m in score.required_skills_breakdown:
        if not m.found:
            status = "✗ missing"
        elif m.semantic_match:
            status = f"~ semantic ({m.matched_term})"
        else:
            status = "✓ matched"
        lines.append(f"| {m.keyword} | {status} | {', '.join(m.locations)} |")

    if score.preferred_skills_breakdown:
        lines += [
            "",
            "## Preferred Skills",
            "",
            "| Keyword | Status | Found In |",
            "|---------|--------|----------|",
        ]
        for m in score.preferred_skills_breakdown:
            if not m.found:
                status = "✗ missing"
            elif m.semantic_match:
                status = f"~ semantic ({m.matched_term})"
            else:
                status = "✓ matched"
            lines.append(f"| {m.keyword} | {status} | {', '.join(m.locations)} |")

    if score.keyword_additions:
        lines += [
            "",
            "---",
            "",
            "## Recommended Keyword Additions",
            "",
            "Add these phrases verbatim to your resume to improve your ATS score:",
            "",
        ]
        for phrase in score.keyword_additions:
            lines.append(f"- {phrase}")

    lines += [
        "",
        "---",
        "",
        "## Summary",
        "",
        score.ats_summary,
    ]

    return "\n".join(lines)


# ── CLI ───────────────────────────────────────────────────────────────────────

@app.command()
def main(
    posting_json: Path = typer.Argument(
        ..., help="Path to extracted job posting JSON (from Phase 1)"
    ),
    resume_json: Path = typer.Option(
        Path("data/resume/resume.json"),
        "--resume",
        help="Path to extracted resume JSON",
        exists=True,
    ),
    out: Optional[Path] = typer.Option(
        None, "--out", help="Save ATSScore JSON to this path"
    ),
    report: Optional[Path] = typer.Option(
        None, "--report", help="Save Markdown ATS report to this path"
    ),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable debug logging"),
) -> None:
    """Simulate ATS keyword scoring of a resume against a job posting."""
    if verbose:
        from src.shared.logger import configure_logging
        configure_logging(verbose=True)

    asyncio.run(_run(posting_json, resume_json, out, report))


async def _run(
    posting_json_path: Path,
    resume_json_path: Path,
    out_path: Optional[Path],
    report_path: Optional[Path],
) -> None:
    for p in [posting_json_path, resume_json_path]:
        if not p.exists():
            console.print(f"[red]File not found: {p}[/red]")
            sys.exit(1)

    posting = JobPosting.model_validate_json(posting_json_path.read_text())
    resume = Resume.model_validate_json(resume_json_path.read_text())

    console.print(f"\n[bold]ATS Scorer[/bold]")
    console.print(f"Posting:  [cyan]{posting.job_title} @ {posting.company_name}[/cyan]")
    console.print(f"Resume:   [cyan]{resume.full_name or resume_json_path.name}[/cyan]\n")

    console.print("[dim]Running ATS analysis...[/dim]")
    score = await score_resume_ats(resume, posting)

    console.print()
    _display_keyword_table(score)
    console.print()
    _display_score_panel(score, posting)

    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(score.model_dump_json(indent=2))
        console.print(f"\n[green]✓ ATS score JSON saved → {out_path}[/green]")

    if report_path:
        md = _render_markdown_report(score, posting, resume)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(md)
        console.print(f"[green]✓ ATS report saved → {report_path}[/green]")


if __name__ == "__main__":
    app()

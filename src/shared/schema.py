"""
src/shared/schemas.py
All Pydantic schemas used across phases.
Keeping them in one place ensures consistent field names everywhere.
"""
from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


# ── Phase 1: Job Posting ──────────────────────────────────────────────────────

class SalaryRange(BaseModel):
    min_value: Optional[int] = Field(None, description="Minimum salary (annual, CAD/USD)")
    max_value: Optional[int] = Field(None, description="Maximum salary (annual, CAD/USD)")
    currency: Optional[str] = Field(None, description="e.g. CAD, USD")
    period: Optional[str] = Field(None, description="e.g. annual, hourly")
    raw: Optional[str] = Field(None, description="Original salary text from posting")


class JobPosting(BaseModel):
    """Structured extraction of a single job posting."""
    job_title: str = Field(description="Exact job title as listed")
    company_name: str = Field(description="Company name")
    location: str = Field(description="City, province/state, country or 'Remote'")
    remote_status: str = Field(
        description="One of: onsite, hybrid, remote, not_specified"
    )
    required_skills: list[str] = Field(
        description="Hard skills and technologies explicitly required"
    )
    preferred_skills: list[str] = Field(
        description="Nice-to-have / preferred skills"
    )
    experience_years_min: Optional[int] = Field(
        None, description="Minimum years of experience required"
    )
    experience_years_max: Optional[int] = Field(
        None, description="Maximum years of experience if stated"
    )
    seniority_level: str = Field(
        description=(
            "One of: intern, coop, junior, mid, senior, lead, staff, principal, not_specified. "
            "Use intern for internship roles, coop for co-op roles, coop_intern if the posting "
            "explicitly says 'co-op/intern' or lists both. Do not use junior for these roles."
        )
    )
    education_requirements: Optional[str] = Field(
        None, description="Degree or certification requirements, or null if not listed"
    )
    salary: Optional[SalaryRange] = Field(
        None, description="Salary information, or null if not listed"
    )
    key_responsibilities: list[str] = Field(
        description="Main duties and responsibilities (bullet-point style)"
    )
    benefits: list[str] = Field(
        default_factory=list,
        description="Listed benefits and perks"
    )
    posting_url: Optional[str] = Field(None, description="URL if known")
    company_research: Optional[str] = Field(
        None,
        description="Summary of company research from web search (size, industry, culture, news)"
    )


# ── Phase 2: Resume ───────────────────────────────────────────────────────────

class WorkExperience(BaseModel):
    company: str
    role: str
    start_date: Optional[str] = Field(None, description="e.g. '2021-06' or '2021'")
    end_date: Optional[str] = Field(None, description="e.g. '2024-01' or 'present'")
    duration_months: Optional[int] = None
    responsibilities: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)


class Education(BaseModel):
    institution: str
    degree: Optional[str] = None
    field_of_study: Optional[str] = None
    graduation_year: Optional[int] = None
    relevant_coursework: list[str] = Field(default_factory=list)


class Certification(BaseModel):
    name: str
    issuer: Optional[str] = None
    year: Optional[int] = None


class Project(BaseModel):
    name: str
    description: str
    technologies: list[str] = Field(default_factory=list)
    url: Optional[str] = None


class Resume(BaseModel):
    """Structured extraction of a candidate's resume."""
    full_name: Optional[str] = None
    email: Optional[str] = None
    location: Optional[str] = None

    hard_skills: list[str] = Field(
        description="Programming languages, frameworks, tools, platforms"
    )
    soft_skills: list[str] = Field(
        description="Communication, leadership, collaboration, etc."
    )
    work_experience: list[WorkExperience] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    keywords: list[str] = Field(
        description="Domain-specific terms: Agile, CI/CD, microservices, REST APIs, etc."
    )
    total_experience_years: Optional[float] = Field(
        None, description="Estimated total professional experience in years"
    )


# ── Phase 3: Application Report ───────────────────────────────────────────────

class SkillMatch(BaseModel):
    skill: str
    status: str = Field(description="One of: match, gap, partial")
    notes: Optional[str] = None


class FitAssessment(BaseModel):
    score_pct: int = Field(description="Overall fit score 0-100")
    recommendation: str = Field(
        description="One of: strong_apply, apply, stretch_apply, growth_target"
    )
    recommendation_label: str = Field(
        description="Human-readable label, e.g. 'Strong Fit — Apply Now'"
    )
    summary: str = Field(description="2-3 sentence overall assessment")
    required_skills_matched: list[SkillMatch]
    preferred_skills_matched: list[SkillMatch]
    experience_meets_requirement: bool
    education_meets_requirement: bool
    scoring_breakdown: str = Field(
        description="Detailed explanation of how score was calculated"
    )


class ResumeAdaptation(BaseModel):
    priority_changes: list[str] = Field(
        description="High-impact, specific changes to make to the resume"
    )
    keyword_additions: list[str] = Field(
        description="ATS keywords from the posting to add to resume"
    )
    reframing_suggestions: list[str] = Field(
        description="Existing experience to reframe for this posting"
    )


class CoverLetterGuidance(BaseModel):
    key_points: list[str] = Field(
        description="Must-hit points specific to this role and company"
    )
    gaps_to_address: list[str] = Field(
        description="How to address skill gaps without drawing too much attention"
    )
    company_specific_angles: list[str] = Field(
        description="Company culture / news angles to reference"
    )
    opening_hook: str = Field(
        description="Suggested opening sentence or hook"
    )


class InterviewPrep(BaseModel):
    likely_questions: list[str] = Field(
        description="Predicted interview questions based on posting"
    )
    skills_to_brush_up: list[str] = Field(
        description="Technologies or concepts to review before the interview"
    )
    company_research_topics: list[str] = Field(
        description="Specific things to research about the company"
    )
    talking_points: list[str] = Field(
        description="Your experience that connects directly to their needs"
    )


class ApplicationReport(BaseModel):
    """Full application report for Phase 3."""
    job_title: str
    company_name: str
    fit_assessment: FitAssessment
    resume_adaptation: ResumeAdaptation
    cover_letter_guidance: CoverLetterGuidance
    interview_prep: InterviewPrep
    cover_letter_draft: Optional[str] = Field(
        None, description="Full cover letter draft (Extra 1)"
    )
    cover_letter_variant: Optional[str] = Field(
        None, description="Alternative cover letter tone variant (Extra 1)"
    )
    resume_rewrite: Optional[str] = Field(
        None, description="Rewritten resume sections (Extra 2)"
    )
    resume_rewrite_changelog: Optional[str] = Field(
        None, description="What changed and why (Extra 2)"
    )


# ── Gap Analysis ──────────────────────────────────────────────────────────────

class GapItem(BaseModel):
    skill_or_area: str
    level: str = Field(
        description="One of: quick_win, short_term, medium_term, long_term"
    )
    specific_action: str = Field(
        description="Concrete, actionable step (not generic)"
    )
    rationale: str = Field(
        description="Why this gap matters based on market data"
    )


class GapAnalysis(BaseModel):
    strengths: list[str] = Field(
        description="Skills you have that are commonly requested"
    )
    gaps: list[GapItem]
    unique_value: list[str] = Field(
        description="Things you bring that differentiate you"
    )
    overall_market_fit: str = Field(
        description="1-2 paragraph summary of how you fit the market"
    )


# ── ATS Scoring ───────────────────────────────────────────────────────────────

class KeywordMatch(BaseModel):
    """Result of matching a single job skill against the resume corpus."""
    keyword: str
    found: bool
    semantic_match: bool = False  # True when LLM found an equivalent (not exact/alias)
    matched_term: Optional[str] = None  # actual resume term that matched
    locations: list[str] = Field(
        default_factory=list,
        description="Where keyword was found: skills, keywords, experience, projects, certifications, not_found",
    )


class EducationMatch(BaseModel):
    """Internal schema for LLM education requirement check."""
    meets: bool
    notes: str = ""


class SemanticMatch(BaseModel):
    """Internal schema for LLM semantic equivalence mapping."""
    matches: dict[str, str] = Field(
        default_factory=dict,
        description="Maps job_skill -> resume_term_that_matches (only clear equivalences)",
    )


class ATSScore(BaseModel):
    """Full ATS scoring result for a resume vs a job posting."""
    # Component scores (0-100 each)
    required_skills_score: int
    preferred_skills_score: int
    experience_score: int
    education_score: int
    sections_score: int

    # Weighted total (0-100)
    total_score: int

    # Verdict
    verdict: str = Field(description="PASS, REVIEW, or REJECT")
    verdict_explanation: str

    # Detailed breakdowns
    required_skills_breakdown: list[KeywordMatch]
    preferred_skills_breakdown: list[KeywordMatch]

    # Optimization output
    missing_keywords: list[str] = Field(
        description="Required skills not found in resume (exact or semantic)"
    )
    keyword_additions: list[str] = Field(
        description="LLM-generated copy-pasteable phrases to add to resume"
    )

    # Plain-language summary
    ats_summary: str
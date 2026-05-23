"""
src/advisor/advise.py
Phase 3 CLI — Application Advisor.

Usage:
    python -m src.advisor.advise POSTING_FILE [OPTIONS]

    POSTING_FILE can be a PDF (extracted on the fly, saved to data/jobs/)
    or an existing JSON from Phase 1 (data/jobs/*.json).

Options:
    --resume-json     Path to extracted resume JSON (default: data/resume/resume.json)
    --gap-json        Path to gap analysis JSON (default: data/analysis/gap_analysis.json)
    --market-report   Path to market analysis MD (default: data/analysis/market_analysis.md)
    --out-dir         Directory for output files (default: reports/advisor)
    --no-cover-letter Skip cover letter draft generation (saves tokens/cost)
    --no-rewrite      Skip resume rewrite generation (saves tokens/cost)
    --no-html         Output Markdown report only, skip HTML rendering
    --converse        Enter interactive Q&A mode after generating the report
    --force           Re-extract posting even if JSON exists (PDF only)
    --verbose / -v    Enable debug logging
"""
from __future__ import annotations

import asyncio
import re
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt

from src.shared.schema import ApplicationReport

app = typer.Typer(help="Phase 3: Application Advisor")
console = Console()


@app.command()
def main(
    posting_file: Path = typer.Argument(..., help="Path to a job posting PDF or existing JSON", exists=True),
    resume_json: Path = typer.Option(
        Path("data/resume/resume.json"), "--resume-json",
        help="Extracted resume JSON from Phase 2",
    ),
    gap_json: Path = typer.Option(
        Path("data/analysis/gap_analysis.json"), "--gap-json",
        help="Gap analysis JSON from Phase 2",
    ),
    market_report: Path = typer.Option(
        Path("data/analysis/market_analysis.md"), "--market-report",
        help="Market analysis Markdown from Phase 1",
    ),
    out_dir: Path = typer.Option(
        Path("reports/advisor"), "--out-dir",
        help="Output directory for report files",
    ),
    cover_letter: bool = typer.Option(True, "--cover-letter/--no-cover-letter"),
    rewrite: bool = typer.Option(True, "--rewrite/--no-rewrite"),
    html: bool = typer.Option(True, "--html/--no-html"),
    converse: bool = typer.Option(False, "--converse", help="Enter conversation mode after report"),
    force: bool = typer.Option(False, "--force"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Generate a comprehensive application report for a job posting."""
    if verbose:
        from src.shared.logger import configure_logging
        configure_logging(verbose=True)

    asyncio.run(_run(
        posting_file, resume_json, gap_json, market_report, out_dir,
        cover_letter, rewrite, html, converse, force,
    ))


async def _run(
    posting_file: Path,
    resume_json_path: Path,
    gap_json_path: Path,
    market_report_path: Path,
    out_dir: Path,
    include_cover_letter: bool,
    include_rewrite: bool,
    include_html: bool,
    converse: bool,
    force: bool,
) -> None:
    from src.advisor.advisor import generate_application_report
    from src.advisor.conversation import ConversationSession
    from src.advisor.report_renderer import render_html_report
    from src.extract.extractor import extract_posting
    from src.shared.schema import ApplicationReport, GapAnalysis, JobPosting, Resume
    from src.shared.search import SearchTool

    # ── Preflight ─────────────────────────────────────────────────────────────
    missing = [
        p for p in [resume_json_path, gap_json_path, market_report_path]
        if not p.exists()
    ]
    if missing:
        console.print("[red]Missing required files:[/red]")
        for p in missing:
            console.print(f"  [red]✗[/red] {p}")
        console.print("\n[dim]Run Phase 1 and Phase 2 first.[/dim]")
        sys.exit(1)

    console.print("\n[bold]Phase 3: Application Advisor[/bold]")
    console.print(f"Posting:  [cyan]{posting_file}[/cyan]")

    out_dir.mkdir(parents=True, exist_ok=True)

    # ── Step 1: Load or extract the posting ───────────────────────────────────
    slug = re.sub(r"[^\w\-]", "_", posting_file.stem.lower())

    console.print("\n[bold]Step 1/4:[/bold] Loading job posting...")
    if posting_file.suffix.lower() == ".json":
        posting = JobPosting.model_validate_json(posting_file.read_text())
        console.print(
            f"  [green]✓[/green] Loaded from JSON: {posting.job_title} at {posting.company_name}"
        )
    else:
        posting_json_path = Path("data/jobs") / f"{slug}.json"
        posting_json_path.parent.mkdir(parents=True, exist_ok=True)
        search_tool = SearchTool()
        posting = await extract_posting(
            posting_file, posting_json_path, search_tool, force=force
        )
        if posting is None:
            console.print("[red]Failed to extract posting. Check the PDF.[/red]")
            sys.exit(1)
        console.print(
            f"  [green]✓[/green] {posting.job_title} at {posting.company_name}"
        )

    # ── Step 2: Load Phase 1 & 2 context ──────────────────────────────────────
    console.print("\n[bold]Step 2/4:[/bold] Loading Phase 1 & 2 context...")
    resume = Resume.model_validate_json(resume_json_path.read_text())
    gap_analysis = GapAnalysis.model_validate_json(gap_json_path.read_text())
    market_report = market_report_path.read_text()
    console.print(
        f"  [green]✓[/green] Resume: {len(resume.hard_skills)} skills, "
        f"{len(resume.work_experience)} roles"
    )
    console.print(
        f"  [green]✓[/green] Gap analysis: {len(gap_analysis.gaps)} gaps identified"
    )

    # ── Step 3: Generate report ────────────────────────────────────────────────
    console.print("\n[bold]Step 3/4:[/bold] Generating application report...")
    console.print(
        f"  [dim](cover letter: {'yes' if include_cover_letter else 'no'}, "
        f"resume rewrite: {'yes' if include_rewrite else 'no'})[/dim]"
    )

    report = await generate_application_report(
        posting=posting,
        resume=resume,
        gap_analysis=gap_analysis,
        market_report=market_report,
        include_cover_letter=include_cover_letter,
        include_resume_rewrite=include_rewrite,
    )

    # ── Step 4: Save outputs ──────────────────────────────────────────────────
    console.print("\n[bold]Step 4/4:[/bold] Saving outputs...")

    # Always save JSON
    json_path = out_dir / f"{slug}_report.json"
    json_path.write_text(report.model_dump_json(indent=2))
    console.print(f"  [green]✓[/green] JSON report → {json_path}")

    # Always save Markdown
    md_path = out_dir / f"{slug}_report.md"
    md_path.write_text(_render_markdown(report))
    console.print(f"  [green]✓[/green] Markdown report → {md_path}")

    # HTML report (Extra 3)
    if include_html:
        html_path = out_dir / f"{slug}_report.html"
        render_html_report(report, html_path)
        console.print(f"  [green]✓[/green] HTML report → {html_path}")

    # ── Summary panel ─────────────────────────────────────────────────────────
    score = report.fit_assessment.score_pct
    score_color = (
        "green" if score >= 80
        else "blue" if score >= 50
        else "yellow" if score >= 30
        else "red"
    )
    console.print(
        Panel(
            f"[{score_color}][bold]{score}%[/bold] fit score[/{score_color}]\n"
            f"[bold]{report.fit_assessment.recommendation_label}[/bold]\n\n"
            f"{report.fit_assessment.summary}",
            title=f"[bold]{posting.job_title} @ {posting.company_name}[/bold]",
            expand=False,
        )
    )

    # ── Conversation mode (Extra 4) ────────────────────────────────────────────
    if converse:
        await _run_conversation(report, posting, resume, gap_analysis, market_report)


async def _run_conversation(report, posting, resume, gap_analysis, market_report) -> None:
    """Interactive Q&A loop — Extra 4: Conversation Mode."""
    from src.advisor.conversation import ConversationSession

    console.print(
        "\n[bold purple]Conversation Mode[/bold purple] — "
        "Ask follow-up questions about your report.\n"
        "[dim]Type 'exit' or 'quit' to stop. Type 'reset' to clear history.[/dim]\n"
    )

    session = ConversationSession(
        report=report,
        posting=posting,
        resume=resume,
        gap_analysis=gap_analysis,
        market_report=market_report,
    )

    while True:
        try:
            question = Prompt.ask("\n[bold purple]You[/bold purple]")
        except (KeyboardInterrupt, EOFError):
            console.print("\n[dim]Exiting conversation mode.[/dim]")
            break

        if question.strip().lower() in {"exit", "quit", "q"}:
            console.print("[dim]Goodbye![/dim]")
            break

        if question.strip().lower() == "reset":
            session.reset()
            console.print("[dim]Conversation history cleared.[/dim]")
            continue

        if not question.strip():
            continue

        response = await session.ask(question)
        console.print(f"\n[bold green]Advisor[/bold green]")
        console.print(Markdown(response))


def _render_markdown(report: ApplicationReport) -> str:
    """Render the ApplicationReport as a plain Markdown string."""
    fit = report.fit_assessment
    adapt = report.resume_adaptation
    cl = report.cover_letter_guidance
    prep = report.interview_prep

    def _skill_line(s) -> str:
        icon = {"match": "✅", "gap": "❌", "partial": "⚠️"}.get(s.status, "•")
        note = f" — {s.notes}" if s.notes else ""
        return f"- {icon} **{s.skill}**{note}"

    req_lines = "\n".join(_skill_line(s) for s in fit.required_skills_matched)
    pref_lines = "\n".join(_skill_line(s) for s in fit.preferred_skills_matched)
    priority_lines = "\n".join(f"1. {c}" for c in adapt.priority_changes)
    keyword_line = ", ".join(f"`{k}`" for k in adapt.keyword_additions)
    reframe_lines = "\n".join(f"- {r}" for r in adapt.reframing_suggestions)
    cl_kp_lines = "\n".join(f"- {p}" for p in cl.key_points)
    cl_gap_lines = "\n".join(f"- {g}" for g in cl.gaps_to_address)
    cl_angle_lines = "\n".join(f"- {a}" for a in cl.company_specific_angles)
    iq_lines = "\n".join(f"- {q}" for q in prep.likely_questions)
    brush_lines = "\n".join(f"- {s}" for s in prep.skills_to_brush_up)
    rt_lines = "\n".join(f"- {t}" for t in prep.company_research_topics)
    tp_lines = "\n".join(f"- {t}" for t in prep.talking_points)

    # Optional extras
    cover_letter_md = ""
    if report.cover_letter_draft:
        cover_letter_md = f"""
## ✉️ Cover Letter Draft (Professional Tone)

{report.cover_letter_draft}
"""
        if report.cover_letter_variant:
            cover_letter_md += f"""
## ✉️ Cover Letter Draft (Warm & Conversational Tone)

{report.cover_letter_variant}
"""

    rewrite_md = ""
    if report.resume_rewrite:
        rewrite_md = f"""
## 📄 Tailored Resume Draft

{report.resume_rewrite}

### Changelog
{report.resume_rewrite_changelog or ""}
"""

    return f"""# Application Report: {report.job_title} at {report.company_name}

---

## 🎯 Fit Assessment — {fit.score_pct}% — {fit.recommendation_label}

{fit.summary}

**Scoring breakdown:** {fit.scoring_breakdown}

**Experience meets requirement:** {'✅ Yes' if fit.experience_meets_requirement else '❌ No'}
**Education meets requirement:** {'✅ Yes' if fit.education_meets_requirement else '❌ No'}

### Required Skills
{req_lines}

### Preferred Skills
{pref_lines}

---

## 📄 Resume Adaptation

### Priority Changes
{priority_lines}

### ATS Keywords to Add
{keyword_line}

### Reframing Suggestions
{reframe_lines}

{rewrite_md}

---

## ✉️ Cover Letter Guidance

**Opening hook:** {cl.opening_hook}

### Key Points to Hit
{cl_kp_lines}

### How to Address Gaps
{cl_gap_lines}

### Company-Specific Angles
{cl_angle_lines}

{cover_letter_md}

---

## 🎤 Interview Prep

### Likely Questions
{iq_lines}

### Skills to Brush Up
{brush_lines}

### Company Research Topics
{rt_lines}

### Your Talking Points
{tp_lines}
"""


if __name__ == "__main__":
    app()

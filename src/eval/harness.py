"""
src/eval/harness.py
Evaluation harness for the Job Search Assistant.

Runs:
  1. Extraction spot-check against manually identified ground-truth fields
  2. Fit scoring check across strong/moderate/weak-fit postings
  3. Consistency check (same posting, two runs)
  4. Produces a structured eval report

Usage:
    python -m src.eval.harness [OPTIONS]
"""
from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(help="Evaluation harness")
console = Console()


# ── Ground-truth helpers ──────────────────────────────────────────────────────

@dataclass
class ExtractionGroundTruth:
    """Manually identified fields for a posting — used in spot-check."""
    posting_json: str          # path to extracted JSON
    expected_title: str
    expected_company: str
    expected_required_skills: list[str]  # skills that MUST appear
    expected_seniority: str
    notes: str = ""


@dataclass
class ScoringTestCase:
    """A posting + expected fit level for scoring validation."""
    posting_pdf: str           # path to PDF
    expected_fit_level: str    # "strong", "moderate", "weak"
    expected_score_range: tuple[int, int]  # (min, max) inclusive
    notes: str = ""


@dataclass
class EvalResult:
    test_name: str
    passed: bool
    details: str
    expected: str = ""
    actual: str = ""


# ── Extraction spot-check ─────────────────────────────────────────────────────

def run_extraction_spotcheck(cases: list[ExtractionGroundTruth]) -> list[EvalResult]:
    results = []

    for case in cases:
        path = Path(case.posting_json)
        if not path.exists():
            results.append(EvalResult(
                test_name=f"extraction:{path.stem}",
                passed=False,
                details=f"JSON not found: {path}",
            ))
            continue

        data = json.loads(path.read_text())

        # Check title
        actual_title = data.get("job_title", "")
        title_ok = case.expected_title.lower() in actual_title.lower()
        results.append(EvalResult(
            test_name=f"extraction:{path.stem}:title",
            passed=title_ok,
            expected=case.expected_title,
            actual=actual_title,
            details="Title match" if title_ok else "Title mismatch",
        ))

        # Check company
        actual_company = data.get("company_name", "")
        company_ok = case.expected_company.lower() in actual_company.lower()
        results.append(EvalResult(
            test_name=f"extraction:{path.stem}:company",
            passed=company_ok,
            expected=case.expected_company,
            actual=actual_company,
            details="Company match" if company_ok else "Company mismatch",
        ))

        # Check seniority
        actual_seniority = data.get("seniority_level", "")
        seniority_ok = actual_seniority == case.expected_seniority
        results.append(EvalResult(
            test_name=f"extraction:{path.stem}:seniority",
            passed=seniority_ok,
            expected=case.expected_seniority,
            actual=actual_seniority,
            details="Seniority match" if seniority_ok else "Seniority mismatch",
        ))

        # Check required skills (all expected skills must appear)
        actual_skills = [s.lower() for s in data.get("required_skills", [])]
        missing = [
            s for s in case.expected_required_skills
            if not any(s.lower() in skill for skill in actual_skills)
        ]
        skills_ok = len(missing) == 0
        results.append(EvalResult(
            test_name=f"extraction:{path.stem}:required_skills",
            passed=skills_ok,
            expected=", ".join(case.expected_required_skills),
            actual=", ".join(data.get("required_skills", [])[:8]),
            details=(
                "All expected skills found"
                if skills_ok
                else f"Missing: {', '.join(missing)}"
            ),
        ))

    return results


# ── Scoring check ─────────────────────────────────────────────────────────────

async def run_scoring_check(
    cases: list[ScoringTestCase],
    resume_json_path: Path,
    gap_json_path: Path,
    market_report_path: Path,
) -> list[EvalResult]:
    from src.analysis.ats_scorer import score_resume_ats
    from src.extract.extractor import extract_posting
    from src.shared.schema import Resume
    from src.shared.search import SearchTool

    resume = Resume.model_validate_json(resume_json_path.read_text())

    results = []

    for case in cases:
        pdf = Path(case.posting_pdf)
        if not pdf.exists():
            results.append(EvalResult(
                test_name=f"scoring:{pdf.stem}",
                passed=False,
                details=f"PDF not found: {pdf}",
            ))
            continue

        try:
            search_tool = SearchTool(max_calls=2)  # limit during eval
            out_path = Path("eval") / "scoring" / f"{pdf.stem}_posting.json"
            out_path.parent.mkdir(parents=True, exist_ok=True)

            posting = await extract_posting(pdf, out_path, search_tool)
            if posting is None:
                results.append(EvalResult(
                    test_name=f"scoring:{pdf.stem}",
                    passed=False,
                    details="Extraction failed",
                ))
                continue

            ats = await score_resume_ats(resume, posting)
            score = ats.total_score
            lo, hi = case.expected_score_range
            score_ok = lo <= score <= hi

            results.append(EvalResult(
                test_name=f"scoring:{pdf.stem}:{case.expected_fit_level}",
                passed=score_ok,
                expected=f"{lo}-{hi}% ({case.expected_fit_level})",
                actual=f"{score}% — {ats.verdict}",
                details=(
                    f"Score {score}% in expected range [{lo},{hi}]"
                    if score_ok
                    else f"Score {score}% OUTSIDE expected range [{lo},{hi}]"
                ),
            ))

        except Exception as exc:
            results.append(EvalResult(
                test_name=f"scoring:{pdf.stem}",
                passed=False,
                details=f"Error: {exc}",
            ))

    return results


# ── Consistency check ─────────────────────────────────────────────────────────

async def run_consistency_check(
    posting_pdf: Path,
    resume_json_path: Path,
    gap_json_path: Path,
    market_report_path: Path,
) -> EvalResult:
    """Run the advisor twice on the same posting, compare scores."""
    from src.advisor.advisor import generate_application_report
    from src.extract.extractor import extract_posting
    from src.shared.schema import GapAnalysis, Resume
    from src.shared.search import SearchTool

    resume = Resume.model_validate_json(resume_json_path.read_text())
    gap_analysis = GapAnalysis.model_validate_json(gap_json_path.read_text())
    market_report = market_report_path.read_text()

    scores = []
    for run_num in range(2):
        search_tool = SearchTool(max_calls=2)
        out_path = Path("eval") / "consistency" / f"{posting_pdf.stem}_run{run_num}.json"
        out_path.parent.mkdir(parents=True, exist_ok=True)

        posting = await extract_posting(posting_pdf, out_path, search_tool, force=True)
        if posting is None:
            return EvalResult(
                test_name="consistency",
                passed=False,
                details="Extraction failed on one of the runs",
            )

        report = await generate_application_report(
            posting=posting,
            resume=resume,
            gap_analysis=gap_analysis,
            market_report=market_report,
            include_cover_letter=False,
            include_resume_rewrite=False,
        )
        scores.append(report.fit_assessment.score_pct)

    diff = abs(scores[0] - scores[1])
    passed = diff <= 10  # within 10 percentage points = consistent

    return EvalResult(
        test_name="consistency:score_delta",
        passed=passed,
        expected="Scores within 10% of each other",
        actual=f"Run 1: {scores[0]}%, Run 2: {scores[1]}%, delta: {diff}%",
        details=(
            f"Consistent (delta={diff}%)"
            if passed
            else f"Inconsistent (delta={diff}% exceeds 10% threshold)"
        ),
    )


# ── Report ────────────────────────────────────────────────────────────────────

def render_eval_report(
    extraction_results: list[EvalResult],
    scoring_results: list[EvalResult],
    consistency_result: EvalResult | None,
    output_path: Path,
) -> None:
    all_results = extraction_results + scoring_results
    if consistency_result:
        all_results.append(consistency_result)

    passed = sum(1 for r in all_results if r.passed)
    total = len(all_results)

    # Rich table
    table = Table(title="Evaluation Results", show_lines=True)
    table.add_column("Test", style="bold")
    table.add_column("Pass")
    table.add_column("Expected")
    table.add_column("Actual")
    table.add_column("Details")

    for r in all_results:
        icon = "[green]✓[/green]" if r.passed else "[red]✗[/red]"
        table.add_row(r.test_name, icon, r.expected, r.actual, r.details)

    console.print(table)
    console.print(
        f"\n[bold]Overall: {passed}/{total} tests passed "
        f"({round(passed/total*100) if total else 0}%)[/bold]"
    )

    # Markdown report
    lines = [
        "# Evaluation Report",
        f"\nGenerated: {datetime.now().isoformat()}",
        f"\n**Overall: {passed}/{total} passed ({round(passed/total*100) if total else 0}%)**",
        "\n## Results\n",
        "| Test | Pass | Expected | Actual | Details |",
        "|------|------|----------|--------|---------|",
    ]
    for r in all_results:
        icon = "✅" if r.passed else "❌"
        lines.append(
            f"| {r.test_name} | {icon} | {r.expected} | {r.actual} | {r.details} |"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines))
    console.print(f"\n[green]Eval report saved → {output_path}[/green]")


# ── CLI ───────────────────────────────────────────────────────────────────────

@app.command()
def main(
    eval_config: Path = typer.Option(
        Path("eval/eval_config.json"),
        "--config",
        help="JSON file defining ground-truth cases and scoring test cases",
    ),
    resume_json: Path = typer.Option(Path("data/resume/resume.json"), "--resume-json"),
    gap_json: Path = typer.Option(Path("data/analysis/gap_analysis.json"), "--gap-json"),
    market_report: Path = typer.Option(Path("data/analysis/market_analysis.md"), "--market-report"),
    out_report: Path = typer.Option(Path("eval/eval_report.md"), "--out"),
    skip_scoring: bool = typer.Option(False, "--skip-scoring", help="Skip LLM scoring tests"),
    skip_consistency: bool = typer.Option(False, "--skip-consistency"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Run the evaluation harness and produce a report."""
    if verbose:
        from src.shared.logger import configure_logging
        configure_logging(verbose=True)

    asyncio.run(_run_eval(
        eval_config, resume_json, gap_json, market_report,
        out_report, skip_scoring, skip_consistency,
    ))


async def _run_eval(
    eval_config: Path,
    resume_json_path: Path,
    gap_json_path: Path,
    market_report_path: Path,
    out_report: Path,
    skip_scoring: bool,
    skip_consistency: bool,
) -> None:
    if not eval_config.exists():
        console.print(
            f"[red]Eval config not found: {eval_config}[/red]\n"
            "[dim]Create eval/eval_config.json. See eval/eval_config.example.json.[/dim]"
        )
        sys.exit(1)

    config = json.loads(eval_config.read_text())

    # ── Extraction spot-check ─────────────────────────────────────────────────
    console.print("\n[bold]Running extraction spot-check...[/bold]")
    gt_cases = [ExtractionGroundTruth(**c) for c in config.get("extraction", [])]
    extraction_results = run_extraction_spotcheck(gt_cases)
    passed = sum(1 for r in extraction_results if r.passed)
    console.print(f"  {passed}/{len(extraction_results)} extraction checks passed")

    # ── Scoring check ─────────────────────────────────────────────────────────
    scoring_results: list[EvalResult] = []
    if not skip_scoring and config.get("scoring"):
        console.print("\n[bold]Running scoring check (this calls LLMs — costs tokens)...[/bold]")
        sc_cases = [ScoringTestCase(**c) for c in config.get("scoring", [])]
        scoring_results = await run_scoring_check(
            sc_cases, resume_json_path, gap_json_path, market_report_path
        )
        passed = sum(1 for r in scoring_results if r.passed)
        console.print(f"  {passed}/{len(scoring_results)} scoring checks passed")

    # ── Consistency check ─────────────────────────────────────────────────────
    consistency_result: EvalResult | None = None
    if not skip_consistency and config.get("consistency_posting"):
        console.print("\n[bold]Running consistency check (2x LLM calls)...[/bold]")
        consistency_result = await run_consistency_check(
            Path(config["consistency_posting"]),
            resume_json_path, gap_json_path, market_report_path,
        )
        icon = "✓" if consistency_result.passed else "✗"
        console.print(f"  [{icon}] {consistency_result.details}")

    # ── Render ────────────────────────────────────────────────────────────────
    render_eval_report(extraction_results, scoring_results, consistency_result, out_report)


if __name__ == "__main__":
    app()
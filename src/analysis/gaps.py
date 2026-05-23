"""
src/analysis/gaps.py
Phase 2 CLI — parses a resume and produces a triaged gap analysis report.

Usage:
    python -m src.analysis.gaps [OPTIONS] RESUME_PDF

Options:
    --market-report   Path to the market analysis Markdown (default: reports/market_analysis.md)
    --out-dir         Directory for resume JSON (default: data/resume)
    --gap-json        Output path for gap analysis JSON (default: data/analysis/gap_analysis.json)
    --report          Output path for gap report (default: data/analysis/gap_analysis.md)
    --force           Re-run analysis even if outputs already exist
    --verbose / -v    Enable debug logging
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel

app = typer.Typer(help="Phase 2: Resume Gap Analysis")
console = Console()


@app.command()
def main(
    resume_pdf: Path = typer.Argument(
        ...,
        help="Path to your resume PDF",
        exists=True,
    ),
    market_report: Path = typer.Option(
        Path("data/analysis/market_analysis.md"),
        "--market-report",
        help="Path to the Phase 1 market analysis report",
    ),
    out_dir: Path = typer.Option(
        Path("data/resume"),
        "--out-dir",
        help="Directory to save extracted resume JSON",
    ),
    gap_json_path: Path = typer.Option(
        Path("data/analysis/gap_analysis.json"),
        "--gap-json",
        help="Output path for gap analysis JSON",
    ),
    report_path: Path = typer.Option(
        Path("data/analysis/gap_analysis.md"),
        "--report",
        help="Output path for the gap analysis report",
    ),
    force: bool = typer.Option(False, "--force", help="Re-run even if outputs exist"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable debug logging"),
) -> None:
    """Parse a resume PDF and produce a triaged gap analysis against the job market."""
    if verbose:
        from src.shared.logger import configure_logging
        configure_logging(verbose=True)

    asyncio.run(_run(resume_pdf, market_report, out_dir, gap_json_path, report_path, force))


async def _run(
    resume_pdf: Path,
    market_report_path: Path,
    out_dir: Path,
    gap_json_path: Path,
    report_path: Path,
    force: bool,
) -> None:
    from src.analysis.gap_analyzer import run_gap_analysis
    from src.analysis.resume_extractor import extract_resume

    # ── Preflight checks ──────────────────────────────────────────────────────
    if not market_report_path.exists():
        console.print(
            f"[red]Market analysis report not found: {market_report_path}[/red]\n"
            "[dim]Run Phase 1 first: python -m src.extract.market[/dim]"
        )
        sys.exit(1)

    console.print("\n[bold]Phase 2: Resume Gap Analysis[/bold]")
    console.print(f"Resume:        [cyan]{resume_pdf}[/cyan]")
    console.print(f"Market report: [cyan]{market_report_path}[/cyan]\n")

    # ── Step 1: Extract resume ────────────────────────────────────────────────
    resume_json_path = out_dir / "resume.json"
    console.print("[bold]Step 1/2:[/bold] Extracting resume structure...")

    resume = await extract_resume(resume_pdf, resume_json_path, force=force)
    if resume is None:
        console.print("[red]Failed to extract resume. Check the PDF and try again.[/red]")
        sys.exit(1)

    console.print(
        f"  [green]✓[/green] {len(resume.hard_skills)} hard skills, "
        f"{len(resume.work_experience)} roles, "
        f"~{resume.total_experience_years}yr experience"
    )

    # ── Step 2: Gap analysis ──────────────────────────────────────────────────
    gap_json_path.parent.mkdir(parents=True, exist_ok=True)
    console.print("\n[bold]Step 2/2:[/bold] Running gap analysis against market...")

    gap, report = await run_gap_analysis(
        resume=resume,
        market_report_path=market_report_path,
        output_json_path=gap_json_path,
        output_report_path=report_path,
        force=force,
    )

    # ── Summary panel ─────────────────────────────────────────────────────────
    quick_wins  = [g for g in gap.gaps if g.level == "quick_win"]
    short_term  = [g for g in gap.gaps if g.level == "short_term"]
    medium_term = [g for g in gap.gaps if g.level == "medium_term"]
    long_term   = [g for g in gap.gaps if g.level == "long_term"]

    summary = (
        f"[green]Strengths:[/green]    {len(gap.strengths)}\n"
        f"[yellow]Quick wins:[/yellow]   {len(quick_wins)}\n"
        f"[yellow]Short-term:[/yellow]   {len(short_term)}\n"
        f"[orange3]Medium-term:[/orange3]  {len(medium_term)}\n"
        f"[red]Long-term:[/red]    {len(long_term)}\n"
        f"[cyan]Unique value:[/cyan] {len(gap.unique_value)}"
    )

    console.print(
        Panel(summary, title="[bold]Gap Analysis Summary[/bold]", expand=False)
    )

    console.print(f"\n[green]✓ Gap report saved → {report_path}[/green]")
    console.print(f"[green]✓ Gap JSON saved   → {gap_json_path}[/green]")
    console.print(f"[green]✓ Resume JSON saved → {resume_json_path}[/green]")
    console.print(f"\n[dim]Preview:[/dim]")
    console.print(f"[dim]{report[:500]}...[/dim]")


if __name__ == "__main__":
    app()
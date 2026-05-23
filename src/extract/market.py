"""
src/extract/market.py
Phase 1 CLI — processes job postings and generates market analysis report.

Usage:
    python -m src.extract.market [OPTIONS] [PDF_DIR]

Options:
    --jobs-dir    Directory containing job posting PDFs (default: data/raw/jobs)
    --out-dir     Directory for extracted JSON (default: data/jobs)
    --report      Output path for market report (default: reports/market_analysis.md)
    --force       Re-extract postings even if JSON already exists
    --verbose     Enable debug logging
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

app = typer.Typer(help="Phase 1: Job Market Analysis")
console = Console()


@app.command()
def main(
    jobs_dir: Path = typer.Option(
        Path("data/raw/jobs"),
        "--jobs-dir",
        help="Directory with job posting PDFs",
        exists=False,
    ),
    out_dir: Path = typer.Option(
        Path("data/jobs"),
        "--out-dir",
        help="Directory to save extracted JSON",
    ),
    report_path: Path = typer.Option(
        Path("data/analysis/market_analysis.md"),
        "--report",
        help="Output path for the market analysis report",
    ),
    force: bool = typer.Option(False, "--force", help="Re-extract all postings"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable debug logging"),
) -> None:
    """Process job posting PDFs and generate a market analysis report."""
    if verbose:
        from src.shared.logger import configure_logging
        configure_logging(verbose=True)

    asyncio.run(_run(jobs_dir, out_dir, report_path, force))


async def _run(
    jobs_dir: Path,
    out_dir: Path,
    report_path: Path,
    force: bool,
) -> None:
    from src.extract.extractor import extract_posting
    from src.extract.market_report import generate_market_report
    from src.shared.search import SearchTool

    pdfs = sorted(jobs_dir.glob("*.pdf"))
    if not pdfs:
        console.print(f"[red]No PDF files found in {jobs_dir}[/red]")
        console.print(
            f"[dim]Place your job posting PDFs in [bold]{jobs_dir}[/bold] and try again.[/dim]"
        )
        sys.exit(1)

    console.print(f"\n[bold]Phase 1: Job Market Analysis[/bold]")
    console.print(f"Found [green]{len(pdfs)}[/green] job posting PDF(s) in {jobs_dir}\n")

    postings = []
    failed = []

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        for pdf in pdfs:
            slug = pdf.stem.replace(" ", "_").lower()
            output_path = out_dir / f"{slug}.json"

            # Each posting gets its own SearchTool so the LLM can make up to
            # 3 search decisions per company without hitting a shared global limit.
            search_tool = SearchTool(max_calls=3)

            task = progress.add_task(f"Processing {pdf.name}...", total=None)
            try:
                posting = await extract_posting(
                    pdf,
                    output_path,
                    search_tool,
                    force=force,
                )
                if posting:
                    postings.append(posting)
                    progress.update(task, description=f"[green]✓[/green] {pdf.name}")
                else:
                    failed.append(pdf.name)
                    progress.update(task, description=f"[red]✗[/red] {pdf.name} (extraction failed)")
            except Exception as exc:
                failed.append(pdf.name)
                progress.update(task, description=f"[red]✗[/red] {pdf.name} ({exc})")
            finally:
                progress.stop_task(task)

    console.print(
        f"\n[green]Successfully extracted:[/green] {len(postings)}/{len(pdfs)} postings"
    )
    if failed:
        console.print(f"[red]Failed:[/red] {', '.join(failed)}")

    if len(postings) < 2:
        console.print("[red]Need at least 2 postings to generate a market report.[/red]")
        sys.exit(1)

    console.print("\n[bold]Generating market analysis report...[/bold]")
    report = await generate_market_report(postings, report_path)

    console.print(f"[green]✓ Market analysis report saved → {report_path}[/green]")
    console.print(
        f"\n[dim]Preview (first 400 chars):[/dim]\n{report[:400]}..."
    )


if __name__ == "__main__":
    app()
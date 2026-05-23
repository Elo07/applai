"""
src/web/tasks/phase1_task.py
Phase 1 background task: extract job posting PDFs → market analysis report.
Enqueues SSE progress events into session.task_queue as it runs.
"""
from __future__ import annotations

import asyncio
import re
from pathlib import Path

from src.shared.search import SearchTool
from src.web.state import SessionState


async def run_phase1_task(state: SessionState) -> None:
    """
    Process all PDFs in tmp_dir/raw/jobs/, extract each to tmp_dir/jobs/<slug>.json,
    then generate the market analysis report.
    """
    queue = state.task_queue
    assert queue is not None

    async def emit(event: str, **data) -> None:
        await queue.put({"event": event, "data": data})

    try:
        jobs_dir = state.tmp_dir / "raw" / "jobs"
        out_dir = state.tmp_dir / "jobs"
        report_path = state.tmp_dir / "analysis" / "market_analysis.md"

        pdfs = sorted(jobs_dir.glob("*.pdf"))
        if not pdfs:
            await emit("error", msg="No PDF files found. Upload job posting PDFs first.")
            return

        await emit("progress", step="start", msg=f"Found {len(pdfs)} PDF(s) to process", pct=0)

        from src.extract.extractor import extract_posting
        from src.extract.market_report import generate_market_report

        postings = []
        for i, pdf in enumerate(pdfs):
            slug = re.sub(r"[^\w\-]", "_", pdf.stem.lower())
            output_path = out_dir / f"{slug}.json"
            pct = int((i / len(pdfs)) * 80)

            # Skip if already extracted and stored in session
            if slug in state.postings:
                await emit(
                    "progress",
                    step="extract_skip",
                    msg=f"Already extracted: {pdf.name}",
                    pct=pct,
                    slug=slug,
                )
                postings.append(state.postings[slug])
                continue

            await emit(
                "progress",
                step="extract",
                msg=f"Processing {pdf.name} ({i + 1}/{len(pdfs)})",
                pct=pct,
            )

            search_tool = SearchTool(max_calls=3)
            try:
                posting = await extract_posting(pdf, output_path, search_tool)
                if posting:
                    state.postings[slug] = posting
                    postings.append(posting)
                    await emit(
                        "progress",
                        step="extract_done",
                        msg=f"Extracted: {posting.job_title} @ {posting.company_name}",
                        pct=pct + int(80 / len(pdfs)),
                        slug=slug,
                        job_title=posting.job_title,
                        company_name=posting.company_name,
                        seniority_level=posting.seniority_level,
                    )
                else:
                    await emit("progress", step="extract_fail", msg=f"Failed: {pdf.name}", pct=pct)
            except Exception as exc:
                await emit("progress", step="extract_fail", msg=f"Error on {pdf.name}: {exc}", pct=pct)

        if len(postings) < 2:
            await emit("error", msg="Need at least 2 successfully extracted postings to generate a market report.")
            return

        await emit("progress", step="market_report", msg="Generating market analysis report...", pct=85)

        try:
            report = await generate_market_report(postings, report_path)
            state.market_report = report
            await emit(
                "done",
                step="complete",
                msg=f"Done — {len(postings)} postings extracted",
                posting_slugs=list(state.postings.keys()),
            )
        except Exception as exc:
            await emit("error", msg=f"Market report failed: {exc}")

    except Exception as exc:
        await queue.put({"event": "error", "data": {"msg": str(exc)}})
    finally:
        await queue.put(None)  # sentinel: stream is finished

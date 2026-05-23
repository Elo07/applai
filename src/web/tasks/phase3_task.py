"""
src/web/tasks/phase3_task.py
Phase 3 background task: generate application report + ATS score for one posting.
Requires Phase 1 (postings + market report) and Phase 2 (resume + gap analysis).
"""
from __future__ import annotations

from src.web.state import SessionState


async def run_phase3_task(
    state: SessionState,
    slug: str,
    include_cover_letter: bool = True,
    include_rewrite: bool = True,
) -> None:
    queue = state.task_queue
    assert queue is not None

    async def emit(event: str, **data) -> None:
        await queue.put({"event": event, "data": data})

    try:
        # Preflight checks
        if slug not in state.postings:
            await emit("error", msg=f"Posting '{slug}' not found. Run Phase 1 first.")
            return
        if not state.has_resume:
            await emit("error", msg="Resume not found. Run Phase 2 first.")
            return
        if not state.has_gap:
            await emit("error", msg="Gap analysis not found. Run Phase 2 first.")
            return

        posting = state.postings[slug]
        resume = state.resume
        gap_analysis = state.gap_analysis
        market_report = state.market_report or ""

        from src.advisor.advisor import generate_application_report
        from src.advisor.report_renderer import render_html_report
        from src.analysis.ats_scorer import score_resume_ats

        await emit(
            "progress",
            step="generating",
            msg=f"Generating report for {posting.job_title} @ {posting.company_name}...",
            pct=10,
        )

        report = await generate_application_report(
            posting=posting,
            resume=resume,
            gap_analysis=gap_analysis,
            market_report=market_report,
            include_cover_letter=include_cover_letter,
            include_resume_rewrite=include_rewrite,
        )
        state.app_reports[slug] = report

        await emit("progress", step="ats", msg="Running ATS keyword scoring...", pct=85)

        ats_score = await score_resume_ats(resume, posting)
        state.ats_scores[slug] = ats_score

        await emit("progress", step="html", msg="Rendering HTML report...", pct=95)

        html_path = state.tmp_dir / "reports" / "advisor" / f"{slug}_report.html"
        render_html_report(report, html_path)

        await emit(
            "done",
            step="complete",
            msg="Report ready",
            slug=slug,
            score_pct=report.fit_assessment.score_pct,
            recommendation_label=report.fit_assessment.recommendation_label,
            ats_total=ats_score.total_score,
            ats_verdict=ats_score.verdict,
        )

    except Exception as exc:
        await queue.put({"event": "error", "data": {"msg": str(exc)}})
    finally:
        await queue.put(None)

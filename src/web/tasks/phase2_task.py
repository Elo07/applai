"""
src/web/tasks/phase2_task.py
Phase 2 background task: extract resume PDF → gap analysis.
Requires Phase 1 market report to be present in session.
"""
from __future__ import annotations

from src.web.state import SessionState


async def run_phase2_task(state: SessionState) -> None:
    queue = state.task_queue
    assert queue is not None

    async def emit(event: str, **data) -> None:
        await queue.put({"event": event, "data": data})

    try:
        if not state.has_market:
            await emit("error", msg="Phase 1 market report not found. Run Phase 1 first.")
            return

        resume_pdf = state.tmp_dir / "raw" / "resume.pdf"
        if not resume_pdf.exists():
            await emit("error", msg="Resume PDF not found. Upload your resume first.")
            return

        resume_json_path = state.tmp_dir / "resume" / "resume.json"
        market_report_path = state.tmp_dir / "analysis" / "market_analysis.md"
        gap_json_path = state.tmp_dir / "analysis" / "gap_analysis.json"
        gap_report_path = state.tmp_dir / "analysis" / "gap_analysis.md"

        from src.analysis.resume_extractor import extract_resume
        from src.analysis.gap_analyzer import run_gap_analysis

        await emit("progress", step="resume", msg="Extracting resume structure...", pct=10)
        resume = await extract_resume(resume_pdf, resume_json_path)
        if resume is None:
            await emit("error", msg="Failed to extract resume. Check the PDF.")
            return

        state.resume = resume
        await emit(
            "progress",
            step="resume_done",
            msg=f"Resume extracted: {len(resume.hard_skills)} skills, {len(resume.work_experience)} roles",
            pct=40,
        )

        await emit("progress", step="gap", msg="Running gap analysis against market...", pct=50)
        gap_analysis, gap_md = await run_gap_analysis(
            resume,
            market_report_path,
            gap_json_path,
            gap_report_path,
            force=True,
        )
        state.gap_analysis = gap_analysis
        state.gap_report_md = gap_md

        await emit(
            "done",
            step="complete",
            msg=f"Gap analysis ready — {len(gap_analysis.gaps)} gaps identified",
            strengths_count=len(gap_analysis.strengths),
            gaps_count=len(gap_analysis.gaps),
        )

    except Exception as exc:
        await queue.put({"event": "error", "data": {"msg": str(exc)}})
    finally:
        await queue.put(None)

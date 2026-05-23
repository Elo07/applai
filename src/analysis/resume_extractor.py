"""
src/analysis/resume_extractor.py
Parses a resume PDF into structured data using the Resume Pydantic schema.
"""
from __future__ import annotations

import json
from pathlib import Path

from src.shared.llm import structured_chat
from src.shared.logger import get_logger
from src.shared.pdf import extract_text
from src.shared.schema import Resume

log = get_logger(__name__)


async def extract_resume(
    pdf_path: Path,
    output_path: Path,
    *,
    force: bool = False,
) -> Resume | None:
    """
    Parse a resume PDF into structured data.
    Saves JSON to output_path and returns the Resume object.
    """
    if output_path.exists() and not force:
        log.debug(f"Skipping resume extraction — already exists ({output_path})")
        return Resume.model_validate_json(output_path.read_text())

    log.debug(f"Extracting resume: {pdf_path.name}")

    text = extract_text(pdf_path)
    if not text:
        log.warning(f"Could not extract text from {pdf_path}.")
        return None

    resume = await structured_chat(
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an expert HR analyst and ATS specialist. "
                    "Extract all relevant information from this resume into structured data. "
                    "Be thorough — capture every skill, technology, and keyword mentioned. "
                    "Estimate total_experience_years from dates listed. "
                    "Do not invent information not present in the text."
                ),
            },
            {
                "role": "user",
                "content": f"Extract structured data from this resume:\n\n{text}",
            },
        ],
        schema=Resume,
    )

    log.debug(
        f"Extracted resume: {len(resume.hard_skills)} hard skills, "
        f"{len(resume.work_experience)} roles, "
        f"{resume.total_experience_years}yr experience"
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(resume.model_dump_json(indent=2))
    log.debug(f"Resume saved → {output_path}")

    return resume
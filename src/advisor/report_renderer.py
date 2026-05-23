"""
src/advisor/report_renderer.py
Renders an ApplicationReport as a rich, self-contained HTML file.
Implements Extra 3: Rich Visual Reports.
"""
from __future__ import annotations

import json
from pathlib import Path

from src.shared.schema import ApplicationReport

_RECOMMENDATION_COLORS = {
    "strong_apply":  ("#22c55e", "#dcfce7"),   # green
    "apply":         ("#3b82f6", "#dbeafe"),   # blue
    "stretch_apply": ("#f59e0b", "#fef3c7"),   # amber
    "growth_target": ("#ef4444", "#fee2e2"),   # red
}

_HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Application Report — {job_title} at {company_name}</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<style>
  :root {{
    --brand: #6366f1;
    --brand-light: #e0e7ff;
    --green: #22c55e;
    --amber: #f59e0b;
    --red: #ef4444;
    --blue: #3b82f6;
    --gray-50: #f9fafb;
    --gray-100: #f3f4f6;
    --gray-200: #e5e7eb;
    --gray-700: #374151;
    --gray-900: #111827;
    --radius: 12px;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    background: var(--gray-50);
    color: var(--gray-700);
    line-height: 1.6;
  }}
  .header {{
    background: linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%);
    color: white;
    padding: 2.5rem 2rem;
    text-align: center;
  }}
  .header h1 {{ font-size: 1.8rem; font-weight: 700; margin-bottom: .4rem; }}
  .header .subtitle {{ opacity: .85; font-size: 1rem; }}
  .badge {{
    display: inline-block;
    margin-top: 1rem;
    padding: .5rem 1.5rem;
    border-radius: 9999px;
    font-weight: 700;
    font-size: 1.1rem;
    background: {rec_bg};
    color: {rec_color};
  }}
  .container {{ max-width: 900px; margin: 2rem auto; padding: 0 1rem; }}
  .card {{
    background: white;
    border-radius: var(--radius);
    box-shadow: 0 1px 4px rgba(0,0,0,.08);
    padding: 1.75rem;
    margin-bottom: 1.5rem;
  }}
  .card h2 {{
    font-size: 1.15rem;
    font-weight: 700;
    color: var(--gray-900);
    margin-bottom: 1rem;
    display: flex;
    align-items: center;
    gap: .5rem;
  }}
  .score-ring-wrap {{
    display: flex;
    align-items: center;
    gap: 2rem;
    flex-wrap: wrap;
  }}
  .score-ring {{ position: relative; width: 140px; height: 140px; flex-shrink: 0; }}
  .score-ring canvas {{ width: 140px !important; height: 140px !important; }}
  .score-number {{
    position: absolute;
    inset: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
  }}
  .score-number .pct {{ font-size: 2rem; font-weight: 800; color: var(--gray-900); }}
  .score-number .lbl {{ font-size: .7rem; color: #6b7280; }}
  .breakdown {{ flex: 1; min-width: 200px; }}
  .breakdown p {{ font-size: .9rem; color: var(--gray-700); }}
  .skill-grid {{ display: flex; flex-wrap: wrap; gap: .5rem; margin-top: .75rem; }}
  .pill {{
    padding: .25rem .75rem;
    border-radius: 9999px;
    font-size: .8rem;
    font-weight: 500;
  }}
  .pill-match  {{ background: #dcfce7; color: #166534; }}
  .pill-gap    {{ background: #fee2e2; color: #991b1b; }}
  .pill-partial {{ background: #fef3c7; color: #92400e; }}
  .pill-neutral {{ background: var(--brand-light); color: #3730a3; }}
  .chart-wrap {{ height: 220px; margin-top: 1rem; }}
  ul.action-list {{ list-style: none; }}
  ul.action-list li {{
    padding: .6rem .75rem;
    border-left: 3px solid var(--brand);
    background: var(--gray-50);
    margin-bottom: .5rem;
    border-radius: 0 6px 6px 0;
    font-size: .9rem;
  }}
  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }}
  @media (max-width: 600px) {{ .two-col {{ grid-template-columns: 1fr; }} }}
  .letter-box {{
    background: var(--gray-50);
    border: 1px solid var(--gray-200);
    border-radius: 8px;
    padding: 1.25rem;
    font-size: .9rem;
    line-height: 1.8;
    white-space: pre-wrap;
    margin-bottom: .75rem;
  }}
  .tab-row {{ display: flex; gap: .5rem; margin-bottom: 1rem; }}
  .tab {{
    padding: .4rem 1rem;
    border-radius: 9999px;
    border: 1px solid var(--gray-200);
    cursor: pointer;
    font-size: .85rem;
    background: white;
  }}
  .tab.active {{ background: var(--brand); color: white; border-color: var(--brand); }}
  .tab-panel {{ display: none; }}
  .tab-panel.active {{ display: block; }}
  .diff-change {{
    background: #fef3c7;
    padding: .1rem .3rem;
    border-radius: 3px;
  }}
  footer {{
    text-align: center;
    padding: 2rem;
    color: #9ca3af;
    font-size: .8rem;
  }}
</style>
</head>
<body>

<div class="header">
  <div class="subtitle">Application Report</div>
  <h1>{job_title}</h1>
  <div class="subtitle">{company_name}</div>
  <div class="badge">{rec_label}</div>
</div>

<div class="container">

  <!-- ── Fit Assessment ── -->
  <div class="card">
    <h2>🎯 Fit Assessment</h2>
    <div class="score-ring-wrap">
      <div class="score-ring">
        <canvas id="scoreChart"></canvas>
        <div class="score-number">
          <span class="pct">{score_pct}%</span>
          <span class="lbl">fit score</span>
        </div>
      </div>
      <div class="breakdown">
        <p><strong>Summary:</strong> {fit_summary}</p>
        <br>
        <p style="font-size:.85rem;color:#6b7280">{scoring_breakdown}</p>
      </div>
    </div>

    <!-- Skill match chart -->
    <div class="chart-wrap">
      <canvas id="skillChart"></canvas>
    </div>

    <h2 style="margin-top:1.25rem">Required Skills</h2>
    <div class="skill-grid">
      {required_pills}
    </div>

    <h2 style="margin-top:1rem">Preferred Skills</h2>
    <div class="skill-grid">
      {preferred_pills}
    </div>
  </div>

  <!-- ── Resume Adaptation ── -->
  <div class="card">
    <h2>📄 Resume Adaptation</h2>
    <h3 style="font-size:.95rem;margin-bottom:.5rem;color:#374151">Priority Changes</h3>
    <ul class="action-list">
      {priority_changes}
    </ul>
    <div class="two-col" style="margin-top:1rem">
      <div>
        <h3 style="font-size:.9rem;margin-bottom:.5rem">ATS Keywords to Add</h3>
        <div class="skill-grid">{keyword_pills}</div>
      </div>
      <div>
        <h3 style="font-size:.9rem;margin-bottom:.5rem">Reframing Suggestions</h3>
        <ul class="action-list" style="font-size:.85rem">{reframing_list}</ul>
      </div>
    </div>
    {resume_rewrite_section}
  </div>

  <!-- ── Cover Letter ── -->
  <div class="card">
    <h2>✉️ Cover Letter</h2>
    <h3 style="font-size:.95rem;margin-bottom:.5rem;color:#374151">Key Points to Hit</h3>
    <ul class="action-list">{cl_key_points}</ul>

    <h3 style="font-size:.95rem;margin:.75rem 0 .5rem;color:#374151">Company-Specific Angles</h3>
    <ul class="action-list">{cl_angles}</ul>

    <h3 style="font-size:.95rem;margin:.75rem 0 .5rem;color:#374151">Opening Hook</h3>
    <div class="letter-box" style="border-color:#6366f1;background:#eef2ff">
      {cl_hook}
    </div>

    {cover_letter_section}
  </div>

  <!-- ── Interview Prep ── -->
  <div class="card">
    <h2>🎤 Interview Prep</h2>
    <div class="two-col">
      <div>
        <h3 style="font-size:.9rem;margin-bottom:.5rem">Likely Questions</h3>
        <ul class="action-list">{interview_questions}</ul>
      </div>
      <div>
        <h3 style="font-size:.9rem;margin-bottom:.5rem">Skills to Brush Up</h3>
        <div class="skill-grid">{brush_up_pills}</div>
        <h3 style="font-size:.9rem;margin:.75rem 0 .5rem">Research Topics</h3>
        <ul class="action-list" style="font-size:.85rem">{research_topics}</ul>
      </div>
    </div>
    <h3 style="font-size:.9rem;margin:.75rem 0 .5rem">Your Talking Points</h3>
    <ul class="action-list">{talking_points}</ul>
  </div>

</div>

<footer>Generated by Job Search Assistant &nbsp;·&nbsp; Phase 3 Application Advisor</footer>

<script>
// ── Score donut chart ─────────────────────────────────────────────────────────
new Chart(document.getElementById('scoreChart'), {{
  type: 'doughnut',
  data: {{
    datasets: [{{
      data: [{score_pct}, {score_remain}],
      backgroundColor: ['{chart_color}', '#e5e7eb'],
      borderWidth: 0,
      circumference: 360,
    }}]
  }},
  options: {{ cutout: '72%', plugins: {{ legend: {{ display: false }} }} }}
}});

// ── Skill bar chart ───────────────────────────────────────────────────────────
const skillData = {skill_chart_data};
new Chart(document.getElementById('skillChart'), {{
  type: 'bar',
  data: {{
    labels: skillData.labels,
    datasets: [
      {{
        label: 'Match',
        data: skillData.match,
        backgroundColor: '#22c55e',
        borderRadius: 4,
      }},
      {{
        label: 'Partial',
        data: skillData.partial,
        backgroundColor: '#f59e0b',
        borderRadius: 4,
      }},
      {{
        label: 'Gap',
        data: skillData.gap,
        backgroundColor: '#ef4444',
        borderRadius: 4,
      }},
    ]
  }},
  options: {{
    responsive: true,
    maintainAspectRatio: false,
    scales: {{
      x: {{ stacked: true }},
      y: {{ stacked: true, max: 100, ticks: {{ callback: v => v + '%' }} }}
    }},
    plugins: {{ legend: {{ position: 'bottom' }} }}
  }}
}});

// ── Cover letter tabs ─────────────────────────────────────────────────────────
document.querySelectorAll('.tab').forEach(tab => {{
  tab.addEventListener('click', () => {{
    const group = tab.dataset.group;
    document.querySelectorAll(`[data-group="${{group}}"]`).forEach(t => t.classList.remove('active'));
    document.querySelectorAll(`[data-panel="${{group}}"]`).forEach(p => p.classList.remove('active'));
    tab.classList.add('active');
    document.querySelector(`[data-panel="${{group}}"][data-idx="${{tab.dataset.idx}}"]`)
      ?.classList.add('active');
  }});
}});
</script>
</body>
</html>
"""


def _pill(text: str, cls: str) -> str:
    return f'<span class="pill {cls}">{text}</span>'


def _li(text: str) -> str:
    return f"<li>{text}</li>"


def _skill_chart_data(report: ApplicationReport) -> str:
    """Build Chart.js bar chart data: required vs preferred, match/partial/gap counts."""
    req = report.fit_assessment.required_skills_matched
    pref = report.fit_assessment.preferred_skills_matched

    def counts(skills):
        total = len(skills) or 1
        m = sum(1 for s in skills if s.status == "match")
        p = sum(1 for s in skills if s.status == "partial")
        g = sum(1 for s in skills if s.status == "gap")
        return (
            round(m / total * 100),
            round(p / total * 100),
            round(g / total * 100),
        )

    rm, rp, rg = counts(req)
    pm, pp, pg = counts(pref)

    return json.dumps({
        "labels": ["Required Skills", "Preferred Skills"],
        "match":   [rm, pm],
        "partial": [rp, pp],
        "gap":     [rg, pg],
    })


def render_html_report(report: ApplicationReport, output_path: Path) -> None:
    """Render the ApplicationReport as a rich HTML file."""
    rec = report.fit_assessment.recommendation
    rec_color, rec_bg = _RECOMMENDATION_COLORS.get(rec, ("#6366f1", "#e0e7ff"))

    # Score ring color matches recommendation
    chart_color = rec_color

    # Skill pills
    req_pills = "".join(
        _pill(s.skill, f"pill-{'match' if s.status == 'match' else 'gap' if s.status == 'gap' else 'partial'}")
        for s in report.fit_assessment.required_skills_matched
    )
    pref_pills = "".join(
        _pill(s.skill, f"pill-{'match' if s.status == 'match' else 'gap' if s.status == 'gap' else 'partial'}")
        for s in report.fit_assessment.preferred_skills_matched
    )

    # Resume adaptation
    priority_lis = "".join(_li(c) for c in report.resume_adaptation.priority_changes)
    keyword_pills_html = "".join(
        _pill(k, "pill-neutral") for k in report.resume_adaptation.keyword_additions
    )
    reframing_lis = "".join(_li(r) for r in report.resume_adaptation.reframing_suggestions)

    # Resume rewrite section (Extra 2)
    if report.resume_rewrite:
        resume_rewrite_section = f"""
        <details style="margin-top:1rem">
          <summary style="cursor:pointer;font-weight:600;color:#6366f1">
            📝 View Tailored Resume Draft (Extra: Resume Rewriter)
          </summary>
          <div class="letter-box" style="margin-top:.75rem">{report.resume_rewrite}</div>
          <div class="letter-box" style="border-color:#f59e0b;background:#fef9c3;margin-top:.5rem">
            <strong>Changelog:</strong><br>{report.resume_rewrite_changelog or ""}
          </div>
        </details>
        """
    else:
        resume_rewrite_section = ""

    # Cover letter section (Extra 1)
    if report.cover_letter_draft:
        has_variant = bool(report.cover_letter_variant)
        v2_tab = '<button class="tab" data-group="cl" data-idx="2">Warm &amp; Conversational</button>' if has_variant else ""
        v2_panel = f'<div class="tab-panel" data-panel="cl" data-idx="2"><div class="letter-box">{report.cover_letter_variant}</div></div>' if has_variant else ""
        cover_letter_section = f"""
        <h3 style="font-size:.95rem;margin:1rem 0 .5rem;color:#374151">
          ✉️ Cover Letter Draft (Extra: Cover Letter Generator)
        </h3>
        <div class="tab-row">
          <button class="tab active" data-group="cl" data-idx="1">Professional &amp; Confident</button>
          {v2_tab}
        </div>
        <div class="tab-panel active" data-panel="cl" data-idx="1">
          <div class="letter-box">{report.cover_letter_draft}</div>
        </div>
        {v2_panel}
        """
    else:
        cover_letter_section = ""

    # Cover letter guidance
    cl_kp = "".join(_li(p) for p in report.cover_letter_guidance.key_points)
    cl_angles = "".join(_li(a) for a in report.cover_letter_guidance.company_specific_angles)

    # Interview prep
    iq = "".join(_li(q) for q in report.interview_prep.likely_questions)
    brush = "".join(_pill(s, "pill-neutral") for s in report.interview_prep.skills_to_brush_up)
    rt = "".join(_li(t) for t in report.interview_prep.company_research_topics)
    tp = "".join(_li(t) for t in report.interview_prep.talking_points)

    html = _HTML_TEMPLATE.format(
        job_title=report.job_title,
        company_name=report.company_name,
        rec_label=report.fit_assessment.recommendation_label,
        rec_color=rec_color,
        rec_bg=rec_bg,
        score_pct=report.fit_assessment.score_pct,
        score_remain=100 - report.fit_assessment.score_pct,
        chart_color=chart_color,
        fit_summary=report.fit_assessment.summary,
        scoring_breakdown=report.fit_assessment.scoring_breakdown,
        required_pills=req_pills,
        preferred_pills=pref_pills,
        skill_chart_data=_skill_chart_data(report),
        priority_changes=priority_lis,
        keyword_pills=keyword_pills_html,
        reframing_list=reframing_lis,
        resume_rewrite_section=resume_rewrite_section,
        cl_key_points=cl_kp,
        cl_angles=cl_angles,
        cl_hook=report.cover_letter_guidance.opening_hook,
        cover_letter_section=cover_letter_section,
        interview_questions=iq,
        brush_up_pills=brush,
        research_topics=rt,
        talking_points=tp,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    log.debug(f"HTML report saved → {output_path}")


log = __import__("logging").getLogger(__name__)
"use client";

import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import {
  createSSE,
  getAtsScore,
  getReport,
  getReportHtmlUrl,
  runPhase3,
  type ApplicationReport,
  type ATSScore,
  type PostingSummary,
} from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";

interface Props {
  postings: PostingSummary[];
  hasGap: boolean;
  reportSlugs: string[];
  onReportReady: (slug: string) => void;
}

const verdictColor: Record<string, string> = {
  PASS: "bg-green-100 text-green-800",
  REVIEW: "bg-yellow-100 text-yellow-800",
  REJECT: "bg-red-100 text-red-800",
};

const skillStatusIcon: Record<string, string> = {
  match: "✅",
  gap: "❌",
  partial: "⚠️",
};

export default function Phase3Tab({ postings, hasGap, reportSlugs, onReportReady }: Props) {
  const [selectedSlug, setSelectedSlug] = useState<string>("");
  const [coverLetter, setCoverLetter] = useState(true);
  const [rewrite, setRewrite] = useState(true);
  const [running, setRunning] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [pct, setPct] = useState(0);
  const [report, setReport] = useState<ApplicationReport | null>(null);
  const [ats, setAts] = useState<ATSScore | null>(null);
  const [error, setError] = useState<string | null>(null);

  // When the user picks a slug that already has a report, load it immediately
  useEffect(() => {
    if (!selectedSlug || !reportSlugs.includes(selectedSlug)) return;
    setReport(null);
    setAts(null);
    Promise.all([getReport(selectedSlug), getAtsScore(selectedSlug)])
      .then(([rep, atsScore]) => {
        setReport(rep);
        setAts(atsScore);
      })
      .catch(() => {});
  }, [selectedSlug, reportSlugs]);
  const [expandedSection, setExpandedSection] = useState<string | null>("fit");

  async function run() {
    if (!selectedSlug) return;
    setRunning(true);
    setError(null);
    setReport(null);
    setAts(null);
    setPct(0);
    setStatusMsg("Starting…");

    try {
      await runPhase3(selectedSlug, { include_cover_letter: coverLetter, include_rewrite: rewrite });
    } catch (e: unknown) {
      setError((e as Error).message);
      setRunning(false);
      return;
    }

    const sse = createSSE(`/api/phase3/stream/${selectedSlug}`);

    sse.addEventListener("progress", (e: MessageEvent) => {
      const data = JSON.parse(e.data);
      setStatusMsg(data.msg);
      if (data.pct !== undefined) setPct(data.pct);
    });

    sse.addEventListener("done", async () => {
      setPct(100);
      sse.close();
      setRunning(false);
      setStatusMsg("Report ready!");
      onReportReady(selectedSlug);

      const [rep, atsScore] = await Promise.all([
        getReport(selectedSlug),
        getAtsScore(selectedSlug),
      ]);
      setReport(rep);
      setAts(atsScore);
    });

    sse.addEventListener("error", (e: MessageEvent) => {
      const data = e.data ? JSON.parse(e.data) : { msg: "Unknown error" };
      setError(data.msg);
      sse.close();
      setRunning(false);
    });
  }

  if (!hasGap) {
    return (
      <div className="flex items-center justify-center h-48 text-gray-400 text-sm">
        Complete Phase 1 and Phase 2 first.
      </div>
    );
  }

  if (postings.length === 0) {
    return (
      <div className="flex items-center justify-center h-48 text-gray-400 text-sm">
        No postings found. Run Phase 1 first.
      </div>
    );
  }

  const scoreColor = (score: number) =>
    score >= 80 ? "text-green-600" : score >= 50 ? "text-yellow-600" : score >= 30 ? "text-orange-500" : "text-red-600";

  function toggle(section: string) {
    setExpandedSection(expandedSection === section ? null : section);
  }

  return (
    <div className="space-y-6">
      {/* Controls */}
      <Card>
        <CardHeader><CardTitle>Generate Application Report</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <select
            value={selectedSlug}
            onChange={(e) => setSelectedSlug(e.target.value)}
            className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
          >
            <option value="">Select a job posting…</option>
            {postings.map((p) => (
              <option key={p.slug} value={p.slug}>
                {p.job_title} @ {p.company_name}
              </option>
            ))}
          </select>

          <div className="flex gap-4 text-sm">
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={coverLetter} onChange={(e) => setCoverLetter(e.target.checked)} className="rounded" />
              Cover letter draft
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" checked={rewrite} onChange={(e) => setRewrite(e.target.checked)} className="rounded" />
              Resume rewrite
            </label>
          </div>

          <Button onClick={run} disabled={!selectedSlug || running} className="w-full">
            {running ? "Generating…" : "Generate Report"}
          </Button>

          {running && (
            <div className="space-y-2">
              <Progress value={pct} className="h-2" />
              <p className="text-sm text-gray-500">{statusMsg}</p>
            </div>
          )}
          {error && <p className="text-red-500 text-sm">{error}</p>}
        </CardContent>
      </Card>

      {/* Score cards */}
      {report && ats && (
        <div className="grid sm:grid-cols-2 gap-4">
          <Card>
            <CardContent className="pt-6 text-center">
              <p className={`text-5xl font-bold ${scoreColor(report.fit_assessment.score_pct)}`}>
                {report.fit_assessment.score_pct}%
              </p>
              <p className="text-sm font-medium text-gray-700 mt-1">{report.fit_assessment.recommendation_label}</p>
              <p className="text-xs text-gray-500 mt-2">Advisor fit score</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-6 text-center">
              <p className={`text-5xl font-bold ${scoreColor(ats.total_score)}`}>{ats.total_score}%</p>
              <span className={`inline-block text-xs px-2 py-0.5 rounded-full font-medium mt-1 ${verdictColor[ats.verdict]}`}>
                {ats.verdict}
              </span>
              <p className="text-xs text-gray-500 mt-2">ATS keyword score</p>
            </CardContent>
          </Card>
        </div>
      )}

      {/* HTML Report link */}
      {report && (
        <div className="flex gap-3">
          <a
            href={getReportHtmlUrl(selectedSlug)}
            target="_blank"
            rel="noopener noreferrer"
            className="flex-1"
          >
            <Button variant="outline" className="w-full">View Full HTML Report ↗</Button>
          </a>
        </div>
      )}

      {/* Collapsible sections */}
      {report && (
        <div className="space-y-3">
          {/* Fit Assessment */}
          <Section title="Fit Assessment" id="fit" expanded={expandedSection} onToggle={toggle}>
            <p className="text-sm text-gray-700 mb-3">{report.fit_assessment.summary}</p>
            <p className="text-xs text-gray-500 mb-3">{report.fit_assessment.scoring_breakdown}</p>
            <div className="grid sm:grid-cols-2 gap-4">
              <div>
                <p className="text-xs font-semibold text-gray-500 uppercase mb-2">Required Skills</p>
                <div className="space-y-1">
                  {report.fit_assessment.required_skills_matched.map((s) => (
                    <div key={s.skill} className="flex items-center gap-2 text-sm">
                      <span>{skillStatusIcon[s.status] ?? "•"}</span>
                      <span className={s.status === "gap" ? "text-gray-400 line-through" : ""}>{s.skill}</span>
                    </div>
                  ))}
                </div>
              </div>
              <div>
                <p className="text-xs font-semibold text-gray-500 uppercase mb-2">Preferred Skills</p>
                <div className="space-y-1">
                  {report.fit_assessment.preferred_skills_matched.map((s) => (
                    <div key={s.skill} className="flex items-center gap-2 text-sm">
                      <span>{skillStatusIcon[s.status] ?? "•"}</span>
                      <span className={s.status === "gap" ? "text-gray-400" : ""}>{s.skill}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </Section>

          {/* ATS Details */}
          {ats && (
            <Section title="ATS Score Breakdown" id="ats" expanded={expandedSection} onToggle={toggle}>
              <p className="text-sm text-gray-600 mb-3">{ats.ats_summary}</p>
              <div className="space-y-2 text-sm">
                {[
                  { label: "Required skills", score: ats.required_skills_score, weight: "50%" },
                  { label: "Preferred skills", score: ats.preferred_skills_score, weight: "20%" },
                  { label: "Experience", score: ats.experience_score, weight: "15%" },
                  { label: "Education", score: ats.education_score, weight: "10%" },
                  { label: "Section completeness", score: ats.sections_score, weight: "5%" },
                ].map((row) => (
                  <div key={row.label} className="flex items-center gap-3">
                    <span className="w-40 text-gray-600">{row.label}</span>
                    <Progress value={row.score} className="flex-1 h-1.5" />
                    <span className="w-10 text-right text-gray-500">{row.score}%</span>
                    <span className="text-gray-400 text-xs">{row.weight}</span>
                  </div>
                ))}
              </div>
              {ats.missing_keywords.length > 0 && (
                <div className="mt-3">
                  <p className="text-xs font-semibold text-red-600 mb-1">Missing keywords:</p>
                  <div className="flex flex-wrap gap-1">
                    {ats.missing_keywords.map((k) => (
                      <Badge key={k} variant="outline" className="text-xs text-red-600 border-red-200">{k}</Badge>
                    ))}
                  </div>
                </div>
              )}
            </Section>
          )}

          {/* Resume Adaptation */}
          <Section title="Resume Adaptation" id="adapt" expanded={expandedSection} onToggle={toggle}>
            <div className="space-y-4">
              <div>
                <p className="text-xs font-semibold text-gray-500 uppercase mb-2">Priority Changes</p>
                <ol className="space-y-1">
                  {report.resume_adaptation.priority_changes.map((c, i) => (
                    <li key={i} className="text-sm text-gray-700">{i + 1}. {c}</li>
                  ))}
                </ol>
              </div>
              <div>
                <p className="text-xs font-semibold text-gray-500 uppercase mb-2">ATS Keywords to Add</p>
                <div className="flex flex-wrap gap-1">
                  {report.resume_adaptation.keyword_additions.map((k) => (
                    <Badge key={k} className="bg-indigo-100 text-indigo-800 hover:bg-indigo-100 text-xs">{k}</Badge>
                  ))}
                </div>
              </div>
            </div>
          </Section>

          {/* Cover Letter */}
          <Section title="Cover Letter Guidance" id="cl" expanded={expandedSection} onToggle={toggle}>
            <div className="space-y-3 text-sm">
              <div className="bg-indigo-50 rounded-lg p-3 italic text-indigo-800">
                &quot;{report.cover_letter_guidance.opening_hook}&quot;
              </div>
              <div>
                <p className="font-medium text-gray-700 mb-1">Key points to hit:</p>
                <ul className="list-disc list-inside space-y-1 text-gray-600">
                  {report.cover_letter_guidance.key_points.map((p, i) => <li key={i}>{p}</li>)}
                </ul>
              </div>
              {report.cover_letter_draft && (
                <details className="mt-3">
                  <summary className="cursor-pointer font-medium text-indigo-700">View cover letter draft (professional)</summary>
                  <div className="mt-2 prose prose-sm max-w-none text-gray-700 bg-gray-50 p-4 rounded-lg">
                    <ReactMarkdown>{report.cover_letter_draft}</ReactMarkdown>
                  </div>
                </details>
              )}
              {report.cover_letter_variant && (
                <details>
                  <summary className="cursor-pointer font-medium text-indigo-700">View cover letter draft (warm tone)</summary>
                  <div className="mt-2 prose prose-sm max-w-none text-gray-700 bg-gray-50 p-4 rounded-lg">
                    <ReactMarkdown>{report.cover_letter_variant}</ReactMarkdown>
                  </div>
                </details>
              )}
            </div>
          </Section>

          {/* Interview Prep */}
          <Section title="Interview Prep" id="interview" expanded={expandedSection} onToggle={toggle}>
            <div className="space-y-4 text-sm">
              <div>
                <p className="font-medium text-gray-700 mb-2">Likely questions:</p>
                <ul className="list-disc list-inside space-y-1 text-gray-600">
                  {report.interview_prep.likely_questions.map((q, i) => <li key={i}>{q}</li>)}
                </ul>
              </div>
              <div>
                <p className="font-medium text-gray-700 mb-2">Skills to brush up:</p>
                <div className="flex flex-wrap gap-1">
                  {report.interview_prep.skills_to_brush_up.map((s) => (
                    <Badge key={s} variant="secondary" className="text-xs">{s}</Badge>
                  ))}
                </div>
              </div>
              <div>
                <p className="font-medium text-gray-700 mb-2">Your talking points:</p>
                <ul className="list-disc list-inside space-y-1 text-gray-600">
                  {report.interview_prep.talking_points.map((t, i) => <li key={i}>{t}</li>)}
                </ul>
              </div>
            </div>
          </Section>

          {/* Resume Rewrite */}
          {report.resume_rewrite && (
            <Section title="Tailored Resume Draft" id="rewrite" expanded={expandedSection} onToggle={toggle}>
              <div className="prose prose-sm max-w-none text-gray-700">
                <ReactMarkdown>{report.resume_rewrite}</ReactMarkdown>
              </div>
              {report.resume_rewrite_changelog && (
                <details className="mt-3">
                  <summary className="cursor-pointer text-sm font-medium text-gray-500">View changelog</summary>
                  <div className="mt-2 prose prose-sm max-w-none text-gray-600">
                    <ReactMarkdown>{report.resume_rewrite_changelog}</ReactMarkdown>
                  </div>
                </details>
              )}
            </Section>
          )}
        </div>
      )}
    </div>
  );
}

function Section({
  title, id, expanded, onToggle, children,
}: {
  title: string;
  id: string;
  expanded: string | null;
  onToggle: (id: string) => void;
  children: React.ReactNode;
}) {
  const isOpen = expanded === id;
  return (
    <Card>
      <button
        onClick={() => onToggle(id)}
        className="w-full flex items-center justify-between px-6 py-4 text-left"
      >
        <span className="font-semibold text-gray-800">{title}</span>
        <span className="text-gray-400 text-lg">{isOpen ? "−" : "+"}</span>
      </button>
      {isOpen && <CardContent className="pt-0">{children}</CardContent>}
    </Card>
  );
}

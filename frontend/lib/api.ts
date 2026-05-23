/**
 * lib/api.ts
 * Typed fetch wrappers for all backend routes.
 * NEXT_PUBLIC_API_URL is empty in production (same origin) and
 * "http://localhost:8000" in development.
 */

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "";

async function request<T>(
  path: string,
  options?: RequestInit
): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    credentials: "include",
    ...options,
  });

  if (res.status === 401) {
    // Redirect to login — works in both browser and server context
    if (typeof window !== "undefined") {
      window.location.href = "/login";
    }
    throw new Error("Not authenticated");
  }

  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(body.detail ?? res.statusText);
  }

  return res.json();
}

// ── Auth ──────────────────────────────────────────────────────────────────────

export async function login(password: string): Promise<{ ok: boolean }> {
  return request("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password }),
  });
}

export async function logout(): Promise<{ ok: boolean }> {
  return request("/api/auth/logout", { method: "POST" });
}

export async function checkAuth(): Promise<{ authed: boolean }> {
  return request("/api/auth/check");
}

// ── Session ───────────────────────────────────────────────────────────────────

export interface SessionSummary {
  has_market: boolean;
  has_resume: boolean;
  has_gap: boolean;
  posting_slugs: string[];
  report_slugs: string[];
  ats_slugs: string[];
  postings: PostingSummary[];
}

export async function getSession(): Promise<SessionSummary> {
  return request("/api/session");
}

// ── Phase 1 ───────────────────────────────────────────────────────────────────

export async function uploadJobPdfs(files: File[]): Promise<{ ok: boolean; saved: string[] }> {
  const form = new FormData();
  for (const f of files) form.append("files", f);
  return request("/api/phase1/upload", { method: "POST", body: form });
}

export interface PostingSummary {
  slug: string;
  job_title: string;
  company_name: string;
  seniority_level: string;
  location: string;
  required_skills: string[];
}

export async function getPostings(): Promise<PostingSummary[]> {
  return request("/api/phase1/postings");
}

export async function getMarketReport(): Promise<{ markdown: string }> {
  return request("/api/phase1/market-report");
}

// ── Phase 2 ───────────────────────────────────────────────────────────────────

export async function uploadResume(file: File): Promise<{ ok: boolean; saved: string }> {
  const form = new FormData();
  form.append("file", file);
  return request("/api/phase2/upload", { method: "POST", body: form });
}

export interface GapItem {
  skill_or_area: string;
  level: "quick_win" | "short_term" | "medium_term" | "long_term";
  specific_action: string;
  rationale: string;
}

export interface GapAnalysis {
  strengths: string[];
  gaps: GapItem[];
  unique_value: string[];
  overall_market_fit: string;
}

export async function getGapAnalysis(): Promise<{ gap: GapAnalysis; report_md: string }> {
  return request("/api/phase2/gap-analysis");
}

// ── Phase 3 ───────────────────────────────────────────────────────────────────

export async function runPhase3(
  slug: string,
  opts: { include_cover_letter: boolean; include_rewrite: boolean }
): Promise<{ ok: boolean }> {
  return request(`/api/phase3/run/${slug}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(opts),
  });
}

export interface ATSScore {
  total_score: number;
  verdict: "PASS" | "REVIEW" | "REJECT";
  verdict_explanation: string;
  required_skills_score: number;
  preferred_skills_score: number;
  experience_score: number;
  education_score: number;
  sections_score: number;
  missing_keywords: string[];
  keyword_additions: string[];
  ats_summary: string;
}

export async function getAtsScore(slug: string): Promise<ATSScore> {
  return request(`/api/phase3/ats/${slug}`);
}

export interface FitAssessment {
  score_pct: number;
  recommendation: string;
  recommendation_label: string;
  summary: string;
  scoring_breakdown: string;
  experience_meets_requirement: boolean;
  education_meets_requirement: boolean;
  required_skills_matched: { skill: string; status: string; notes?: string }[];
  preferred_skills_matched: { skill: string; status: string; notes?: string }[];
}

export interface ApplicationReport {
  job_title: string;
  company_name: string;
  fit_assessment: FitAssessment;
  resume_adaptation: {
    priority_changes: string[];
    keyword_additions: string[];
    reframing_suggestions: string[];
  };
  cover_letter_guidance: {
    key_points: string[];
    gaps_to_address: string[];
    company_specific_angles: string[];
    opening_hook: string;
  };
  interview_prep: {
    likely_questions: string[];
    skills_to_brush_up: string[];
    company_research_topics: string[];
    talking_points: string[];
  };
  cover_letter_draft?: string;
  cover_letter_variant?: string;
  resume_rewrite?: string;
  resume_rewrite_changelog?: string;
}

export async function getReport(slug: string): Promise<ApplicationReport> {
  return request(`/api/phase3/report/${slug}`);
}

export function getReportHtmlUrl(slug: string): string {
  return `${BASE}/api/phase3/report/${slug}/html`;
}

// ── Conversation ──────────────────────────────────────────────────────────────

export async function askQuestion(
  slug: string,
  question: string
): Promise<{ answer: string }> {
  return request(`/api/conversation/${slug}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
}

export async function resetConversation(slug: string): Promise<{ ok: boolean }> {
  return request(`/api/conversation/${slug}/reset`, { method: "POST" });
}

export async function getHistory(
  slug: string
): Promise<{ history: { role: string; content: string }[] }> {
  return request(`/api/conversation/${slug}/history`);
}

// ── SSE helper ────────────────────────────────────────────────────────────────

export function createSSE(path: string): EventSource {
  return new EventSource(`${BASE}${path}`, { withCredentials: true });
}

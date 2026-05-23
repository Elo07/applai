"use client";

import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { createSSE, getMarketReport, getPostings, uploadJobPdfs, type PostingSummary } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";

interface Props {
  hasMarket: boolean;
  onComplete: (postings: PostingSummary[]) => void;
}

interface ProgressEvent {
  step: string;
  msg: string;
  pct?: number;
}

export default function Phase1Tab({ hasMarket, onComplete }: Props) {
  const [files, setFiles] = useState<File[]>([]);
  const [running, setRunning] = useState(false);
  const [events, setEvents] = useState<ProgressEvent[]>([]);
  const [pct, setPct] = useState(0);
  const [postings, setPostings] = useState<PostingSummary[]>([]);
  const [marketMd, setMarketMd] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  // Restore data from server session on mount
  useEffect(() => {
    if (!hasMarket) return;
    Promise.all([getPostings(), getMarketReport()])
      .then(([ps, mr]) => {
        setPostings(ps);
        setMarketMd(mr.markdown);
        setDone(true);
      })
      .catch(() => {});
  }, [hasMarket]);

  function handleFileDrop(e: React.DragEvent) {
    e.preventDefault();
    const dropped = Array.from(e.dataTransfer.files).filter((f) => f.name.endsWith(".pdf"));
    setFiles((prev) => [...prev, ...dropped]);
  }

  function handleFileInput(e: React.ChangeEvent<HTMLInputElement>) {
    const selected = Array.from(e.target.files ?? []).filter((f) => f.name.endsWith(".pdf"));
    setFiles((prev) => [...prev, ...selected]);
  }

  async function run() {
    if (files.length === 0) return;
    setRunning(true);
    setEvents([]);
    setError(null);
    setPct(0);

    try {
      await uploadJobPdfs(files);
    } catch (e: unknown) {
      setError((e as Error).message);
      setRunning(false);
      return;
    }

    const sse = createSSE("/api/phase1/stream");

    sse.addEventListener("progress", (e: MessageEvent) => {
      const data = JSON.parse(e.data) as ProgressEvent;
      setEvents((prev) => [...prev, data]);
      if (data.pct !== undefined) setPct(data.pct);
    });

    sse.addEventListener("done", async () => {
      setPct(100);
      sse.close();
      setRunning(false);
      setDone(true);

      const [ps, mr] = await Promise.all([getPostings(), getMarketReport()]);
      setPostings(ps);
      setMarketMd(mr.markdown);
      onComplete(ps);
    });

    sse.addEventListener("error", (e: MessageEvent) => {
      const data = e.data ? JSON.parse(e.data) : { msg: "Unknown error" };
      setError(data.msg);
      sse.close();
      setRunning(false);
    });

    sse.onerror = () => {
      if (running) {
        setError("Connection lost. Refresh and try again.");
        setRunning(false);
      }
    };
  }

  const levelColor: Record<string, string> = {
    intern: "bg-blue-100 text-blue-800",
    junior: "bg-green-100 text-green-800",
    mid: "bg-yellow-100 text-yellow-800",
    senior: "bg-orange-100 text-orange-800",
    not_specified: "bg-gray-100 text-gray-600",
  };

  return (
    <div className="space-y-6">
      {/* Upload zone */}
      <Card>
        <CardHeader>
          <CardTitle>Upload Job Postings</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={handleFileDrop}
            onClick={() => inputRef.current?.click()}
            className="border-2 border-dashed border-gray-200 rounded-xl p-8 text-center cursor-pointer hover:border-indigo-400 hover:bg-indigo-50 transition-colors"
          >
            <p className="text-gray-500 text-sm">
              Drop job posting PDFs here or <span className="text-indigo-600 font-medium">click to browse</span>
            </p>
            <input ref={inputRef} type="file" multiple accept=".pdf" className="hidden" onChange={handleFileInput} />
          </div>

          {files.length > 0 && (
            <div className="space-y-1">
              {files.map((f, i) => (
                <div key={i} className="flex items-center gap-2 text-sm text-gray-700">
                  <span className="text-indigo-500">📄</span>
                  {f.name}
                  <button
                    onClick={() => setFiles((prev) => prev.filter((_, j) => j !== i))}
                    className="ml-auto text-gray-400 hover:text-red-500"
                  >
                    ✕
                  </button>
                </div>
              ))}
            </div>
          )}

          <Button onClick={run} disabled={files.length === 0 || running} className="w-full">
            {running ? "Running…" : `Run Market Analysis (${files.length} PDF${files.length !== 1 ? "s" : ""})`}
          </Button>
        </CardContent>
      </Card>

      {/* Progress */}
      {(running || done) && (
        <Card>
          <CardHeader>
            <CardTitle>Progress</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <Progress value={pct} className="h-2" />
            <div className="space-y-1 max-h-48 overflow-y-auto text-sm font-mono">
              {events.map((ev, i) => (
                <div key={i} className="text-gray-700">
                  {ev.step === "extract_fail" ? "✗" : ev.step === "done" || ev.step === "complete" ? "✓" : "⟳"} {ev.msg}
                </div>
              ))}
            </div>
            {error && <p className="text-red-500 text-sm">{error}</p>}
          </CardContent>
        </Card>
      )}

      {/* Postings list */}
      {postings.length > 0 && (
        <div>
          <h3 className="font-semibold text-gray-800 mb-3">Extracted Postings ({postings.length})</h3>
          <div className="grid gap-3 sm:grid-cols-2">
            {postings.map((p) => (
              <Card key={p.slug}>
                <CardContent className="pt-4">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="font-medium text-sm text-gray-900">{p.job_title}</p>
                      <p className="text-xs text-gray-500">{p.company_name} · {p.location}</p>
                    </div>
                    <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${levelColor[p.seniority_level] ?? "bg-gray-100 text-gray-600"}`}>
                      {p.seniority_level}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-1 mt-2">
                    {p.required_skills.slice(0, 4).map((s) => (
                      <Badge key={s} variant="secondary" className="text-xs">{s}</Badge>
                    ))}
                    {p.required_skills.length > 4 && (
                      <Badge variant="outline" className="text-xs">+{p.required_skills.length - 4}</Badge>
                    )}
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      )}

      {/* Market report */}
      {marketMd && (
        <Card>
          <CardHeader>
            <CardTitle>Market Analysis Report</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="prose prose-sm max-w-none text-gray-700">
              <ReactMarkdown>{marketMd}</ReactMarkdown>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

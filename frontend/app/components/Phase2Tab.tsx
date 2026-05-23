"use client";

import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { createSSE, getGapAnalysis, uploadResume, type GapAnalysis } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";

interface Props {
  hasMarket: boolean;
  hasGap: boolean;
  onComplete: () => void;
}

const levelLabel: Record<string, string> = {
  quick_win: "Quick Win",
  short_term: "Short Term",
  medium_term: "Medium Term",
  long_term: "Long Term",
};

const levelColor: Record<string, string> = {
  quick_win: "bg-green-100 text-green-800",
  short_term: "bg-blue-100 text-blue-800",
  medium_term: "bg-yellow-100 text-yellow-800",
  long_term: "bg-red-100 text-red-800",
};

export default function Phase2Tab({ hasMarket, hasGap, onComplete }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [running, setRunning] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [pct, setPct] = useState(0);
  const [gap, setGap] = useState<GapAnalysis | null>(null);
  const [gapMd, setGapMd] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Restore gap analysis from server session on mount
  useEffect(() => {
    if (!hasGap) return;
    getGapAnalysis()
      .then((result) => {
        setGap(result.gap);
        setGapMd(result.report_md ?? null);
      })
      .catch(() => {});
  }, [hasGap]);
  const inputRef = useRef<HTMLInputElement>(null);

  async function run() {
    if (!file) return;
    setRunning(true);
    setError(null);
    setPct(0);
    setStatusMsg("Uploading resume…");

    try {
      await uploadResume(file);
    } catch (e: unknown) {
      setError((e as Error).message);
      setRunning(false);
      return;
    }

    setStatusMsg("Starting analysis…");
    const sse = createSSE("/api/phase2/stream");

    sse.addEventListener("progress", (e: MessageEvent) => {
      const data = JSON.parse(e.data);
      setStatusMsg(data.msg);
      if (data.pct !== undefined) setPct(data.pct);
    });

    sse.addEventListener("done", async () => {
      setPct(100);
      sse.close();
      setRunning(false);
      setStatusMsg("Done!");

      const result = await getGapAnalysis();
      setGap(result.gap);
      setGapMd(result.report_md ?? null);
      onComplete();
    });

    sse.addEventListener("error", (e: MessageEvent) => {
      const data = e.data ? JSON.parse(e.data) : { msg: "Unknown error" };
      setError(data.msg);
      sse.close();
      setRunning(false);
    });
  }

  if (!hasMarket) {
    return (
      <div className="flex items-center justify-center h-48 text-gray-400 text-sm">
        Complete Phase 1 (market analysis) first.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Upload Your Resume</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div
            onClick={() => inputRef.current?.click()}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              const f = e.dataTransfer.files[0];
              if (f?.name.endsWith(".pdf")) setFile(f);
            }}
            className="border-2 border-dashed border-gray-200 rounded-xl p-8 text-center cursor-pointer hover:border-indigo-400 hover:bg-indigo-50 transition-colors"
          >
            <p className="text-gray-500 text-sm">
              {file ? (
                <span className="text-indigo-700 font-medium">📄 {file.name}</span>
              ) : (
                <>Drop your resume PDF or <span className="text-indigo-600 font-medium">click to browse</span></>
              )}
            </p>
            <input ref={inputRef} type="file" accept=".pdf" className="hidden" onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) setFile(f);
            }} />
          </div>

          <Button onClick={run} disabled={!file || running} className="w-full">
            {running ? "Analyzing…" : "Analyze Resume"}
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

      {/* Gap analysis results */}
      {gap && (
        <div className="space-y-4">
          {/* Strengths */}
          <Card>
            <CardHeader><CardTitle>Your Strengths</CardTitle></CardHeader>
            <CardContent>
              <div className="flex flex-wrap gap-2">
                {gap.strengths.map((s) => (
                  <Badge key={s} className="bg-green-100 text-green-800 hover:bg-green-100">{s}</Badge>
                ))}
              </div>
            </CardContent>
          </Card>

          {/* Gaps */}
          <Card>
            <CardHeader><CardTitle>Skill Gaps</CardTitle></CardHeader>
            <CardContent>
              <div className="space-y-3">
                {gap.gaps.map((g, i) => (
                  <div key={i} className="border rounded-lg p-3">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="font-medium text-sm">{g.skill_or_area}</span>
                      <span className={`text-xs px-2 py-0.5 rounded-full ${levelColor[g.level]}`}>
                        {levelLabel[g.level]}
                      </span>
                    </div>
                    <p className="text-xs text-gray-600">{g.specific_action}</p>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>

          {/* Full report */}
          {gapMd && (
            <Card>
              <CardHeader><CardTitle>Full Gap Report</CardTitle></CardHeader>
              <CardContent>
                <div className="prose prose-sm max-w-none text-gray-700">
                  <ReactMarkdown>{gapMd}</ReactMarkdown>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}

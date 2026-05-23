"use client";

import { useEffect, useState } from "react";
import { checkAuth, getSession, logout, type PostingSummary } from "@/lib/api";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import Phase1Tab from "./components/Phase1Tab";
import Phase2Tab from "./components/Phase2Tab";
import Phase3Tab from "./components/Phase3Tab";
import ChatTab from "./components/ChatTab";

export default function Home() {
  const [authed, setAuthed] = useState<boolean | null>(null);
  const [postings, setPostings] = useState<PostingSummary[]>([]);
  const [reportSlugs, setReportSlugs] = useState<string[]>([]);
  const [hasMarket, setHasMarket] = useState(false);
  const [hasGap, setHasGap] = useState(false);
  const [activeTab, setActiveTab] = useState("phase1");

  useEffect(() => {
    checkAuth().then(({ authed }) => {
      if (!authed) {
        window.location.href = "/login";
        return;
      }
      setAuthed(true);

      // Restore session state on page refresh
      getSession().then((s) => {
        setHasMarket(s.has_market);
        setHasGap(s.has_gap);
        setReportSlugs(s.report_slugs);
        setPostings(s.postings);
      });
    });
  }, []);

  async function handleLogout() {
    await logout();
    window.location.href = "/login";
  }

  if (authed === null) {
    return (
      <div className="min-h-screen flex items-center justify-center text-gray-400 text-sm">
        Loading…
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <header className="bg-white border-b border-gray-200 sticky top-0 z-10">
        <div className="max-w-4xl mx-auto px-4 py-3 flex items-center justify-between">
          <div>
            <h1 className="text-lg font-bold text-gray-900">Job Search Assistant</h1>
            <p className="text-xs text-gray-400">AI-powered job application advisor</p>
          </div>
          <Button variant="ghost" size="sm" onClick={handleLogout} className="text-gray-500">
            Sign out
          </Button>
        </div>
      </header>

      {/* Phase progress indicator */}
      <div className="max-w-4xl mx-auto px-4 py-3">
        <div className="flex items-center gap-2 text-xs text-gray-500">
          <Step done={hasMarket} label="1. Market Analysis" />
          <span className="text-gray-300">→</span>
          <Step done={hasGap} label="2. Gap Analysis" />
          <span className="text-gray-300">→</span>
          <Step done={reportSlugs.length > 0} label="3. Advisor Report" />
          <span className="text-gray-300">→</span>
          <Step done={reportSlugs.length > 0} label="4. Chat" />
        </div>
      </div>

      {/* Main content */}
      <main className="max-w-4xl mx-auto px-4 pb-12">
        <Tabs value={activeTab} onValueChange={setActiveTab}>
          <TabsList className="w-full mb-6">
            <TabsTrigger value="phase1" className="flex-1">
              Market Analysis
            </TabsTrigger>
            <TabsTrigger value="phase2" className="flex-1">
              Resume &amp; Gaps
            </TabsTrigger>
            <TabsTrigger value="phase3" className="flex-1">
              Advisor
            </TabsTrigger>
            <TabsTrigger value="chat" className="flex-1">
              Chat
            </TabsTrigger>
          </TabsList>

          <TabsContent value="phase1">
            <Phase1Tab
              hasMarket={hasMarket}
              onComplete={(ps) => {
                setPostings(ps);
                setHasMarket(true);
                setTimeout(() => setActiveTab("phase2"), 800);
              }}
            />
          </TabsContent>

          <TabsContent value="phase2">
            <Phase2Tab
              hasMarket={hasMarket}
              hasGap={hasGap}
              onComplete={() => {
                setHasGap(true);
                setTimeout(() => setActiveTab("phase3"), 800);
              }}
            />
          </TabsContent>

          <TabsContent value="phase3">
            <Phase3Tab
              postings={postings}
              hasGap={hasGap}
              reportSlugs={reportSlugs}
              onReportReady={(slug) => {
                setReportSlugs((prev) => prev.includes(slug) ? prev : [...prev, slug]);
              }}
            />
          </TabsContent>

          <TabsContent value="chat">
            <ChatTab postings={postings} reportSlugs={reportSlugs} />
          </TabsContent>
        </Tabs>
      </main>
    </div>
  );
}

function Step({ done, label }: { done: boolean; label: string }) {
  return (
    <span className={done ? "text-green-600 font-medium" : "text-gray-400"}>
      {done ? "✓ " : ""}{label}
    </span>
  );
}

"use client";

import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { askQuestion, getHistory, resetConversation, type PostingSummary } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";

interface Message {
  role: "user" | "assistant";
  content: string;
}

interface Props {
  postings: PostingSummary[];
  reportSlugs: string[];
}

export default function ChatTab({ postings, reportSlugs }: Props) {
  const [selectedSlug, setSelectedSlug] = useState<string>("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  const readyPostings = postings.filter((p) => reportSlugs.includes(p.slug));

  useEffect(() => {
    if (!selectedSlug) return;
    getHistory(selectedSlug)
      .then((res) => setMessages(res.history as Message[]))
      .catch(() => setMessages([]));
  }, [selectedSlug]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  async function send() {
    const q = input.trim();
    if (!q || !selectedSlug || loading) return;
    setInput("");
    setError(null);
    setMessages((prev) => [...prev, { role: "user", content: q }]);
    setLoading(true);

    try {
      const res = await askQuestion(selectedSlug, q);
      setMessages((prev) => [...prev, { role: "assistant", content: res.answer }]);
    } catch (e: unknown) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  async function reset() {
    if (!selectedSlug) return;
    await resetConversation(selectedSlug);
    setMessages([]);
  }

  function handleKeyDown(e: React.KeyboardEvent) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  }

  if (readyPostings.length === 0) {
    return (
      <div className="flex items-center justify-center h-48 text-gray-400 text-sm">
        Generate at least one Phase 3 report to start chatting.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Career Advisor Chat</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex gap-3">
            <select
              value={selectedSlug}
              onChange={(e) => setSelectedSlug(e.target.value)}
              className="flex-1 border border-gray-300 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="">Select a posting…</option>
              {readyPostings.map((p) => (
                <option key={p.slug} value={p.slug}>
                  {p.job_title} @ {p.company_name}
                </option>
              ))}
            </select>
            <Button variant="outline" onClick={reset} disabled={!selectedSlug || messages.length === 0}>
              Clear
            </Button>
          </div>
        </CardContent>
      </Card>

      {selectedSlug && (
        <Card className="flex flex-col" style={{ height: "60vh" }}>
          {/* Messages */}
          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {messages.length === 0 && (
              <p className="text-gray-400 text-sm text-center mt-8">
                Ask anything about your application report.<br />
                e.g. &quot;Why did I score 67%?&quot; or &quot;What should I focus on before applying?&quot;
              </p>
            )}
            {messages.map((m, i) => (
              <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                <div
                  className={`max-w-[80%] rounded-2xl px-4 py-2.5 text-sm ${
                    m.role === "user"
                      ? "bg-indigo-600 text-white"
                      : "bg-gray-100 text-gray-800"
                  }`}
                >
                  {m.role === "assistant" ? (
                    <div className="prose prose-sm max-w-none prose-p:my-1">
                      <ReactMarkdown>{m.content}</ReactMarkdown>
                    </div>
                  ) : (
                    m.content
                  )}
                </div>
              </div>
            ))}
            {loading && (
              <div className="flex justify-start">
                <div className="bg-gray-100 rounded-2xl px-4 py-2.5 text-sm text-gray-500 animate-pulse">
                  Thinking…
                </div>
              </div>
            )}
            {error && <p className="text-red-500 text-sm text-center">{error}</p>}
            <div ref={bottomRef} />
          </div>

          {/* Input */}
          <div className="border-t p-3 flex gap-2">
            <Textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask a follow-up question… (Enter to send, Shift+Enter for newline)"
              className="flex-1 resize-none text-sm min-h-[40px] max-h-[120px]"
              rows={1}
              disabled={loading}
            />
            <Button onClick={send} disabled={!input.trim() || loading}>
              Send
            </Button>
          </div>
        </Card>
      )}
    </div>
  );
}

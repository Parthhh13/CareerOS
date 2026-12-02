import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import type { Health } from "../lib/chatTypes";
import type { ChatTurn } from "../lib/chatTypes";

function JobListCard({ jobs }: { jobs: NonNullable<ChatTurn["card"]> extends null ? never : NonNullable<ChatTurn["card"]>["jobs"] }) {
  if (!jobs?.length) return null;
  return (
    <div className="mt-2 space-y-1.5">
      {jobs.map((j) => (
        <div key={j.job_id} className="bg-ink-900 border border-ink-600 rounded-lg px-3 py-2 flex items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="text-[11px] font-medium text-slate-200 truncate">{j.title}</div>
            <div className="text-[10px] text-slate-500">
              {j.company}{j.location ? ` · ${j.location}` : ""}
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {j.score != null && (
              <span
                className={`text-[10px] px-1.5 py-0.5 rounded font-semibold ${
                  j.score >= 85
                    ? "bg-neon-green/15 text-neon-green"
                    : j.score >= 70
                      ? "bg-neon-cyan/15 text-neon-cyan"
                      : j.score >= 55
                        ? "bg-neon-amber/15 text-neon-amber"
                        : "bg-ink-800 text-slate-500"
                }`}
              >
                {j.score}
              </span>
            )}
            {j.application_url && (
              <a
                href={j.application_url}
                target="_blank"
                rel="noreferrer"
                className="text-[10px] px-2 py-0.5 rounded bg-neon-cyan/15 border border-neon-cyan/40 text-neon-cyan"
              >
                Apply →
              </a>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

function RunCard({ runId, runType }: { runId: number; runType?: string }) {
  const [status, setStatus] = useState<string>("running");
  const [output, setOutput] = useState<{ message?: string } | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function poll() {
      for (let i = 0; i < 60; i++) {
        if (cancelled) return;
        try {
          const res = await api.getRun(runId);
          setStatus(res.run.status);
          if (res.run.status !== "running") {
            setOutput(res.run.output);
            return;
          }
        } catch {
          return;
        }
        await new Promise((r) => setTimeout(r, 3000));
      }
    }
    poll();
    return () => {
      cancelled = true;
    };
  }, [runId]);

  return (
    <div className="mt-2 bg-ink-900 border border-ink-600 rounded-lg px-3 py-2 text-[10px] font-mono">
      <div className="flex items-center gap-2">
        {status === "running" ? (
          <span className="w-1.5 h-1.5 rounded-full bg-neon-cyan animate-pulse" />
        ) : status === "completed" ? (
          <span className="w-1.5 h-1.5 rounded-full bg-neon-green" />
        ) : (
          <span className="w-1.5 h-1.5 rounded-full bg-neon-red" />
        )}
        <span className="text-slate-400">
          run #{runId} {runType} — {status}
        </span>
      </div>
      {output?.message && <div className="mt-1 text-neon-green">{output.message}</div>}
      {status === "completed" && runType === "enrich_feed" && (
        <div className="mt-1 text-slate-500">Ask "what are my strong matches?" to see results.</div>
      )}
    </div>
  );
}

export default function ChatPane({ health }: { health: Health | null }) {
  const [messages, setMessages] = useState<ChatTurn[]>([
    {
      role: "assistant",
      content:
        "CareerOS online. I'm your Career Agent — try \"find AI engineer jobs in Gurgaon\", \"analyze the top 10 jobs\", or \"what are my strong matches?\"",
    },
  ]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  async function send() {
    const text = input.trim();
    if (!text || busy) return;
    setInput("");
    setMessages((m) => [...m, { role: "user", content: text }]);
    setBusy(true);
    try {
      const res = await api.chat(text, "default");
      setMessages((m) => [
        ...m,
        { role: "assistant", content: res.reply, traceId: res.trace_id, card: res.card, intent: res.intent },
      ]);
    } catch (e) {
      setMessages((m) => [
        ...m,
        { role: "assistant", content: `⚠️ ${e instanceof Error ? e.message : "Request failed"}` },
      ]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex-1 flex flex-col min-h-0">
      <div className="flex-1 overflow-y-auto px-6 py-5 space-y-4">
        {messages.map((m, i) => (
          <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-[80%] rounded-xl px-4 py-3 text-sm whitespace-pre-wrap ${
                m.role === "user"
                  ? "bg-neon-cyan/15 border border-neon-cyan/30 text-slate-100"
                  : "bg-ink-850 border border-ink-700 text-slate-200"
              }`}
            >
              {m.intent && m.role === "assistant" && (
                <div className="text-[9px] font-mono text-slate-600 mb-1">{m.intent.toLowerCase()}</div>
              )}
              {m.content}
              {m.card?.type === "job_list" && <JobListCard jobs={m.card.jobs} />}
              {m.card?.type === "run_started" && m.card.run_id != null && (
                <RunCard runId={m.card.run_id} runType={m.card.run_type} />
              )}
              {m.traceId && (
                <div className="mt-1.5 text-[10px] font-mono text-slate-600">trace {m.traceId}</div>
              )}
            </div>
          </div>
        ))}
        {busy && (
          <div className="flex justify-start">
            <div className="bg-ink-850 border border-ink-700 rounded-xl px-4 py-3 text-sm text-slate-400">
              <span className="animate-pulse">Career Agent is thinking…</span>
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>
      <div className="border-t border-ink-700 p-4">
        <div className="flex gap-3">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && send()}
            placeholder={
              health && !health.llm_configured
                ? "LLM not configured — set .env first"
                : "e.g. find AI engineer jobs in Gurgaon"
            }
            className="flex-1 bg-ink-850 border border-ink-600 rounded-lg px-4 py-3 text-sm text-slate-200 placeholder-slate-600 outline-none focus:border-neon-cyan/60"
          />
          <button
            onClick={send}
            disabled={busy || !input.trim()}
            className="px-5 py-3 rounded-lg bg-neon-cyan/20 border border-neon-cyan/40 text-neon-cyan text-sm font-medium hover:bg-neon-cyan/30 disabled:opacity-40 disabled:cursor-not-allowed"
          >
            Send
          </button>
        </div>
      </div>
    </div>
  );
}

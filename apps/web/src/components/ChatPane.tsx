import { useEffect, useRef, useState } from "react";
import { api, type ChatTurn, type Health } from "../lib/api";

export default function ChatPane({ health }: { health: Health | null }) {
  const [messages, setMessages] = useState<ChatTurn[]>([
    {
      role: "assistant",
      content:
        "CareerOS online — live. I'm your Career Agent — ask me to find jobs, analyze a role, or check your search status.",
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
        { role: "assistant", content: res.reply, traceId: res.trace_id },
      ]);
    } catch (e) {
      setMessages((m) => [
        ...m,
        { role: "assistant", content: `⚠️ Request failed: ${e instanceof Error ? e.message : "unknown error"}` },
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
              className={`max-w-[75%] rounded-xl px-4 py-3 text-sm whitespace-pre-wrap ${
                m.role === "user"
                  ? "bg-neon-cyan/15 border border-neon-cyan/30 text-slate-100"
                  : "bg-ink-850 border border-ink-700 text-slate-200"
              }`}
            >
              {m.content}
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
                ? "LLM not configured — set .env, then e.g. 'Find me AI Engineer jobs in Gurgaon'"
                : "e.g. Find me AI Engineer jobs in Gurgaon paying at least 15 LPA"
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

import { useEffect, useState } from "react";
import Sidebar from "./components/Sidebar";
import ChatPane from "./components/ChatPane";
import StatCards from "./components/StatCards";
import { api, type Health, type Summary, type ToolInfo } from "./lib/api";

export default function App() {
  const [active, setActive] = useState("jobsearch");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [tools, setTools] = useState<ToolInfo[]>([]);

  useEffect(() => {
    api.summary().then(setSummary).catch(() => {});
    api.health().then(setHealth).catch(() => {});
    api.tools().then((t) => setTools(t.tools)).catch(() => {});
  }, []);

  return (
    <div className="h-full flex">
      <Sidebar active={active} onNavigate={setActive} />
      <main className="flex-1 flex flex-col min-w-0">
        <header className="flex items-center justify-between px-6 py-3 border-b border-ink-700 bg-ink-900/40">
          <div>
            <div className="text-sm font-medium text-white">Career Agent</div>
            <div className="text-[11px] text-slate-500">
              Conversational control plane — tell it what you want
            </div>
          </div>
          <div className="flex items-center gap-4 text-[11px] font-mono">
            <span className="flex items-center gap-1.5">
              <span
                className={`w-2 h-2 rounded-full ${
                  health?.llm_configured ? "bg-neon-green" : "bg-neon-amber"
                }`}
              />
              {health?.llm_configured ? "LLM connected" : "LLM not configured"}
            </span>
            <span className="text-slate-500">{tools.length} tools</span>
            <span className="text-slate-600">v0.1.0</span>
          </div>
        </header>
        <StatCards summary={summary} />
        <ChatPane health={health} />
      </main>
    </div>
  );
}

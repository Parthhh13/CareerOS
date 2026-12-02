import { useEffect, useState } from "react";
import Sidebar from "./components/Sidebar";
import ChatPane from "./components/ChatPane";
import StatCards from "./components/StatCards";
import ProfileTab from "./components/ProfileTab";
import JobsTab from "./components/JobsTab";
import ResumeTab from "./components/ResumeTab";
import ApplicationsTab from "./components/ApplicationsTab";
import LoginScreen from "./components/LoginScreen";
import { AuthProvider, useAuth } from "./lib/auth";
import { api, type Health, type Summary, type ToolInfo } from "./lib/api";

function Shell() {
  const { user, loading, logout } = useAuth();
  const [active, setActive] = useState("jobsearch");
  const [summary, setSummary] = useState<Summary | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [tools, setTools] = useState<ToolInfo[]>([]);
  const [profileKey, setProfileKey] = useState(0);

  useEffect(() => {
    if (!user) return;
    api.summary().then(setSummary).catch(() => {});
    api.health().then(setHealth).catch(() => {});
    api.tools().then((t) => setTools(t.tools)).catch(() => {});
  }, [user, profileKey]);

  if (loading) {
    return <div className="h-full flex items-center justify-center text-sm text-slate-500">CareerOS…</div>;
  }
  if (!user) return <LoginScreen />;

  return (
    <div className="h-full flex">
      <Sidebar active={active} onNavigate={setActive} username={user.full_name || user.username} onLogout={logout} />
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
              <span className={`w-2 h-2 rounded-full ${health?.llm_configured ? "bg-neon-green" : "bg-neon-amber"}`} />
              {health?.llm_configured ? "LLM connected" : "LLM not configured"}
            </span>
            <span className="text-slate-500">{tools.length} tools</span>
            <span className="text-slate-600">v0.2.0</span>
          </div>
        </header>
        {active === "brain" ? (
          <ProfileTab key={profileKey} />
        ) : active === "resume" ? (
          <ResumeTab />
        ) : active === "applications" ? (
          <ApplicationsTab />
        ) : active === "jobs" || active === "jobsearch" ? (
          <JobsTab />
        ) : (
          <>
            <StatCards summary={summary} />
            <ChatPane health={health} />
          </>
        )}
      </main>
    </div>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <Shell />
    </AuthProvider>
  );
}

import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import type { ApplicationAnswerItem, ApplicationItem } from "../lib/types";

const STATUS_STYLES: Record<string, string> = {
  PREPARED: "bg-neon-amber/10 border-neon-amber/30 text-neon-amber",
  APPROVED: "bg-neon-cyan/10 border-neon-cyan/30 text-neon-cyan",
  APPLIED: "bg-neon-green/15 border-neon-green/40 text-neon-green",
  SCREENING: "bg-neon-violet/10 border-neon-violet/30 text-neon-violet",
  INTERVIEW: "bg-neon-green/15 border-neon-green/40 text-neon-green",
  REJECTED: "bg-ink-800 border-ink-600 text-slate-500",
};

export default function ApplicationsTab() {
  const [apps, setApps] = useState<ApplicationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [openId, setOpenId] = useState<number | null>(null);

  const load = useCallback(async () => {
    try {
      const r = await api.listApplications();
      setApps(r.applications);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) return <div className="p-8 text-sm text-slate-500">Loading applications…</div>;

  return (
    <div className="flex-1 flex flex-col min-h-0">
      <div className="px-6 pt-5 pb-4 border-b border-ink-700">
        <div className="text-sm font-medium text-white">Applications</div>
        <div className="text-[11px] text-slate-500 mt-0.5">
          {apps.length} tracked · prepare → review → approve → you apply via link
        </div>
      </div>
      <div className="flex-1 overflow-y-auto p-6 space-y-3">
        {apps.map((a) => (
          <div key={a.id} className="bg-ink-850 border border-ink-700 rounded-xl p-4">
            <div className="flex items-start justify-between gap-4">
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-sm font-medium text-white">{a.title}</span>
                  <span className={`text-[10px] px-2 py-0.5 rounded border ${STATUS_STYLES[a.status] ?? "bg-ink-800 border-ink-600 text-slate-500"}`}>
                    {a.status}
                  </span>
                </div>
                <div className="text-xs text-slate-400 mt-1">
                  {a.company}
                  {a.applied_at && <span className="text-slate-600"> · applied {new Date(a.applied_at).toLocaleDateString()}</span>}
                  {a.followup_next_at && <span className="text-slate-600"> · follow-up {new Date(a.followup_next_at).toLocaleDateString()}</span>}
                </div>
              </div>
              <div className="flex gap-1.5 shrink-0">
                {a.application_url && a.status === "APPROVED" && (
                  <a
                    href={a.application_url}
                    target="_blank"
                    rel="noreferrer"
                    className="px-3 py-1.5 rounded-md bg-neon-cyan/15 border border-neon-cyan/40 text-neon-cyan text-[11px] font-medium"
                  >
                    Apply →
                  </a>
                )}
                <button
                  onClick={() => setOpenId(openId === a.id ? null : a.id)}
                  className="px-3 py-1.5 rounded-md border border-ink-600 text-[11px] text-slate-300 hover:border-neon-cyan/50 hover:text-neon-cyan"
                >
                  {openId === a.id ? "Close" : "Review"}
                </button>
              </div>
            </div>
            {openId === a.id && <ApplicationDetail applicationId={a.id} onChanged={load} />}
          </div>
        ))}
        {apps.length === 0 && (
          <div className="text-xs text-slate-600 border border-dashed border-ink-700 rounded-xl p-8 text-center">
            No applications yet — prepare one from the Jobs tab or ask the agent.
          </div>
        )}
      </div>
    </div>
  );
}

function ApplicationDetail({ applicationId, onChanged }: { applicationId: number; onChanged: () => void }) {
  const [data, setData] = useState<{ application: ApplicationItem; answers: ApplicationAnswerItem[]; needs_input: number } | null>(null);
  const [answerText, setAnswerText] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const d = await api.getApplication(applicationId);
    setData(d);
  }, [applicationId]);

  useEffect(() => {
    load();
  }, [load]);

  if (!data) return <div className="text-[11px] text-slate-600 mt-3">Loading…</div>;

  async function answerAll() {
    setBusy(true);
    try {
      for (const a of data!.answers) {
        if (a.needs_input && answerText[a.question]?.trim()) {
          await api.answerQuestion(applicationId, a.question, answerText[a.question].trim());
        }
      }
      await load();
      onChanged();
    } finally {
      setBusy(false);
    }
  }

  async function approve() {
    setBusy(true);
    try {
      await api.approveApplication(applicationId, true);
      await load();
      onChanged();
    } catch (e) {
      alert(e instanceof Error ? e.message : "Approval failed");
    } finally {
      setBusy(false);
    }
  }

  async function markApplied() {
    setBusy(true);
    try {
      await api.markApplied(applicationId, true);
      await load();
      onChanged();
    } finally {
      setBusy(false);
    }
  }

  const app = data.application;

  return (
    <div className="mt-3 pt-3 border-t border-ink-700 space-y-3">
      <div className="grid grid-cols-2 gap-2 text-[11px]">
        <div className="bg-ink-900 border border-ink-700 rounded-lg px-3 py-2">
          <span className="text-slate-500">Resume: </span>
          {app.resume_version_id ? (
            <span className="text-neon-green">✓ tailored v{app.resume_version_id}</span>
          ) : (
            <span className="text-slate-600">not tailored yet</span>
          )}
        </div>
        <div className="bg-ink-900 border border-ink-700 rounded-lg px-3 py-2">
          <span className="text-slate-500">Answers: </span>
          <span className={data.needs_input > 0 ? "text-neon-amber" : "text-neon-green"}>
            {data.answers.length - data.needs_input}/{data.answers.length}
            {data.needs_input > 0 ? ` · ${data.needs_input} need input` : " · complete"}
          </span>
        </div>
      </div>

      <div className="space-y-1.5">
        {data.answers.map((a, i) => (
          <div key={i} className="bg-ink-900 border border-ink-700 rounded-lg px-3 py-2">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] text-slate-300">{a.question}</span>
              <span className={`text-[9px] px-1.5 py-0.5 rounded ${a.needs_input ? "bg-neon-amber/10 text-neon-amber" : "bg-neon-green/10 text-neon-green"}`}>
                {a.needs_input ? "needs input" : `${a.source} · ${a.confidence}%`}
              </span>
            </div>
            {a.needs_input ? (
              <div className="flex gap-2 mt-1.5">
                <input
                  value={answerText[a.question] ?? ""}
                  onChange={(e) => setAnswerText((t) => ({ ...t, [a.question]: e.target.value }))}
                  placeholder="Your verified answer — saved for future applications"
                  className="flex-1 bg-ink-850 border border-ink-600 rounded-md px-2.5 py-1.5 text-[11px] outline-none focus:border-neon-cyan/60"
                />
              </div>
            ) : (
              <div className="text-[11px] text-slate-400 mt-0.5">{a.answer}</div>
            )}
          </div>
        ))}
      </div>

      <div className="flex gap-2">
        {data.needs_input > 0 && (
          <button
            onClick={answerAll}
            disabled={busy}
            className="px-4 py-2 rounded-lg bg-neon-amber/15 border border-neon-amber/40 text-neon-amber text-[11px] font-medium disabled:opacity-40"
          >
            Save answers
          </button>
        )}
        {app.status === "PREPARED" && data.needs_input === 0 && (
          <button
            onClick={approve}
            disabled={busy}
            className="px-4 py-2 rounded-lg bg-neon-green/15 border border-neon-green/40 text-neon-green text-[11px] font-medium disabled:opacity-40"
          >
            Approve application
          </button>
        )}
        {app.status === "APPROVED" && app.application_url && (
          <button
            onClick={markApplied}
            disabled={busy}
            className="px-4 py-2 rounded-lg bg-neon-cyan/15 border border-neon-cyan/40 text-neon-cyan text-[11px] font-medium disabled:opacity-40"
          >
            I applied via the link
          </button>
        )}
      </div>
    </div>
  );
}

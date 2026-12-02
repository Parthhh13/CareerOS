import { useEffect, useState } from "react";
import { api } from "../lib/api";
import ResumeImport from "./ResumeImport";
import type { TailoredContent } from "../lib/types";

type View = "menu" | "import" | "versions" | "tailor";

export default function ResumeTab() {
  const [view, setView] = useState<View>("menu");
  const [versions, setVersions] = useState<{ id: number; label: string; job_id: number | null; ats_score: number | null; created_at: string }[]>([]);
  const [openVersion, setOpenVersion] = useState<{ label: string; ats_score: number; content: TailoredContent; diff: Record<string, unknown>[] } | null>(null);

  useEffect(() => {
    if (view === "versions") {
      api.listResumeVersions().then((r) => setVersions(r.versions)).catch(() => {});
    }
  }, [view]);

  return (
    <div className="flex-1 flex flex-col min-h-0">
      <div className="px-6 pt-5 pb-4 border-b border-ink-700">
        <div className="text-sm font-medium text-white">Resume</div>
        <div className="text-[11px] text-slate-500 mt-0.5">
          One immutable master · tailored versions per job · every claim evidence-grounded
        </div>
        <div className="flex gap-1 mt-3">
          {([["menu", "Overview"], ["import", "Import"], ["versions", "Versions"], ["tailor", "Tailor for a job"]] as const).map(([id, label]) => (
            <button
              key={id}
              onClick={() => setView(id)}
              className={`px-4 py-2 text-xs rounded-lg border transition-colors ${
                view === id ? "bg-ink-800 border-ink-600 text-white" : "border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-6">
        {view === "menu" && (
          <div className="max-w-2xl grid grid-cols-3 gap-3">
            <Card title="Import" desc="Upload a resume PDF — parsed into reviewable drafts." onClick={() => setView("import")} />
            <Card title="Tailor" desc="Generate a job-specific version from your Evidence Bank." onClick={() => setView("tailor")} />
            <Card title="Versions" desc="Every generated version, immutable, with diffs." onClick={() => setView("versions")} />
          </div>
        )}

        {view === "import" && <ResumeImport onImported={() => setView("menu")} />}

        {view === "versions" && (
          <div className="max-w-3xl space-y-2">
            {versions.map((v) => (
              <div key={v.id} className="bg-ink-850 border border-ink-700 rounded-xl px-4 py-3 flex items-center justify-between">
                <div className="min-w-0">
                  <div className="text-xs font-medium text-slate-200 truncate">{v.label}</div>
                  <div className="text-[10px] text-slate-600">{new Date(v.created_at).toLocaleString()}</div>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {v.ats_score != null && (
                    <span className={`text-[10px] px-2 py-0.5 rounded font-semibold ${v.ats_score >= 80 ? "bg-neon-green/15 text-neon-green" : "bg-neon-amber/15 text-neon-amber"}`}>
                      ATS {v.ats_score}
                    </span>
                  )}
                  <button
                    onClick={async () => {
                      const detail = await api.getResumeVersion(v.id);
                      const diff = await api.getResumeDiff(v.id);
                      setOpenVersion({ label: v.label, ats_score: v.ats_score ?? 0, content: detail.version.content, diff: diff.diff.changes });
                    }}
                    className="text-[10px] px-3 py-1.5 rounded-md border border-ink-600 text-slate-300 hover:border-neon-cyan/50 hover:text-neon-cyan"
                  >
                    View + diff
                  </button>
                </div>
              </div>
            ))}
            {versions.length === 0 && (
              <div className="text-xs text-slate-600 border border-dashed border-ink-700 rounded-xl p-8 text-center">
                No versions yet — tailor one for a job.
              </div>
            )}
          </div>
        )}

        {view === "tailor" && <TailorFlow onDone={(result) => { setOpenVersion(result); setView("versions"); }} />}

        {openVersion && (
          <VersionDetail
            data={openVersion}
            onClose={() => setOpenVersion(null)}
          />
        )}
      </div>
    </div>
  );
}

function Card({ title, desc, onClick }: { title: string; desc: string; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className="bg-ink-850 border border-ink-700 rounded-xl p-5 text-left hover:border-neon-cyan/40 transition-colors"
    >
      <div className="text-sm font-medium text-white mb-1.5">{title}</div>
      <div className="text-[11px] text-slate-500 leading-relaxed">{desc}</div>
    </button>
  );
}

function TailorFlow({ onDone }: { onDone: (r: { label: string; ats_score: number; content: TailoredContent; diff: Record<string, unknown>[] }) => void }) {
  const [jobs, setJobs] = useState<{ id: number; title: string; company: string; score?: number | null }[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.jobsFeed("page_size=12").then((f) =>
      setJobs(f.jobs.map((j) => ({ id: j.id, title: j.title, company: j.company, score: j.fit_score })))
    ).catch(() => {});
  }, []);

  async function tailor() {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      const res = await api.tailorResume(selected);
      onDone({ label: res.version.label, ats_score: res.version.ats_score, content: res.version.content, diff: res.diff.changes });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Tailoring failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="max-w-3xl space-y-4">
      <div className="text-[11px] text-slate-500">
        Pick a job — the resume is generated from your Evidence Bank only, with DRDO restrictions enforced.
      </div>
      <div className="grid grid-cols-2 gap-2">
        {jobs.map((j) => (
          <button
            key={j.id}
            onClick={() => setSelected(j.id)}
            className={`bg-ink-850 border rounded-xl px-3 py-2.5 text-left transition-colors ${
              selected === j.id ? "border-neon-cyan/60" : "border-ink-700 hover:border-ink-600"
            }`}
          >
            <div className="text-[11px] font-medium text-slate-200 truncate">{j.title}</div>
            <div className="text-[10px] text-slate-500">{j.company}{j.score != null ? ` · fit ${j.score}` : ""}</div>
          </button>
        ))}
      </div>
      {error && <div className="text-xs text-neon-red">{error}</div>}
      <button
        onClick={tailor}
        disabled={!selected || busy}
        className="px-5 py-2.5 rounded-lg bg-neon-cyan/20 border border-neon-cyan/40 text-neon-cyan text-sm font-medium hover:bg-neon-cyan/30 disabled:opacity-40"
      >
        {busy ? "Tailoring with GLM…" : "Tailor resume"}
      </button>
    </div>
  );
}

function VersionDetail({
  data,
  onClose,
}: {
  data: { label: string; ats_score: number; content: TailoredContent; diff: Record<string, unknown>[] };
  onClose: () => void;
}) {
  return (
    <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-50 p-6" onClick={onClose}>
      <div
        className="bg-ink-900 border border-ink-600 rounded-2xl max-w-3xl w-full max-h-[85vh] overflow-y-auto p-6 space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between">
          <div>
            <div className="text-sm font-medium text-white">{data.label}</div>
            <div className="text-[11px] text-slate-500">
              ATS score: <span className="text-neon-green font-semibold">{data.ats_score}/100</span> · immutable version
            </div>
          </div>
          <button onClick={onClose} className="text-slate-500 hover:text-white text-sm">✕</button>
        </div>

        {data.diff.length > 0 && (
          <div className="bg-ink-850 border border-ink-700 rounded-xl p-4">
            <div className="text-[10px] uppercase tracking-wider text-neon-amber mb-2">What changed vs master</div>
            <ul className="space-y-1">
              {data.diff.map((c, i) => (
                <li key={i} className="text-[11px] text-slate-400 font-mono">{JSON.stringify(c)}</li>
              ))}
            </ul>
          </div>
        )}

        {data.content.summary && (
          <div>
            <div className="text-[10px] uppercase tracking-wider text-slate-500 mb-1">Summary</div>
            <p className="text-xs text-slate-300 leading-relaxed">{data.content.summary}</p>
          </div>
        )}

        {data.content.experience?.map((e) => (
          <div key={e.employer}>
            <div className="text-xs font-medium text-slate-200">
              {e.title} — {e.employer} <span className="text-slate-600">({e.dates})</span>
            </div>
            <ul className="mt-1 space-y-0.5">
              {e.bullets.slice(0, 5).map((b, i) => (
                <li key={i} className="text-[11px] text-slate-400">• {b}</li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}

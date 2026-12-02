import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { FitScore, JDAnalysisData } from "../lib/jobTypes";

const REC_STYLES: Record<string, string> = {
  STRONG: "bg-neon-green/15 border-neon-green/40 text-neon-green",
  GOOD: "bg-neon-cyan/15 border-neon-cyan/40 text-neon-cyan",
  MAYBE: "bg-neon-amber/15 border-neon-amber/40 text-neon-amber",
  PASS: "bg-ink-800 border-ink-600 text-slate-500",
};

function ScoreRing({ score }: { score: number }) {
  const color = score >= 85 ? "#34d399" : score >= 70 ? "#22d3ee" : score >= 55 ? "#fbbf24" : "#f87171";
  return (
    <div
      className="w-16 h-16 rounded-full flex items-center justify-center shrink-0"
      style={{ background: `conic-gradient(${color} ${score * 3.6}deg, #1d2742 0deg)` }}
    >
      <div className="w-12 h-12 rounded-full bg-ink-850 flex items-center justify-center">
        <span className="text-sm font-semibold" style={{ color }}>{score}</span>
      </div>
    </div>
  );
}

function DimBar({ label, value }: { label: string; value: number }) {
  const color = value >= 85 ? "bg-neon-green" : value >= 70 ? "bg-neon-cyan" : value >= 55 ? "bg-neon-amber" : "bg-neon-red";
  return (
    <div className="flex items-center gap-2">
      <span className="text-[10px] text-slate-500 w-16 shrink-0">{label}</span>
      <div className="flex-1 h-1.5 bg-ink-800 rounded-full overflow-hidden">
        <div className={`h-full ${color} rounded-full`} style={{ width: `${value}%` }} />
      </div>
      <span className="text-[10px] font-mono text-slate-400 w-7 text-right">{value}</span>
    </div>
  );
}

export default function JobIntelPanel({ jobId }: { jobId: number }) {
  const [score, setScore] = useState<FitScore | null>(null);
  const [analysis, setAnalysis] = useState<JDAnalysisData | null>(null);
  const [enriching, setEnriching] = useState(false);
  const [loaded, setLoaded] = useState(false);

  async function load() {
    const [s, a] = await Promise.all([api.getScore(jobId), api.getAnalysis(jobId)]);
    setScore(s.score);
    setAnalysis(a.analysis);
    setLoaded(true);
  }

  useEffect(() => {
    setLoaded(false);
    setScore(null);
    setAnalysis(null);
    load().catch(() => setLoaded(true));
  }, [jobId]);

  async function enrich(force = false) {
    setEnriching(true);
    try {
      await api.enrichJob(jobId, force);
      await load();
    } finally {
      setEnriching(false);
    }
  }

  if (!loaded) {
    return <div className="text-[11px] text-slate-600 py-3">Checking intelligence…</div>;
  }

  if (!score && !analysis) {
    return (
      <button
        onClick={() => enrich(false)}
        disabled={enriching}
        className="mt-2 px-3 py-1.5 rounded-md bg-neon-cyan/15 border border-neon-cyan/40 text-neon-cyan text-[11px] disabled:opacity-40"
      >
        {enriching ? "Analyzing JD + scoring…" : "Analyze & score this job"}
      </button>
    );
  }

  return (
    <div className="mt-3 pt-3 border-t border-ink-700 space-y-3">
      {score && (
        <div className="flex gap-4">
          <ScoreRing score={score.overall} />
          <div className="flex-1 min-w-0 space-y-2">
            <div className="flex items-center gap-2">
              <span className={`text-[10px] px-2 py-0.5 rounded border font-medium ${REC_STYLES[score.recommendation] ?? REC_STYLES.PASS}`}>
                {score.recommendation}
              </span>
              <span className="text-[10px] text-slate-600 font-mono">prompt {score.prompt_version}</span>
            </div>
            <div className="grid grid-cols-1 gap-1.5">
              <DimBar label="Technical" value={score.dimensions.technical} />
              <DimBar label="Experience" value={score.dimensions.experience} />
              <DimBar label="Location" value={score.dimensions.location} />
              <DimBar label="Salary" value={score.dimensions.salary} />
            </div>
          </div>
        </div>
      )}

      {score?.reason && (
        <div className="text-[11px] text-slate-400 bg-ink-900 border border-ink-700 rounded-lg px-3 py-2">
          <span className="text-slate-500 font-medium">Why: </span>{score.reason}
        </div>
      )}

      {score && (score.strengths?.length > 0 || score.gaps?.length > 0) && (
        <div className="grid grid-cols-2 gap-3">
          {score.strengths?.length > 0 && (
            <div>
              <div className="text-[10px] uppercase tracking-wider text-neon-green mb-1">✓ Strengths</div>
              <ul className="space-y-1">
                {score.strengths.slice(0, 4).map((s, i) => (
                  <li key={i} className="text-[11px] text-slate-300">
                    <span className="text-neon-green">+</span> {s.text}
                    {s.evidence_topic && <span className="text-slate-600"> · {s.evidence_topic}</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {score.gaps?.length > 0 && (
            <div>
              <div className="text-[10px] uppercase tracking-wider text-neon-amber mb-1">⚠ Gaps</div>
              <ul className="space-y-1">
                {score.gaps.slice(0, 4).map((g, i) => (
                  <li key={i} className="text-[11px] text-slate-400">
                    <span className={g.hard ? "text-neon-red" : "text-slate-600"}>{g.hard ? "!" : "·"}</span> {g.text}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {analysis && (
        <div className="grid grid-cols-2 gap-3 text-[11px]">
          {analysis.role_summary && (
            <div className="col-span-2">
              <span className="text-slate-500 font-medium">What they need: </span>
              <span className="text-slate-400">{analysis.role_summary}</span>
            </div>
          )}
          {analysis.hidden_priorities?.length > 0 && (
            <div className="col-span-2">
              <span className="text-slate-500 font-medium">Hidden priorities: </span>
              <span className="text-slate-400">{analysis.hidden_priorities.slice(0, 3).join(" · ")}</span>
            </div>
          )}
          {analysis.tech_stack?.length > 0 && (
            <div className="col-span-2 flex gap-1.5 flex-wrap">
              {analysis.tech_stack.slice(0, 8).map((t) => (
                <span key={t} className="text-[10px] px-2 py-0.5 rounded bg-ink-800 border border-ink-600 text-slate-400">{t}</span>
              ))}
            </div>
          )}
          {analysis.suspicious?.length > 0 && (
            <div className="col-span-2 text-neon-amber">
              ⚠ {analysis.suspicious[0]}
            </div>
          )}
        </div>
      )}

      <button
        onClick={() => enrich(true)}
        disabled={enriching}
        className="text-[10px] text-slate-600 hover:text-neon-cyan"
      >
        {enriching ? "Re-analyzing…" : "Re-analyze"}
      </button>
    </div>
  );
}

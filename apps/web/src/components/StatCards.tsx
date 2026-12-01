import type { Summary } from "../lib/api";

function Stat({ label, value, tone }: { label: string; value: number; tone: string }) {
  return (
    <div className="bg-ink-850 border border-ink-700 rounded-xl px-5 py-4">
      <div className={`text-2xl font-semibold ${tone}`}>{value}</div>
      <div className="text-[11px] text-slate-500 mt-1 uppercase tracking-wider">{label}</div>
    </div>
  );
}

export default function StatCards({ summary }: { summary: Summary | null }) {
  return (
    <div className="grid grid-cols-5 gap-3 px-6 py-4 border-b border-ink-700">
      <Stat label="New Jobs" value={summary?.jobs.new ?? 0} tone="text-neon-cyan" />
      <Stat label="Strong Matches" value={summary?.jobs.strong ?? 0} tone="text-neon-green" />
      <Stat label="Active Applications" value={summary?.applications.active ?? 0} tone="text-neon-violet" />
      <Stat label="Interviews" value={summary?.applications.interviews ?? 0} tone="text-neon-green" />
      <Stat label="Resume Versions" value={summary?.resume.versions ?? 0} tone="text-neon-amber" />
    </div>
  );
}

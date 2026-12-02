import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import JobIntelPanel from "./JobIntelPanel";
import type { DiscoveryStats, Job, JobsFeed, JobsSummary } from "../lib/jobTypes";

const STATUS_STYLES: Record<string, string> = {
  NEW: "bg-neon-green/15 border-neon-green/40 text-neon-green",
  ACTIVE: "bg-neon-cyan/10 border-neon-cyan/30 text-neon-cyan",
  ARCHIVED: "bg-ink-800 border-ink-600 text-slate-500",
  NOT_AI: "bg-ink-800 border-ink-600 text-slate-600",
  YOE_HIGH: "bg-neon-amber/10 border-neon-amber/30 text-neon-amber",
};

function daysAgo(iso?: string | null): string {
  if (!iso) return "—";
  const d = Math.floor((Date.now() - new Date(iso).getTime()) / 86400000);
  if (d <= 0) return "today";
  if (d === 1) return "1 day ago";
  return `${d} days ago`;
}

export default function JobsTab() {
  const [feed, setFeed] = useState<JobsFeed | null>(null);
  const [summary, setSummary] = useState<JobsSummary | null>(null);
  const [keyword, setKeyword] = useState("");
  const [location, setLocation] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [aiOnly, setAiOnly] = useState(true);
  const [page, setPage] = useState(1);
  const [discovering, setDiscovering] = useState(false);
  const [stats, setStats] = useState<DiscoveryStats | null>(null);

  const load = useCallback(async () => {
    const params = new URLSearchParams();
    if (keyword) params.set("keyword", keyword);
    if (location) params.set("location", location);
    if (statusFilter) params.set("status", statusFilter);
    params.set("ai_only", String(aiOnly));
    params.set("page", String(page));
    const [f, s] = await Promise.all([
      api.jobsFeed(params.toString()),
      api.jobsSummary(),
    ]);
    setFeed(f);
    setSummary(s);
  }, [keyword, location, statusFilter, aiOnly, page]);

  useEffect(() => {
    load().catch(() => {});
  }, [load]);

  async function discover() {
    setDiscovering(true);
    setStats(null);
    try {
      const res = await api.discoverJobs();
      setStats(res.stats);
      await load();
    } finally {
      setDiscovering(false);
    }
  }

  return (
    <div className="flex-1 flex flex-col min-h-0">
      {/* header + discover */}
      <div className="px-6 pt-5 pb-4 border-b border-ink-700">
        <div className="flex items-center justify-between mb-3">
          <div>
            <div className="text-sm font-medium text-white">Jobs</div>
            <div className="text-[11px] text-slate-500">
              {summary ? `${summary.jobs.total} AI-relevant jobs · ${summary.jobs.new} new (7d)` : "Loading…"}
              {" "}· daily discovery 8:30 AM IST
            </div>
          </div>
          <button
            onClick={discover}
            disabled={discovering}
            className="px-5 py-2.5 rounded-lg bg-neon-cyan/20 border border-neon-cyan/40 text-neon-cyan text-sm font-medium hover:bg-neon-cyan/30 disabled:opacity-40"
          >
            {discovering ? "Discovering…" : "⟳ Discover jobs"}
          </button>
        </div>

        {/* live activity */}
        {(discovering || stats) && (
          <div className="bg-ink-850 border border-ink-600 rounded-lg px-4 py-3 text-[11px] font-mono text-slate-400 space-y-1">
            {discovering && <div className="animate-pulse text-neon-cyan">Scanning watchlist companies (ATS auto-detect: greenhouse → lever → ashby → workday)…</div>}
            {stats && (
              <>
                <div>{stats.companies_scanned} companies scanned → {stats.sources_fetched} sources fetched</div>
                <div>{stats.jobs_found} jobs found → {stats.duplicates_merged} duplicates merged → <span className="text-neon-green">{stats.new_jobs} new</span></div>
                {stats.inaccessible > 0 && <div className="text-neon-amber">{stats.inaccessible} companies not on public ATS boards</div>}
                {stats.errors.length > 0 && <div className="text-neon-red">{stats.errors.length} source errors</div>}
              </>
            )}
          </div>
        )}

        {/* filters */}
        <div className="flex gap-2 mt-3 flex-wrap">
          <input
            value={keyword}
            onChange={(e) => { setKeyword(e.target.value); setPage(1); }}
            placeholder="Keyword (e.g. AI engineer)"
            className="flex-1 min-w-40 bg-ink-850 border border-ink-600 rounded-lg px-3 py-2 text-xs outline-none focus:border-neon-cyan/60"
          />
          <input
            value={location}
            onChange={(e) => { setLocation(e.target.value); setPage(1); }}
            placeholder="Location (gurgaon, remote…)"
            className="w-44 bg-ink-850 border border-ink-600 rounded-lg px-3 py-2 text-xs outline-none focus:border-neon-cyan/60"
          />
          <select
            value={statusFilter}
            onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
            className="bg-ink-850 border border-ink-600 rounded-lg px-3 py-2 text-xs outline-none"
          >
            <option value="">All statuses</option>
            <option value="NEW">NEW (≤7 days)</option>
            <option value="ACTIVE">ACTIVE</option>
            <option value="ARCHIVED">ARCHIVED</option>
            <option value="YOE_HIGH">YOE too high</option>
            <option value="NOT_AI">Not AI (hidden by default)</option>
          </select>
          <label className="flex items-center gap-1.5 text-[11px] text-slate-400 px-2">
            <input
              type="checkbox"
              checked={aiOnly}
              onChange={(e) => { setAiOnly(e.target.checked); setPage(1); }}
            />
            AI jobs only
          </label>
        </div>
      </div>

      {/* job cards */}
      <div className="flex-1 overflow-y-auto p-6 space-y-3">
        {feed?.jobs.map((job) => <JobCard key={job.id} job={job} />)}
        {feed && feed.jobs.length === 0 && (
          <div className="text-xs text-slate-600 border border-dashed border-ink-700 rounded-xl p-8 text-center">
            No jobs yet — click <span className="text-neon-cyan">Discover jobs</span> to run the first scan.
          </div>
        )}
        {feed && feed.total > (feed.page_size ?? 25) * 1 && (
          <div className="flex items-center justify-center gap-3 pt-2 text-xs">
            <button
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page <= 1}
              className="px-3 py-1.5 rounded-md border border-ink-600 text-slate-400 disabled:opacity-30"
            >
              ← Prev
            </button>
            <span className="text-slate-500">page {feed.page} of {Math.ceil(feed.total / (feed.page_size ?? 25))}</span>
            <button
              onClick={() => setPage((p) => p + 1)}
              disabled={page >= Math.ceil(feed.total / (feed.page_size ?? 25))}
              className="px-3 py-1.5 rounded-md border border-ink-600 text-slate-400 disabled:opacity-30"
            >
              Next →
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

function JobCard({ job }: { job: Job }) {
  const [expanded, setExpanded] = useState(false);
  const salary =
    job.salary_min != null
      ? job.salary_currency === "INR" || (job.salary_min < 1000)
        ? `${job.salary_min}${job.salary_max ? `–${job.salary_max}` : ""} LPA`
        : `${job.salary_min}${job.salary_max ? `–${job.salary_max}` : ""} ${job.salary_currency ?? ""}`
      : null;

  return (
    <div className="bg-ink-850 border border-ink-700 rounded-xl p-4 hover:border-ink-600 transition-colors">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2 flex-wrap">
            {job.fit_score != null && (
              <span
                className={`text-[10px] px-1.5 py-0.5 rounded font-semibold ${
                  job.fit_score >= 85
                    ? "bg-neon-green/15 text-neon-green"
                    : job.fit_score >= 70
                      ? "bg-neon-cyan/15 text-neon-cyan"
                      : job.fit_score >= 55
                        ? "bg-neon-amber/15 text-neon-amber"
                        : "bg-ink-800 text-slate-500"
                }`}
              >
                {job.fit_score}
              </span>
            )}
            <span className="text-sm font-medium text-white">{job.title}</span>
            <span className={`text-[10px] px-2 py-0.5 rounded border ${STATUS_STYLES[job.status] ?? STATUS_STYLES.ARCHIVED}`}>
              {job.status}
            </span>
            {job.is_remote && <span className="text-[10px] px-2 py-0.5 rounded bg-neon-violet/10 border border-neon-violet/30 text-neon-violet">remote</span>}
          </div>
          <div className="text-xs text-slate-400 mt-1">
            {job.company} · {job.location ?? "—"}
            {salary && <span className="text-neon-green"> · {salary}</span>}
            <span className="text-slate-600"> · posted {daysAgo(job.posted_at)}</span>
            {job.applicants_count != null && <span className="text-slate-600"> · {job.applicants_count} applicants</span>}
            {job.yoe_required != null && <span className="text-slate-500"> · {job.yoe_required}+ YOE</span>}
          </div>
          {job.skills && job.skills.length > 0 && (
            <div className="flex gap-1.5 flex-wrap mt-2">
              {job.skills.slice(0, 8).map((s) => (
                <span key={s} className="text-[10px] px-2 py-0.5 rounded bg-ink-800 border border-ink-600 text-slate-400">{s}</span>
              ))}
            </div>
          )}
          {expanded && job.description && (
            <p className="text-[11px] text-slate-500 mt-2 leading-relaxed whitespace-pre-wrap">{job.description}</p>
          )}
          {expanded && <JobIntelPanel jobId={job.id} />}
        </div>
        <div className="flex flex-col gap-1.5 shrink-0 items-end">
          {job.application_url && (
            <a
              href={job.application_url}
              target="_blank"
              rel="noreferrer"
              className="px-3 py-1.5 rounded-md bg-neon-cyan/15 border border-neon-cyan/40 text-neon-cyan text-[11px] font-medium hover:bg-neon-cyan/25"
            >
              Apply →
            </a>
          )}
          <button
            onClick={() => setExpanded((e) => !e)}
            className="px-3 py-1.5 rounded-md border border-ink-600 text-[11px] text-slate-400 hover:text-slate-200"
          >
            {expanded ? "Less" : "Details"}
          </button>
          <span className="text-[9px] font-mono text-slate-600">
            {(job.sources ?? []).map((s) => s.source).join(", ") || job.status.toLowerCase()}
          </span>
        </div>
      </div>
    </div>
  );
}

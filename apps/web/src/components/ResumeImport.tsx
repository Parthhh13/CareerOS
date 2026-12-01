import { useRef, useState } from "react";
import { api } from "../lib/api";
import type { CommitDrafts, ImportDraftsResponse } from "../lib/types";

export default function ResumeImport({ onImported }: { onImported: () => void }) {
  const [uploading, setUploading] = useState(false);
  const [drafts, setDrafts] = useState<ImportDraftsResponse["drafts"] | null>(null);
  const [committing, setCommitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [committed, setCommitted] = useState<Record<string, number> | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  async function upload(file: File) {
    setUploading(true);
    setError(null);
    setDrafts(null);
    setCommitted(null);
    try {
      const res = await api.uploadResume(file);
      setDrafts(res.drafts);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  }

  async function commit() {
    if (!drafts) return;
    setCommitting(true);
    try {
      const payload: CommitDrafts = {
        experience: (drafts.experience ?? []) as Record<string, unknown>[],
        projects: (drafts.projects ?? []) as Record<string, unknown>[],
        skills: (drafts.skills ?? []) as Record<string, unknown>[],
        certifications: (drafts.certifications ?? []) as Record<string, unknown>[],
        education: (drafts.education ?? []) as Record<string, unknown>[],
      };
      const res = await api.commitDrafts(payload);
      setCommitted(res.committed);
      onImported();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Commit failed");
    } finally {
      setCommitting(false);
    }
  }

  const count = (arr?: unknown[]) => arr?.length ?? 0;

  return (
    <div className="max-w-2xl space-y-4">
      <div className="bg-ink-850 border border-ink-700 rounded-xl p-5">
        <div className="text-sm font-medium text-slate-200 mb-1">Import Master Resume</div>
        <div className="text-xs text-slate-500 mb-4">
          Upload your resume PDF — it's parsed into draft records. Nothing is written to your Career
          Brain until you review and commit.
        </div>
        <input
          ref={fileRef}
          type="file"
          accept=".pdf,.docx,.txt"
          className="hidden"
          onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])}
        />
        <button
          onClick={() => fileRef.current?.click()}
          disabled={uploading}
          className="px-5 py-2.5 rounded-lg bg-neon-cyan/20 border border-neon-cyan/40 text-neon-cyan text-sm font-medium hover:bg-neon-cyan/30 disabled:opacity-40"
        >
          {uploading ? "Parsing with GLM…" : "Choose resume file"}
        </button>
        {error && <div className="mt-3 text-xs text-neon-red">{error}</div>}
      </div>

      {drafts && (
        <div className="bg-ink-850 border border-ink-700 rounded-xl p-5 space-y-3">
          <div className="text-sm font-medium text-slate-200">Extracted drafts — review before committing</div>
          <div className="grid grid-cols-3 gap-2 text-xs">
            <DraftStat label="Experience" value={count(drafts.experience)} />
            <DraftStat label="Projects" value={count(drafts.projects)} />
            <DraftStat label="Skills" value={count(drafts.skills)} />
            <DraftStat label="Certifications" value={count(drafts.certifications)} />
            <DraftStat label="Education" value={count(drafts.education)} />
            <DraftStat label="Candidate" value={drafts.candidate ? 1 : 0} />
          </div>
          <pre className="text-[11px] bg-ink-900 border border-ink-600 rounded-lg p-3 max-h-72 overflow-auto text-slate-400 whitespace-pre-wrap">
            {JSON.stringify(drafts, null, 2)}
          </pre>
          <div className="flex gap-2">
            <button
              onClick={commit}
              disabled={committing}
              className="px-5 py-2.5 rounded-lg bg-neon-green/15 border border-neon-green/40 text-neon-green text-sm font-medium hover:bg-neon-green/25 disabled:opacity-40"
            >
              {committing ? "Committing…" : "Commit to Career Brain"}
            </button>
            <button onClick={() => setDrafts(null)} className="px-4 py-2.5 rounded-lg border border-ink-600 text-slate-400 text-sm">
              Discard
            </button>
          </div>
        </div>
      )}

      {committed && (
        <div className="bg-neon-green/10 border border-neon-green/40 rounded-xl p-4 text-sm text-neon-green">
          Imported: {Object.entries(committed).map(([k, v]) => `${v} ${k}`).join(", ")} — check the other tabs.
        </div>
      )}
    </div>
  );
}

function DraftStat({ label, value }: { label: string; value: number }) {
  return (
    <div className="bg-ink-900 border border-ink-600 rounded-lg px-3 py-2">
      <div className="text-base font-semibold text-neon-cyan">{value}</div>
      <div className="text-[10px] text-slate-500">{label}</div>
    </div>
  );
}

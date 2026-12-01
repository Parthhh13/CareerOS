import { useCallback, useEffect, useState } from "react";
import { api } from "../lib/api";
import type {
  AnswerBankItem,
  Certification,
  Education,
  Evidence,
  Experience,
  Preference,
  Project,
  Skill,
} from "../lib/types";

type TabId = "identity" | "experience" | "projects" | "skills" | "evidence" | "preferences" | "answers";

const TABS: { id: TabId; label: string }[] = [
  { id: "identity", label: "Identity" },
  { id: "experience", label: "Experience" },
  { id: "projects", label: "Projects" },
  { id: "skills", label: "Skills" },
  { id: "evidence", label: "Evidence Bank" },
  { id: "preferences", label: "Preferences" },
  { id: "answers", label: "Answer Bank" },
];

interface ProfileState {
  profile: { name: string; current_role: string | null; profile: Record<string, unknown> } | null;
  experience: Experience[];
  projects: Project[];
  skills: Skill[];
  evidence: Evidence[];
  certifications: Certification[];
  education: Education[];
  answers: AnswerBankItem[];
  preferences: Preference[];
}

const EMPTY: ProfileState = {
  profile: null,
  experience: [],
  projects: [],
  skills: [],
  evidence: [],
  certifications: [],
  education: [],
  answers: [],
  preferences: [],
};

export default function ProfileTab() {
  const [tab, setTab] = useState<TabId>("identity");
  const [state, setState] = useState<ProfileState>(EMPTY);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const [profile, experience, projects, skills, evidence, certifications, education, answers, preferences] =
        await Promise.all([
          api.getProfile(),
          api.list<Experience>("experience"),
          api.list<Project>("projects"),
          api.list<Skill>("skills"),
          api.list<Evidence>("evidence"),
          api.list<Certification>("certifications"),
          api.list<Education>("education"),
          api.list<AnswerBankItem>("answers"),
          api.list<Preference>("preferences"),
        ]);
      setState({
        profile: profile.profile,
        experience: experience.experience,
        projects: projects.projects,
        skills: skills.skills,
        evidence: evidence.evidence,
        certifications: certifications.certifications,
        education: education.education,
        answers: answers.answers,
        preferences: preferences.preferences,
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const patch = (partial: Partial<ProfileState>) => setState((s) => ({ ...s, ...partial }));

  if (loading) {
    return <div className="p-8 text-sm text-slate-500">Loading your Career Brain…</div>;
  }

  return (
    <div className="flex-1 flex flex-col min-h-0">
      <div className="px-6 pt-5 pb-0 border-b border-ink-700">
        <div className="text-sm font-medium text-white">Career Brain</div>
        <div className="text-[11px] text-slate-500 mt-0.5 mb-3">
          Everything the app knows about you — edit freely. Every resume claim is grounded here.
        </div>
        <div className="flex gap-1 flex-wrap">
          {TABS.map((t) => (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`px-4 py-2 text-xs rounded-t-lg border border-b-0 transition-colors ${
                tab === t.id
                  ? "bg-ink-800 border-ink-600 text-white"
                  : "bg-transparent border-transparent text-slate-400 hover:text-slate-200"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>
      <div className="flex-1 overflow-y-auto p-6">
        {tab === "identity" && <IdentitySection profile={state.profile} onSaved={() => load()} />}
        {tab === "experience" && (
          <ExperienceSection items={state.experience} onChange={(v) => patch({ experience: v })} />
        )}
        {tab === "projects" && <ProjectsSection items={state.projects} onChange={(v) => patch({ projects: v })} />}
        {tab === "skills" && <SkillsSection items={state.skills} onChange={(v) => patch({ skills: v })} />}
        {tab === "evidence" && <EvidenceSection items={state.evidence} onChange={(v) => patch({ evidence: v })} />}
        {tab === "preferences" && (
          <PreferencesSection items={state.preferences} onChange={(v) => patch({ preferences: v })} />
        )}
        {tab === "answers" && <AnswersSection items={state.answers} onChange={(v) => patch({ answers: v })} />}
      </div>
    </div>
  );
}

/* ---------------- Identity ---------------- */

function IdentitySection({
  profile,
  onSaved,
}: {
  profile: ProfileState["profile"];
  onSaved: () => void;
}) {
  const p = profile?.profile ?? {};
  const [name, setName] = useState(profile?.name ?? "");
  const [currentRole, setCurrentRole] = useState(profile?.current_role ?? "");
  const [targetRoles, setTargetRoles] = useState(((p.target_roles as string[]) ?? []).join(", "));
  const [targetLocations, setTargetLocations] = useState(((p.target_locations as string[]) ?? []).join(", "));
  const [salaryMin, setSalaryMin] = useState(String(p.salary_min ?? ""));
  const [salaryPref, setSalaryPref] = useState(String(p.salary_preferred ?? ""));
  const [salaryStretch, setSalaryStretch] = useState(String(p.salary_stretch ?? ""));
  const [notice, setNotice] = useState((p.notice_period as string) ?? "");
  const [workMode, setWorkMode] = useState((p.work_mode as string) ?? "");
  const [saved, setSaved] = useState(false);

  async function save() {
    await api.putProfile({
      name,
      current_role: currentRole || null,
      profile: {
        ...p,
        target_roles: targetRoles.split(",").map((s) => s.trim()).filter(Boolean),
        target_locations: targetLocations.split(",").map((s) => s.trim()).filter(Boolean),
        salary_min: Number(salaryMin) || undefined,
        salary_preferred: Number(salaryPref) || undefined,
        salary_stretch: Number(salaryStretch) || undefined,
        notice_period: notice || undefined,
        work_mode: workMode || undefined,
      },
    });
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
    onSaved();
  }

  const field = "w-full bg-ink-850 border border-ink-600 rounded-lg px-3 py-2.5 text-sm outline-none focus:border-neon-cyan/60";
  return (
    <div className="max-w-2xl space-y-4">
      <Row label="Full name"><input className={field} value={name} onChange={(e) => setName(e.target.value)} /></Row>
      <Row label="Current role"><input className={field} value={currentRole} onChange={(e) => setCurrentRole(e.target.value)} /></Row>
      <Row label="Target roles" hint="comma-separated">
        <input className={field} value={targetRoles} onChange={(e) => setTargetRoles(e.target.value)} placeholder="AI Engineer, GenAI Engineer" />
      </Row>
      <Row label="Target locations" hint="comma-separated">
        <input className={field} value={targetLocations} onChange={(e) => setTargetLocations(e.target.value)} placeholder="Gurgaon, Delhi NCR, Remote" />
      </Row>
      <div className="grid grid-cols-3 gap-3">
        <Row label="Salary min (LPA)"><input className={field} value={salaryMin} onChange={(e) => setSalaryMin(e.target.value)} /></Row>
        <Row label="Preferred (LPA)"><input className={field} value={salaryPref} onChange={(e) => setSalaryPref(e.target.value)} /></Row>
        <Row label="Stretch (LPA)"><input className={field} value={salaryStretch} onChange={(e) => setSalaryStretch(e.target.value)} /></Row>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Row label="Notice period"><input className={field} value={notice} onChange={(e) => setNotice(e.target.value)} placeholder="e.g. 60 days" /></Row>
        <Row label="Work mode"><input className={field} value={workMode} onChange={(e) => setWorkMode(e.target.value)} placeholder="remote / hybrid / onsite" /></Row>
      </div>
      <button onClick={save} className="px-5 py-2.5 rounded-lg bg-neon-cyan/20 border border-neon-cyan/40 text-neon-cyan text-sm font-medium hover:bg-neon-cyan/30">
        {saved ? "Saved ✓" : "Save profile"}
      </button>
    </div>
  );
}

function Row({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="text-[11px] uppercase tracking-wider text-slate-500 mb-1.5">
        {label} {hint && <span className="normal-case text-slate-600">· {hint}</span>}
      </div>
      {children}
    </div>
  );
}

/* ---------------- Generic list section machinery ---------------- */

interface SectionProps<T> {
  items: T[];
  onChange: (items: T[]) => void;
}

function CardList<T extends { id: number }>({
  items,
  render,
  renderEdit,
  makeNew,
  save,
  remove,
  titleOf,
}: {
  items: T[];
  render: (item: T) => React.ReactNode;
  renderEdit: (draft: Partial<T>, setDraft: (d: Partial<T>) => void) => React.ReactNode;
  makeNew: () => Partial<T>;
  save: (draft: Partial<T>, id?: number) => Promise<void>;
  remove: (id: number) => Promise<void>;
  titleOf: (item: T) => string;
}) {
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const [draft, setDraft] = useState<Partial<T>>({});

  return (
    <div className="space-y-3 max-w-3xl">
      <button
        onClick={() => {
          setDraft(makeNew());
          setEditing("new");
        }}
        className="px-4 py-2 rounded-lg bg-neon-cyan/15 border border-neon-cyan/40 text-neon-cyan text-xs font-medium hover:bg-neon-cyan/25"
      >
        + Add
      </button>
      {editing === "new" && (
        <div className="bg-ink-850 border border-ink-600 rounded-xl p-4 space-y-3">
          {renderEdit(draft, setDraft)}
          <div className="flex gap-2">
            <button
              onClick={async () => {
                await save(draft);
                setEditing(null);
              }}
              className="px-4 py-2 rounded-lg bg-neon-green/15 border border-neon-green/40 text-neon-green text-xs"
            >
              Save
            </button>
            <button onClick={() => setEditing(null)} className="px-4 py-2 rounded-lg border border-ink-600 text-slate-400 text-xs">
              Cancel
            </button>
          </div>
        </div>
      )}
      {items.map((item) =>
        editing === item.id ? (
          <div key={item.id} className="bg-ink-850 border border-neon-cyan/40 rounded-xl p-4 space-y-3">
            {renderEdit(draft, setDraft)}
            <div className="flex gap-2">
              <button
                onClick={async () => {
                  await save(draft, item.id);
                  setEditing(null);
                }}
                className="px-4 py-2 rounded-lg bg-neon-green/15 border border-neon-green/40 text-neon-green text-xs"
              >
                Save
              </button>
              <button onClick={() => setEditing(null)} className="px-4 py-2 rounded-lg border border-ink-600 text-slate-400 text-xs">
                Cancel
              </button>
            </div>
          </div>
        ) : (
          <div key={item.id} className="bg-ink-850 border border-ink-700 rounded-xl p-4">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="text-sm font-medium text-slate-200">{titleOf(item)}</div>
                <div className="text-xs text-slate-400 mt-1">{render(item)}</div>
              </div>
              <div className="flex gap-1.5 shrink-0">
                <button
                  onClick={() => {
                    setDraft({ ...item });
                    setEditing(item.id);
                  }}
                  className="px-3 py-1.5 rounded-md border border-ink-600 text-[11px] text-slate-300 hover:border-neon-cyan/50 hover:text-neon-cyan"
                >
                  Edit
                </button>
                <button
                  onClick={async () => {
                    await remove(item.id);
                  }}
                  className="px-3 py-1.5 rounded-md border border-ink-600 text-[11px] text-slate-400 hover:border-neon-red/50 hover:text-neon-red"
                >
                  Delete
                </button>
              </div>
            </div>
          </div>
        )
      )}
      {items.length === 0 && editing !== "new" && (
        <div className="text-xs text-slate-600 border border-dashed border-ink-700 rounded-xl p-6 text-center">
          Nothing here yet — add your first entry.
        </div>
      )}
    </div>
  );
}

const inputCls = "w-full bg-ink-900 border border-ink-600 rounded-lg px-3 py-2 text-sm outline-none focus:border-neon-cyan/60";

/* ---------------- Experience ---------------- */

function ExperienceSection({ items, onChange }: SectionProps<Experience>) {
  return (
    <CardList<Experience>
      items={items}
      titleOf={(e) => `${e.title} — ${e.employer}`}
      render={(e) => (
        <div>
          {[e.start_date, e.end_date ?? (e.is_current ? "Present" : null)].filter(Boolean).join(" · ") || "—"}
          {e.summary && <div className="mt-1">{e.summary}</div>}
        </div>
      )}
      renderEdit={(d, set) => (
        <div className="grid grid-cols-2 gap-3">
          <input className={inputCls} placeholder="Employer" value={d.employer ?? ""} onChange={(e) => set({ ...d, employer: e.target.value })} />
          <input className={inputCls} placeholder="Title" value={d.title ?? ""} onChange={(e) => set({ ...d, title: e.target.value })} />
          <input className={inputCls} placeholder="Start (e.g. 2023-01)" value={d.start_date ?? ""} onChange={(e) => set({ ...d, start_date: e.target.value })} />
          <input className={inputCls} placeholder="End (blank if current)" value={d.end_date ?? ""} onChange={(e) => set({ ...d, end_date: e.target.value })} />
          <label className="flex items-center gap-2 text-xs text-slate-400 col-span-2">
            <input type="checkbox" checked={d.is_current ?? false} onChange={(e) => set({ ...d, is_current: e.target.checked })} /> Current role
          </label>
          <textarea className={`${inputCls} col-span-2`} rows={2} placeholder="Summary" value={d.summary ?? ""} onChange={(e) => set({ ...d, summary: e.target.value })} />
        </div>
      )}
      makeNew={() => ({ is_current: false })}
      save={async (draft, id) => {
        const clean = { ...draft, end_date: draft.end_date || null };
        onChange(id ? items.map((i) => (i.id === id ? ({ ...i, ...clean } as Experience) : i)) : [...items, (await api.create("experience", clean, "experience")) as Experience]);
        if (id) await api.update("experience", id, clean, "experience");
      }}
      remove={async (id) => {
        await api.remove("experience", id);
        onChange(items.filter((i) => i.id !== id));
      }}
    />
  );
}

/* ---------------- Projects ---------------- */

function ProjectsSection({ items, onChange }: SectionProps<Project>) {
  return (
    <CardList<Project>
      items={items}
      titleOf={(p) => p.name}
      render={(p) => (
        <div>
          {p.role && <span className="text-slate-500">{p.role} · </span>}
          {p.description}
          {p.technologies && p.technologies.length > 0 && (
            <div className="flex gap-1.5 flex-wrap mt-1.5">
              {p.technologies.map((t) => (
                <span key={t} className="text-[10px] px-2 py-0.5 rounded bg-ink-800 border border-ink-600 text-slate-400">{t}</span>
              ))}
            </div>
          )}
        </div>
      )}
      renderEdit={(d, set) => (
        <div className="space-y-3">
          <input className={inputCls} placeholder="Project name" value={d.name ?? ""} onChange={(e) => set({ ...d, name: e.target.value })} />
          <input className={inputCls} placeholder="Your role" value={d.role ?? ""} onChange={(e) => set({ ...d, role: e.target.value })} />
          <textarea className={inputCls} rows={3} placeholder="Description" value={d.description ?? ""} onChange={(e) => set({ ...d, description: e.target.value })} />
          <input className={inputCls} placeholder="Technologies (comma-separated)" value={(d.technologies ?? []).join(", ")} onChange={(e) => set({ ...d, technologies: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} />
        </div>
      )}
      makeNew={() => ({ technologies: [] })}
      save={async (draft, id) => {
        if (id) {
          await api.update("projects", id, draft, "project");
          onChange(items.map((i) => (i.id === id ? ({ ...i, ...draft } as Project) : i)));
        } else {
          const created = await api.create("projects", draft, "project");
          onChange([...items, created as Project]);
        }
      }}
      remove={async (id) => {
        await api.remove("projects", id);
        onChange(items.filter((i) => i.id !== id));
      }}
    />
  );
}

/* ---------------- Skills ---------------- */

function SkillsSection({ items, onChange }: SectionProps<Skill>) {
  return (
    <CardList<Skill>
      items={items}
      titleOf={(s) => s.name}
      render={(s) => [s.category, s.proficiency, s.years != null ? `${s.years}y` : null].filter(Boolean).join(" · ") || "—"}
      renderEdit={(d, set) => (
        <div className="grid grid-cols-2 gap-3">
          <input className={inputCls} placeholder="Skill" value={d.name ?? ""} onChange={(e) => set({ ...d, name: e.target.value })} />
          <input className={inputCls} placeholder="Category" value={d.category ?? ""} onChange={(e) => set({ ...d, category: e.target.value })} />
          <input className={inputCls} placeholder="Proficiency (beginner/intermediate/advanced/expert)" value={d.proficiency ?? ""} onChange={(e) => set({ ...d, proficiency: e.target.value })} />
          <input className={inputCls} placeholder="Years" value={d.years ?? ""} onChange={(e) => set({ ...d, years: Number(e.target.value) || null })} />
        </div>
      )}
      makeNew={() => ({})}
      save={async (draft, id) => {
        if (id) {
          await api.update("skills", id, draft, "skill");
          onChange(items.map((i) => (i.id === id ? ({ ...i, ...draft } as Skill) : i)));
        } else {
          const created = await api.create("skills", draft, "skill");
          onChange([...items, created as Skill]);
        }
      }}
      remove={async (id) => {
        await api.remove("skills", id);
        onChange(items.filter((i) => i.id !== id));
      }}
    />
  );
}

/* ---------------- Evidence Bank ---------------- */

function EvidenceSection({ items, onChange }: SectionProps<Evidence>) {
  return (
    <CardList<Evidence>
      items={items}
      titleOf={(e) => `${e.skill}${e.verified ? "  ✓" : ""}`}
      render={(e) => (
        <div>
          {e.evidence}
          <div className="mt-1.5 flex gap-2 flex-wrap text-[10px] text-slate-500">
            {e.context && <span>ctx: {e.context}</span>}
            {e.project && <span>project: {e.project}</span>}
            <span>confidence: {e.confidence}%</span>
            {e.restrictions && <span className="text-neon-amber">⚠ {e.restrictions}</span>}
          </div>
        </div>
      )}
      renderEdit={(d, set) => (
        <div className="space-y-3">
          <input className={inputCls} placeholder="Skill (e.g. RAG)" value={d.skill ?? ""} onChange={(e) => set({ ...d, skill: e.target.value })} />
          <textarea className={inputCls} rows={3} placeholder="Evidence — what you actually did" value={d.evidence ?? ""} onChange={(e) => set({ ...d, evidence: e.target.value })} />
          <div className="grid grid-cols-2 gap-3">
            <input className={inputCls} placeholder="Context / employer" value={d.context ?? ""} onChange={(e) => set({ ...d, context: e.target.value })} />
            <input className={inputCls} placeholder="Project" value={d.project ?? ""} onChange={(e) => set({ ...d, project: e.target.value })} />
            <input className={inputCls} placeholder="Proficiency" value={d.proficiency ?? ""} onChange={(e) => set({ ...d, proficiency: e.target.value })} />
            <input className={inputCls} placeholder="Keywords (comma-separated)" value={(d.keywords ?? []).join(", ")} onChange={(e) => set({ ...d, keywords: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} />
          </div>
          <input className={inputCls} placeholder="Restrictions (what can't be shared publicly)" value={d.restrictions ?? ""} onChange={(e) => set({ ...d, restrictions: e.target.value })} />
          <label className="flex items-center gap-2 text-xs text-slate-400">
            <input type="checkbox" checked={d.verified ?? false} onChange={(e) => set({ ...d, verified: e.target.checked })} /> Verified
          </label>
        </div>
      )}
      makeNew={() => ({ confidence: 100, verified: false, keywords: [] })}
      save={async (draft, id) => {
        if (id) {
          await api.update("evidence", id, draft, "evidence");
          onChange(items.map((i) => (i.id === id ? ({ ...i, ...draft } as Evidence) : i)));
        } else {
          const created = await api.create("evidence", draft, "evidence");
          onChange([...items, created as Evidence]);
        }
      }}
      remove={async (id) => {
        await api.remove("evidence", id);
        onChange(items.filter((i) => i.id !== id));
      }}
    />
  );
}

/* ---------------- Preferences ---------------- */

function PreferencesSection({ items, onChange }: SectionProps<Preference>) {
  return (
    <CardList<Preference>
      items={items}
      titleOf={(p) => `${p.category}: ${p.key}`}
      render={(p) => JSON.stringify(p.value)}
      renderEdit={(d, set) => (
        <div className="grid grid-cols-2 gap-3">
          <input className={inputCls} placeholder="Category (avoid_roles, industries, companies, style)" value={d.category ?? ""} onChange={(e) => set({ ...d, category: e.target.value })} />
          <input className={inputCls} placeholder="Key" value={d.key ?? ""} onChange={(e) => set({ ...d, key: e.target.value })} />
          <input className={`${inputCls} col-span-2`} placeholder="Value (JSON)" value={JSON.stringify(d.value ?? {})} onChange={(e) => { try { set({ ...d, value: JSON.parse(e.target.value) }); } catch { /* keep typing */ } }} />
        </div>
      )}
      makeNew={() => ({ source: "user", value: {} })}
      save={async (draft, id) => {
        if (id) {
          await api.update("preferences", id, draft, "preference");
          onChange(items.map((i) => (i.id === id ? ({ ...i, ...draft } as Preference) : i)));
        } else {
          const created = await api.create("preferences", draft, "preference");
          onChange([...items, created as Preference]);
        }
      }}
      remove={async (id) => {
        await api.remove("preferences", id);
        onChange(items.filter((i) => i.id !== id));
      }}
    />
  );
}

/* ---------------- Answer Bank ---------------- */

function AnswersSection({ items, onChange }: SectionProps<AnswerBankItem>) {
  return (
    <CardList<AnswerBankItem>
      items={items}
      titleOf={(a) => a.question}
      render={(a) => (
        <div>
          {a.answer}
          <div className="mt-1 text-[10px] text-slate-500">{a.answer_type} · confidence {a.confidence}%{a.verified ? " · ✓ verified" : ""}</div>
        </div>
      )}
      renderEdit={(d, set) => (
        <div className="space-y-3">
          <input className={inputCls} placeholder="Question (e.g. Are you authorized to work in India?)" value={d.question ?? ""} onChange={(e) => set({ ...d, question: e.target.value })} />
          <textarea className={inputCls} rows={3} placeholder="Verified answer" value={d.answer ?? ""} onChange={(e) => set({ ...d, answer: e.target.value })} />
          <div className="grid grid-cols-2 gap-3">
            <input className={inputCls} placeholder="Type (short/long)" value={d.answer_type ?? "short"} onChange={(e) => set({ ...d, answer_type: e.target.value })} />
            <input className={inputCls} placeholder="Source" value={d.source ?? ""} onChange={(e) => set({ ...d, source: e.target.value })} />
          </div>
        </div>
      )}
      makeNew={() => ({ answer_type: "short", confidence: 100, verified: true })}
      save={async (draft, id) => {
        if (id) {
          await api.update("answers", id, draft, "answer");
          onChange(items.map((i) => (i.id === id ? ({ ...i, ...draft } as AnswerBankItem) : i)));
        } else {
          const created = await api.create("answers", draft, "answer");
          onChange([...items, created as AnswerBankItem]);
        }
      }}
      remove={async (id) => {
        await api.remove("answers", id);
        onChange(items.filter((i) => i.id !== id));
      }}
    />
  );
}

export interface User {
  user_id: number;
  username: string;
  full_name?: string | null;
}

const TOKEN_KEY = "careeros_token";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

export interface AuthResponse {
  token: string;
  username: string;
  full_name: string | null;
  user_id: number;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers as Record<string, string> | undefined),
  };
  let res: Response;
  try {
    res = await fetch(path, { ...options, headers });
  } catch {
    // API process down — connection refused
    throw new Error("CareerOS API is unreachable — run `make dev` to start it");
  }
  if (res.status === 401) {
    clearToken();
    window.dispatchEvent(new Event("careeros:unauthorized"));
    throw new Error("Not authenticated");
  }
  if (!res.ok) {
    const detail = await res.text().then((t) => { try { return JSON.parse(t); } catch { return {}; } }).catch(() => ({}));
    throw new Error((detail as { detail?: string }).detail ?? `API ${res.status}`);
  }
  const text = await res.text();
  if (!text) throw new Error(`API ${res.status}: empty response`);
  try {
    return JSON.parse(text) as T;
  } catch {
    throw new Error("API returned invalid data");
  }
}

export const api = {
  // auth
  register: (username: string, password: string, fullName?: string) =>
    fetch("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password, full_name: fullName || null }),
    })
      .catch(() => Promise.reject(new Error("CareerOS API is unreachable — run `make dev` to start it")))
      .then((r) => {
        if (!r.ok) return r.json().then((d) => Promise.reject(new Error(d.detail ?? `API ${r.status}`)));
        return r.json() as Promise<AuthResponse>;
      }),
  login: (username: string, password: string) =>
    fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    })
      .catch(() => Promise.reject(new Error("CareerOS API is unreachable — run `make dev` to start it")))
      .then((r) => {
        if (!r.ok) return r.json().then((d) => Promise.reject(new Error(d.detail ?? `API ${r.status}`)));
        return r.json() as Promise<AuthResponse>;
      }),
  me: () => request<User>("/api/auth/me"),

  // health / summary / tools (public)
  health: () => fetch("/api/health").then((r) => r.json() as Promise<import("./types").Health>),
  summary: () => fetch("/api/summary").then((r) => r.json() as Promise<import("./types").Summary>),
  tools: () => fetch("/api/tools").then((r) => r.json() as Promise<{ tools: import("./types").ToolInfo[] }>),

  // chat (auth)
  chat: (message: string, conversationId: string) =>
    request<{ reply: string; card: import("./chatTypes").ChatCard | null; intent: string | null; llm: string; trace_id: string }>(`/api/chat`, {
      method: "POST",
      body: JSON.stringify({ message, conversation_id: conversationId }),
    }),
  getRun: (runId: number) =>
    request<{ run: { id: number; status: string; output: { message?: string } | null; error: string | null }; events: unknown[] }>(
      `/api/agent/runs/${runId}`
    ),
  getResumeVersion: (versionId: number) =>
    request<{ version: { id: number; label: string; ats_score: number | null; content: import("./types").TailoredContent } }>(`/api/resumes/${versionId}`),
  getResumeDiff: (versionId: number) =>
    request<{ diff: { changes: Record<string, unknown>[] } }>(`/api/resumes/${versionId}/diff`),

  // applications (auth)
  prepareApplication: (jobId: number, force = false) =>
    request<{ application_id: number; status: string; needs_input?: number; total_questions?: number; message: string; already_prepared?: boolean }>(
      `/api/applications/prepare`, { method: "POST", body: JSON.stringify({ job_id: jobId, force }) }
    ),
  listApplications: (status?: string) =>
    request<{ applications: import("./types").ApplicationItem[] }>(`/api/applications${status ? `?status=${status}` : ""}`),
  getApplication: (id: number) =>
    request<{
      application: import("./types").ApplicationItem;
      answers: import("./types").ApplicationAnswerItem[];
      needs_input: number;
    }>(`/api/applications/${id}`),
  answerQuestion: (applicationId: number, question: string, answer: string, saveToBank = true) =>
    request<{ answered: string; saved_to_bank: boolean }>(`/api/applications/${applicationId}/answer`, {
      method: "POST",
      body: JSON.stringify({ question, answer, save_to_bank: saveToBank }),
    }),
  approveApplication: (applicationId: number, approve = true) =>
    request<{ application_id: number; status: string }>(`/api/applications/${applicationId}/approve`, {
      method: "POST",
      body: JSON.stringify({ approve }),
    }),
  markApplied: (applicationId: number, applied = true) =>
    request<{ application_id: number; status: string; followup_next_at?: string | null; application_url?: string | null }>(
      `/api/applications/${applicationId}/mark-applied`, { method: "POST", body: JSON.stringify({ applied }) }
    ),

  // jobs (auth)
  jobsFeed: (queryString: string) =>
    request<import("./jobTypes").JobsFeed>(`/api/jobs?${queryString}`),
  jobsSummary: () => request<import("./jobTypes").JobsSummary>("/api/jobs/summary"),
  discoverJobs: () =>
    request<{ stats: import("./jobTypes").DiscoveryStats }>("/api/jobs/discover", {
      method: "POST",
      body: JSON.stringify({}),
    }),
  enrichJob: (jobId: number, force = false) =>
    request<import("./jobTypes").EnrichResult>(`/api/intelligence/jobs/${jobId}/enrich?force=${force}`, {
      method: "POST",
    }),
  getScore: (jobId: number) =>
    request<{ score: import("./jobTypes").FitScore | null }>(`/api/intelligence/jobs/${jobId}/score`),
  getAnalysis: (jobId: number) =>
    request<{ analysis: import("./jobTypes").JDAnalysisData | null }>(`/api/intelligence/jobs/${jobId}/analysis`),
  getExplanation: (jobId: number) =>
    request<{ explanation: { score: FitScore | null; role_summary?: string | null; hidden_priorities?: string[]; reason?: string | null } }>(
      `/api/intelligence/jobs/${jobId}/explain`
    ),

  // career brain (auth)
  getProfile: () => request<{ profile: import("./types").CandidateProfile | null }>("/api/career/profile"),
  putProfile: (p: import("./types").CandidateProfileInput) =>
    request<{ profile: import("./types").CandidateProfile }>("/api/career/profile", {
      method: "PUT",
      body: JSON.stringify(p),
    }),
  list: <T>(resource: string) => request<{ [k: string]: T[] }>(`/api/career/${resource}`),
  create: <T>(resource: string, body: unknown, singular: string) =>
    request<{ [k: string]: T }>(`/api/career/${resource}`, { method: "POST", body: JSON.stringify(body) }).then(
      (r) => r[singular] as T
    ),
  update: <T>(resource: string, id: number, body: unknown, singular: string) =>
    request<{ [k: string]: T }>(`/api/career/${resource}/${id}`, { method: "PUT", body: JSON.stringify(body) }).then(
      (r) => r[singular] as T
    ),
  remove: (resource: string, id: number) =>
    request<{ deleted: number }>(`/api/career/${resource}/${id}`, { method: "DELETE" }),

  // resume import (auth)
  uploadResume: (file: File) => {
    const token = getToken();
    const form = new FormData();
    form.append("file", file);
    return fetch("/api/resume/upload", {
      method: "POST",
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: form,
    }).then((r) => {
      if (!r.ok) return r.json().then((d) => Promise.reject(new Error(d.detail ?? `API ${r.status}`)));
      return r.json() as Promise<import("./types").ImportDraftsResponse>;
    });
  },
  commitDrafts: (drafts: import("./types").CommitDrafts) =>
    request<{ committed: Record<string, number> }>("/api/resume/commit", {
      method: "POST",
      body: JSON.stringify(drafts),
    }),

  // resume tailoring (auth)
  tailorResume: (jobId: number, force = false) =>
    request<{
      version: { id: number; label: string; ats_score: number; file_path: string; content: import("./types").TailoredContent; evidence_used: number[] };
      diff: { changes: Record<string, unknown>[] };
      message: string;
    }>(`/api/resumes/tailor/${jobId}`, { method: "POST", body: JSON.stringify({ force }) }),
  listResumeVersions: () =>
    request<{ versions: { id: number; label: string; job_id: number | null; ats_score: number | null; file_path: string | null; created_at: string }[] }>(`/api/resumes`),
  coverNote: (jobId: number, tone = "confident", force = false) =>
    request<{ cover_note: { id: number; content: string; tone: string } }>(`/api/resumes/cover-note/${jobId}`, {
      method: "POST",
      body: JSON.stringify({ tone, force }),
    }),
};

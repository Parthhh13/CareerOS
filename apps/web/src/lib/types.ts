export interface Health {
  status: string;
  env: string;
  llm_configured: boolean;
  llm_endpoint: string;
}

export interface Summary {
  jobs: { new: number; strong: number; applications: number };
  applications: { active: number; interviews: number };
  interviews: { upcoming: number };
  resume: { versions: number };
}

export interface ToolInfo {
  name: string;
  description: string;
  permission: string;
}

export interface CandidateProfile {
  id: number;
  name: string;
  current_role: string | null;
  profile: {
    target_roles?: string[];
    target_locations?: string[];
    salary_min?: number;
    salary_preferred?: number;
    salary_stretch?: number;
    notice_period?: string;
    work_mode?: string;
    [k: string]: unknown;
  };
}

export interface CandidateProfileInput {
  name: string;
  current_role: string | null;
  profile: CandidateProfile["profile"];
}

export interface Experience {
  id: number;
  employer: string;
  title: string;
  location?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  is_current: boolean;
  summary?: string | null;
}

export interface Project {
  id: number;
  name: string;
  description?: string | null;
  role?: string | null;
  technologies?: string[];
}

export interface Skill {
  id: number;
  name: string;
  category?: string | null;
  proficiency?: string | null;
  years?: number | null;
}

export interface Evidence {
  id: number;
  skill: string;
  evidence: string;
  project?: string | null;
  context?: string | null;
  proficiency?: string | null;
  keywords?: string[];
  source?: string | null;
  restrictions?: string | null;
  confidence: number;
  verified: boolean;
}

export interface Certification {
  id: number;
  name: string;
  issuer?: string | null;
  issue_date?: string | null;
}

export interface Education {
  id: number;
  institution: string;
  degree: string;
  field?: string | null;
  start_year?: string | null;
  end_year?: string | null;
}

export interface AnswerBankItem {
  id: number;
  question: string;
  answer: string;
  answer_type: string;
  confidence: number;
  verified: boolean;
}

export interface Preference {
  id: number;
  category: string;
  key: string;
  value: Record<string, unknown>;
  source: string;
}

export interface ImportDraftsResponse {
  drafts: {
    candidate?: { name: string; current_role?: string | null };
    experience?: Partial<Experience>[];
    projects?: Partial<Project>[];
    skills?: Partial<Skill>[];
    certifications?: Partial<Certification>[];
    education?: Partial<Education>[];
    evidence?: Partial<Evidence>[];
    master_resume_path?: string;
  };
  message: string;
}

export interface CommitDrafts {
  candidate?: Record<string, unknown> | null;
  experience?: Record<string, unknown>[];
  projects?: Record<string, unknown>[];
  skills?: Record<string, unknown>[];
  certifications?: Record<string, unknown>[];
  education?: Record<string, unknown>[];
  evidence?: Record<string, unknown>[];
}

export interface TailoredContent {
  summary?: string;
  skills?: Record<string, string[]>;
  experience?: { employer: string; title: string; dates: string; location?: string | null; bullets: string[] }[];
  projects?: { name: string; tech?: string[]; bullets: string[] }[];
  certifications?: string[];
  education?: { institution: string; degree: string; field?: string | null; years?: string }[];
  changes?: { section: string; what?: string }[];
}

export interface ApplicationItem {
  id: number;
  job_id: number;
  company: string;
  title: string;
  status: string;
  application_url?: string | null;
  resume_version_id?: number | null;
  applied_at?: string | null;
  followup_next_at?: string | null;
  notes?: string | null;
  updated_at: string;
}

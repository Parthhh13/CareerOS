export interface Job {
  id: number;
  company: string;
  title: string;
  title_normalized?: string;
  location?: string | null;
  location_normalized?: string | null;
  is_remote: boolean;
  salary_min?: number | null;
  salary_max?: number | null;
  salary_currency?: string | null;
  employment?: string | null;
  skills?: string[];
  application_url?: string | null;
  posted_at?: string | null;
  applicants_count?: number | null;
  status: string;
  ai_relevant?: boolean;
  yoe_required?: number | null;
  description?: string | null;
  first_discovered_at: string;
  last_seen_at: string;
  sources?: { source: string; url?: string | null; source_job_id?: string | null }[];
}

export interface JobsFeed {
  jobs: Job[];
  total: number;
  page: number;
  page_size: number;
}

export interface DiscoveryStats {
  companies_scanned: number;
  sources_fetched: number;
  jobs_found: number;
  duplicates_merged: number;
  new_jobs: number;
  inaccessible: number;
  errors: { company: string; error: string }[];
}

export interface JobsSummary {
  jobs: { total: number; new: number };
  by_status: Record<string, number>;
}

export interface JobDetail {
  job: Job;
}

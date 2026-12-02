export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
  traceId?: string;
  card?: ChatCard | null;
  intent?: string | null;
}

export interface ChatCard {
  type: "job_list" | "run_started";
  jobs?: {
    job_id: number;
    title: string;
    company: string;
    location?: string | null;
    score?: number | null;
    application_url?: string | null;
  }[];
  run_id?: number;
  run_type?: string;
}

export interface Health {
  status: string;
  env: string;
  llm_configured: boolean;
  llm_endpoint: string;
}
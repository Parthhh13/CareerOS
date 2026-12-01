export interface Summary {
  jobs: { new: number; strong: number; applications: number };
  applications: { active: number; interviews: number };
  interviews: { upcoming: number };
  resume: { versions: number };
}

export interface Health {
  status: string;
  env: string;
  llm_configured: boolean;
  llm_endpoint: string;
}

export interface ToolInfo {
  name: string;
  description: string;
  permission: string;
}

export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
  traceId?: string;
}

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) throw new Error(`API ${res.status}`);
  return res.json() as Promise<T>;
}

export const api = {
  health: () => fetch("/api/health").then((r) => json<Health>(r)),
  summary: () => fetch("/api/summary").then((r) => json<Summary>(r)),
  tools: () => fetch("/api/tools").then((r) => json<{ tools: ToolInfo[] }>(r)),
  chat: (message: string, conversationId: string) =>
    fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, conversation_id: conversationId }),
    }).then((r) => json<{ reply: string; llm: string; trace_id: string }>(r)),
};

import { useState, type FormEvent } from "react";
import { useAuth } from "../lib/auth";

export default function LoginScreen() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "login") await login(username, password);
      else await register(username, password, fullName || undefined);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="h-full flex items-center justify-center bg-ink-950">
      <div className="w-full max-w-sm">
        <div className="text-center mb-8">
          <div className="text-3xl font-semibold tracking-wide text-white">
            CAREER<span className="text-neon-cyan">OS</span>
          </div>
          <div className="text-xs text-slate-500 mt-1">Personal AI Career Operating System</div>
        </div>
        <form
          onSubmit={submit}
          className="bg-ink-900 border border-ink-700 rounded-2xl p-6 space-y-4 shadow-2xl shadow-black/50"
        >
          <div className="flex rounded-lg bg-ink-850 p-1 text-sm">
            {(["login", "register"] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => {
                  setMode(m);
                  setError(null);
                }}
                className={`flex-1 py-2 rounded-md capitalize transition-colors ${
                  mode === m ? "bg-ink-700 text-white" : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {m === "login" ? "Sign in" : "Create account"}
              </button>
            ))}
          </div>
          {mode === "register" && (
            <input
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Full name"
              className="w-full bg-ink-850 border border-ink-600 rounded-lg px-4 py-3 text-sm outline-none focus:border-neon-cyan/60"
            />
          )}
          <input
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="Username"
            autoFocus
            className="w-full bg-ink-850 border border-ink-600 rounded-lg px-4 py-3 text-sm outline-none focus:border-neon-cyan/60"
          />
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password"
            className="w-full bg-ink-850 border border-ink-600 rounded-lg px-4 py-3 text-sm outline-none focus:border-neon-cyan/60"
          />
          {error && <div className="text-xs text-neon-red bg-neon-red/10 border border-neon-red/30 rounded-lg px-3 py-2">{error}</div>}
          <button
            type="submit"
            disabled={busy || !username || !password}
            className="w-full py-3 rounded-lg bg-neon-cyan/20 border border-neon-cyan/40 text-neon-cyan text-sm font-medium hover:bg-neon-cyan/30 disabled:opacity-40"
          >
            {busy ? "…" : mode === "login" ? "Sign in" : "Create account"}
          </button>
        </form>
        <div className="text-center text-[11px] text-slate-600 mt-4">Local-first · Evidence-grounded · Your data stays yours</div>
      </div>
    </div>
  );
}

import { NAV_SECTIONS } from "../lib/nav";

interface Props {
  active: string;
  onNavigate: (id: string) => void;
  username: string;
  onLogout: () => void;
}

export default function Sidebar({ active, onNavigate, username, onLogout }: Props) {
  return (
    <aside className="w-60 shrink-0 border-r border-ink-700 bg-ink-900/60 flex flex-col">
      <div className="px-5 py-5 border-b border-ink-700">
        <div className="text-lg font-semibold tracking-wide text-white">
          CAREER<span className="text-neon-cyan">OS</span>
        </div>
        <div className="text-[11px] text-slate-500 mt-0.5">Personal AI Career Manager</div>
      </div>
      <nav className="flex-1 overflow-y-auto py-3">
        {NAV_SECTIONS.map((item) => (
          <button
            key={item.id}
            onClick={() => onNavigate(item.id)}
            className={`w-full text-left px-5 py-2.5 text-sm transition-colors ${
              active === item.id
                ? "bg-ink-800 text-white border-l-2 border-neon-cyan"
                : "text-slate-400 hover:text-slate-200 hover:bg-ink-850 border-l-2 border-transparent"
            }`}
          >
            <div className="font-medium">{item.label}</div>
            {item.counts && (
              <div className="flex gap-4 mt-1.5">
                {item.counts.map((c) => (
                  <div key={c.label} className="flex items-baseline gap-1">
                    <span
                      className={`text-base font-semibold ${
                        c.tone === "cyan"
                          ? "text-neon-cyan"
                          : c.tone === "green"
                            ? "text-neon-green"
                            : c.tone === "amber"
                              ? "text-neon-amber"
                              : "text-neon-violet"
                      }`}
                    >
                      {c.value}
                    </span>
                    <span className="text-[11px] text-slate-500">{c.label}</span>
                  </div>
                ))}
              </div>
            )}
          </button>
        ))}
      </nav>
      <div className="px-5 py-4 border-t border-ink-700">
        <div className="flex items-center justify-between">
          <div className="text-[11px] text-slate-400 truncate">{username}</div>
          <button
            onClick={onLogout}
            className="text-[11px] text-slate-500 hover:text-neon-cyan transition-colors"
          >
            Sign out
          </button>
        </div>
        <div className="text-[10px] text-slate-600 mt-1">Local-first · Evidence-grounded</div>
      </div>
    </aside>
  );
}

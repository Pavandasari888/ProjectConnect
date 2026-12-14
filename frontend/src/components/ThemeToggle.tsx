import { Monitor, Moon, Sun } from "lucide-react";
import { ThemeMode, useTheme } from "../context/ThemeContext";

const OPTIONS: Array<{ value: ThemeMode; label: string; icon: typeof Sun }> = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
  { value: "system", label: "System", icon: Monitor },
];

export function ThemeToggle({ compact = false }: { compact?: boolean }) {
  const { theme, resolvedTheme, setTheme } = useTheme();

  if (compact) {
    return (
      <div
        className="inline-flex items-center rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 p-0.5"
        role="group"
        aria-label="Theme selection"
      >
        {OPTIONS.map((opt) => {
          const Icon = opt.icon;
          const active = theme === opt.value;
          return (
            <button
              key={opt.value}
              type="button"
              onClick={() => void setTheme(opt.value)}
              title={`${opt.label} Mode${opt.value === "system" ? ` (Currently ${resolvedTheme})` : ""}`}
              aria-pressed={active}
              className={`inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium transition-colors ${
                active
                  ? "bg-white dark:bg-slate-700 text-navy-900 dark:text-white shadow-sm"
                  : "text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">{opt.label}</span>
            </button>
          );
        })}
      </div>
    );
  }

  return (
    <div className="space-y-2">
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3" role="group" aria-label="Theme selection">
        {OPTIONS.map((opt) => {
          const Icon = opt.icon;
          const active = theme === opt.value;
          return (
            <button
              key={opt.value}
              type="button"
              onClick={() => void setTheme(opt.value)}
              aria-pressed={active}
              className={`flex items-center gap-3 rounded-xl border p-3.5 text-left transition-all ${
                active
                  ? "border-navy-600 bg-navy-50/70 dark:border-blue-400 dark:bg-blue-950/40 ring-1 ring-navy-600/20 dark:ring-blue-400/30"
                  : "border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 hover:border-slate-300 dark:hover:border-slate-600"
              }`}
            >
              <div
                className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${
                  active
                    ? "bg-navy-800 text-white dark:bg-blue-500 dark:text-slate-950"
                    : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"
                }`}
              >
                <Icon className="h-4 w-4" />
              </div>
              <div className="min-w-0">
                <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  {opt.label} Mode
                </p>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  {opt.value === "system"
                    ? `Follows OS (${resolvedTheme})`
                    : opt.value === "dark"
                      ? "Slate & charcoal theme"
                      : "Bright daylight theme"}
                </p>
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}

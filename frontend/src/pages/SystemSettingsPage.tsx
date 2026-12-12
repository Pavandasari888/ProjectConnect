import React, { useEffect, useState } from "react";
import { Settings } from "lucide-react";
import { apiRequest } from "../api/client";

interface SystemSettingItem {
  id: number;
  key: string;
  value: string;
  description: string | null;
}

export function SystemSettingsPage() {
  const [settings, setSettings] = useState<SystemSettingItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [newKey, setNewKey] = useState("");
  const [newVal, setNewVal] = useState("");
  const [newDesc, setNewDesc] = useState("");

  const load = async () => {
    setLoading(true);
    try {
      const items = await apiRequest<SystemSettingItem[]>("/system/settings");
      setSettings(items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load system settings");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleSave = async (key: string, value: string, description?: string | null) => {
    setError("");
    setMsg("");
    try {
      await apiRequest(`/system/settings/${encodeURIComponent(key)}`, {
        method: "PUT",
        body: JSON.stringify({ value, description }),
      });
      setMsg(`Saved setting '${key}'.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save setting");
    }
  };

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newKey.trim()) return;
    await handleSave(newKey, newVal, newDesc || null);
    setNewKey("");
    setNewVal("");
    setNewDesc("");
  };

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2">
          <Settings className="h-6 w-6 text-navy-700" /> System Settings
        </h1>
        <p className="text-sm text-slate-500">Global platform configuration managed by Super Admin.</p>
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}
      {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{msg}</div>}

      <div className="card p-5 space-y-4">
        {loading ? (
          <p className="text-sm text-slate-500">Loading settings...</p>
        ) : (
          settings.map((s) => (
            <div key={s.key} className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-3 last:border-b-0">
              <div>
                <div className="font-mono text-xs font-bold text-navy-800">{s.key}</div>
                {s.description && <div className="text-xs text-slate-500">{s.description}</div>}
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  defaultValue={s.value}
                  id={`setting-${s.key}`}
                  className="input-field sm:w-64"
                />
                <button
                  onClick={() => {
                    const el = document.getElementById(`setting-${s.key}`) as HTMLInputElement | null;
                    if (el) handleSave(s.key, el.value, s.description);
                  }}
                  className="btn-secondary text-xs"
                >
                  Save
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      <div className="card p-5">
        <h2 className="text-sm font-bold text-slate-900 mb-3">Add Configuration Key</h2>
        <form onSubmit={handleAdd} className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <input type="text" required placeholder="Setting key" value={newKey} onChange={(e) => setNewKey(e.target.value)} className="input-field" />
          <input type="text" required placeholder="Value" value={newVal} onChange={(e) => setNewVal(e.target.value)} className="input-field" />
          <div className="flex gap-2">
            <input type="text" placeholder="Description" value={newDesc} onChange={(e) => setNewDesc(e.target.value)} className="input-field" />
            <button type="submit" className="btn-primary whitespace-nowrap">Add</button>
          </div>
        </form>
      </div>
    </div>
  );
}

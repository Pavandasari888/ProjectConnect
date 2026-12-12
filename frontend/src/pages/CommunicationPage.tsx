import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { MessageSquare, Send } from "lucide-react";
import { apiRequest } from "../api/client";
import type { CommentItem, Project } from "../types";

export function CommunicationPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedPid, setSelectedPid] = useState("");
  const [comments, setComments] = useState<CommentItem[]>([]);
  const [body, setBody] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadComments = async (pid: string) => {
    if (!pid) return;
    setLoading(true);
    try {
      const list = await apiRequest<CommentItem[]>(`/projects/${pid}/comments`);
      setComments(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load project messages");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    apiRequest<Project[]>("/projects")
      .then((list) => {
        setProjects(list);
        if (list[0]) {
          const pid = String(list[0].id);
          setSelectedPid(pid);
          loadComments(pid);
        } else {
          setLoading(false);
        }
      })
      .catch(() => setLoading(false));
  }, []);

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedPid || !body.trim()) return;
    try {
      const added = await apiRequest<CommentItem>(`/projects/${selectedPid}/comments`, {
        method: "POST",
        body: JSON.stringify({ body }),
      });
      setComments((prev) => [...prev, added]);
      setBody("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to post message");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Project Communication</h1>
          <p className="text-sm text-slate-500">
            Centralized cross-department coordination within your assigned projects.
          </p>
        </div>
        <div className="flex gap-2">
          <select
            value={selectedPid}
            onChange={(e) => {
              setSelectedPid(e.target.value);
              loadComments(e.target.value);
            }}
            className="input-field sm:w-72"
          >
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.project_code} — {p.name}
              </option>
            ))}
          </select>
          <Link to="/customer-inputs" className="btn-secondary whitespace-nowrap text-xs">
            Customer Inputs
          </Link>
        </div>
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}

      <div className="card p-5 space-y-4">
        <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
          <MessageSquare className="h-4 w-4 text-navy-700" /> Project Channel
        </h2>

        {loading ? (
          <p className="text-sm text-slate-500">Loading messages...</p>
        ) : comments.length === 0 ? (
          <p className="text-sm text-slate-500">No messages on this project yet.</p>
        ) : (
          <div className="space-y-3 max-h-[28rem] overflow-y-auto">
            {comments.map((c) => (
              <div key={c.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-900">
                    {c.author_name}{" "}
                    <span className="font-medium text-navy-700">
                      ({c.department_name || c.author_role})
                    </span>
                  </span>
                  <span className="text-[11px] text-slate-400">
                    {new Date(c.created_at).toLocaleString()}
                  </span>
                </div>
                <p className="mt-1.5 text-sm text-slate-800">{c.body}</p>
              </div>
            ))}
          </div>
        )}

        <form onSubmit={handleSend} className="flex gap-2 border-t border-slate-200 pt-4">
          <input
            type="text"
            value={body}
            onChange={(e) => setBody(e.target.value)}
            placeholder="Write a cross-department technical note or handover message..."
            className="input-field"
          />
          <button type="submit" className="btn-primary whitespace-nowrap">
            <Send className="h-4 w-4" /> Send
          </button>
        </form>
      </div>
    </div>
  );
}

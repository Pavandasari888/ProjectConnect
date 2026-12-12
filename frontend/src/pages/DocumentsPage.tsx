import React, { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { FileText, Upload, Search, Eye, Lock } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { DEPARTMENT_DOC_CATEGORIES, DOCUMENT_CARD_STATUS_OPTIONS, type Department, type DocumentItem, type Project } from "../types";
import { StatusBadge } from "../components/StatusBadge";
import { Modal } from "../components/Modal";

const ALL_CATEGORIES = Array.from(new Set(Object.values(DEPARTMENT_DOC_CATEGORIES).flat()));
const DOC_STATUSES = Array.from(new Set([...DOCUMENT_CARD_STATUS_OPTIONS, "Draft", "Submitted for Review", "Revision Required", "Rejected"]));

export function DocumentsPage() {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const canUpload = Boolean(user?.department_id) && user?.role !== "super_admin";

  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);

  const [projectFilter, setProjectFilter] = useState(searchParams.get("project_id") || "");
  const [deptFilter, setDeptFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const myCategories =
    (user?.department_code && DEPARTMENT_DOC_CATEGORIES[user.department_code]) || ALL_CATEGORIES;

  const [uploadOpen, setUploadOpen] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [form, setForm] = useState({
    project_id: "",
    document_number: "",
    title: "",
    category: myCategories[0],
    description: "",
    revision_number: "A",
    change_description: "Initial submission",
    is_confidential: false,
    shared_with_all_project_depts: true,
  });

  const loadDocs = async () => {
    if (!projectFilter) {
      setDocs([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams();
      qs.set("project_id", projectFilter);
      if (deptFilter) qs.set("department_id", deptFilter);
      if (categoryFilter) qs.set("category", categoryFilter);
      if (statusFilter) qs.set("status", statusFilter);
      if (search.trim()) qs.set("search", search.trim());
      const data = await apiRequest<DocumentItem[]>(`/documents?${qs.toString()}`);
      setDocs(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load documents");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDocs();
  }, [projectFilter, deptFilter, categoryFilter, statusFilter]);

  useEffect(() => {
    Promise.all([apiRequest<Project[]>("/projects"), apiRequest<Department[]>("/departments")])
      .then(([p, d]) => {
        setProjects(p);
        setDepartments(d);
        if (!projectFilter && p.length > 0) {
          setProjectFilter(String(p[0].id));
        }
      })
      .catch(() => {});
  }, []);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file || !user?.department_id) {
      setError("Please select a file.");
      return;
    }
    if (form.change_description.trim().length < 3) {
      setError("A mandatory comment (at least 3 characters) is required when uploading a document.");
      return;
    }
    setError("");
    try {
      const fd = new FormData();
      fd.append("project_id", form.project_id);
      fd.append("department_id", String(user.department_id));
      fd.append("document_number", form.document_number);
      fd.append("title", form.title);
      fd.append("category", form.category);
      if (form.description) fd.append("description", form.description);
      fd.append("revision_number", form.revision_number);
      fd.append("change_description", form.change_description);
      fd.append("is_confidential", String(form.is_confidential));
      fd.append("shared_with_all_project_depts", String(form.shared_with_all_project_depts));
      fd.append("file", file);

      await apiRequest<DocumentItem>("/documents", { method: "POST", body: fd });
      setUploadOpen(false);
      setFile(null);
      await loadDocs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Department Document Repository</h1>
          <p className="text-sm text-slate-500">
            Organized by Project → Department → Category with immutable revisions and access permissions.
          </p>
        </div>
        {canUpload && (
          <button
            onClick={() => {
              setForm({
                project_id: projectFilter || (projects[0] ? String(projects[0].id) : ""),
                document_number: "",
                title: "",
                category: myCategories[0],
                description: "",
                revision_number: "A",
                change_description: "Initial submission",
                is_confidential: false,
                shared_with_all_project_depts: true,
              });
              setFile(null);
              setUploadOpen(true);
            }}
            className="btn-primary"
          >
            <Upload className="h-4 w-4" />
            <span>Upload {user?.department_name} Document</span>
          </button>
        )}
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}

      <div className="rounded-xl border border-[#D97706]/30 bg-[#D97706]/5 px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div>
          <span className="font-bold text-[#D97706] uppercase tracking-wide">Project-Specific Document Repository</span>
          <span className="mx-2 text-slate-300">|</span>
          <span className="font-semibold text-slate-800">
            {projects.find((p) => String(p.id) === projectFilter)
              ? `${projects.find((p) => String(p.id) === projectFilter)!.project_code} — ${projects.find((p) => String(p.id) === projectFilter)!.name}`
              : "Select an accessible project"}
          </span>
        </div>
        <span className="text-slate-500">Isolated to the selected project only</span>
      </div>

      <div className="card p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        <div className="relative">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && loadDocs()}
            placeholder="Search doc number or title..."
            className="input-field pl-9"
          />
        </div>
        <select value={projectFilter} onChange={(e) => setProjectFilter(e.target.value)} className="input-field font-semibold">
          {projects.length === 0 ? (
            <option value="">No accessible projects</option>
          ) : (
            projects.map((p) => <option key={p.id} value={p.id}>{p.project_code} — {p.name}</option>)
          )}
        </select>
        <select value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)} className="input-field">
          <option value="">All Departments</option>
          {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
        <select value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)} className="input-field">
          <option value="">All Categories</option>
          {ALL_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
        <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="input-field">
          <option value="">All Statuses</option>
          {DOC_STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3 text-left">Document No. & Title</th>
                <th className="px-4 py-3 text-left">Project & Dept</th>
                <th className="px-4 py-3 text-left">Category</th>
                <th className="px-4 py-3 text-left">Revision</th>
                <th className="px-4 py-3 text-left">Status</th>
                <th className="px-4 py-3 text-right">Open</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {loading ? (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-500">Loading documents...</td></tr>
              ) : docs.length === 0 ? (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-500">No accessible documents found.</td></tr>
              ) : (
                docs.map((d) => (
                  <tr key={d.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2">
                        <FileText className="h-4 w-4 text-navy-700 shrink-0" />
                        <span className="font-mono text-xs font-bold text-navy-800">{d.document_number}</span>
                        {d.is_confidential && (
                          <span className="inline-flex items-center gap-0.5 rounded bg-rose-50 px-1.5 py-0.5 text-[10px] font-bold text-rose-700">
                            <Lock className="h-2.5 w-2.5" /> Confidential
                          </span>
                        )}
                      </div>
                      <Link to={`/documents/${d.id}`} className="mt-0.5 block font-semibold text-slate-900 hover:text-navy-700">
                        {d.title}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-700">
                      <div className="font-semibold">{d.project_code}</div>
                      <div className="text-slate-500">{d.department_name}</div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-700">{d.category}</td>
                    <td className="px-4 py-3">
                      <span className="rounded bg-navy-100 px-2 py-0.5 text-xs font-bold text-navy-800">
                        Rev {d.current_revision_number || "-"}
                      </span>
                    </td>
                    <td className="px-4 py-3"><StatusBadge value={d.status} /></td>
                    <td className="px-4 py-3 text-right">
                      <Link to={`/documents/${d.id}`} className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-navy-700 hover:bg-navy-50">
                        <Eye className="h-3.5 w-3.5" /> Open
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <Modal open={uploadOpen} onClose={() => setUploadOpen(false)} title={`Upload Document (${user?.department_name})`} maxWidth="max-w-xl">
        <form onSubmit={handleUpload} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="label-text">Project</label>
              <select required value={form.project_id} onChange={(e) => setForm({ ...form, project_id: e.target.value })} className="input-field">
                {projects.map((p) => <option key={p.id} value={p.id}>{p.project_code} — {p.name}</option>)}
              </select>
            </div>
            <div>
              <label className="label-text">{user?.department_name} Category</label>
              <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} className="input-field">
                {myCategories.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="label-text">Document Number</label>
              <input type="text" required value={form.document_number} onChange={(e) => setForm({ ...form, document_number: e.target.value })} className="input-field" />
            </div>
            <div className="sm:col-span-2">
              <label className="label-text">Document Title</label>
              <input type="text" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="input-field" />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label-text">Initial Revision</label>
              <input type="text" required value={form.revision_number} onChange={(e) => setForm({ ...form, revision_number: e.target.value })} className="input-field" />
            </div>
            <div>
              <label className="label-text">Mandatory Upload Comment *</label>
              <input type="text" required minLength={3} placeholder="Explain this upload..." value={form.change_description} onChange={(e) => setForm({ ...form, change_description: e.target.value })} className="input-field" />
            </div>
          </div>

          <div>
            <label className="label-text">File</label>
            <input type="file" required onChange={(e) => setFile(e.target.files?.[0] || null)} className="input-field py-1.5" />
          </div>

          <div className="space-y-2 text-xs">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={form.is_confidential}
                onChange={(e) => setForm({ ...form, is_confidential: e.target.checked, shared_with_all_project_depts: !e.target.checked })}
              />
              <span>Confidential (restrict strictly to {user?.department_name} or explicit permission)</span>
            </label>
            {!form.is_confidential && (
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.shared_with_all_project_depts}
                  onChange={(e) => setForm({ ...form, shared_with_all_project_depts: e.target.checked })}
                />
                <span>Share read-only visibility with other departments involved in this project</span>
              </label>
            )}
          </div>

          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setUploadOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Upload Document</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

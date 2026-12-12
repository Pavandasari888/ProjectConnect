import React, { useEffect, useState } from "react";
import { UserPlus, Search, Power, Edit3, Trash2 } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { Department, User } from "../types";
import { StatusBadge } from "../components/StatusBadge";
import { Modal } from "../components/Modal";

export function UserManagementPage() {
  const { user: currentUser } = useAuth();
  const isSuperAdmin = currentUser?.role === "super_admin";

  const [users, setUsers] = useState<User[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [modalOpen, setModalOpen] = useState(false);
  const [editingUser, setEditingUser] = useState<User | null>(null);
  const [form, setForm] = useState({
    email: "",
    full_name: "",
    password: "",
    role: "employee",
    department_id: "",
    job_title: "",
    phone: "",
  });

  const loadData = async () => {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams();
      if (roleFilter) qs.set("role", roleFilter);
      if (search.trim()) qs.set("search", search.trim());
      const [userList, deptList] = await Promise.all([
        apiRequest<User[]>(`/users?${qs.toString()}`),
        apiRequest<Department[]>("/departments").catch(() => []),
      ]);
      setUsers(userList);
      setDepartments(deptList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load users");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [roleFilter]);

  const openCreate = () => {
    setEditingUser(null);
    setForm({
      email: "",
      full_name: "",
      password: "",
      role: isSuperAdmin ? "department_admin" : "employee",
      department_id: isSuperAdmin ? (departments[0] ? String(departments[0].id) : "") : String(currentUser?.department_id || ""),
      job_title: "",
      phone: "",
    });
    setModalOpen(true);
  };

  const openEdit = (u: User) => {
    setEditingUser(u);
    setForm({
      email: u.email,
      full_name: u.full_name,
      password: "",
      role: u.role,
      department_id: u.department_id ? String(u.department_id) : "",
      job_title: u.job_title || "",
      phone: u.phone || "",
    });
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      if (editingUser) {
        await apiRequest(`/users/${editingUser.id}`, {
          method: "PATCH",
          body: JSON.stringify({
            full_name: form.full_name,
            role: isSuperAdmin ? form.role : undefined,
            department_id: isSuperAdmin ? (form.department_id ? Number(form.department_id) : 0) : undefined,
            job_title: form.job_title,
            phone: form.phone,
            reset_password: form.password.trim() ? form.password : undefined,
          }),
        });
      } else {
        await apiRequest("/users", {
          method: "POST",
          body: JSON.stringify({
            email: form.email,
            full_name: form.full_name,
            password: form.password,
            role: isSuperAdmin ? form.role : "employee",
            department_id: form.department_id ? Number(form.department_id) : null,
            job_title: form.job_title || null,
            phone: form.phone || null,
          }),
        });
      }
      setModalOpen(false);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    }
  };

  const handleToggleActive = async (u: User) => {
    try {
      await apiRequest(`/users/${u.id}/toggle-active`, { method: "POST" });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update user status");
    }
  };

  const handleSoftDelete = async (u: User) => {
    if (!window.confirm(`Remove engineer "${u.full_name}" from active team?\n\nTheir historical documents, comments, tasks, and man-hour records will be preserved.`)) {
      return;
    }
    setError("");
    try {
      await apiRequest(`/users/${u.id}`, { method: "DELETE" });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete engineer");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            {isSuperAdmin ? "System User Management" : `${currentUser?.department_name} Team Management`}
          </h1>
          <p className="text-sm text-slate-500">
            {isSuperAdmin
              ? "Create and manage Level 0 Super Admins and Level 1 Department Admins. Level 2 Engineers are managed by their Department Managers."
              : `Create, edit, deactivate, or soft-delete Level 2 Engineers within ${currentUser?.department_name}.`}
          </p>
        </div>
        <button onClick={openCreate} className="btn-primary">
          <UserPlus className="h-4 w-4" />
          <span>{isSuperAdmin ? "Add Admin" : "Add Dept Engineer"}</span>
        </button>
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">{error}</div>}

      <div className="card p-4 flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && loadData()}
            placeholder="Search by name or email..."
            className="input-field pl-9"
          />
        </div>
        {isSuperAdmin && (
          <select value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)} className="input-field sm:w-52">
            <option value="">All Roles</option>
            <option value="super_admin">Super Admin</option>
            <option value="department_admin">Department Admin</option>
            <option value="employee">Employee</option>
          </select>
        )}
        <button onClick={loadData} className="btn-secondary">Filter</button>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3 text-left">User</th>
                <th className="px-4 py-3 text-left">Role</th>
                <th className="px-4 py-3 text-left">Department</th>
                <th className="px-4 py-3 text-left">Job Title</th>
                <th className="px-4 py-3 text-left">Status</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {loading ? (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-500">Loading users...</td></tr>
              ) : users.length === 0 ? (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-500">No users found.</td></tr>
              ) : (
                users.map((u) => (
                  <tr key={u.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-900">{u.full_name}</div>
                      <div className="text-xs text-slate-500">{u.email}</div>
                    </td>
                    <td className="px-4 py-3"><StatusBadge value={u.role} /></td>
                    <td className="px-4 py-3 text-slate-700">{u.department_name || "System"}</td>
                    <td className="px-4 py-3 text-slate-600">{u.job_title || "—"}</td>
                    <td className="px-4 py-3"><StatusBadge value={u.is_active ? "Active" : "Archived"} /></td>
                    <td className="px-4 py-3 text-right space-x-2 whitespace-nowrap">
                      {isSuperAdmin && u.role === "employee" ? (
                        <span className="text-[11px] italic text-slate-400">Managed by Dept Manager</span>
                      ) : (isSuperAdmin || u.role === "employee") ? (
                        <>
                          <button onClick={() => openEdit(u)} className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100">
                            <Edit3 className="h-3.5 w-3.5" /> Edit
                          </button>
                          <button onClick={() => handleToggleActive(u)} className="inline-flex items-center gap-1 rounded border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100">
                            <Power className="h-3.5 w-3.5" /> {u.is_active ? "Deactivate" : "Activate"}
                          </button>
                          {!isSuperAdmin && u.role === "employee" && (
                            <button onClick={() => handleSoftDelete(u)} className="inline-flex items-center gap-1 rounded border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-100">
                              <Trash2 className="h-3.5 w-3.5" /> Delete
                            </button>
                          )}
                        </>
                      ) : null}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={editingUser ? `Edit User: ${editingUser.full_name}` : "Create User"}>
        <form onSubmit={handleSave} className="space-y-4">
          {!editingUser && (
            <div>
              <label className="label-text">Email</label>
              <input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="input-field" />
            </div>
          )}
          <div>
            <label className="label-text">Full Name</label>
            <input type="text" required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className="input-field" />
          </div>
          {isSuperAdmin && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="label-text">Role</label>
                <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} className="input-field">
                  <option value="department_admin">Level 1 — Department Admin</option>
                  <option value="super_admin">Level 0 — Super Admin</option>
                </select>
              </div>
              <div>
                <label className="label-text">Department</label>
                <select value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })} className="input-field">
                  <option value="">None (System)</option>
                  {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                </select>
              </div>
            </div>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="label-text">Job Title</label>
              <input type="text" value={form.job_title} onChange={(e) => setForm({ ...form, job_title: e.target.value })} className="input-field" />
            </div>
            <div>
              <label className="label-text">Phone</label>
              <input type="text" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} className="input-field" />
            </div>
          </div>
          <div>
            <label className="label-text">
              {editingUser ? "Reset Password (optional)" : "Initial Password (min 8 chars)"}
            </label>
            <input type="password" required={!editingUser} minLength={editingUser ? undefined : 8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} className="input-field" />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">{editingUser ? "Save Changes" : "Create User"}</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

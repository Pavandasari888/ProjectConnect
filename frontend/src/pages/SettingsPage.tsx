import React, { useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { StatusBadge } from "../components/StatusBadge";
import { ThemeToggle } from "../components/ThemeToggle";

export function SettingsPage() {
  const { user, refreshUser } = useAuth();
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [jobTitle, setJobTitle] = useState(user?.job_title || "");
  const [phone, setPhone] = useState(user?.phone || "");
  const [profileMsg, setProfileMsg] = useState("");
  const [profileErr, setProfileErr] = useState("");

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [pwMsg, setPwMsg] = useState("");
  const [pwErr, setPwErr] = useState("");

  if (!user) return null;

  const handleProfileSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setProfileMsg("");
    setProfileErr("");
    try {
      await apiRequest("/auth/me", {
        method: "PUT",
        body: JSON.stringify({
          full_name: fullName,
          job_title: jobTitle,
          phone,
        }),
      });
      await refreshUser();
      setProfileMsg("Profile updated.");
    } catch (err) {
      setProfileErr(err instanceof Error ? err.message : "Update failed");
    }
  };

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwMsg("");
    setPwErr("");
    try {
      await apiRequest("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      setCurrentPassword("");
      setNewPassword("");
      setPwMsg("Password updated successfully.");
    } catch (err) {
      setPwErr(err instanceof Error ? err.message : "Password update failed");
    }
  };

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Account Settings</h1>
        <p className="text-sm text-slate-500">Manage your profile information, appearance theme, and password.</p>
      </div>

      <div className="card p-6 space-y-4">
        <div>
          <h2 className="text-base font-bold text-slate-900">Appearance & Theme</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Choose Light Mode, Dark Mode, or System Default. Your preference is saved to your account.
          </p>
        </div>
        <ThemeToggle />
      </div>

      <div className="card p-6">
        <div className="flex items-center justify-between border-b border-slate-200 pb-4 mb-5">
          <div>
            <div className="text-base font-bold text-slate-900">{user.full_name}</div>
            <div className="text-xs text-slate-500">
              {user.email} • {user.department_name || "System Administration"}
            </div>
          </div>
          <StatusBadge value={user.role} />
        </div>

        {profileMsg && <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">{profileMsg}</div>}
        {profileErr && <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">{profileErr}</div>}

        <form onSubmit={handleProfileSave} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="label-text">Full Name</label>
              <input type="text" required value={fullName} onChange={(e) => setFullName(e.target.value)} className="input-field" />
            </div>
            <div>
              <label className="label-text">Job Title</label>
              <input type="text" value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} className="input-field" />
            </div>
            <div>
              <label className="label-text">Phone</label>
              <input type="text" value={phone} onChange={(e) => setPhone(e.target.value)} className="input-field" />
            </div>
          </div>
          <div className="flex justify-end">
            <button type="submit" className="btn-primary">Save Profile</button>
          </div>
        </form>
      </div>

      <div className="card p-6">
        <h2 className="text-base font-bold text-slate-900 mb-4">Change Password</h2>
        {pwMsg && <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">{pwMsg}</div>}
        {pwErr && <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">{pwErr}</div>}
        <form onSubmit={handlePasswordChange} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="label-text">Current Password</label>
              <input type="password" required value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} className="input-field" />
            </div>
            <div>
              <label className="label-text">New Password (min 8 chars)</label>
              <input type="password" required minLength={8} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="input-field" />
            </div>
          </div>
          <div className="flex justify-end">
            <button type="submit" className="btn-primary">Update Password</button>
          </div>
        </form>
      </div>
    </div>
  );
}

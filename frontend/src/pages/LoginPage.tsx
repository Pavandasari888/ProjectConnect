import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ShieldCheck, Lock, Mail, KeyRound, ArrowRight } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { apiRequest } from "../api/client";
import { Modal } from "../components/Modal";
import { ThemeToggle } from "../components/ThemeToggle";

const DEMO_ACCOUNTS = [
  { role: "Project Management", email: "superadmin@projectconnect.demo", desc: "Global project monitoring, creation & audit" },
  { role: "Sales Admin", email: "sales.admin@projectconnect.demo", desc: "Creates projects & commercial handovers" },
  { role: "Design Admin", email: "design.admin@projectconnect.demo", desc: "Design timelines, P&IDs & ECM" },
  { role: "Dev Admin", email: "dev.admin@projectconnect.demo", desc: "Development Manager — backups, timelines & tasks" },
  { role: "Validation Admin", email: "val.admin@projectconnect.demo", desc: "Validation Manager — DQ/IQ/OQ & acceptance" },
  { role: "Sales Exec", email: "sales.exec1@projectconnect.demo", desc: "Assigned to PRJ-2026-001 & 002" },
  { role: "Design Eng", email: "design.eng1@projectconnect.demo", desc: "Assigned to PRJ-2026-001 & 003" },
  { role: "Dev Eng", email: "dev.eng1@projectconnect.demo", desc: "Development Engineer — PRJ-2026-001" },
  { role: "Validation Eng", email: "val.eng1@projectconnect.demo", desc: "Assigned to PRJ-2026-001" },
];

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const [resetOpen, setResetOpen] = useState(false);
  const [resetEmail, setResetEmail] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [resetMsg, setResetMsg] = useState("");
  const [resetErr, setResetErr] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await login(email, password);
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setSubmitting(false);
    }
  };

  const handleRequestReset = async () => {
    setResetErr("");
    setResetMsg("");
    try {
      const res = await apiRequest<{ message: string; dev_reset_token?: string }>("/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ email: resetEmail }),
      });
      if (res.dev_reset_token) {
        setResetToken(res.dev_reset_token);
        setResetMsg("Reset token generated (pre-filled for local dev verification). Enter a new password below.");
      } else {
        setResetMsg(res.message);
      }
    } catch (err) {
      setResetErr(err instanceof Error ? err.message : "Failed to request reset");
    }
  };

  const handleConfirmReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setResetErr("");
    setResetMsg("");
    try {
      const res = await apiRequest<{ message: string }>("/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ token: resetToken, new_password: newPassword }),
      });
      setResetMsg(res.message);
      setEmail(resetEmail);
      setPassword(newPassword);
    } catch (err) {
      setResetErr(err instanceof Error ? err.message : "Failed to reset password");
    }
  };

  return (
    <div className="min-h-screen bg-slate-100 flex flex-col lg:flex-row">
      <div className="lg:w-5/12 bg-navy-900 text-white p-8 lg:p-10 flex flex-col justify-between">
        <div>
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-navy-600 text-white">
              <ShieldCheck className="h-6 w-6" />
            </div>
            <div>
              <div className="text-lg font-bold tracking-tight">PROJECT CONNECT</div>
              <div className="text-xs text-navy-300">Sales • Design • Development • Validation</div>
            </div>
          </div>

          <h1 className="mt-8 text-2xl sm:text-3xl font-bold leading-tight">
            Project-centric collaboration across all four engineering departments.
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-navy-200">
            Strict department visibility, Admin-managed timelines and engineering changes,
            immutable document revisions, and traceable cross-department handovers.
          </p>
        </div>

        {((import.meta as unknown as { env?: { DEV?: boolean; VITE_SHOW_DEMO_SHORTCUTS?: string } }).env?.DEV ||
          (import.meta as unknown as { env?: { VITE_SHOW_DEMO_SHORTCUTS?: string } }).env?.VITE_SHOW_DEMO_SHORTCUTS === "true") && (
        <div className="mt-6 border-t border-navy-800 pt-5">
          <div className="text-xs font-semibold uppercase tracking-wider text-navy-300 mb-2">
            Demo Accounts (Password: <code className="text-amber-300">DemoPass@2026!</code>)
          </div>
          <div className="space-y-1.5 max-h-72 overflow-y-auto pr-1">
            {DEMO_ACCOUNTS.map((acc) => (
              <button
                key={acc.email}
                type="button"
                onClick={() => {
                  setEmail(acc.email);
                  setPassword("DemoPass@2026!");
                  setError("");
                }}
                className="w-full flex items-center justify-between rounded-lg border border-navy-800 bg-navy-950/50 px-3 py-1.5 text-left text-xs hover:border-navy-500 hover:bg-navy-800 transition-colors"
              >
                <div>
                  <span className="font-bold text-white">{acc.role}:</span>{" "}
                  <span className="text-sky-300">{acc.email}</span>
                </div>
                <span className="text-[11px] text-navy-300 hidden sm:inline">{acc.desc}</span>
              </button>
            ))}
          </div>
        </div>
        )}
      </div>

      <div className="flex-1 flex flex-col items-center justify-center p-6 sm:p-12">
        <div className="w-full max-w-md flex justify-end mb-4">
          <ThemeToggle compact />
        </div>
        <div className="w-full max-w-md card p-8">
          <h2 className="text-xl font-bold text-slate-900">Sign in to Project Connect</h2>
          <p className="mt-1 text-sm text-slate-500">
            Select a fictional demo account on the left or enter your credentials.
          </p>

          {error && (
            <div className="mt-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <div>
              <label className="label-text">Work Email</label>
              <div className="relative">
                <Mail className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@projectconnect.demo"
                  className="input-field pl-9"
                />
              </div>
            </div>

            <div>
              <label className="label-text">Password</label>
              <div className="relative">
                <Lock className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter password"
                  className="input-field pl-9"
                />
              </div>
            </div>

            <div className="flex items-center justify-between">
              <button
                type="button"
                onClick={() => {
                  setResetEmail(email);
                  setResetOpen(true);
                }}
                className="text-xs font-semibold text-navy-700 hover:underline"
              >
                Forgot / Reset password?
              </button>
            </div>

            <button type="submit" disabled={submitting} className="btn-primary w-full py-2.5">
              <span>{submitting ? "Authenticating..." : "Sign In"}</span>
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>
        </div>
      </div>

      <Modal
        open={resetOpen}
        onClose={() => setResetOpen(false)}
        title="Password Reset"
        subtitle="Generate a time-limited reset token and set a new password."
      >
        <div className="space-y-4">
          {resetMsg && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800">
              {resetMsg}
            </div>
          )}
          {resetErr && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
              {resetErr}
            </div>
          )}
          <div className="flex gap-2">
            <input
              type="email"
              value={resetEmail}
              onChange={(e) => setResetEmail(e.target.value)}
              placeholder="Account email"
              className="input-field"
            />
            <button type="button" onClick={handleRequestReset} className="btn-secondary whitespace-nowrap">
              Get Token
            </button>
          </div>
          <form onSubmit={handleConfirmReset} className="space-y-3 border-t border-slate-200 pt-4">
            <div>
              <label className="label-text">Reset Token</label>
              <div className="relative">
                <KeyRound className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                <input
                  type="text"
                  required
                  value={resetToken}
                  onChange={(e) => setResetToken(e.target.value)}
                  className="input-field pl-9"
                  placeholder="Paste reset token"
                />
              </div>
            </div>
            <div>
              <label className="label-text">New Password (min 8 chars)</label>
              <input
                type="password"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="input-field"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setResetOpen(false)} className="btn-secondary">
                Close
              </button>
              <button type="submit" className="btn-primary">
                Update Password
              </button>
            </div>
          </form>
        </div>
      </Modal>
    </div>
  );
}

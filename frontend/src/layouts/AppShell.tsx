import React, { useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { ThemeToggle } from "../components/ThemeToggle";
import {
  LayoutDashboard,
  FolderKanban,
  Building2,
  CheckSquare,
  FileText,
  GitPullRequest,
  MessageSquareWarning,
  MessageSquare,
  Bell,
  BarChart3,
  Users,
  Settings,
  LogOut,
  Menu,
  X,
  ShieldCheck,
  CalendarRange,
  ScrollText,
  ClipboardList,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";

interface AppShellProps {
  children: React.ReactNode;
  unreadCount?: number;
}

interface NavItem {
  to: string;
  label: string;
  icon: React.ElementType;
}

export function AppShell({ children, unreadCount = 0 }: AppShellProps) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  if (!user) return null;

  const navItems: NavItem[] = (() => {
    if (user.role === "super_admin") {
      return [
        { to: "/", label: "Project Management", icon: LayoutDashboard },
        { to: "/projects", label: "All Projects", icon: FolderKanban },
        { to: "/tasks", label: "Tasks", icon: ClipboardList },
        { to: "/documents", label: "Documents", icon: FileText },
        { to: "/change-requests", label: "Engineering Changes", icon: GitPullRequest },
        { to: "/reports", label: "Portfolio Reports", icon: BarChart3 },
        { to: "/users", label: "User Management", icon: Users },
        { to: "/departments", label: "Departments", icon: Building2 },
        { to: "/audit-logs", label: "Audit History", icon: ScrollText },
        { to: "/system-settings", label: "System Settings", icon: Settings },
        { to: "/notifications", label: "Notifications", icon: Bell },
        { to: "/settings", label: "My Profile", icon: ShieldCheck },
      ];
    }

    if (user.role === "department_admin") {
      return [
        { to: "/", label: `${user.department_name || "Dept"} Dashboard`, icon: LayoutDashboard },
        { to: "/projects", label: "Projects", icon: FolderKanban },
        { to: "/timeline", label: "Timeline & Milestones", icon: CalendarRange },
        { to: "/departments", label: "Departments", icon: Building2 },
        { to: "/tasks", label: "Tasks", icon: ClipboardList },
        { to: "/pending", label: "Pending", icon: CheckSquare },
        { to: "/documents", label: "Documents", icon: FileText },
        { to: "/change-requests", label: "Engineering Changes", icon: GitPullRequest },
        { to: "/customer-inputs", label: "Client Inputs", icon: MessageSquareWarning },
        { to: "/reports", label: "Reports", icon: BarChart3 },
        { to: "/users", label: "Team Management", icon: Users },
        { to: "/notifications", label: "Notifications", icon: Bell },
        { to: "/settings", label: "Profile Settings", icon: Settings },
      ];
    }

    // Employee — strictly project-centric, NO Engineering Changes
    return [
      { to: "/", label: `${user.department_name || "My"} Dashboard`, icon: LayoutDashboard },
      { to: "/projects", label: "My Projects", icon: FolderKanban },
      { to: "/tasks", label: "My Tasks", icon: ClipboardList },
      { to: "/pending", label: "Pending", icon: CheckSquare },
      { to: "/documents", label: "Project Documents", icon: FileText },
      { to: "/change-requests", label: "Engineering Changes", icon: GitPullRequest },
      { to: "/customer-inputs", label: "Client Inputs", icon: MessageSquareWarning },
      { to: "/communication", label: "Communication", icon: MessageSquare },
      { to: "/notifications", label: "Notifications", icon: Bell },
      { to: "/settings", label: "Settings", icon: Settings },
    ];
  })();

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50">
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-navy-950/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-40 flex h-screen w-64 shrink-0 flex-col overflow-hidden bg-navy-900 text-slate-200 transition-transform duration-200 lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-navy-800 px-5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-navy-600 text-white shadow-inner">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-white">PROJECT CONNECT</div>
              <div className="text-[10px] font-medium uppercase tracking-wider text-navy-300">
                {user.role === "super_admin" ? "Project Management Dept" : (user.department_name || "Enterprise Platform")}
              </div>
            </div>
          </div>
          <button
            onClick={() => setSidebarOpen(false)}
            className="rounded p-1 text-navy-300 hover:bg-navy-800 lg:hidden"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 py-4">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  `flex items-center justify-between rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-navy-700 text-white shadow-sm"
                      : "text-navy-200 hover:bg-navy-800 hover:text-white"
                  }`
                }
              >
                <span className="flex items-center gap-3">
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </span>
                {item.to === "/notifications" && unreadCount > 0 && (
                  <span className="rounded-full bg-amber-500 px-1.5 py-0.5 text-[10px] font-bold text-navy-950">
                    {unreadCount}
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-navy-800 p-3">
          <div className="rounded-lg bg-navy-950/60 px-3 py-2.5 text-xs">
            <div className="font-semibold text-white truncate">{user.full_name}</div>
            <div className="mt-0.5 flex items-center justify-between text-navy-300">
              <span className="uppercase tracking-wider font-semibold text-[10px] text-sky-300">
                {user.role === "super_admin" ? "Project Management" : user.role.replace("_", " ")}
              </span>
              <span className="truncate ml-2">{user.department_name || "PMO"}</span>
            </div>
          </div>
        </div>
      </aside>

      <div className="flex flex-1 flex-col min-w-0 h-screen overflow-hidden">
        <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen(true)}
              className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50 lg:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Sales • Design • Development • Validation
              </span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <ThemeToggle compact />
            <button
              onClick={() => navigate("/notifications")}
              className="relative rounded-lg border border-slate-200 dark:border-slate-700 p-2 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800"
              title="Notifications"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-bold text-white">
                  {unreadCount}
                </span>
              )}
            </button>

            <button
              onClick={() => navigate("/settings")}
              className="hidden sm:flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-1.5 text-left hover:bg-slate-50"
            >
              <div className="flex h-7 w-7 items-center justify-center rounded-full bg-navy-800 text-xs font-bold text-white">
                {user.full_name
                  .split(" ")
                  .map((p) => p[0])
                  .slice(0, 2)
                  .join("")}
              </div>
              <div className="leading-tight">
                <div className="text-xs font-semibold text-slate-800">{user.full_name}</div>
                <div className="text-[11px] text-slate-500 capitalize">
                  {user.role === "super_admin"
                    ? "Project Management Dept"
                    : `${user.department_name ? `${user.department_name} • ` : ""}${user.role.replace("_", " ")}`}
                </div>
              </div>
            </button>

            <button
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-rose-50 hover:text-rose-700 hover:border-rose-200 transition-colors"
            >
              <LogOut className="h-4 w-4" />
              <span className="hidden sm:inline">Sign Out</span>
            </button>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}

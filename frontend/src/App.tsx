import React, { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { apiRequest } from "./api/client";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ThemeProvider } from "./context/ThemeContext";
import { AppShell } from "./layouts/AppShell";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { UserManagementPage } from "./pages/UserManagementPage";
import { SettingsPage } from "./pages/SettingsPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { ProjectDetailPage } from "./pages/ProjectDetailPage";
import { DepartmentsPage } from "./pages/DepartmentsPage";
import { TimelinePage } from "./pages/TimelinePage";
import { PendingPage } from "./pages/PendingPage";
import { DocumentsPage } from "./pages/DocumentsPage";
import { DocumentDetailPage } from "./pages/DocumentDetailPage";
import { ChangeRequestsPage } from "./pages/ChangeRequestsPage";
import { ChangeRequestDetailPage } from "./pages/ChangeRequestDetailPage";
import { CommunicationPage } from "./pages/CommunicationPage";
import { CustomerInputsPage } from "./pages/CustomerInputsPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { ReportsPage } from "./pages/ReportsPage";
import { AuditLogsPage } from "./pages/AuditLogsPage";
import { SystemSettingsPage } from "./pages/SystemSettingsPage";
import { TasksPage } from "./pages/TasksPage";

function ProtectedLayout({
  children,
  roles,
  requirePerm,
  unreadCount,
}: {
  children: React.ReactNode;
  roles?: string[];
  requirePerm?: keyof NonNullable<ReturnType<typeof useAuth>["user"]>["permissions"];
  unreadCount: number;
}) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-500">
        Loading Project Connect...
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  const roleOk = !roles || roles.includes(user.role);
  const permOk = requirePerm ? Boolean(user.permissions?.[requirePerm]) : false;
  if (!roleOk && !permOk) return <Navigate to="/" replace />;
  return <AppShell unreadCount={unreadCount}>{children}</AppShell>;
}

function AppRoutes() {
  const { user } = useAuth();
  const [unreadCount, setUnreadCount] = useState(0);

  const refreshUnread = useCallback(() => {
    if (!user) {
      setUnreadCount(0);
      return;
    }
    apiRequest<{ unread_count: number }>("/notifications?unread_only=true")
      .then((res) => setUnreadCount(res.unread_count))
      .catch(() => {});
  }, [user]);

  useEffect(() => {
    refreshUnread();
    const timer = setInterval(refreshUnread, 30000);
    return () => clearInterval(timer);
  }, [refreshUnread]);

  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/" element={<ProtectedLayout unreadCount={unreadCount}><DashboardPage /></ProtectedLayout>} />
      <Route path="/projects" element={<ProtectedLayout unreadCount={unreadCount}><ProjectsPage /></ProtectedLayout>} />
      <Route path="/projects/:projectId" element={<ProtectedLayout unreadCount={unreadCount}><ProjectDetailPage /></ProtectedLayout>} />
      <Route path="/departments" element={<ProtectedLayout unreadCount={unreadCount} roles={["super_admin", "department_admin"]}><DepartmentsPage /></ProtectedLayout>} />
      <Route path="/timeline" element={<ProtectedLayout unreadCount={unreadCount} roles={["department_admin"]}><TimelinePage /></ProtectedLayout>} />
      <Route path="/pending" element={<ProtectedLayout unreadCount={unreadCount} roles={["department_admin", "employee"]}><PendingPage /></ProtectedLayout>} />
      <Route path="/tasks" element={<ProtectedLayout unreadCount={unreadCount}><TasksPage /></ProtectedLayout>} />
      <Route path="/activities" element={<Navigate to="/pending" replace />} />
      <Route path="/documents" element={<ProtectedLayout unreadCount={unreadCount}><DocumentsPage /></ProtectedLayout>} />
      <Route path="/documents/:documentId" element={<ProtectedLayout unreadCount={unreadCount}><DocumentDetailPage /></ProtectedLayout>} />
      <Route path="/communication" element={<ProtectedLayout unreadCount={unreadCount} roles={["department_admin", "employee"]}><CommunicationPage /></ProtectedLayout>} />

      {/* Engineering Changes: Department-wise Change Register accessible to authorized project users & Project Management */}
      <Route path="/change-requests" element={<ProtectedLayout unreadCount={unreadCount} roles={["super_admin", "department_admin", "employee"]} requirePerm="can_access_ecm"><ChangeRequestsPage /></ProtectedLayout>} />
      <Route path="/change-requests/:ecrId" element={<ProtectedLayout unreadCount={unreadCount} roles={["super_admin", "department_admin", "employee"]} requirePerm="can_access_ecm"><ChangeRequestDetailPage /></ProtectedLayout>} />

      <Route path="/time-tracking" element={<Navigate to="/" replace />} />
      <Route path="/customer-inputs" element={<ProtectedLayout unreadCount={unreadCount} roles={["department_admin", "employee"]}><CustomerInputsPage /></ProtectedLayout>} />
      <Route path="/notifications" element={<ProtectedLayout unreadCount={unreadCount}><NotificationsPage onUnreadChange={refreshUnread} /></ProtectedLayout>} />
      <Route path="/reports" element={<ProtectedLayout unreadCount={unreadCount} roles={["super_admin", "department_admin"]} requirePerm="can_view_all_reports"><ReportsPage /></ProtectedLayout>} />
      <Route path="/users" element={<ProtectedLayout unreadCount={unreadCount} roles={["super_admin", "department_admin"]}><UserManagementPage /></ProtectedLayout>} />

      {/* Project Management Administration (Access Control tab removed) */}
      <Route path="/access-control" element={<Navigate to="/" replace />} />
      <Route path="/audit-logs" element={<ProtectedLayout unreadCount={unreadCount} roles={["super_admin"]}><AuditLogsPage /></ProtectedLayout>} />
      <Route path="/system-settings" element={<ProtectedLayout unreadCount={unreadCount} roles={["super_admin"]}><SystemSettingsPage /></ProtectedLayout>} />
      <Route path="/settings" element={<ProtectedLayout unreadCount={unreadCount}><SettingsPage /></ProtectedLayout>} />

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export function App() {
  return (
    <AuthProvider>
      <ThemeProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </ThemeProvider>
    </AuthProvider>
  );
}

export default App;

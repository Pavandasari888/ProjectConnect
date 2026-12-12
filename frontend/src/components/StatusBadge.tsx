interface StatusBadgeProps {
  value: string;
}

const STYLE_MAP: Record<string, string> = {
  // Completed (#16A34A)
  Completed: "bg-[#16A34A]/10 text-[#16A34A] border-[#16A34A]/30",
  Approved: "bg-[#16A34A]/10 text-[#16A34A] border-[#16A34A]/30",
  Received: "bg-[#16A34A]/10 text-[#16A34A] border-[#16A34A]/30",
  Closed: "bg-slate-100 text-slate-700 border-slate-300",

  // Overdue / Delayed (#DC2626)
  Delayed: "bg-[#DC2626]/10 text-[#DC2626] border-[#DC2626]/30",
  Overdue: "bg-[#DC2626]/10 text-[#DC2626] border-[#DC2626]/30",
  Rejected: "bg-[#DC2626]/10 text-[#DC2626] border-[#DC2626]/30",
  Critical: "bg-[#DC2626]/15 text-[#DC2626] border-[#DC2626]/40",

  // Pending / Upcoming / Blocked (#DC8A24)
  Pending: "bg-[#DC8A24]/10 text-[#DC8A24] border-[#DC8A24]/30",
  Upcoming: "bg-[#DC8A24]/10 text-[#DC8A24] border-[#DC8A24]/30",
  "Pending Input": "bg-[#DC8A24]/15 text-[#DC8A24] border-[#DC8A24]/40",
  "Pending Handover": "bg-[#DC8A24]/10 text-[#DC8A24] border-[#DC8A24]/30",
  "At Risk": "bg-[#DC8A24]/15 text-[#DC8A24] border-[#DC8A24]/40",
  "On Hold": "bg-[#DC8A24]/10 text-[#DC8A24] border-[#DC8A24]/30",
  "Changes Required": "bg-[#DC8A24]/15 text-[#DC8A24] border-[#DC8A24]/40",
  "Revision Required": "bg-[#DC8A24]/15 text-[#DC8A24] border-[#DC8A24]/40",
  "Changes Requested": "bg-[#DC8A24]/15 text-[#DC8A24] border-[#DC8A24]/40",
  "Awaiting Response": "bg-[#DC8A24]/10 text-[#DC8A24] border-[#DC8A24]/30",
  "Pending Department Response": "bg-[#DC8A24]/10 text-[#DC8A24] border-[#DC8A24]/30",
  "Awaiting Department Submissions": "bg-[#0891B2]/10 text-[#0891B2] border-[#0891B2]/30",
  "Request Received": "bg-slate-100 text-slate-700 border-slate-300",
  Acknowledged: "bg-[#2563EB]/10 text-[#2563EB] border-[#2563EB]/30",
  Open: "bg-[#2563EB]/10 text-[#2563EB] border-[#2563EB]/30",
  Cancelled: "bg-rose-50 text-rose-700 border-rose-200",
  High: "bg-[#DC8A24]/10 text-[#DC8A24] border-[#DC8A24]/30",

  // In Review (#64748B)
  "Under Review": "bg-[#64748B]/10 text-[#64748B] border-[#64748B]/30",
  "Submitted for Review": "bg-[#64748B]/10 text-[#64748B] border-[#64748B]/30",
  "Impact Assessment": "bg-[#64748B]/10 text-[#64748B] border-[#64748B]/30",

  // In Progress / Active (#2563EB)
  Active: "bg-[#2563EB]/10 text-[#2563EB] border-[#2563EB]/30",
  "In Progress": "bg-[#2563EB]/10 text-[#2563EB] border-[#2563EB]/30",
  Submitted: "bg-[#0891B2]/10 text-[#0891B2] border-[#0891B2]/30",
  Handover: "bg-[#0D9488]/10 text-[#0D9488] border-[#0D9488]/30",
  Medium: "bg-[#2563EB]/10 text-[#2563EB] border-[#2563EB]/30",

  // Neutral / Not Started
  "Not Started": "bg-slate-100 text-slate-600 border-slate-200",
  "Not Available": "bg-slate-100 text-slate-600 border-slate-300",
  Draft: "bg-slate-100 text-slate-600 border-slate-200",
  Planned: "bg-slate-100 text-slate-600 border-slate-200",
  Archived: "bg-slate-100 text-slate-600 border-slate-300",
  Low: "bg-slate-100 text-slate-600 border-slate-200",

  // Roles
  super_admin: "bg-navy-100 text-navy-900 border-navy-300",
  department_admin: "bg-[#2563EB]/10 text-[#2563EB] border-[#2563EB]/30",
  employee: "bg-[#16A34A]/10 text-[#16A34A] border-[#16A34A]/30",
};

export function StatusBadge({ value }: StatusBadgeProps) {
  const cls = STYLE_MAP[value] || "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap ${cls}`}>
      {value}
    </span>
  );
}

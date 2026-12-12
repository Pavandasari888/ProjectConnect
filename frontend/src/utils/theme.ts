export const DEPT_COLORS: Record<string, { hex: string; bg: string; text: string; border: string }> = {
  SALES: {
    hex: "#2563EB",
    bg: "bg-[#2563EB]/10",
    text: "text-[#2563EB]",
    border: "border-[#2563EB]/30",
  },
  DESIGN: {
    hex: "#7C3AED",
    bg: "bg-[#7C3AED]/10",
    text: "text-[#7C3AED]",
    border: "border-[#7C3AED]/30",
  },
  DEV: {
    hex: "#0891B2",
    bg: "bg-[#0891B2]/10",
    text: "text-[#0891B2]",
    border: "border-[#0891B2]/30",
  },
  VAL: {
    hex: "#0D9488",
    bg: "bg-[#0D9488]/10",
    text: "text-[#0D9488]",
    border: "border-[#0D9488]/30",
  },
};

export const STATUS_COLORS = {
  Documents: "#D97706",
  Pending: "#DC8A24",
  Completed: "#16A34A",
  Overdue: "#DC2626",
  InReview: "#64748B",
} as const;

export function getDepartmentColor(code?: string | null) {
  return DEPT_COLORS[(code || "").toUpperCase()] || DEPT_COLORS.SALES;
}

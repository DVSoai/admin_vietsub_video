// Mảnh giao diện dùng chung, xây trên shadcn/ui.
import type { ReactNode } from "react";
import { AlertCircle } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { JobState } from "@/api";

export const STATE_TEXT: Record<JobState, string> = {
  queued: "Hàng chờ",
  running: "Đang chạy",
  pausing: "Đang tạm dừng",
  waiting: "Chờ duyệt",
  failed: "Lỗi",
  stopped: "Đã tạm dừng",
  done: "Xong",
  cancelled: "Đã đóng",
};

const TONE: Record<string, string> = {
  queued: "bg-slate-100 text-slate-700",
  running: "bg-blue-50 text-blue-800",
  pausing: "bg-amber-50 text-amber-800",
  waiting: "bg-amber-50 text-amber-900",
  failed: "bg-red-50 text-red-800",
  stopped: "bg-zinc-100 text-zinc-700",
  done: "bg-emerald-50 text-emerald-800",
  cancelled: "bg-zinc-100 text-zinc-600",
  ok: "bg-emerald-50 text-emerald-800",
  off: "bg-zinc-100 text-zinc-600",
  err: "bg-red-50 text-red-800",
  warn: "bg-amber-50 text-amber-900",
  info: "bg-blue-50 text-blue-800",
};

/** Nhãn trạng thái có màu (job, hook, node…). */
export function StatusBadge({ tone, children, className, title }: { tone: string; children?: ReactNode; className?: string; title?: string }) {
  return (
    <Badge variant="secondary" title={title} className={cn("font-semibold", TONE[tone] || TONE.queued, className)}>
      {children ?? STATE_TEXT[tone as JobState] ?? tone}
    </Badge>
  );
}

export function LabelChip({ children }: { children: ReactNode }) {
  return <Badge variant="outline" className="font-normal text-muted-foreground">{children}</Badge>;
}

export function ErrorAlert({ msg, className }: { msg?: string; className?: string }) {
  if (!msg) return null;
  return (
    <Alert variant="destructive" className={className}>
      <AlertCircle />
      <AlertDescription>{msg}</AlertDescription>
    </Alert>
  );
}

export function PageHeader({ title, desc, children }: { title: ReactNode; desc?: ReactNode; children?: ReactNode }) {
  return (
    <header className="flex flex-wrap items-center gap-3">
      <div className="min-w-60 flex-1">
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
        {desc && <p className="text-sm text-muted-foreground">{desc}</p>}
      </div>
      {children}
    </header>
  );
}

export function Field({ label, hint, children, className }: { label: ReactNode; hint?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <label className={cn("flex flex-col gap-1.5 text-sm font-medium", className)}>
      {label}
      {children}
      {hint && <span className="text-xs font-normal text-muted-foreground">{hint}</span>}
    </label>
  );
}

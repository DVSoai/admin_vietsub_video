// Định dạng thời gian / tên file dùng chung.

export function ago(ts?: number | null): string {
  if (!ts) return "—";
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 45) return "vừa xong";
  if (s < 3600) return `${Math.round(s / 60)} phút trước`;
  if (s < 86400) return `${Math.round(s / 3600)} giờ trước`;
  const d = new Date(ts * 1000);
  return `${d.getDate()}/${d.getMonth() + 1}`;
}

export function clock(ts: number): string {
  return new Date(ts * 1000).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

export function duration(start: number, end?: number | null): string {
  const stop = end ?? Date.now() / 1000;
  const s = Math.max(0, Math.round(stop - start));
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m${String(s % 60).padStart(2, "0")}s`;
  return `${Math.floor(s / 3600)}h${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}m`;
}

export function fileName(p?: unknown): string {
  return typeof p === "string" && p ? p.split(/[\\/]/).pop() || p : "";
}

// Gọi API backend (FastAPI). Cookie phiên đăng nhập gửi tự động; mọi request ghi kèm X-Requested-With (chống CSRF).

export type Role = "admin" | "member";
export interface User {
  id: number;
  username: string;
  display_name: string;
  role: Role;
  active: number;
  telegram_id: number | null;
  created_at: number;
  last_login: number | null;
  /** "env" = tài khoản admin khai trong file .env (tạm thời) — không sửa được trên giao diện */
  source: "db" | "env";
}

export interface Cover { mode: "none" | "blur" | "box" | "erase"; y_pct: number; h_pct: number; x_pct: number; blur?: number }
export interface Region {
  x_pct: number; y_pct: number; w_pct: number; h_pct: number;
  mode: "blur" | "erase" | "box"; blur?: number; start?: number; end?: number; enabled?: boolean;
}
export interface LogoCfg { path: string; pos: "tl" | "tr" | "bl" | "br" | "cover"; size: number; opacity?: number }
export interface Overrides { cover?: Cover; regions?: Region[]; logo?: LogoCfg; style?: Record<string, unknown> }
export interface PreviewFrame { at: number; raw: string; before: string; after: string }
export interface PreviewResult {
  frames: PreviewFrame[]; width: number; height: number; duration: number;
  applied?: { cover?: Partial<Cover>; regions?: number; logo?: Partial<LogoCfg> };
}

export type JobState = "queued" | "running" | "pausing" | "waiting" | "failed" | "stopped" | "done" | "cancelled";
export interface Step {
  node_id: string;
  node_name: string;
  node_type: string;
  status: string;
}
export interface Report {
  cues?: number;
  src_cues?: number | null;
  count_match?: boolean | null;
  errors?: number;
  warnings?: number;
  names_fixed?: number;
  items?: { i: number; start: string; end: string; level: string; reasons: string[]; text: string; src: string | null }[];
}
export interface Job {
  id: number;
  title: string;
  link: string;
  labels: string[];
  note: string;
  series: string;
  source: string;
  workflow_id: number;
  workflow: { id: number; name: string } | null;
  state: JobState;
  vars: Record<string, unknown> & {
    report?: Report; video?: string; vi?: string; src?: string; out?: string; cues?: number;
    render_overrides?: Overrides; preview?: PreviewResult; preview_rev?: number; capcut_dir?: string;
    cut?: { from: string; video: string; spec: string; removed?: number[][]; duration?: number; new_duration?: number; history?: string[] };
    logo_detect?: { from_preset?: boolean; found?: number; note?: string; series?: string };
    suggest?: Suggest; suggest_rev?: number; suggest_title?: string;
    social_clip?: { path: string; start: number; end: number; choices?: { start: number; end: number; reason: string }[] };
  };
  cursor: { node: string; decision?: unknown }[];
  progress: number;
  current_node: string;
  error: string;
  created_at: number;
  updated_at: number;
  steps: Step[];
  gate_node?: string;
}
export interface NodeRun {
  id: number;
  node_id: string;
  node_type: string;
  node_name: string;
  status: string;
  port: string;
  output: Record<string, unknown>;
  error: string;
  attempt: number;
  started_at: number;
  finished_at: number | null;
}
export interface JobEvent {
  id: number;
  kind: string;
  actor: string;
  text: string;
  created_at: number;
}
export interface JobFull extends Job {
  runs: NodeRun[];
  events: JobEvent[];
  graph?: Graph;
}
export interface LogLine {
  id: number;
  node_id: string;
  ts: number;
  msg: string;
}

export interface GNode {
  id: string;
  type: string;
  name: string;
  x: number;
  y: number;
  params: Record<string, unknown>;
}
export interface GEdge {
  from: string;
  port: string;
  to: string;
}
export interface GNote {
  id: string;
  x: number;
  y: number;
  w: number;
  text: string;
}
export interface Graph {
  nodes: GNode[];
  edges: GEdge[];
  notes?: GNote[];
}
export interface Workflow {
  id: number;
  name: string;
  description: string;
  active: number;
  graph: Graph;
  problems?: string[];
  updated_at: number;
}
export interface WorkflowBrief {
  id: number;
  name: string;
  description: string;
  active: number;
  nodes: number;
  jobs: number;
  updated_at: number;
}

export interface Param {
  key: string;
  label: string;
  kind: "text" | "number" | "bool" | "select" | "textarea";
  default: unknown;
  options: string[];
  help: string;
}
export interface NodeType {
  type: string;
  label: string;
  group: "trigger" | "engine" | "logic" | "gate" | "notify";
  inputs: boolean;
  ports: string[];
  dynamic_ports: boolean;
  params: Param[];
  retries: number;
  help: string;
}

export interface Hook {
  id: number;
  name: string;
  event: string;
  match: { label?: string; node_type?: string; workflow_id?: number | null };
  action: "telegram" | "webhook";
  config: { url?: string; text?: string; buttons?: boolean };
  enabled: number;
  created_at: number;
  last: { ok: number; status: string; detail: string; created_at: number } | null;
}
export interface Delivery {
  id: number;
  hook_id: number;
  hook_name: string | null;
  event: string;
  job_id: number | null;
  ok: number;
  status: string;
  detail: string;
  created_at: number;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (method !== "GET") headers["X-Requested-With"] = "vietsub-admin";
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const res = await fetch(path, {
    method,
    headers,
    credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const text = await res.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = text;
  }
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/api/auth/") && onUnauthorized) onUnauthorized();
    const detail = (data as { detail?: unknown })?.detail;
    const msg =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail.map((d: { msg?: string }) => d.msg).join("; ")
          : `Lỗi ${res.status}`;
    throw new ApiError(res.status, msg);
  }
  return data as T;
}

export const api = {
  get: <T>(p: string) => request<T>("GET", p),
  post: <T>(p: string, b: unknown = {}) => request<T>("POST", p, b),
  put: <T>(p: string, b: unknown) => request<T>("PUT", p, b),
  patch: <T>(p: string, b: unknown) => request<T>("PATCH", p, b),
  del: <T>(p: string) => request<T>("DELETE", p),
};

export type Suggest = {
  error?: string;
  titles?: string[]; description?: string; hashtags?: string[]; thumbnail_text?: string[];
  thumbnail_prompt?: string; thumbnail_prompt_vi?: string; genres?: string[]; motifs?: string[]; motif_names?: string[];
  characters?: { name: string; role?: string }[];
  frames?: { at: number; path: string; score?: number }[];
  dir?: string; txt?: string;
};

export type LogoItem = { name: string; path: string; kb: number };
export type LogoList = { logos: LogoItem[]; default: LogoCfg | null };
export const logoUrl = (pathOrName: string) =>
  `/api/logos/file/${encodeURIComponent(pathOrName.split(/[\/]/).pop() || "")}`;

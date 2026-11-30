// Trình sửa quy trình dạng node (kiểu n8n) dùng React Flow.
// - Kéo node, kéo từ cổng ra (bên phải) sang node khác để nối dây; chọn dây/node rồi bấm Delete để xoá.
// - Bảng bên trái: thêm node. Bảng bên phải: cấu hình node đang chọn.
// - Tab "Lần chạy": tô màu node theo một job đã chạy (✓ xong, ‖ chờ duyệt, ! lỗi).
import { memo, useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  Background, Controls, Handle, MiniMap, Position, ReactFlow, ReactFlowProvider, addEdge, useEdgesState,
  useNodesState, useReactFlow, type Connection, type Edge, type Node, type NodeProps,
} from "@xyflow/react";
import {
  ArrowLeft, Bell, Check, CircleAlert, Download, Filter, Film, GitBranch, GitMerge, Globe, ImageIcon, Languages, Package, Pause, ScanSearch,
  Save, Send, StickyNote, Trash2, X, Zap, type LucideIcon,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { Checkbox } from "@/components/ui/checkbox";
import { ErrorAlert, Field } from "@/components/common";
import { usePoll } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import { api, type GNode, type Graph, type Job, type JobFull, type NodeType, type Workflow } from "@/api";
import { isAdmin, useUser } from "@/auth";

const GROUP_TEXT: Record<string, string> = { trigger: "Trigger", engine: "Engine", logic: "Logic", gate: "Cổng duyệt", notify: "Thông báo" };
const TYPE_ICON: Record<string, LucideIcon> = {
  "trigger.manual": Zap, "trigger.telegram": Send, "trigger.error": CircleAlert,
  "engine.download": Download, "engine.translate": Languages, "engine.check": Check, "engine.render": Film, "engine.detect_logo": ScanSearch, "engine.preview": ImageIcon, "engine.capcut_pack": Package,
  "logic.if": GitBranch, "logic.switch": Filter, "logic.merge": GitMerge, "gate.approve": Pause,
  "notify.telegram": Bell, "notify.webhook": Globe,
};

function TypeIcon({ type, className }: { type: string; className?: string }) {
  const I = TYPE_ICON[type] || Zap;
  return <I className={className} aria-hidden="true" />;
}

type VsData = { gn: GNode; nt?: NodeType; status?: string; ports: string[] };
type VsNode = Node<VsData, "vs">;
type NoteNode = Node<{ text: string; w: number }, "note">;
type AnyNode = VsNode | NoteNode;

function portsFor(nt: NodeType | undefined, params: Record<string, unknown>): string[] {
  if (!nt) return ["main"];
  if (nt.type === "logic.switch") {
    const cases = String(params.cases ?? "").split(",").map((c) => c.trim()).filter(Boolean);
    return [...cases, "khác"];
  }
  return nt.ports;
}

const PORT_TEXT: Record<string, string> = { true: "đúng", false: "sai", approved: "Duyệt", rejected: "Yêu cầu sửa" };

const VsNodeView = memo(function VsNodeView({ data, selected }: NodeProps<VsNode>) {
  const { gn, nt, status, ports } = data;
  const group = nt?.group || "logic";
  const kind = gn.type === "trigger.error" ? "error" : group;
  const badge = status === "done" ? "✓" : status === "waiting" ? "‖" : status === "failed" ? "!" : status === "running" ? "…" : status === "stopped" ? "■" : "";
  return (
    <div className={`fnode fnode-${kind}${selected ? " sel" : ""}${status === "none" ? " faded" : ""}`}>
      {nt?.inputs !== false && <Handle type="target" position={Position.Left} className="fport fport-in" />}
      <div className="fnode-box" title={nt?.help || gn.type}>
        <TypeIcon type={gn.type} className="size-6.5" />
      </div>
      {badge && <span className={`fbadge fbadge-${status}`}>{badge}</span>}
      {ports.map((p, i) => (
        <Handle key={p} id={p} type="source" position={Position.Right} className="fport fport-out"
          style={{ top: ports.length === 1 ? "50%" : `${((i + 1) * 100) / (ports.length + 1)}%` }}>
          {ports.length > 1 && <span className="fport-label">{PORT_TEXT[p] || p}</span>}
        </Handle>
      ))}
      <div className="fnode-label">
        <b>{gn.name || nt?.label}</b>
        <small>{nt?.label || gn.type}</small>
      </div>
    </div>
  );
});

const NoteView = memo(function NoteView({ data, selected }: NodeProps<NoteNode>) {
  return <div className={`fnote${selected ? " sel" : ""}`} style={{ width: data.w }}>{data.text}</div>;
});

const nodeTypes = { vs: VsNodeView, note: NoteView };

function toFlow(g: Graph, types: Map<string, NodeType>): { nodes: AnyNode[]; edges: Edge[] } {
  const nodes: AnyNode[] = g.nodes.map((n) => ({
    id: n.id, type: "vs", position: { x: n.x, y: n.y },
    data: { gn: n, nt: types.get(n.type), ports: portsFor(types.get(n.type), n.params || {}) },
  }));
  for (const t of g.notes || []) {
    nodes.push({ id: `note:${t.id}`, type: "note", position: { x: t.x, y: t.y }, data: { text: t.text, w: t.w || 220 } });
  }
  const edges: Edge[] = g.edges.map((e) => edgeOf(e.from, e.port || "main", e.to));
  return { nodes, edges };
}

function edgeOf(from: string, port: string, to: string): Edge {
  return {
    id: `${from}:${port}->${to}`, source: from, sourceHandle: port, target: to,
    label: port !== "main" ? PORT_TEXT[port] || port : undefined,
  };
}

function fromFlow(nodes: AnyNode[], edges: Edge[]): Graph {
  const out: Graph = { nodes: [], edges: [], notes: [] };
  for (const n of nodes) {
    if (n.type === "note") {
      const d = n.data as NoteNode["data"];
      out.notes!.push({ id: n.id.slice(5), x: Math.round(n.position.x), y: Math.round(n.position.y), w: d.w, text: d.text });
    } else {
      const d = n.data as VsData;
      out.nodes.push({ ...d.gn, x: Math.round(n.position.x), y: Math.round(n.position.y) });
    }
  }
  out.edges = edges.map((e) => ({ from: e.source, port: e.sourceHandle || "main", to: e.target }));
  return out;
}

export default function WorkflowEditor() {
  return (
    <ReactFlowProvider>
      <Editor />
    </ReactFlowProvider>
  );
}

function Editor() {
  const id = Number(useParams().id);
  const [search, setSearch] = useSearchParams();
  const { user } = useUser();
  const admin = isAdmin(user);
  const rf = useReactFlow();
  const typesQ = usePoll(() => api.get<NodeType[]>("/api/node-types"), []);
  const [wf, setWf] = useState<Workflow | null>(null);
  const [nodes, setNodes, onNodesChange] = useNodesState<AnyNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [selId, setSelId] = useState<string | null>(null);
  const [mode, setMode] = useState<"edit" | "exec">(search.get("job") ? "exec" : "edit");
  const [jobId, setJobId] = useState<number | null>(search.get("job") ? Number(search.get("job")) : null);
  const [err, setErr] = useState("");
  const [dirty, setDirty] = useState(false);
  const types = useMemo(() => new Map((typesQ.data || []).map((t) => [t.type, t])), [typesQ.data]);

  useEffect(() => {
    if (!typesQ.data) return;
    api.get<Workflow>(`/api/workflows/${id}`).then((w) => {
      setWf(w);
      const f = toFlow(w.graph, types);
      setNodes(f.nodes);
      setEdges(f.edges);
      setDirty(false);
      if (w.problems?.length) setErr("Sơ đồ đang có lỗi: " + w.problems.join("; "));
    }).catch((e) => setErr((e as Error).message));
  }, [id, typesQ.data, types, setNodes, setEdges]);

  // ---------------------------------------------------------------- lần chạy
  const jobsQ = usePoll(() => api.get<{ jobs: Job[] }>("/api/jobs?tab=all"), [], 0);
  const wfJobs = (jobsQ.data?.jobs || []).filter((j) => j.workflow_id === id).slice(0, 30);
  const runQ = usePoll(() => (jobId ? api.get<JobFull>(`/api/jobs/${jobId}`) : Promise.resolve(null)), [jobId], mode === "exec" ? 2500 : 0);
  const run = mode === "exec" ? runQ.data : null;

  const status = useMemo(() => {
    const m = new Map<string, { status: string; port: string }>();
    for (const r of run?.runs || []) m.set(r.node_id, { status: r.status, port: r.port });
    return m;
  }, [run]);

  const shownNodes = useMemo(() => nodes.map((n) => {
    if (n.type !== "vs") return n;
    const st = mode === "exec" ? status.get(n.id)?.status || "none" : undefined;
    return st === (n.data as VsData).status ? n : { ...n, data: { ...(n.data as VsData), status: st } };
  }), [nodes, status, mode]);

  const shownEdges = useMemo(() => edges.map((e) => {
    if (mode !== "exec") return { ...e, className: undefined, animated: false };
    const s = status.get(e.source);
    const went = !!s && s.status === "done" && (s.port || "main") === (e.sourceHandle || "main") && status.has(e.target);
    return { ...e, className: went ? "edge-ran" : "edge-idle", animated: went && status.get(e.target)?.status === "running" };
  }), [edges, status, mode]);

  // ---------------------------------------------------------------- sửa
  const onConnect = useCallback((c: Connection) => {
    if (!admin || mode !== "edit") return;
    const port = c.sourceHandle || "main";
    setEdges((es) => (es.some((e) => e.source === c.source && (e.sourceHandle || "main") === port && e.target === c.target)
      ? es : addEdge(edgeOf(c.source, port, c.target), es)));
    setDirty(true);
  }, [admin, mode, setEdges]);

  const sel = nodes.find((n) => n.id === selId) || null;

  function addNode(t: NodeType) {
    const center = rf.screenToFlowPosition({ x: window.innerWidth / 2, y: window.innerHeight / 2 });
    const base = t.type.split(".")[1] || "node";
    let i = 1;
    while (nodes.some((n) => n.id === `${base}${i}`)) i++;
    const params = Object.fromEntries(t.params.map((p) => [p.key, p.default]));
    const gn: GNode = { id: `${base}${i}`, type: t.type, name: t.label, x: center.x, y: center.y, params };
    setNodes((ns) => [...ns, { id: gn.id, type: "vs", position: { x: center.x, y: center.y }, data: { gn, nt: t, ports: portsFor(t, params) } }]);
    setSelId(gn.id);
    setDirty(true);
  }

  function addNote() {
    const center = rf.screenToFlowPosition({ x: window.innerWidth / 2, y: window.innerHeight / 3 });
    const nid = `note:n${Date.now().toString(36)}`;
    setNodes((ns) => [...ns, { id: nid, type: "note", position: center, data: { text: "Ghi chú…", w: 220 } }]);
    setSelId(nid);
    setDirty(true);
  }

  function updateSel(patch: Partial<GNode>) {
    setNodes((ns) => ns.map((n) => {
      if (n.id !== selId || n.type !== "vs") return n;
      const d = n.data as VsData;
      const gn = { ...d.gn, ...patch, params: { ...d.gn.params, ...(patch.params || {}) } };
      return { ...n, data: { ...d, gn, ports: portsFor(d.nt, gn.params) } };
    }));
    setDirty(true);
  }

  function updateNote(text: string, w?: number) {
    setNodes((ns) => ns.map((n) => (n.id === selId && n.type === "note" ? { ...n, data: { text, w: w ?? (n.data as NoteNode["data"]).w } } : n)));
    setDirty(true);
  }

  function removeSel() {
    if (!selId) return;
    setNodes((ns) => ns.filter((n) => n.id !== selId));
    setEdges((es) => es.filter((e) => e.source !== selId && e.target !== selId));
    setSelId(null);
    setDirty(true);
  }

  async function save() {
    if (!wf) return;
    setErr("");
    try {
      const w = await api.put<Workflow>(`/api/workflows/${wf.id}`, {
        name: wf.name, description: wf.description, active: !!wf.active, graph: fromFlow(nodes, edges),
      });
      setWf(w);
      setDirty(false);
      toast.success("Đã lưu quy trình");
    } catch (e) {
      setErr((e as Error).message);
    }
  }

  function pickJob(v: string) {
    const n = v ? Number(v) : null;
    setJobId(n);
    if (n) setSearch({ job: String(n) });
    else setSearch({});
  }

  if (!wf) return <div className="p-8"><ErrorAlert msg={err || typesQ.error} />{!err && <p className="text-muted-foreground">Đang tải…</p>}</div>;
  const editable = admin && mode === "edit";
  const groups = ["trigger", "engine", "logic", "gate", "notify"];

  return (
    <div className="flex h-svh min-h-[640px] flex-col">
      <header className="flex flex-wrap items-center gap-3 border-b bg-background px-4 py-3">
        <Button variant="ghost" size="icon" asChild aria-label="Về danh sách quy trình"><Link to="/workflows"><ArrowLeft /></Link></Button>
        <div className="flex min-w-60 flex-1 flex-col gap-1">
          {admin ? (
            <>
              <Input aria-label="Tên quy trình" className="h-8 border-transparent px-1.5 text-lg font-bold shadow-none hover:border-input" value={wf.name}
                onChange={(e) => { setWf({ ...wf, name: e.target.value }); setDirty(true); }} />
              <Input aria-label="Mô tả" className="h-7 border-transparent px-1.5 text-sm text-muted-foreground shadow-none hover:border-input" placeholder="Mô tả ngắn…"
                value={wf.description} onChange={(e) => { setWf({ ...wf, description: e.target.value }); setDirty(true); }} />
            </>
          ) : (
            <><h1 className="text-lg font-bold">{wf.name}</h1><span className="text-sm text-muted-foreground">{wf.description}</span></>
          )}
        </div>
        <Tabs value={mode} onValueChange={(v) => setMode(v as "edit" | "exec")}>
          <TabsList>
            <TabsTrigger value="edit">{admin ? "Sửa quy trình" : "Sơ đồ"}</TabsTrigger>
            <TabsTrigger value="exec">Lần chạy</TabsTrigger>
          </TabsList>
        </Tabs>
        {admin && (
          <div className="flex items-center gap-2">
            <Switch id="wf-active" checked={!!wf.active} onCheckedChange={(c) => { setWf({ ...wf, active: c ? 1 : 0 }); setDirty(true); }} />
            <Label htmlFor="wf-active">Đang bật</Label>
          </div>
        )}
        {admin && <Button size="lg" className="h-9" onClick={save} disabled={!dirty}><Save /> {dirty ? "Lưu" : "Đã lưu"}</Button>}
      </header>
      {err && <ErrorAlert msg={err} className="m-3 mb-0" />}
      {mode === "exec" && (
        <div className="flex flex-wrap items-center gap-3 border-b bg-background px-4 py-2 text-sm">
          <Label htmlFor="pick-job">Xem lần chạy của job</Label>
          <NativeSelect id="pick-job" value={jobId ? String(jobId) : ""} onChange={(e) => pickJob(e.target.value)}>
            <NativeSelectOption value="">— chọn job —</NativeSelectOption>
            {wfJobs.map((j) => <NativeSelectOption key={j.id} value={String(j.id)}>#{j.id} · {j.title} · {j.state}</NativeSelectOption>)}
          </NativeSelect>
          {run && <Link className="text-primary hover:underline" to={`/jobs/${run.id}`}>Mở job #{run.id}</Link>}
          <span className="ml-auto flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
            {([["bg-emerald-600", "xong"], ["bg-amber-500", "chờ duyệt"], ["bg-blue-600", "đang chạy"], ["bg-red-600", "lỗi"]] as const).map(([c, t]) => (
              <span key={t} className="flex items-center gap-1"><span className={cn("size-2.5 rounded-full", c)} />{t}</span>
            ))}
          </span>
        </div>
      )}

      <div className="relative flex min-h-0 flex-1">
        {editable && (
          <aside aria-label="Thêm node" className="flex w-52 shrink-0 flex-col gap-0.5 overflow-y-auto border-r bg-background p-2.5">
            {groups.map((g) => (
              <div key={g} className="flex flex-col gap-0.5">
                <div className="px-2 pt-2.5 pb-1 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">{GROUP_TEXT[g]}</div>
                {(typesQ.data || []).filter((t) => t.group === g).map((t) => (
                  <Button key={t.type} variant="ghost" className="h-9 justify-start" title={t.help} onClick={() => addNode(t)}>
                    <span className={cn("fnode-" + (t.type === "trigger.error" ? "error" : g), "flex size-6 items-center justify-center rounded-md border")}
                      style={{ background: "var(--nbg)", color: "var(--nc)", borderColor: "var(--nb)" }}>
                      <TypeIcon type={t.type} className="size-3.5" />
                    </span>
                    {t.label}
                  </Button>
                ))}
              </div>
            ))}
            <div className="px-2 pt-2.5 pb-1 text-[11px] font-semibold tracking-wide text-muted-foreground uppercase">Khác</div>
            <Button variant="ghost" className="h-9 justify-start" onClick={addNote}><StickyNote className="text-amber-600" /> Ghi chú</Button>
            <p className="mt-3 px-2 text-xs text-muted-foreground">Kéo từ chấm bên phải node sang node khác để nối dây. Chọn rồi bấm Delete để xoá.</p>
          </aside>
        )}

        <div className="min-w-0 flex-1 bg-[#fbfbfc]">
          <ReactFlow<AnyNode, Edge>
            nodes={shownNodes}
            edges={shownEdges}
            nodeTypes={nodeTypes}
            onNodesChange={(c) => { onNodesChange(c); if (editable) setDirty(true); }}
            onEdgesChange={(c) => { onEdgesChange(c); if (editable) setDirty(true); }}
            onConnect={onConnect}
            onNodeClick={(_, n) => setSelId(n.id)}
            onPaneClick={() => setSelId(null)}
            nodesDraggable={editable}
            nodesConnectable={editable}
            elementsSelectable
            deleteKeyCode={editable ? ["Delete", "Backspace"] : null}
            fitView
            fitViewOptions={{ padding: 0.15 }}
            minZoom={0.3}
            maxZoom={1.6}
          >
            <Background gap={20} size={1.2} />
            <Controls showInteractive={false} />
            <MiniMap pannable zoomable />
          </ReactFlow>
        </div>

        {sel && sel.type === "vs" && (
          <Inspector data={sel.data as VsData} editable={editable} onChange={updateSel} onRemove={removeSel}
            onClose={() => setSelId(null)} run={run?.runs.filter((r) => r.node_id === sel.id).slice(-1)[0]} />
        )}
        {sel && sel.type === "note" && (
          <aside aria-label="Ghi chú" className="flex w-80 shrink-0 flex-col gap-3 overflow-y-auto border-l bg-background p-4">
            <div className="flex items-center"><b className="flex-1">Ghi chú</b>
              <Button variant="ghost" size="icon" aria-label="Đóng" onClick={() => setSelId(null)}><X /></Button></div>
            <Field label="Nội dung">
              <Textarea rows={6} disabled={!editable} value={(sel.data as NoteNode["data"]).text} onChange={(e) => updateNote(e.target.value)} />
            </Field>
            {editable && <Button variant="destructive" onClick={removeSel}><Trash2 /> Xoá ghi chú</Button>}
          </aside>
        )}
      </div>
    </div>
  );
}

function Inspector({ data, editable, onChange, onRemove, onClose, run }: {
  data: VsData; editable: boolean; onChange: (p: Partial<GNode>) => void; onRemove: () => void; onClose: () => void;
  run?: JobFull["runs"][number];
}) {
  const { gn, nt } = data;
  const params = gn.params || {};
  const runTone: Record<string, string> = {
    done: "border-emerald-200 bg-emerald-50 text-emerald-900", failed: "border-red-200 bg-red-50 text-red-900",
    waiting: "border-amber-200 bg-amber-50 text-amber-900", running: "border-blue-200 bg-blue-50 text-blue-900",
  };
  return (
    <aside aria-label="Cấu hình node" className="flex w-84 shrink-0 flex-col gap-3.5 overflow-y-auto border-l bg-background p-4">
      <div className="flex items-start gap-2.5">
        <span className={cn("fnode-" + (gn.type === "trigger.error" ? "error" : nt?.group), "flex size-10 shrink-0 items-center justify-center rounded-lg border-2")}
          style={{ background: "var(--nbg)", color: "var(--nc)", borderColor: "var(--nb)" }}>
          <TypeIcon type={gn.type} className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="font-bold">{gn.name || nt?.label}</div>
          <div className="font-mono text-xs text-muted-foreground">{gn.type} · id {gn.id}</div>
        </div>
        <Button variant="ghost" size="icon" aria-label="Đóng" onClick={onClose}><X /></Button>
      </div>
      {nt?.help && <p className="text-sm text-muted-foreground">{nt.help}</p>}
      {run && (
        <div className={cn("rounded-lg border px-3 py-2 text-sm", runTone[run.status] || "bg-muted")}>
          <b>Lần chạy:</b> {run.status}{run.port && run.port !== "main" ? ` · nhánh “${run.port}”` : ""}{run.error ? ` — ${run.error}` : ""}
          {Object.keys(run.output || {}).length > 0 && (
            <pre className="mt-2 max-h-60 overflow-auto rounded-md bg-zinc-950 p-2.5 font-mono text-xs whitespace-pre-wrap text-zinc-200">
              {JSON.stringify(run.output, null, 2).slice(0, 3000)}
            </pre>
          )}
        </div>
      )}
      <Field label="Tên hiển thị">
        <Input disabled={!editable} value={gn.name} onChange={(e) => onChange({ name: e.target.value })} />
      </Field>
      {(nt?.params || []).map((p) => {
        const val = params[p.key] ?? p.default;
        const set = (v: unknown) => onChange({ params: { [p.key]: v } });
        if (p.kind === "bool") {
          return (
            <label key={p.key} className="flex items-start gap-2.5 text-sm">
              <Checkbox className="mt-0.5" disabled={!editable} checked={val === true || val === "true"} onCheckedChange={(c) => set(c === true)} />
              <span>{p.label}{p.help && <span className="block text-xs text-muted-foreground">{p.help}</span>}</span>
            </label>
          );
        }
        return (
          <Field key={p.key} label={p.label} hint={p.help}>
            {p.kind === "select" ? (
              <NativeSelect className="w-full" disabled={!editable} value={String(val ?? "")} onChange={(e) => set(e.target.value)}>
                {p.options.map((o) => <NativeSelectOption key={o} value={o}>{o || "(không)"}</NativeSelectOption>)}
              </NativeSelect>
            ) : p.kind === "textarea" ? (
              <Textarea rows={4} disabled={!editable} value={String(val ?? "")} onChange={(e) => set(e.target.value)} />
            ) : (
              <Input type={p.kind === "number" ? "number" : "text"} disabled={!editable} value={String(val ?? "")}
                onChange={(e) => set(p.kind === "number" ? (e.target.value === "" ? "" : Number(e.target.value)) : e.target.value)} />
            )}
          </Field>
        );
      })}
      {nt && nt.group !== "trigger" && (
        <Field label="Thử lại khi lỗi (lần)" hint="Chỉ áp dụng lỗi tạm thời (mạng, AI quá tải). Sai tham số / thiếu key thì không thử lại.">
          <Input type="number" min={0} max={5} disabled={!editable} value={String(params._retries ?? nt.retries)}
            onChange={(e) => onChange({ params: { _retries: Number(e.target.value) } })} />
        </Field>
      )}
      {(gn.type === "notify.telegram" || gn.type === "gate.approve" || gn.type === "notify.webhook") && (
        <p className="text-xs text-muted-foreground">Chèn dữ liệu bằng {"{job.id}"}, {"{job.title}"}, {"{vars.vi}"}, {"{vars.report.errors}"}, {"{error.message}"}…</p>
      )}
      {editable && <Button variant="destructive" onClick={onRemove}><Trash2 /> Xoá node</Button>}
    </aside>
  );
}

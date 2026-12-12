// Chi tiết job: tiến trình từng node, thẻ cổng duyệt, log trực tiếp, hoạt động + bình luận.
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { ArrowLeft, Check, ChevronDown, Lock, Play, RotateCcw, Pause, Trash2, X } from "lucide-react";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
  AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { ErrorAlert, Field, LabelChip, StatusBadge } from "@/components/common";
import { ago, clock, duration, fileName } from "@/lib/format";
import { usePoll } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import { api, type JobFull, type LogLine, type NodeRun } from "@/api";
import { isAdmin, useUser } from "@/auth";
import { FramePreview } from "@/components/FramePreview";
import { SuggestCard } from "@/components/SuggestCard";
import { CutCard } from "@/components/CutCard";
import { SocialClipCard } from "@/components/SocialClipCard";
import { ChatCard } from "@/components/ChatCard";

const RUN_TEXT: Record<string, string> = {
  done: "Xong", running: "Đang chạy", waiting: "Đang chờ duyệt", failed: "Lỗi", stopped: "Đã dừng", skipped: "Đã bỏ qua",
};
const DOT: Record<string, string> = {
  done: "bg-emerald-600 text-white", running: "bg-blue-600 text-white", waiting: "bg-amber-500 text-white",
  failed: "bg-red-600 text-white", stopped: "bg-zinc-400 text-white",
};

type Confirm = { title: string; desc: string; run: () => void } | null;

export default function JobPage() {
  const id = Number(useParams().id);
  const { user } = useUser();
  const nav = useNavigate();
  const { data: job, error, reload } = usePoll(() => api.get<JobFull>(`/api/jobs/${id}`), [id], 2500);
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState<Confirm>(null);
  const [filename, setFilename] = useState("");
  const canUseLocal = !!job && ["failed", "stopped"].includes(job.state) &&
    !!job.graph?.nodes.some((node) => node.id === job.cursor[0]?.node && node.type === "engine.download");
  const localVideos = usePoll(
    () => canUseLocal ? api.get<string[]>("/api/jobs/local-videos") : Promise.resolve([]),
    [canUseLocal, id], canUseLocal ? 4000 : 0,
  );

  async function act(path: string, body: unknown = {}, done = "") {
    setBusy(true);
    try {
      await api.post(`/api/jobs/${id}/${path}`, body);
      if (done) toast.success(done);
      await reload();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    try {
      await api.del(`/api/jobs/${id}`);
      toast.success("Đã xoá job (file trên máy vẫn giữ nguyên)");
      nav("/jobs");
    } catch (e) {
      toast.error((e as Error).message);
    }
  }

  if (!job) {
    return <div className="p-8"><ErrorAlert msg={error} />{!error && <p className="text-muted-foreground">Đang tải…</p>}</div>;
  }
  const steps = lastRuns(job.runs);
  const v = job.vars;
  const s = job.state;

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-5 p-6 md:p-8">
      <Link to="/jobs" className="flex w-fit items-center gap-1 text-sm text-primary hover:underline"><ArrowLeft className="size-4" /> Tất cả job</Link>
      <header className="flex flex-wrap items-start gap-4">
        <div className="min-w-72 flex-1">
          <h1 className="text-2xl font-bold tracking-tight">{job.title} <span className="font-mono text-xl font-normal text-muted-foreground">#{job.id}</span></h1>
          <div className="mt-1.5 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <StatusBadge tone={s} />
            <span>
              tạo từ {job.source === "telegram" ? "Telegram" : "dashboard"} · {ago(job.created_at)} · quy trình{" "}
              {job.workflow ? <Link className="text-primary hover:underline" to={`/workflows/${job.workflow.id}?job=${job.id}`}>{job.workflow.name}</Link> : "—"}
            </span>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          {["running", "queued"].includes(s) && <Button variant="outline" disabled={busy} onClick={() => act("pause", {}, "Đã gửi yêu cầu tạm dừng")}><Pause /> Tạm dừng</Button>}
          {s === "pausing" && <Button variant="outline" disabled>Đang lưu tiến độ…</Button>}
          {s === "stopped" && <Button disabled={busy} onClick={() => act("resume", {}, "Đã đưa vào hàng chờ")}><Play /> Tiếp tục</Button>}
          {s === "failed" && <Button disabled={busy} onClick={() => act("retry", {}, "Đã đưa vào hàng chờ")}><Play /> Chạy lại từ bước dở</Button>}
          {["failed", "stopped", "done", "waiting", "cancelled"].includes(s) && (
            <Button variant="outline" disabled={busy} onClick={() => setConfirm({
              title: "Chạy lại từ đầu?", desc: "Quy trình chạy lại từ trigger. File đã có (video, .zh.srt) sẽ được dùng lại, không tải lại.",
              run: () => act("restart", {}, "Đã đưa vào hàng chờ"),
            })}><RotateCcw /> Chạy lại từ đầu</Button>
          )}
          {!["running", "pausing", "cancelled"].includes(s) && <Button variant="outline" disabled={busy} onClick={() => act("close", {}, "Đã đóng job")}><X /> Đóng job</Button>}
          {isAdmin(user) && !["running", "pausing"].includes(s) && (
            <Button variant="destructive" onClick={() => setConfirm({
              title: "Xoá job này?", desc: "Chỉ xoá trong dashboard (lịch sử, log). File video / phụ đề trên máy vẫn giữ nguyên.", run: remove,
            })}><Trash2 /> Xoá</Button>
          )}
        </div>
      </header>
      {s === "stopped" && <p className="text-sm text-muted-foreground">Đã lưu vị trí trong quy trình và giữ các file trên máy. Bấm Tiếp tục khi muốn chạy lại bước đang dở.</p>}
      {s === "failed" && job.error && <ErrorAlert msg={`Lỗi: ${job.error}`} />}
      {s === "failed" && /api key|chưa chọn mô hình|key không đúng|hết lượt|HTTP 40[13]|HTTP 429/i.test(job.error || "") && (
        <p className="text-sm">Lỗi do key AI: <a href="#/ai-keys" className="font-medium text-primary underline">thêm / bật key ở trang Key AI</a> rồi bấm chạy lại job.</p>
      )}

      <div className="flex flex-wrap items-start gap-5">
        <div className="flex min-w-0 flex-[999_1_520px] flex-col gap-5">
          <Card className="gap-0 py-1">
            {steps.map((r) => (
              <div key={r.node_id} className={cn("flex items-center gap-3 px-4 py-2.5", r.status === "waiting" && "bg-amber-50", r.status === "running" && "bg-blue-50/60")}>
                <span className={cn("flex size-6 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-bold", DOT[r.status])}>
                  {r.status === "done" ? "✓" : r.status === "failed" ? "!" : r.status === "waiting" ? "‖" : "•"}
                </span>
                <span className="w-40 shrink-0 font-semibold">{r.node_name}</span>
                <span className="min-w-0 flex-1 text-sm text-muted-foreground">
                  {r.status === "running" ? `Đang chạy · ${Math.round(job.progress)}%` : RUN_TEXT[r.status] || r.status}
                  {r.attempt > 1 && ` · lần ${r.attempt}`}
                  {r.port && r.port !== "main" && ` · nhánh “${r.port}”`}
                  {r.error && <span className="text-red-700"> — {r.error}</span>}
                </span>
                <span className="font-mono text-xs text-muted-foreground">
                  {r.finished_at || r.status === "running" || r.status === "waiting" ? duration(r.started_at, r.finished_at) : ""}
                </span>
              </div>
            ))}
            {!steps.length && <p className="px-4 py-8 text-center text-muted-foreground">{s === "queued" ? "Đang chờ tới lượt chạy…" : "Chưa có bước nào chạy."}</p>}
          </Card>

          {canUseLocal && <Card>
            <CardHeader><CardTitle>Dùng video đã tải</CardTitle></CardHeader>
            <CardContent className="space-y-3">
              <p className="text-sm text-muted-foreground">
                Mở <a className="underline" href="https://snapany.com/download-bilibili-video" target="_blank" rel="noreferrer">SnapAny</a>,
                dán link Bilibili và lưu MP4 vào thư mục lưu video của Admin.
              </p>
              <ErrorAlert msg={localVideos.error} />
              <NativeSelect className="w-full" aria-label="Chọn file video" value={filename} onChange={(e) => setFilename(e.target.value)}>
                <NativeSelectOption value="">Chọn file video</NativeSelectOption>
                {localVideos.data?.map((name) => <NativeSelectOption key={name} value={name}>{name}</NativeSelectOption>)}
              </NativeSelect>
              <Button disabled={busy || !localVideos.data?.includes(filename)}
                onClick={() => void act("use-local-video", { filename }, "Đã gắn video và đưa job vào hàng chờ")}>
                Dùng file và chạy tiếp
              </Button>
            </CardContent>
          </Card>}
          <FramePreview job={job} onChanged={reload} editable={!["running", "queued"].includes(s)} />
          <CutCard job={job} onChanged={reload} />
          <SocialClipCard job={job} onChanged={reload} />
          <SuggestCard job={job} />
          {s === "waiting" && <GateCard job={job} busy={busy} onDecide={(ok, note) => act(ok ? "approve" : "reject", { note }, ok ? "Đã duyệt — quy trình chạy tiếp" : "Đã yêu cầu sửa")} />}
          <ChatCard job={job} onChanged={reload} />
          <Logs jobId={job.id} live={s === "running" || s === "pausing"} />
          <Activity job={job} onPosted={reload} />
        </div>

        <aside className="flex flex-[1_1_260px] flex-col gap-4">
          <SideCard title="Nhãn">
            <div className="flex flex-wrap gap-1.5">{job.labels.length ? job.labels.map((l) => <LabelChip key={l}>{l}</LabelChip>) : <span className="text-muted-foreground">—</span>}</div>
          </SideCard>
          <SideCard title="Nguồn">
            <a href={job.link} target="_blank" rel="noreferrer noopener" className="text-sm break-all text-primary hover:underline">{job.link}</a>
            {job.series && <p className="text-sm text-muted-foreground">Bộ phim: {job.series}</p>}
            {job.note && <p className="text-sm italic">“{job.note}”</p>}
          </SideCard>
          <SideCard title="File">
            {([["Video", v.video], ["Phụ đề gốc", v.src], ["Phụ đề Việt", v.vi], ["Video vietsub", v.out], ["Gói CapCut", v.capcut_dir]] as const).map(([k, p]) => (
              <div key={k} className="flex justify-between gap-3 text-sm">
                <span className="text-muted-foreground">{k}</span>
                <span className={cn("truncate font-mono text-xs", !p && "text-muted-foreground")} title={(p as string) || ""}>{fileName(p) || "chưa có"}</span>
              </div>
            ))}
            {typeof v.film_dir === "string" && <p className="text-xs break-all text-muted-foreground">Thư mục: {v.film_dir}</p>}
          </SideCard>
        </aside>
      </div>

      <AlertDialog open={!!confirm} onOpenChange={(o) => !o && setConfirm(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{confirm?.title}</AlertDialogTitle>
            <AlertDialogDescription>{confirm?.desc}</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Huỷ</AlertDialogCancel>
            <AlertDialogAction onClick={() => { confirm?.run(); setConfirm(null); }}>Đồng ý</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}

function SideCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Card className="gap-2 px-4 py-3.5">
      <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">{title}</h3>
      {children}
    </Card>
  );
}

function lastRuns(runs: NodeRun[]): NodeRun[] {
  const order: string[] = [];
  const last = new Map<string, NodeRun>();
  for (const r of runs) {
    if (r.node_type.startsWith("trigger")) continue;
    if (!last.has(r.node_id)) order.push(r.node_id);
    last.set(r.node_id, r);
  }
  return order.map((k) => last.get(k)!);
}

function GateCard({ job, busy, onDecide }: { job: JobFull; busy: boolean; onDecide: (ok: boolean, note: string) => void }) {
  const [note, setNote] = useState("");
  const rep = job.vars.report;
  const gateRun = [...job.runs].reverse().find((r) => r.status === "waiting");
  const gateNode = job.graph?.nodes.find((n) => n.id === job.gate_node);
  const frameGate = !!gateNode?.params?.attach_preview;
  if (frameGate) {
    return (
      <Card className="gap-0 overflow-hidden border-2 border-amber-500 py-0" aria-label="Cổng duyệt khung hình">
        <div className="flex items-center gap-3 border-b border-amber-200 bg-amber-50 px-5 py-3.5 text-amber-900">
          <Lock className="size-5" aria-hidden="true" />
          <div>
            <div className="font-bold">Cổng duyệt — {gateRun?.node_name || "Duyệt khung hình"}</div>
            <div className="text-sm">Xem ảnh ở trên: khung đỏ là logo cũ sẽ làm mờ, khung cam là dải che phụ đề gốc. Sai thì bấm “Sửa vùng”.</div>
          </div>
        </div>
        <CardContent className="flex flex-wrap gap-2 p-5">
          <Button size="lg" className="h-10 bg-emerald-700 hover:bg-emerald-800" disabled={busy} onClick={() => onDecide(true, "")}><Check /> Duyệt · xuất video</Button>
          <Button size="lg" variant="outline" className="h-10" disabled={busy} onClick={() => onDecide(false, "")}>Tạo lại ảnh &amp; gửi lại Telegram</Button>
        </CardContent>
      </Card>
    );
  }
  const items = rep?.items || [];
  const checks: [number | string, string, string][] = rep ? [
    [rep.cues ?? "?", rep.count_match === false ? `câu (bản gốc ${rep.src_cues})` : "câu, khớp số câu gốc", rep.count_match === false ? "text-amber-700" : ""],
    [rep.errors ?? 0, "lỗi (trống, còn chữ gốc…)", (rep.errors ?? 0) > 0 ? "text-red-700" : "text-emerald-700"],
    [rep.warnings ?? 0, "cảnh báo (đọc nhanh, chồng giờ)", (rep.warnings ?? 0) > 0 ? "text-amber-700" : "text-emerald-700"],
    [rep.names_fixed ?? 0, "tên sai đã tự sửa", "text-blue-700"],
  ] : [];
  return (
    <Card className="gap-0 overflow-hidden border-2 border-amber-500 py-0" aria-label="Cổng duyệt">
      <div className="flex items-center gap-3 border-b border-amber-200 bg-amber-50 px-5 py-3.5 text-amber-900">
        <Lock className="size-5" aria-hidden="true" />
        <div>
          <div className="font-bold">Cổng duyệt — {gateRun?.node_name || "Duyệt"}</div>
          <div className="text-sm">Quy trình đang dừng. Các bước sau chỉ chạy khi bạn bấm Duyệt.</div>
        </div>
      </div>
      <CardContent className="flex flex-col gap-4 p-5">
        {rep && (
          <div className="grid grid-cols-2 gap-2.5 md:grid-cols-4">
            {checks.map(([n, label, tone]) => (
              <div key={label} className="rounded-lg border px-3 py-2.5">
                <div className={cn("text-xl font-bold", tone)}>{n}</div>
                <div className="text-xs text-muted-foreground">{label}</div>
              </div>
            ))}
          </div>
        )}
        {items.length > 0 && (
          <div className="flex flex-col gap-1.5">
            <div className="text-sm font-semibold">Câu cần xem ({items.length}{items.length >= 50 ? "+" : ""})</div>
            {items.slice(0, 12).map((it) => (
              <div key={it.i} className="grid grid-cols-[70px_minmax(0,1fr)_minmax(0,1.3fr)_auto] items-start gap-3 rounded-md bg-muted px-3 py-2 text-sm">
                <span className="font-mono text-xs text-muted-foreground">{it.start.slice(0, 8)}</span>
                <span lang="zh" className="text-muted-foreground">{it.src || ""}</span>
                <span>{it.text || <i className="text-muted-foreground">(trống)</i>}</span>
                <StatusBadge tone={it.level === "err" ? "err" : "warn"}>{it.reasons.join(", ")}</StatusBadge>
              </div>
            ))}
          </div>
        )}
        {typeof job.vars.vi === "string" && (
          <p className="text-sm text-muted-foreground">
            Muốn sửa tay: mở <span className="font-mono">{fileName(job.vars.vi)}</span> bằng “Sửa phụ đề” trong app Subtitle Translator, lưu lại rồi bấm Duyệt.
          </p>
        )}
        <Field label="Ghi chú (gửi kèm khi yêu cầu sửa)">
          <Textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="vd: giữ nguyên tên Hỗn Độn Thần Chùy" />
        </Field>
        <div className="flex flex-wrap gap-2">
          <Button size="lg" className="h-10 bg-emerald-700 hover:bg-emerald-800" disabled={busy} onClick={() => onDecide(true, note)}><Check /> Duyệt · chạy tiếp</Button>
          <Button size="lg" variant="outline" className="h-10" disabled={busy} onClick={() => onDecide(false, note)}>Yêu cầu sửa (dịch lại)</Button>
        </div>
      </CardContent>
    </Card>
  );
}

function Logs({ jobId, live }: { jobId: number; live: boolean }) {
  const [lines, setLines] = useState<LogLine[]>([]);
  const [open, setOpen] = useState(live);
  const after = useRef(0);
  const box = useRef<HTMLPreElement>(null);

  useEffect(() => {
    after.current = 0;
    setLines([]);
  }, [jobId]);

  useEffect(() => {
    if (!open) return;
    let stop = false;
    const tick = async () => {
      try {
        const got = await api.get<LogLine[]>(`/api/jobs/${jobId}/logs?after=${after.current}`);
        if (got.length && !stop) {
          after.current = got[got.length - 1].id;
          setLines((l) => [...l, ...got].slice(-3000));
        }
      } catch { /* lần sau thử lại */ }
    };
    void tick();
    const t = window.setInterval(tick, live ? 1500 : 6000);
    return () => { stop = true; window.clearInterval(t); };
  }, [jobId, open, live]);

  useEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [lines]);

  return (
    <Card className="gap-0 py-0">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
        className="flex min-h-12 items-center gap-2 px-4 text-left font-semibold">
        <span className="flex-1">Nhật ký chạy {live && <span className="ml-1 inline-block size-2 animate-pulse rounded-full bg-blue-600" aria-label="đang chạy" />}</span>
        <ChevronDown className={cn("size-4 transition-transform", open && "rotate-180")} aria-hidden="true" />
      </button>
      {open && (
        <pre ref={box} className="max-h-96 overflow-auto rounded-b-xl bg-zinc-950 px-4 py-3 font-mono text-xs leading-relaxed whitespace-pre-wrap text-zinc-200">
          {lines.length ? lines.map((l) => `${clock(l.ts)}  ${l.msg}`).join("\n") : "Chưa có log."}
        </pre>
      )}
    </Card>
  );
}

function Activity({ job, onPosted }: { job: JobFull; onPosted: () => void }) {
  const [text, setText] = useState("");
  async function post() {
    if (!text.trim()) return;
    try {
      await api.post(`/api/jobs/${job.id}/comment`, { text });
      setText("");
      onPosted();
    } catch (e) {
      toast.error((e as Error).message);
    }
  }
  const av = (k: string, actor: string) => (k === "hook" ? "HK" : k === "system" ? "BOT" : actor.slice(0, 2).toUpperCase());
  const avTone: Record<string, string> = { hook: "bg-violet-100 text-violet-800", system: "bg-zinc-900 text-white", approve: "bg-emerald-700 text-white", reject: "bg-amber-600 text-white" };
  return (
    <Card>
      <CardHeader><CardTitle>Hoạt động</CardTitle></CardHeader>
      <CardContent className="flex flex-col gap-4">
        <ol className="ml-3.5 flex flex-col border-l-2">
          {job.events.filter((e) => !e.kind.startsWith("chat_")).map((e) => (
            <li key={e.id} className="relative flex gap-3 py-2 pl-5">
              <span className={cn("absolute -left-3.5 flex size-7 items-center justify-center rounded-full text-[10px] font-bold", avTone[e.kind] || "bg-primary text-primary-foreground")}>
                {av(e.kind, e.actor)}
              </span>
              <div className={cn("min-w-0 text-sm", e.kind === "comment" && "rounded-lg border bg-muted/50 px-3 py-2")}>
                <b>{e.actor}</b> {e.text}<span className="text-xs text-muted-foreground"> · {ago(e.created_at)}</span>
              </div>
            </li>
          ))}
        </ol>
        <div className="flex flex-col gap-2">
          <Textarea aria-label="Bình luận" rows={2} placeholder="Viết bình luận…" value={text} onChange={(e) => setText(e.target.value)} />
          <Button variant="outline" className="self-end" onClick={post} disabled={!text.trim()}>Bình luận</Button>
        </div>
      </CardContent>
    </Card>
  );
}

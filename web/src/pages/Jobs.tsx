// Danh sách job (giống danh sách issue): lọc theo trạng thái, khung "chờ bạn duyệt", tạo job mới từ link.
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Lock, Pause, Play, Plus, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { ErrorAlert, Field, LabelChip, PageHeader, StatusBadge } from "@/components/common";
import { ago } from "@/lib/format";
import { usePoll } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import { api, type Job, type WorkflowBrief } from "@/api";

type Tab = "open" | "waiting" | "closed";

export default function JobsPage() {
  const [tab, setTab] = useState<Tab>("open");
  const [q, setQ] = useState("");
  const [creating, setCreating] = useState(false);
  const [updating, setUpdating] = useState<number | null>(null);
  const { data, error, reload } = usePoll(
    () => api.get<{ jobs: Job[]; counts: Record<string, number> }>(`/api/jobs?tab=${tab}&q=${encodeURIComponent(q)}`),
    [tab, q], 3000);
  const waiting = usePoll(() => api.get<{ jobs: Job[] }>("/api/jobs?tab=waiting"), [], 4000);
  const jobs = data?.jobs || [];
  const counts = data?.counts || {};
  const stat = (s: string) => (tab === "open" ? jobs.filter((j) => j.state === s).length : "—");
  const gates = waiting.data?.jobs || [];

  async function changeJobState(job: Job) {
    setUpdating(job.id);
    try {
      await api.post(`/api/jobs/${job.id}/${job.state === "stopped" ? "resume" : "pause"}`, {});
      await reload();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setUpdating(null);
    }
  }

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-5 p-6 md:p-8">
      <PageHeader title="Job" desc="Mỗi phim / tập là một job. Quy trình chạy tự động và dừng ở cổng duyệt chờ bạn.">
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
          <Input type="search" aria-label="Tìm job" className="h-9 bg-background pl-8" placeholder="Tìm theo tên, link, bộ phim, #số…"
            value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <Button size="lg" className="h-9" onClick={() => setCreating(true)}><Plus /> Job mới</Button>
      </PageHeader>
      <ErrorAlert msg={error} />

      <section aria-label="Tóm tắt" className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {([["running", "Đang chạy", "bg-blue-600"], ["waiting", "Chờ bạn duyệt", "bg-amber-500"],
          ["failed", "Lỗi cần xử lý", "bg-red-600"], ["queued", "Trong hàng chờ", "bg-slate-400"]] as const).map(([s, l, dot]) => (
          <Card key={s} className="gap-1 px-4 py-3">
            <span className="flex items-center gap-2 text-sm text-muted-foreground"><span className={cn("size-2.5 rounded-full", dot)} />{l}</span>
            <span className="text-2xl font-bold">{stat(s)}</span>
          </Card>
        ))}
      </section>

      {gates.length > 0 && (
        <section aria-label="Đang chờ bạn duyệt" className="flex flex-col gap-2.5 rounded-xl border border-amber-200 bg-amber-50 p-4">
          <div className="flex items-center gap-2 font-semibold text-amber-900">
            <Lock className="size-4" aria-hidden="true" />
            {gates.length} job đang dừng ở cổng duyệt — không job nào tự chạy tiếp khi chưa có người duyệt
          </div>
          <div className="grid gap-2 md:grid-cols-2">
            {gates.slice(0, 6).map((j) => (
              <Link key={j.id} to={`/jobs/${j.id}`}
                className="flex min-h-12 items-center gap-3 rounded-lg border border-amber-200 bg-background px-3 py-2 hover:border-amber-400">
                <span className="font-mono text-sm text-muted-foreground">#{j.id}</span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{j.title}</span>
                  <span className="text-xs text-amber-900">
                    {j.vars.report ? `${j.vars.report.errors ?? 0} lỗi · ${j.vars.report.warnings ?? 0} cảnh báo · ${j.vars.cues ?? "?"} câu` : "chờ duyệt"}
                  </span>
                </span>
                <span className="text-sm font-semibold text-primary">Mở để duyệt →</span>
              </Link>
            ))}
          </div>
        </section>
      )}

      <Card className="gap-0 py-0">
        <div className="border-b px-3 py-2.5">
          <Tabs value={tab} onValueChange={(v) => setTab(v as Tab)}>
            <TabsList>
              <TabsTrigger value="open">Đang mở <span className="text-xs opacity-70">{counts.open ?? ""}</span></TabsTrigger>
              <TabsTrigger value="waiting">Chờ duyệt <span className="text-xs opacity-70">{counts.waiting ?? ""}</span></TabsTrigger>
              <TabsTrigger value="closed">Đã đóng <span className="text-xs opacity-70">{counts.closed ?? ""}</span></TabsTrigger>
            </TabsList>
          </Tabs>
        </div>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Job</TableHead>
              <TableHead className="w-60">Tiến trình</TableHead>
              <TableHead className="w-44">Trạng thái</TableHead>
              <TableHead className="w-44">Quy trình</TableHead>
              <TableHead className="w-28">Cập nhật</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {jobs.map((j) => (
              <TableRow key={j.id}>
                <TableCell className="pl-4 whitespace-normal">
                  <Link to={`/jobs/${j.id}`} className="font-semibold hover:text-primary hover:underline">{j.title}</Link>
                  <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
                    <span className="font-mono">#{j.id}</span>
                    {j.series && <span>· {j.series}</span>}
                    <span>· {j.source === "telegram" ? "Telegram" : "dashboard"}</span>
                    {j.labels.map((l) => <LabelChip key={l}>{l}</LabelChip>)}
                  </div>
                </TableCell>
                <TableCell><StepBar job={j} /></TableCell>
                <TableCell className="whitespace-normal">
                  <StatusBadge tone={j.state} />
                  {["running", "queued", "stopped"].includes(j.state) && (
                    <Button className="mt-1 flex" size="sm" variant="ghost" disabled={updating !== null}
                      onClick={() => changeJobState(j)}>
                      {j.state === "stopped" ? <><Play /> Tiếp tục</> : <><Pause /> Tạm dừng</>}
                    </Button>
                  )}
                  {j.state === "failed" && <div className="mt-1 line-clamp-2 text-xs text-red-700" title={j.error}>{j.error}</div>}
                </TableCell>
                <TableCell className="text-muted-foreground">{j.workflow?.name || "—"}</TableCell>
                <TableCell className="text-muted-foreground">{ago(j.updated_at)}</TableCell>
              </TableRow>
            ))}
            {!jobs.length && (
              <TableRow>
                <TableCell colSpan={5} className="py-10 text-center text-muted-foreground">
                  {tab === "open" ? "Chưa có job nào. Bấm “Job mới” hoặc gửi link cho bot Telegram." : "Không có job nào."}
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </Card>
      <NewJobDialog open={creating} onOpenChange={setCreating} onCreated={reload} />
    </div>
  );
}

const SEG: Record<string, string> = {
  done: "bg-emerald-600", running: "bg-blue-600", waiting: "bg-amber-500", failed: "bg-red-600", stopped: "bg-zinc-400",
};

export function StepBar({ job }: { job: Job }) {
  const steps = job.steps.filter((s) => !s.node_type.startsWith("trigger"));
  const cur = steps.find((s) => s.node_id === job.current_node);
  const text =
    ["running", "pausing", "stopped"].includes(job.state) && cur ? `${cur.node_name} · ${Math.round(job.progress)}%`
      : job.state === "waiting" ? `Dừng ở ${steps.find((s) => s.status === "waiting")?.node_name || "cổng duyệt"}`
        : job.state === "queued" ? (steps.length ? "Chờ chạy tiếp" : "Chưa bắt đầu")
          : `${steps.filter((s) => s.status === "done").length} bước xong`;
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex gap-0.5" aria-hidden="true">
        {(steps.length ? steps : [{ node_id: "x", status: "" }]).map((s) => (
          <span key={s.node_id} className={cn("h-1.5 flex-1 rounded-full bg-border", SEG[s.status])} />
        ))}
      </div>
      <span className="text-xs text-muted-foreground">{text}</span>
    </div>
  );
}

function NewJobDialog({ open, onOpenChange, onCreated }: { open: boolean; onOpenChange: (v: boolean) => void; onCreated: () => void }) {
  const nav = useNavigate();
  const wfs = usePoll(() => api.get<WorkflowBrief[]>("/api/workflows"), [open]);
  const empty = { source: "link", local_video: "", link: "", title: "", series: "", labels: "", note: "", workflow_id: "", episodes: "" };
  const [f, setF] = useState(empty);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  const active = (wfs.data || []).filter((w) => w.active);
  const local = f.source === "local";
  const videos = usePoll(() => open && local ? api.get<string[]>("/api/jobs/local-videos") : Promise.resolve([]), [open, local]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try {
      const j = await api.post<Job & { batch?: number[]; episodes_total?: number }>("/api/jobs", {
        link: local ? "" : f.link, local_video: local ? f.local_video : "",
        title: f.title, series: f.series, note: f.note, episodes: local ? "" : f.episodes,
        labels: f.labels.split(",").map((x) => x.trim()).filter(Boolean),
        workflow_id: f.workflow_id ? Number(f.workflow_id) : null,
      });
      setF(empty);
      onOpenChange(false);
      onCreated();
      if (j.batch && j.batch.length > 1) {
        toast.success(`Đã tạo ${j.batch.length}/${j.episodes_total} tập: job #${j.batch[0]}–#${j.batch[j.batch.length - 1]}, chạy lần lượt`);
      } else {
        nav(`/jobs/${j.id}`);
      }
    } catch (e2) {
      setErr((e2 as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Job mới</DialogTitle>
          <DialogDescription>Job vào hàng chờ ngay và chạy theo quy trình đã chọn.</DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="flex flex-col gap-4">
          <ErrorAlert msg={err} />
          <Field label="Nguồn video">
            <NativeSelect className="w-full" value={f.source} onChange={set("source")}>
              <NativeSelectOption value="link">Link video</NativeSelectOption>
              <NativeSelectOption value="local">Video đã tải</NativeSelectOption>
            </NativeSelect>
          </Field>
          {local ? (
            <Field label="Video đã tải">
              <ErrorAlert msg={videos.error} />
              <NativeSelect required className="w-full" value={f.local_video} onChange={set("local_video")}>
                <NativeSelectOption value="">{videos.data?.length ? "Chọn video" : "Chưa thấy video trong thư mục lưu"}</NativeSelectOption>
                {videos.data?.map((name) => <NativeSelectOption key={name} value={name}>{name}</NativeSelectOption>)}
              </NativeSelect>
            </Field>
          ) : (
            <Field label="Link video (Bilibili, Douyin…)">
              <Input required value={f.link} onChange={set("link")} placeholder="https://www.bilibili.com/video/BV…" />
            </Field>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Tên job" hint={local ? "Để trống = theo tên file" : "Để trống = theo link"}>
              <Input value={f.title} onChange={set("title")} placeholder="Quý Bạch tu tiên — tập 1130" />
            </Field>
            <Field label="Bộ phim (thư mục chung)" hint="Để trống với link nhiều tập = lấy tên tuyển tập. Các tập cùng bộ dùng chung thuật ngữ, mẫu che / logo">
              <Input value={f.series} onChange={set("series")} placeholder="Quy Bach tu tien" />
            </Field>
          </div>
          {!local && <Field label="Tập (link có nhiều tập)" hint="Để trống = tải cả bộ, mỗi tập một job · vd 1-10 · 1,3,5 · “này” = chỉ tập trong link">
            <Input value={f.episodes} onChange={set("episodes")} placeholder="tất cả" />
          </Field>}
          <Field label="Nhãn (cách nhau dấu phẩy)">
            <Input value={f.labels} onChange={set("labels")} placeholder="tu tiên, hài" />
          </Field>
          <Field label="Ghi chú">
            <Textarea rows={2} value={f.note} onChange={set("note")} placeholder="nam chính Quý Bạch…" />
          </Field>
          <Field label="Quy trình">
            <NativeSelect className="w-full" value={f.workflow_id} onChange={set("workflow_id")}>
              <NativeSelectOption value="">Mặc định ({active[0]?.name || "chưa có quy trình đang bật"})</NativeSelectOption>
              {active.map((w) => <NativeSelectOption key={w.id} value={String(w.id)}>{w.name}</NativeSelectOption>)}
            </NativeSelect>
          </Field>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Huỷ</Button>
            <Button disabled={busy}>{busy ? "Đang tạo…" : "Tạo job"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

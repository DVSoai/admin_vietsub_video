// Hook: "khi sự kiện → làm việc" (Telegram / webhook), bật tắt, gửi thử, lịch sử gửi.
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { ArrowRight, Pencil, Plus, Send, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Switch } from "@/components/ui/switch";
import { Table, TableBody, TableCell, TableRow } from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { ErrorAlert, Field, PageHeader, StatusBadge } from "@/components/common";
import { ago } from "@/lib/format";
import { usePoll } from "@/lib/hooks";
import { api, type Delivery, type Hook } from "@/api";
import { isAdmin, useUser } from "@/auth";

const EVENT_TEXT: Record<string, string> = {
  "job.created": "có job mới",
  "job.done": "job chạy xong",
  "job.failed": "job bị lỗi",
  "job.stopped": "job bị dừng",
  "gate.waiting": "job dừng ở cổng duyệt",
  "step.failed": "một bước bị lỗi",
  "step.finished": "xong một bước engine",
};

export default function HooksPage() {
  const { user } = useUser();
  const admin = isAdmin(user);
  const { data, error, reload } = usePoll(() => api.get<{ hooks: Hook[]; events: string[]; actions: string[] }>("/api/hooks"), [], 5000);
  const dl = usePoll(() => api.get<Delivery[]>("/api/hook-deliveries?limit=30"), [], 5000);
  const [edit, setEdit] = useState<Partial<Hook> | null>(null);

  async function toggle(h: Hook) {
    try {
      await api.put(`/api/hooks/${h.id}`, { ...h, enabled: !h.enabled });
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  }
  async function test(h: Hook) {
    try {
      const r = await api.post<{ ok: boolean; detail: string }>(`/api/hooks/${h.id}/test`);
      if (r.ok) toast.success(`Đã gửi thử “${h.name || h.event}”`);
      else toast.error(`Gửi thử lỗi: ${r.detail}`);
      reload();
      dl.reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  }
  async function remove(h: Hook) {
    if (!window.confirm(`Xoá hook “${h.name || h.event}”?`)) return;
    try {
      await api.del(`/api/hooks/${h.id}`);
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  }

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-5 p-6 md:p-8">
      <PageHeader title="Hook" desc="Khi một sự kiện xảy ra với job, hệ thống tự làm việc bạn đặt: báo Telegram hoặc gọi webhook (vd sang n8n).">
        {admin && <Button size="lg" className="h-9" onClick={() => setEdit({ event: "gate.waiting", action: "telegram", enabled: 1, match: {}, config: {} })}><Plus /> Thêm hook</Button>}
      </PageHeader>
      <ErrorAlert msg={error} />

      <Card className="gap-0 py-0">
        {(data?.hooks || []).map((h) => (
          <div key={h.id} className="flex flex-wrap items-center gap-3 border-b px-4 py-3.5 last:border-b-0">
            <div className="min-w-72 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-md bg-violet-50 px-2 py-0.5 font-mono text-xs text-violet-800">{h.event}</span>
                <ArrowRight className="size-4 text-muted-foreground" aria-hidden="true" />
                <b>{h.action === "telegram" ? "Gửi Telegram" : "Gọi webhook"}</b>
                {h.name && <span className="text-muted-foreground">· {h.name}</span>}
              </div>
              <div className="mt-1 text-sm text-muted-foreground">
                Khi {EVENT_TEXT[h.event] || h.event}
                {h.match?.label ? ` · chỉ job có nhãn “${h.match.label}”` : ""}
                {h.match?.node_type ? ` · chỉ node ${h.match.node_type}` : ""}
                {h.action === "webhook" && h.config.url ? ` · ${h.config.url}` : ""}
              </div>
            </div>
            <StatusBadge tone={!h.enabled ? "off" : h.last ? (h.last.ok ? "ok" : "err") : "queued"} title={h.last?.detail}>
              {!h.enabled ? "Đang tắt" : h.last ? `${h.last.ok ? "OK" : "Lỗi"} · ${ago(h.last.created_at)}` : "Chưa chạy"}
            </StatusBadge>
            {admin && (
              <div className="flex items-center gap-1.5">
                <Switch checked={!!h.enabled} onCheckedChange={() => toggle(h)} aria-label={`Bật/tắt hook ${h.name || h.event}`} />
                <Button variant="outline" size="sm" onClick={() => test(h)}><Send /> Gửi thử</Button>
                <Button variant="outline" size="sm" onClick={() => setEdit(h)}><Pencil /> Sửa</Button>
                <Button variant="ghost" size="icon" aria-label="Xoá hook" onClick={() => remove(h)}><Trash2 /></Button>
              </div>
            )}
          </div>
        ))}
        {!data?.hooks.length && <p className="px-4 py-10 text-center text-muted-foreground">Chưa có hook nào.</p>}
      </Card>

      <Card>
        <CardHeader><CardTitle>Lần gửi gần đây</CardTitle></CardHeader>
        <CardContent className="px-0">
          <Table>
            <TableBody>
              {(dl.data || []).map((d) => (
                <TableRow key={d.id}>
                  <TableCell className="pl-6 text-muted-foreground">{ago(d.created_at)}</TableCell>
                  <TableCell className="font-mono text-xs">{d.event}</TableCell>
                  <TableCell>{d.job_id ? <Link className="text-primary hover:underline" to={`/jobs/${d.job_id}`}>#{d.job_id}</Link> : <span className="text-muted-foreground">thử</span>}</TableCell>
                  <TableCell className="text-muted-foreground">{d.hook_name}</TableCell>
                  <TableCell className="max-w-md truncate" title={d.detail}>{d.detail}</TableCell>
                  <TableCell className="pr-6"><StatusBadge tone={d.ok ? "ok" : "err"}>{d.ok ? d.status || "OK" : "Lỗi"}</StatusBadge></TableCell>
                </TableRow>
              ))}
              {!dl.data?.length && <TableRow><TableCell className="py-8 text-center text-muted-foreground">Chưa gửi lần nào.</TableCell></TableRow>}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
      <HookDialog hook={edit} events={data?.events || []} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); reload(); }} />
    </div>
  );
}

function HookDialog({ hook, events, onClose, onSaved }: { hook: Partial<Hook> | null; events: string[]; onClose: () => void; onSaved: () => void }) {
  const [h, setH] = useState<Partial<Hook>>({});
  const [err, setErr] = useState("");
  useEffect(() => {
    setH({ match: {}, config: {}, ...(hook || {}) });
    setErr("");
  }, [hook]);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = { name: h.name || "", event: h.event, action: h.action, enabled: !!h.enabled, match: h.match || {}, config: h.config || {} };
    try {
      if (h.id) await api.put(`/api/hooks/${h.id}`, body);
      else await api.post("/api/hooks", body);
      toast.success("Đã lưu hook");
      onSaved();
    } catch (e2) {
      setErr((e2 as Error).message);
    }
  }
  const cfg = h.config || {};
  const match = h.match || {};
  return (
    <Dialog open={!!hook} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{h.id ? "Sửa hook" : "Hook mới"}</DialogTitle>
          <DialogDescription>Chọn sự kiện, điều kiện và việc cần làm.</DialogDescription>
        </DialogHeader>
        <form className="flex flex-col gap-4" onSubmit={submit}>
          <ErrorAlert msg={err} />
          <Field label="Tên (để nhận ra)">
            <Input value={h.name || ""} onChange={(e) => setH({ ...h, name: e.target.value })} placeholder="Báo chờ duyệt" />
          </Field>
          <Field label="Khi sự kiện">
            <NativeSelect className="w-full" value={h.event} onChange={(e) => setH({ ...h, event: e.target.value })}>
              {events.map((ev) => <NativeSelectOption key={ev} value={ev}>{ev} — {EVENT_TEXT[ev]}</NativeSelectOption>)}
            </NativeSelect>
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Chỉ job có nhãn">
              <Input value={match.label || ""} onChange={(e) => setH({ ...h, match: { ...match, label: e.target.value } })} placeholder="(mọi job)" />
            </Field>
            <Field label="Chỉ loại node">
              <Input value={match.node_type || ""} onChange={(e) => setH({ ...h, match: { ...match, node_type: e.target.value } })}
                placeholder="vd engine.dub hoặc engine.social_clip" />
            </Field>
          </div>
          <div className="flex flex-col gap-2">
            <Label>Thì làm</Label>
            <RadioGroup value={h.action} onValueChange={(v) => setH({ ...h, action: v as Hook["action"] })} className="grid gap-2 sm:grid-cols-2">
              {(["telegram", "webhook"] as const).map((a) => (
                <Label key={a} className="flex min-h-11 cursor-pointer items-center gap-2.5 rounded-lg border px-3 has-data-[state=checked]:border-primary has-data-[state=checked]:bg-primary/5">
                  <RadioGroupItem value={a} />{a === "telegram" ? "Gửi Telegram" : "Gọi webhook (n8n, …)"}
                </Label>
              ))}
            </RadioGroup>
          </div>
          {h.action === "telegram" ? (
            <Field label="Nội dung tin nhắn (để trống = mẫu mặc định)"
              hint="Cổng duyệt sẽ kèm nút Duyệt / Yêu cầu sửa (người bấm phải liên kết Telegram ID ở trang Người dùng).">
              <Textarea rows={3} value={cfg.text || ""} onChange={(e) => setH({ ...h, config: { ...cfg, text: e.target.value } })}
                placeholder="Job #{job.id} {job.title} lỗi ở {node.name}: {error}" />
            </Field>
          ) : (
            <Field label="URL" hint="POST JSON. Có WEBHOOK_SECRET thì kèm header X-Vietsub-Signature (HMAC SHA-256).">
              <Input value={cfg.url || ""} onChange={(e) => setH({ ...h, config: { ...cfg, url: e.target.value } })} placeholder="http://localhost:5678/webhook/vietsub" />
            </Field>
          )}
          <label className="flex items-center gap-2.5 text-sm">
            <Checkbox checked={!!h.enabled} onCheckedChange={(c) => setH({ ...h, enabled: c === true ? 1 : 0 })} /> Bật hook
          </label>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>Huỷ</Button>
            <Button>Lưu hook</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

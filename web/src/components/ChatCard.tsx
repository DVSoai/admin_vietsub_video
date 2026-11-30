// Ô chat của job: gõ yêu cầu sửa bằng lời → AI đề xuất các việc → bấm “Làm” mới thực hiện.
import { useEffect, useRef, useState, type FormEvent } from "react";
import { toast } from "sonner";
import { Bot, Check, Loader2, Send, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import { ago } from "@/lib/format";
import { api, type JobFull } from "@/api";

interface Plan { id: number; reply: string; actions: { type: string }[]; steps: string[] }

const EXAMPLES = [
  "Bỏ đoạn từ 10:25 tới hết, đó là giới thiệu phim khác",
  "Logo sang góc trên trái, nhỏ hơn chút",
  "Câu 15 dịch lại cho tự nhiên hơn",
  "Kỷ Bạch phải là Quý Bạch",
  "Dải che phụ đề gốc cao hơn một chút",
];

export function ChatCard({ job, onChanged }: { job: JobFull; onChanged: () => void }) {
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState<"" | "ask" | "apply">("");
  const end = useRef<HTMLDivElement>(null);
  const plan = (job.vars.chat_pending as Plan | null | undefined) || null;
  const events = job.events.filter((e) => e.kind.startsWith("chat_"));

  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [events.length, plan?.id]);

  async function send(e?: FormEvent) {
    e?.preventDefault();
    const text = msg.trim();
    if (!text) return;
    setBusy("ask");
    try {
      await api.post(`/api/jobs/${job.id}/chat`, { message: text });
      setMsg("");
    } catch (ex) {
      toast.error((ex as Error).message);
    } finally {
      setBusy("");
      onChanged();
    }
  }

  async function apply() {
    if (!plan) return;
    setBusy("apply");
    try {
      const r = await api.post<{ done: string[]; failed: string[] }>(`/api/jobs/${job.id}/chat/apply`, { id: plan.id });
      if (r.failed.length) toast.warning(`Có việc chưa làm được: ${r.failed.join("; ")}`);
      else toast.success("Đã làm xong");
    } catch (ex) {
      toast.error((ex as Error).message);
    } finally {
      setBusy("");
      onChanged();
    }
  }

  async function dismiss() {
    await api.post(`/api/jobs/${job.id}/chat/dismiss`).catch(() => undefined);
    onChanged();
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Bot className="size-4" /> Nhắn AI sửa job này</CardTitle>
        <CardDescription>
          Gõ yêu cầu bằng lời: cắt đoạn, đổi logo, che phụ đề gốc, sửa câu dịch, sửa tên, dịch lại… AI đề xuất việc cần làm,
          bấm <b>Làm</b> mới thực hiện. Dùng key ở trang Key AI.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {events.length > 0 && (
          <div className="flex max-h-96 flex-col gap-2 overflow-y-auto pr-1">
            {events.map((e) => (
              <div key={e.id} className={cn("max-w-[85%] rounded-lg px-3 py-2 text-sm whitespace-pre-line",
                e.kind === "chat_user" ? "self-end bg-primary text-primary-foreground" :
                  e.kind === "chat_done" ? "self-start border border-emerald-200 bg-emerald-50 text-emerald-900" : "self-start bg-muted")}>
                {e.text}
                <div className={cn("mt-0.5 text-[11px]", e.kind === "chat_user" ? "text-primary-foreground/70" : "text-muted-foreground")}>
                  {e.kind === "chat_user" ? e.actor : e.kind === "chat_done" ? `${e.actor} bấm Làm` : "AI"} · {ago(e.created_at)}
                </div>
              </div>
            ))}
            <div ref={end} />
          </div>
        )}
        {plan && plan.steps?.length > 0 && (
          <div className="flex flex-col gap-2 rounded-lg border border-primary/40 bg-primary/5 p-3">
            <span className="text-sm font-semibold">AI đề xuất làm:</span>
            <ol className="list-decimal pl-5 text-sm">{plan.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
            <div className="flex gap-2">
              <Button size="sm" disabled={!!busy} onClick={apply}>
                {busy === "apply" ? <Loader2 className="animate-spin" /> : <Check />} Làm
              </Button>
              <Button size="sm" variant="ghost" disabled={!!busy} onClick={dismiss}><X /> Bỏ qua</Button>
            </div>
            {busy === "apply" && <span className="text-xs text-muted-foreground">Cắt video có thể mất vài phút…</span>}
          </div>
        )}
        <form onSubmit={send} className="flex flex-col gap-2">
          <Textarea value={msg} onChange={(e) => setMsg(e.target.value)} rows={2} disabled={busy === "ask"}
            placeholder="vd: bỏ đoạn từ 10:25 tới hết, logo sang góc trái"
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void send(); } }} />
          <div className="flex flex-wrap items-center gap-1.5">
            {EXAMPLES.map((x) => (
              <button key={x} type="button" onClick={() => setMsg(x)}
                className="rounded-full border px-2.5 py-0.5 text-xs text-muted-foreground hover:bg-muted">{x}</button>
            ))}
            <Button type="submit" size="sm" className="ml-auto" disabled={!!busy || !msg.trim()}>
              {busy === "ask" ? <><Loader2 className="animate-spin" /> AI đang đọc…</> : <><Send /> Gửi</>}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

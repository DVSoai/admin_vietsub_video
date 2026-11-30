// Cắt bỏ đoạn không phải nội dung phim (giới thiệu phim khác ở cuối, quảng cáo ở đầu…): engine cắt video + dời giờ phụ đề.
import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { Loader2, Scissors } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/common";
import { api, type JobFull } from "@/api";

const mmss = (s?: number) => (s == null ? "?" : `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`);

export function CutCard({ job, onChanged }: { job: JobFull; onChanged: () => void }) {
  const [spec, setSpec] = useState("");
  const [busy, setBusy] = useState(false);
  const v = job.vars;
  if (!v.video) return null;
  const locked = ["running", "queued"].includes(job.state);
  const dur = v.preview?.duration;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const r = await api.post<{ cut_message: string }>(`/api/jobs/${job.id}/cut`, { remove: spec.trim() });
      toast.success(`Đã cắt — ${r.cut_message.replace(/^đã cắt,?\s*/, "") || "xong"}`);
      setSpec("");
      onChanged();
    } catch (ex) {
      toast.error((ex as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Scissors className="size-4" /> Cắt bỏ đoạn</CardTitle>
        <CardDescription>
          Bỏ đoạn không phải nội dung phim (giới thiệu phim khác ở cuối, quảng cáo ở đầu…). Video gốc giữ nguyên; phụ đề gốc và
          phụ đề Việt tự dời giờ cho khớp. Đang chờ duyệt thì tạo lại ảnh xem thử; job đã xong thì tự chạy lại từ bước Dò logo.
          {dur ? ` Video dài ${mmss(dur)}.` : ""}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        {v.cut && (
          <p className="text-sm">
            Đã cắt: <b>{(v.cut.history || [v.cut.spec]).join(" → ")}</b> · {mmss(v.cut.duration)} → {mmss(v.cut.new_duration)}
          </p>
        )}
        <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
          <Field label="Đoạn cần bỏ" className="min-w-64 flex-1"
            hint="Ví dụ: 10:25-hết (bỏ từ 10:25 tới cuối) · 0-0:05 (bỏ 5 giây đầu) · nhiều đoạn cách nhau dấu phẩy. Cắt lại lần nữa là cắt tiếp trên bản đã cắt.">
            <Input value={spec} onChange={(e) => setSpec(e.target.value)} placeholder="10:25-hết" disabled={locked || busy} />
          </Field>
          <Button type="submit" disabled={locked || busy || !spec.trim()}>
            {busy ? <><Loader2 className="animate-spin" /> Đang cắt… (vài phút)</> : <><Scissors /> Cắt</>}
          </Button>
        </form>
        {locked && <p className="text-xs text-muted-foreground">Job đang chạy — bấm Dừng hoặc đợi tới cổng duyệt rồi cắt.</p>}
      </CardContent>
    </Card>
  );
}

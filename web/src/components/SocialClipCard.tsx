import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { api, type JobFull } from "@/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Field } from "@/components/common";

function timeLabel(seconds: number) {
  const whole = Math.floor(seconds);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

export function SocialClipCard({ job, onChanged }: { job: JobFull; onChanged: () => void }) {
  const [start, setStart] = useState("");
  const [length, setLength] = useState("600");
  const [busy, setBusy] = useState(false);
  const clip = job.vars.social_clip;
  const locked = busy || ["queued", "running"].includes(job.state);
  const url = `/api/jobs/${job.id}/social-clip`;
  if (!job.vars.out) return null;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post(url, { start: start.trim() === "" ? null : Number(start), length: Number(length) });
      onChanged();
      toast.success("Đã xuất clip TikTok");
    } catch (error) {
      toast.error((error as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Clip TikTok</CardTitle>
        <CardDescription>Xuất bản dọc 9:16 riêng từ MP4 đã dựng, giữ nguyên tiếng của bản xuất.</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {clip && (
          <div className="space-y-2">
            <video key={clip.path} controls preload="metadata" className="max-h-96 w-full bg-black" src={url} />
            <a className="text-sm font-medium underline" href={`${url}?download=true`}>Tải MP4 TikTok</a>
            <p className="text-sm text-muted-foreground">{timeLabel(clip.start)} → {timeLabel(clip.end)}</p>
          </div>
        )}
        {!!clip?.choices?.length && (
          <div className="space-y-2">
            {clip.choices.map((choice) => (
              <Button key={choice.start} type="button" variant="outline" disabled={locked}
                className="h-auto w-full justify-start whitespace-normal text-left"
                onClick={() => { setStart(String(choice.start)); setLength(String(choice.end - choice.start)); }}>
                {timeLabel(choice.start)} → {timeLabel(choice.end)} · {choice.reason}
              </Button>
            ))}
          </div>
        )}
        <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
          <Field label="Bắt đầu (giây)" hint="Để trống để AI chọn theo phụ đề Việt">
            <Input type="number" min={0} step="any" value={start} onChange={(e) => setStart(e.target.value)} disabled={locked} />
          </Field>
          <Field label="Thời lượng (giây)">
            <Input required type="number" min={1} max={900} step="any" value={length} onChange={(e) => setLength(e.target.value)} disabled={locked} />
          </Field>
          <Button type="submit" disabled={locked}>{busy ? "Đang xuất…" : "Tạo clip"}</Button>
        </form>
      </CardContent>
    </Card>
  );
}

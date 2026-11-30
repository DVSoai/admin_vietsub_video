// Gợi ý đăng YouTube của job: tiêu đề, mô tả, hashtag, chữ + prompt thumbnail, mô-típ, khung hình đẹp (đã che chữ gốc).
import { useState, type ReactNode } from "react";
import { toast } from "sonner";
import { Copy, Sparkles } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import type { JobFull } from "@/api";

async function copy(text: string) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const t = document.createElement("textarea");
    t.value = text;
    document.body.appendChild(t);
    t.select();
    document.execCommand("copy");
    t.remove();
  }
  toast.success("Đã chép");
}

function CopyBtn({ text, label = "Chép" }: { text: string; label?: string }) {
  return (
    <Button variant="ghost" size="sm" className="h-7 shrink-0 gap-1 px-2 text-xs" onClick={() => copy(text)} title="Chép vào bộ nhớ tạm">
      <Copy className="size-3.5" /> {label}
    </Button>
  );
}

function Block({ title, copyText, children }: { title: string; copyText?: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between gap-2">
        <h4 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">{title}</h4>
        {copyText && <CopyBtn text={copyText} label="Chép hết" />}
      </div>
      {children}
    </section>
  );
}

export function SuggestCard({ job }: { job: JobFull }) {
  const sg = job.vars.suggest;
  const [big, setBig] = useState<number | null>(null);
  if (!sg) return null;
  const rev = job.vars.suggest_rev ?? 0;
  const frameUrl = (i: number) => `/api/jobs/${job.id}/suggest/frame/${i}?v=${rev}`;
  const frames = sg.frames || [];
  const motifs = sg.motif_names?.length ? sg.motif_names : sg.motifs || [];

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><Sparkles className="size-4" /> Tiêu đề & thumbnail YouTube</CardTitle>
        <CardDescription>
          {sg.error
            ? <span className="text-red-700">Không gợi ý được: {sg.error}</span>
            : <>AI đọc phụ đề Việt của tập để gợi ý. File đầy đủ: <span className="font-mono text-xs break-all">{sg.txt || sg.dir}</span></>}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        {!!sg.titles?.length && (
          <Block title="Tiêu đề">
            <ol className="flex flex-col gap-1">
              {sg.titles.map((t, i) => (
                <li key={i} className="flex items-center gap-2 rounded-md border px-3 py-1.5">
                  <span className="w-4 text-xs text-muted-foreground">{i + 1}</span>
                  <span className="min-w-0 flex-1 font-medium">{t}</span>
                  <CopyBtn text={t} />
                </li>
              ))}
            </ol>
          </Block>
        )}
        {(motifs.length > 0 || !!sg.genres?.length) && (
          <Block title="Thể loại & mô-típ">
            <div className="flex flex-wrap gap-1.5">
              {sg.genres?.map((g) => <Badge key={g} variant="outline">{g}</Badge>)}
              {motifs.map((m) => <Badge key={m} variant="secondary">{m}</Badge>)}
            </div>
          </Block>
        )}
        {sg.description && (
          <Block title="Mô tả" copyText={sg.description + (sg.hashtags?.length ? "\n\n" + sg.hashtags.join(" ") : "")}>
            <p className="text-sm whitespace-pre-line">{sg.description}</p>
          </Block>
        )}
        {!!sg.hashtags?.length && (
          <Block title="Hashtag" copyText={sg.hashtags.join(" ")}>
            <p className="text-sm text-primary">{sg.hashtags.join(" ")}</p>
          </Block>
        )}
        {!!sg.thumbnail_text?.length && (
          <Block title="Chữ trên thumbnail">
            <div className="flex flex-wrap gap-2">
              {sg.thumbnail_text.map((t, i) => (
                <div key={i} className="flex items-center gap-1 rounded-md bg-zinc-900 py-1 pr-1 pl-3 text-sm font-extrabold whitespace-pre-line text-yellow-300">
                  {t}
                  <CopyBtn text={t} label="" />
                </div>
              ))}
            </div>
          </Block>
        )}
        {sg.thumbnail_prompt && (
          <Block title="Prompt tạo ảnh thumbnail" copyText={sg.thumbnail_prompt}>
            <p className="rounded-md bg-muted px-3 py-2 font-mono text-xs">{sg.thumbnail_prompt}</p>
            {sg.thumbnail_prompt_vi && <p className="text-xs text-muted-foreground">{sg.thumbnail_prompt_vi}</p>}
            <p className="text-xs text-muted-foreground">Dán vào ChatGPT / Gemini kèm 1 thumbnail mẫu của kênh và 1 khung hình bên dưới.</p>
          </Block>
        )}
        {frames.length > 0 && (
          <Block title={`Khung hình đẹp (${frames.length}) — bấm để xem to`}>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {frames.map((f, i) => (
                <button key={i} type="button" onClick={() => setBig(i)} className="group relative overflow-hidden rounded-md border">
                  <img src={frameUrl(i)} alt={`Khung giây ${f.at}`} loading="lazy" className="aspect-video w-full object-cover transition group-hover:scale-105" />
                  <span className="absolute right-1 bottom-1 rounded bg-black/70 px-1.5 text-[11px] text-white">{Math.floor(f.at / 60)}:{String(Math.floor(f.at % 60)).padStart(2, "0")}</span>
                </button>
              ))}
            </div>
          </Block>
        )}
      </CardContent>
      <Dialog open={big !== null} onOpenChange={(o) => !o && setBig(null)}>
        <DialogContent className="sm:max-w-5xl">
          <DialogHeader><DialogTitle>Khung hình {big !== null ? big + 1 : ""}</DialogTitle></DialogHeader>
          {big !== null && <img src={frameUrl(big)} alt="" className="w-full rounded-md" />}
          {big !== null && <p className="font-mono text-xs break-all text-muted-foreground">{frames[big]?.path}</p>}
        </DialogContent>
      </Dialog>
    </Card>
  );
}

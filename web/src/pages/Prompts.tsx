// Prompt dịch: prompt chung + theo bộ phim (prompt, bảng thuật ngữ, bảng tên sai) — node Dịch / Kiểm tra tự dùng.
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Loader2, Plus, Trash2, Wand2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { ErrorAlert, Field, PageHeader } from "@/components/common";
import { usePoll } from "@/lib/hooks";
import { api } from "@/api";
import { isAdmin, useUser } from "@/auth";

interface PromptState { global: string; template: string; series: string[] }
interface Term { src: string; vi: string; note?: string }
interface Fix { wrong: string; right: string }
interface SeriesData { series: string; dir: string; prompt: string; glossary: Term[]; fixes: Fix[] }

export default function PromptsPage() {
  const { user } = useUser();
  const admin = isAdmin(user);
  const { data, error, reload } = usePoll(() => api.get<PromptState>("/api/prompts"), []);
  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-5 p-6 md:p-8">
      <PageHeader title="Prompt dịch"
        desc="Dặn AI cách dịch: văn phong, xưng hô, giữ tên Hán Việt… Prompt chung dùng cho mọi bộ phim; mỗi bộ phim thêm prompt riêng, bảng thuật ngữ (dịch cố định) và bảng tên sai (tự sửa sau khi dịch). Ghi chú khi bấm “Yêu cầu sửa” ở cổng duyệt phụ đề cũng được gửi kèm lúc dịch lại." />
      <ErrorAlert msg={error} />
      {data && <GlobalCard key={data.global} data={data} admin={admin} onSaved={reload} />}
      {data && <SeriesCard names={data.series} admin={admin} />}
    </div>
  );
}

function GlobalCard({ data, admin, onSaved }: { data: PromptState; admin: boolean; onSaved: () => void }) {
  const [text, setText] = useState(data.global);
  const [busy, setBusy] = useState(false);
  async function save() {
    setBusy(true);
    try {
      await api.put("/api/prompts/global", { text });
      toast.success("Đã lưu prompt chung — áp dụng từ lần dịch tới");
      onSaved();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle>Prompt chung (mọi bộ phim)</CardTitle>
        <CardDescription>Mỗi dòng một ý. Dòng bắt đầu bằng # là ghi chú, không gửi cho AI. Để trống = AI dịch theo mặc định của engine.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <Textarea value={text} onChange={(e) => setText(e.target.value)} rows={10} disabled={!admin} className="font-mono text-sm"
          placeholder="Vd: Xưng hô sư tôn – đồ nhi; tên người phiên âm Hán Việt…" />
        {admin && (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => {
              if (!text.trim() || confirm("Thay nội dung hiện tại bằng prompt mẫu tu tiên / huyền huyễn?")) setText(data.template);
            }}><Wand2 /> Dùng mẫu tu tiên / huyền huyễn</Button>
            <Button disabled={busy || text === data.global} onClick={save}>{busy && <Loader2 className="animate-spin" />} Lưu prompt chung</Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function SeriesCard({ names, admin }: { names: string[]; admin: boolean }) {
  const [series, setSeries] = useState(names[0] || "");
  const [custom, setCustom] = useState("");
  const [d, setD] = useState<SeriesData | null>(null);
  const [orig, setOrig] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const name = series === "__new" ? custom.trim() : series;

  useEffect(() => {
    if (!name) { setD(null); return; }
    let alive = true;
    api.get<SeriesData>(`/api/prompts/series/${encodeURIComponent(name)}`)
      .then((r) => { if (alive) { setD(r); setOrig(JSON.stringify(r)); setErr(""); } })
      .catch((e) => alive && setErr((e as Error).message));
    return () => { alive = false; };
  }, [name]);

  async function save() {
    if (!d) return;
    setBusy(true);
    try {
      const r = await api.put<SeriesData>(`/api/prompts/series/${encodeURIComponent(name)}`,
        { prompt: d.prompt, glossary: d.glossary, fixes: d.fixes });
      setD(r);
      setOrig(JSON.stringify(r));
      toast.success(`Đã lưu cho “${name}” — áp dụng từ lần dịch tới`);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const set = (patch: Partial<SeriesData>) => d && setD({ ...d, ...patch });
  const dirty = d && JSON.stringify(d) !== orig;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Theo bộ phim</CardTitle>
        <CardDescription>Lưu thành file trong thư mục bộ phim (prompt.txt, thuat_ngu.json, sua_ten.json), dùng chung cho mọi tập của bộ.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Bộ phim" className="min-w-60 flex-1">
            <NativeSelect className="w-full" value={series} onChange={(e) => setSeries(e.target.value)}>
              {!names.length && <NativeSelectOption value="">— chưa có bộ phim nào —</NativeSelectOption>}
              {names.map((n) => <NativeSelectOption key={n} value={n}>{n}</NativeSelectOption>)}
              <NativeSelectOption value="__new">+ Bộ phim khác (gõ tên)…</NativeSelectOption>
            </NativeSelect>
          </Field>
          {series === "__new" && (
            <Field label="Tên bộ phim (đúng như ô Bộ phim khi tạo job)" className="min-w-60 flex-1">
              <Input value={custom} onChange={(e) => setCustom(e.target.value)} placeholder="vd Quy Bach" />
            </Field>
          )}
        </div>
        <ErrorAlert msg={err} />
        {d && (
          <>
            <Field label="Prompt riêng cho bộ phim" hint="Vd: tên nhân vật chính, quan hệ giữa các nhân vật, giọng điệu riêng của phim.">
              <Textarea value={d.prompt} onChange={(e) => set({ prompt: e.target.value })} rows={5} disabled={!admin} className="font-mono text-sm"
                placeholder={"Nam chính: 季白 = Quý Bạch, gọi nữ chính là sư tỷ.\nNữ chính lạnh lùng, nói ngắn."} />
            </Field>
            <PairTable title="Bảng thuật ngữ — AI luôn dịch đúng như vầy" a="Tiếng Trung" b="Tiếng Việt" admin={admin}
              rows={d.glossary.map((t) => [t.src, t.vi])} placeholder={["季白", "Quý Bạch"]}
              onChange={(rows) => set({ glossary: rows.map(([src, vi], i) => ({ src, vi, note: d.glossary[i]?.note })) })} />
            <PairTable title="Bảng tên sai → đúng — tự sửa sau khi dịch" a="Sai" b="Đúng" admin={admin}
              rows={d.fixes.map((f) => [f.wrong, f.right])} placeholder={["Kỷ Bạch", "Quý Bạch"]}
              onChange={(rows) => set({ fixes: rows.map(([wrong, right]) => ({ wrong, right })) })} />
            <p className="font-mono text-xs break-all text-muted-foreground">{d.dir}</p>
            {admin && <Button className="self-start" disabled={busy || !dirty} onClick={save}>{busy && <Loader2 className="animate-spin" />} Lưu cho bộ phim này</Button>}
          </>
        )}
      </CardContent>
    </Card>
  );
}

function PairTable({ title, a, b, rows, onChange, admin, placeholder }: {
  title: string; a: string; b: string; rows: string[][]; onChange: (r: string[][]) => void; admin: boolean; placeholder: string[];
}) {
  const upd = (i: number, j: number, val: string) => onChange(rows.map((r, k) => (k === i ? (j ? [r[0], val] : [val, r[1]]) : r)));
  return (
    <section className="flex flex-col gap-2">
      <div className="flex items-center gap-2">
        <h3 className="flex-1 text-sm font-semibold">{title} ({rows.length})</h3>
        {admin && <Button variant="outline" size="sm" onClick={() => onChange([...rows, ["", ""]])}><Plus /> Thêm dòng</Button>}
      </div>
      {rows.length > 0 && (
        <div className="grid grid-cols-[1fr_1fr_auto] gap-2 text-sm">
          <span className="text-xs text-muted-foreground">{a}</span><span className="text-xs text-muted-foreground">{b}</span><span />
          {rows.map((r, i) => (
            <div key={i} className="contents">
              <Input value={r[0]} placeholder={placeholder[0]} disabled={!admin} onChange={(e) => upd(i, 0, e.target.value)} />
              <Input value={r[1]} placeholder={placeholder[1]} disabled={!admin} onChange={(e) => upd(i, 1, e.target.value)} />
              {admin ? (
                <Button variant="ghost" size="icon" aria-label="Xoá dòng" className="text-red-700"
                  onClick={() => onChange(rows.filter((_, k) => k !== i))}><Trash2 /></Button>
              ) : <span />}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

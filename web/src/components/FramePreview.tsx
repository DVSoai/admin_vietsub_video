// Ảnh xem thử trước / sau + trình kéo vùng: dải che phụ đề gốc (cam), vùng logo cũ (đỏ), logo của bạn.
import { useEffect, useRef, useState, type PointerEvent as RPointerEvent } from "react";
import { toast } from "sonner";
import { ImageIcon, Pencil, Plus, RefreshCw, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Field } from "@/components/common";
import { cn } from "@/lib/utils";
import { api, logoUrl, type Cover, type JobFull, type LogoCfg, type LogoList, type Overrides, type Region } from "@/api";

const DEFAULT_COVER: Cover = { mode: "blur", y_pct: 82, h_pct: 12, x_pct: 5, blur: 30 };
const MODE_TEXT: Record<string, string> = { blur: "Làm mờ", erase: "Xoá (nội suy nền)", box: "Phủ hộp màu", none: "Không che" };
const POS_TEXT: Record<string, string> = { tr: "Trên phải", tl: "Trên trái", br: "Dưới phải", bl: "Dưới trái", cover: "Giữa dải che phụ đề" };

function imgUrl(job: JobFull, i: number, kind: string) {
  return `/api/jobs/${job.id}/preview/${i}/${kind}?v=${job.vars.preview_rev ?? 0}`;
}

export function FramePreview({ job, onChanged, editable }: { job: JobFull; onChanged: () => void; editable: boolean }) {
  const pv = job.vars.preview;
  const [kind, setKind] = useState<"after" | "before">("before");
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  if (!pv?.frames?.length) return null;
  const ov = job.vars.render_overrides || {};
  const det = job.vars.logo_detect;

  async function regenerate() {
    setBusy(true);
    try {
      await api.post(`/api/jobs/${job.id}/preview`);
      toast.success("Đã tạo lại ảnh xem thử");
      onChanged();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><ImageIcon className="size-4" /> Khung hình xem thử</CardTitle>
        <CardDescription>
          <span className="font-semibold text-red-700">Khung đỏ</span>: logo cũ sẽ {MODE_TEXT[ov.regions?.[0]?.mode || "blur"].toLowerCase()} ·{" "}
          <span className="font-semibold text-orange-600">khung cam</span>: dải che phụ đề gốc · ảnh “Sau” giống hệt khi xuất.
          {det && (det.from_preset ? ` Dùng mẫu đã lưu của bộ phim “${det.series}”.` : ` Tự dò được ${det.found ?? 0} vùng logo.`)}
          {det?.note && ` ${det.note}`}
        </CardDescription>
        <CardAction className="flex gap-2">
          <Tabs value={kind} onValueChange={(v) => setKind(v as "after" | "before")}>
            <TabsList>
              <TabsTrigger value="before">Trước</TabsTrigger>
              <TabsTrigger value="after">Sau</TabsTrigger>
            </TabsList>
          </Tabs>
        </CardAction>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <div className="grid gap-3 md:grid-cols-2">
          {pv.frames.map((f, i) => (
            <figure key={i} className="flex flex-col gap-1">
              <img src={imgUrl(job, i, kind)} alt={`${kind === "before" ? "Trước" : "Sau"} — giây ${f.at}`}
                className="w-full rounded-lg border bg-black object-contain" />
              <figcaption className="text-xs text-muted-foreground">Giây {f.at}</figcaption>
            </figure>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
          <span>Che phụ đề gốc: <b className="text-foreground">{MODE_TEXT[ov.cover?.mode || "none"]}</b></span>
          <span>· Vùng logo cũ: <b className="text-foreground">{ov.regions?.length ?? 0}</b></span>
          <span>· Logo của bạn: <b className="text-foreground">{ov.logo?.path ? `${POS_TEXT[ov.logo.pos]}, ${ov.logo.size}%` : "không"}</b></span>
          {editable && (
            <span className="ml-auto flex gap-2">
              <Button variant="outline" disabled={busy} onClick={regenerate}><RefreshCw className={busy ? "animate-spin" : ""} /> Tạo lại ảnh</Button>
              <Button onClick={() => setEditing(true)}><Pencil /> Sửa vùng</Button>
            </span>
          )}
        </div>
      </CardContent>
      {editing && <RegionEditor job={job} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); onChanged(); }} />}
    </Card>
  );
}

type Drag = { kind: "cover" | "region"; idx: number; mode: "move" | "resize"; x0: number; y0: number; start: Region | Cover };

function RegionEditor({ job, onClose, onSaved }: { job: JobFull; onClose: () => void; onSaved: () => void }) {
  const init = job.vars.render_overrides || {};
  const [cover, setCover] = useState<Cover>({ ...DEFAULT_COVER, ...(init.cover || {}) });
  const [regions, setRegions] = useState<Region[]>((init.regions || []).map((r) => ({ ...r })));
  const [logo, setLogo] = useState<LogoCfg>({ path: "", pos: "tr", size: 12, opacity: 90, ...(init.logo || {}) });
  const [savePreset, setSavePreset] = useState(!!job.series);
  const [logos, setLogos] = useState<LogoList | null>(null);
  useEffect(() => { api.get<LogoList>("/api/logos").then(setLogos).catch(() => setLogos({ logos: [], default: null })); }, []);
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const drag = useRef<Drag | null>(null);

  useEffect(() => {
    const up = () => { drag.current = null; };
    window.addEventListener("pointerup", up);
    return () => window.removeEventListener("pointerup", up);
  }, []);

  function begin(e: RPointerEvent, kind: Drag["kind"], idx: number, mode: Drag["mode"]) {
    e.preventDefault();
    e.stopPropagation();
    (e.target as Element).setPointerCapture?.(e.pointerId);
    drag.current = { kind, idx, mode, x0: e.clientX, y0: e.clientY, start: kind === "cover" ? { ...cover } : { ...regions[idx] } };
  }

  function move(e: RPointerEvent) {
    const d = drag.current;
    const el = box.current;
    if (!d || !el) return;
    const rect = el.getBoundingClientRect();
    const dx = ((e.clientX - d.x0) / rect.width) * 100;
    const dy = ((e.clientY - d.y0) / rect.height) * 100;
    const clamp = (v: number, lo: number, hi: number) => Math.round(Math.min(hi, Math.max(lo, v)) * 100) / 100;
    if (d.kind === "cover") {
      const s = d.start as Cover;
      if (d.mode === "move") setCover({ ...cover, y_pct: clamp(s.y_pct + dy, 0, 100 - s.h_pct) });
      else setCover({ ...cover, h_pct: clamp(s.h_pct + dy, 2, 100 - s.y_pct) });
      return;
    }
    const s = d.start as Region;
    setRegions((rs) => rs.map((r, i) => {
      if (i !== d.idx) return r;
      if (d.mode === "move") return { ...r, x_pct: clamp(s.x_pct + dx, 0, 100 - s.w_pct), y_pct: clamp(s.y_pct + dy, 0, 100 - s.h_pct) };
      return { ...r, w_pct: clamp(s.w_pct + dx, 1, 100 - s.x_pct), h_pct: clamp(s.h_pct + dy, 1, 100 - s.y_pct) };
    }));
  }

  async function save() {
    setBusy(true);
    try {
      const overrides: Overrides = { cover, regions, logo };
      await api.put(`/api/jobs/${job.id}/overrides`, { overrides, save_preset: savePreset });
      await api.post(`/api/jobs/${job.id}/preview`);
      toast.success(savePreset ? "Đã lưu vùng (cả mẫu của bộ phim) và tạo lại ảnh" : "Đã lưu vùng và tạo lại ảnh");
      onSaved();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const raw = `/api/jobs/${job.id}/preview/0/raw?v=${job.vars.preview_rev ?? 0}`;
  const pv = job.vars.preview!;
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="flex max-h-[94svh] flex-col overflow-y-auto sm:max-w-5xl">
        <DialogHeader>
          <DialogTitle>Sửa vùng che và logo</DialogTitle>
          <DialogDescription>
            Kéo khung để di chuyển, kéo góc dưới phải để đổi cỡ. Khung cam: dải phụ đề gốc · khung đỏ: logo cũ cần xoá / làm mờ.
          </DialogDescription>
        </DialogHeader>
        {/* Giữ chỗ bằng padding-top theo tỉ lệ khung hình: aspect-ratio trong lưới của Dialog bị co lại làm form đè lên ảnh */}
        <div ref={box} className="relative h-0 w-full shrink-0 touch-none select-none overflow-hidden rounded-lg border bg-black"
          style={{ paddingTop: `${(100 * pv.height) / Math.max(1, pv.width)}%` }} onPointerMove={move}>
          <img src={raw} alt="Khung hình gốc" className="pointer-events-none absolute inset-0 size-full object-contain" draggable={false} />
          {cover.mode !== "none" && (
            <div role="button" tabIndex={0} aria-label="Dải che phụ đề gốc — kéo để di chuyển"
              className="absolute cursor-ns-resize border-[3px] border-orange-500 bg-orange-500/15"
              style={{ left: `${cover.x_pct}%`, width: `${100 - 2 * cover.x_pct}%`, top: `${cover.y_pct}%`, height: `${cover.h_pct}%` }}
              onPointerDown={(e) => begin(e, "cover", 0, "move")}>
              <span className="absolute -top-5 left-0 rounded bg-orange-500 px-1.5 text-[11px] font-semibold text-white">Phụ đề gốc</span>
              <span className="absolute right-0 bottom-0 size-3.5 translate-x-1/2 translate-y-1/2 cursor-ns-resize rounded-full border-2 border-white bg-orange-500"
                onPointerDown={(e) => begin(e, "cover", 0, "resize")} />
            </div>
          )}
          {regions.map((r, i) => (
            <div key={i} role="button" tabIndex={0} aria-label={`Vùng logo ${i + 1} — kéo để di chuyển`}
              className={cn("absolute cursor-move border-[3px] border-red-600 bg-red-600/15", r.enabled === false && "opacity-40")}
              style={{ left: `${r.x_pct}%`, top: `${r.y_pct}%`, width: `${r.w_pct}%`, height: `${r.h_pct}%` }}
              onPointerDown={(e) => begin(e, "region", i, "move")}>
              <span className="absolute -top-5 left-0 rounded bg-red-600 px-1.5 text-[11px] font-semibold text-white">Logo {i + 1}</span>
              <span className="absolute right-0 bottom-0 size-3.5 translate-x-1/2 translate-y-1/2 cursor-nwse-resize rounded-full border-2 border-white bg-red-600"
                onPointerDown={(e) => begin(e, "region", i, "resize")} />
            </div>
          ))}
          {logo.path && (
            <img aria-hidden="true" src={logoUrl(logo.path)} alt=""
              className={cn("pointer-events-none absolute object-contain outline-2 outline-dashed outline-emerald-400",
                logo.pos === "cover" ? "left-1/2 -translate-x-1/2 -translate-y-1/2" :
                  [logo.pos[0] === "t" ? "top-[3%]" : "bottom-[3%]", logo.pos[1] === "l" ? "left-[2%]" : "right-[2%]"])}
              style={{ width: `${logo.size}%`, opacity: (logo.opacity ?? 90) / 100,
                top: logo.pos === "cover" ? `${Math.min(100, cover.y_pct + cover.h_pct / 2)}%` : undefined }} />
          )}
        </div>

        <div className="grid gap-5 md:grid-cols-2">
          <section className="flex flex-col gap-3">
            <h3 className="font-semibold">Phụ đề gốc &amp; logo của bạn</h3>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Che phụ đề gốc">
                <NativeSelect className="w-full" value={cover.mode} onChange={(e) => setCover({ ...cover, mode: e.target.value as Cover["mode"] })}>
                  {(["blur", "erase", "box", "none"] as const).map((m) => <NativeSelectOption key={m} value={m}>{MODE_TEXT[m]}</NativeSelectOption>)}
                </NativeSelect>
              </Field>
              <Field label="Dải bắt đầu / cao (%)">
                <div className="flex gap-2">
                  <Input type="number" aria-label="Bắt đầu (%)" value={cover.y_pct} onChange={(e) => setCover({ ...cover, y_pct: Number(e.target.value) })} />
                  <Input type="number" aria-label="Cao (%)" value={cover.h_pct} onChange={(e) => setCover({ ...cover, h_pct: Number(e.target.value) })} />
                </div>
              </Field>
            </div>
            <Field label="Logo của bạn"
              hint={<>Chọn logo đã tải lên ở trang <a href="#/logos" className="underline">Logo kênh</a>.{logos?.default && !logo.path && " Có logo mặc định nhưng job này đang tắt logo."}</>}>
              <NativeSelect className="w-full" value={logo.path} onChange={(e) => {
                const path = e.target.value;
                const d = logos?.default;
                setLogo(path && !logo.path && d ? { ...d, path } : { ...logo, path });
              }}>
                <NativeSelectOption value="">Không chèn logo</NativeSelectOption>
                {logos?.logos.map((l) => <NativeSelectOption key={l.path} value={l.path}>{l.name}</NativeSelectOption>)}
                {logo.path && logos && !logos.logos.some((l) => l.path === logo.path) && (
                  <NativeSelectOption value={logo.path}>{logo.path}</NativeSelectOption>
                )}
              </NativeSelect>
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Vị trí logo">
                <NativeSelect className="w-full" value={logo.pos} onChange={(e) => setLogo({ ...logo, pos: e.target.value as LogoCfg["pos"] })}>
                  {(["tr", "tl", "br", "bl", "cover"] as const).map((p) => <NativeSelectOption key={p} value={p}>{POS_TEXT[p]}</NativeSelectOption>)}
                </NativeSelect>
              </Field>
              <Field label="Cỡ logo (% ngang)">
                <Input type="number" min={2} max={60} value={logo.size} onChange={(e) => setLogo({ ...logo, size: Number(e.target.value) })} />
              </Field>
            </div>
          </section>
          <section className="flex flex-col gap-3">
            <div className="flex items-center">
              <h3 className="flex-1 font-semibold">Vùng logo cũ ({regions.length})</h3>
              <Button variant="outline" size="sm" onClick={() => setRegions([...regions, { x_pct: 40, y_pct: 40, w_pct: 18, h_pct: 9, mode: "blur", blur: 25, start: 0, end: 0, enabled: true }])}>
                <Plus /> Thêm vùng
              </Button>
            </div>
            {!regions.length && <p className="text-sm text-muted-foreground">Không có vùng nào. Bấm “Thêm vùng” rồi kéo tới chỗ logo.</p>}
            {regions.map((r, i) => (
              <div key={i} className="grid grid-cols-[auto_1fr_80px_80px_auto] items-end gap-2 rounded-lg border p-2">
                <span className="pb-2 text-sm font-semibold text-red-700">#{i + 1}</span>
                <Field label="Cách xử lý">
                  <NativeSelect size="sm" className="w-full" value={r.mode} onChange={(e) => setRegions(regions.map((x, j) => (j === i ? { ...x, mode: e.target.value as Region["mode"] } : x)))}>
                    {(["blur", "erase", "box"] as const).map((m) => <NativeSelectOption key={m} value={m}>{MODE_TEXT[m]}</NativeSelectOption>)}
                  </NativeSelect>
                </Field>
                <Field label="Từ giây">
                  <Input className="h-7" type="number" min={0} value={r.start ?? 0} onChange={(e) => setRegions(regions.map((x, j) => (j === i ? { ...x, start: Number(e.target.value) } : x)))} />
                </Field>
                <Field label="Tới giây" hint={!r.end ? "0 = hết" : undefined}>
                  <Input className="h-7" type="number" min={0} value={r.end ?? 0} onChange={(e) => setRegions(regions.map((x, j) => (j === i ? { ...x, end: Number(e.target.value) } : x)))} />
                </Field>
                <Button variant="ghost" size="icon-sm" aria-label={`Xoá vùng ${i + 1}`} onClick={() => setRegions(regions.filter((_, j) => j !== i))}><Trash2 /></Button>
              </div>
            ))}
          </section>
        </div>
        <DialogFooter className="items-center gap-3">
          {job.series && (
            <label className="mr-auto flex items-center gap-2 text-sm">
              <Checkbox checked={savePreset} onCheckedChange={(c) => setSavePreset(c === true)} />
              Lưu làm mẫu cho bộ phim “{job.series}” (các tập sau dùng lại)
            </label>
          )}
          <Button variant="outline" onClick={onClose}>Huỷ</Button>
          <Button disabled={busy} onClick={save}>{busy ? "Đang tạo lại ảnh…" : "Lưu & tạo lại ảnh"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

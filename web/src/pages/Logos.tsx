// Logo kênh: tải ảnh logo lên, chọn logo mặc định (vị trí, cỡ, độ đậm) — mọi job mới tự chèn vào video / gói CapCut.
import { useRef, useState } from "react";
import { toast } from "sonner";
import { ImagePlus, Loader2, Star, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { ErrorAlert, Field, PageHeader } from "@/components/common";
import { cn } from "@/lib/utils";
import { usePoll } from "@/lib/hooks";
import { api, logoUrl, type LogoCfg, type LogoList } from "@/api";
import { isAdmin, useUser } from "@/auth";

export const POS_TEXT: Record<string, string> = { tr: "Trên phải", tl: "Trên trái", br: "Dưới phải", bl: "Dưới trái" };

function readB64(f: File): Promise<string> {
  return new Promise((ok, fail) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result));
    r.onerror = () => fail(new Error("Không đọc được file"));
    r.readAsDataURL(f);
  });
}

export default function LogosPage() {
  const { user } = useUser();
  const admin = isAdmin(user);
  const { data, error, setData } = usePoll(() => api.get<LogoList>("/api/logos"), []);
  const [uploading, setUploading] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  async function upload(files: FileList | null) {
    if (!files?.length) return;
    setUploading(true);
    try {
      let last: LogoList & { saved?: { path: string } } = data!;
      for (const f of Array.from(files)) {
        if (f.size > 5 * 1024 * 1024) throw new Error(`${f.name}: tối đa 5MB`);
        last = await api.post("/api/logos", { name: f.name, data: await readB64(f) });
      }
      setData(last);
      if (!last.default && last.saved) {          // logo đầu tiên: đặt luôn làm mặc định
        setData(await api.put<LogoList>("/api/logos/default", { path: last.saved.path, pos: "tr", size: 12, opacity: 90 }));
        toast.success("Đã tải lên và đặt làm logo mặc định");
      } else toast.success("Đã tải logo lên");
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setUploading(false);
      if (input.current) input.current.value = "";
    }
  }

  async function remove(name: string) {
    if (!confirm(`Xoá logo ${name}?`)) return;
    try {
      setData(await api.del<LogoList>(`/api/logos/${encodeURIComponent(name)}`));
    } catch (e) {
      toast.error((e as Error).message);
    }
  }

  const def = data?.default;
  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-5 p-6 md:p-8">
      <PageHeader title="Logo kênh"
        desc="Logo của bạn được chèn vào video đã che (gói CapCut) và video vietsub. Đặt một logo mặc định là mọi job mới tự chèn; từng job vẫn đổi được ở “Sửa vùng”.">
        {admin && (
          <>
            <input ref={input} type="file" accept="image/png,image/jpeg,image/webp" multiple hidden onChange={(e) => upload(e.target.files)} />
            <Button size="lg" className="h-9" disabled={uploading} onClick={() => input.current?.click()}>
              {uploading ? <Loader2 className="animate-spin" /> : <ImagePlus />} Tải logo lên
            </Button>
          </>
        )}
      </PageHeader>
      <ErrorAlert msg={error} />
      {data && (
        <>
          <DefaultCard key={JSON.stringify(data.default)} list={data} admin={admin} onSaved={setData} />
          <Card>
            <CardHeader>
              <CardTitle>Logo đã tải lên ({data.logos.length})</CardTitle>
              <CardDescription>Nên dùng ảnh PNG nền trong suốt. Tối đa 5MB.</CardDescription>
            </CardHeader>
            <CardContent>
              {!data.logos.length && <p className="py-6 text-center text-muted-foreground">Chưa có logo. Bấm “Tải logo lên”.</p>}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
                {data.logos.map((l) => {
                  const isDef = def?.path === l.path;
                  return (
                    <div key={l.name} className={cn("flex flex-col gap-2 rounded-lg border p-2", isDef && "border-primary ring-1 ring-primary")}>
                      <div className="flex aspect-video items-center justify-center rounded-md bg-[repeating-conic-gradient(#e5e7eb_0_25%,#fff_0_50%)] bg-[length:16px_16px] p-2">
                        <img src={logoUrl(l.name)} alt={l.name} className="max-h-full max-w-full object-contain" />
                      </div>
                      <div className="flex items-center gap-1">
                        <span className="min-w-0 flex-1 truncate text-xs" title={l.name}>{l.name}</span>
                        {isDef && <Badge className="shrink-0">Mặc định</Badge>}
                      </div>
                      {admin && (
                        <div className="flex gap-1">
                          {!isDef && (
                            <Button variant="outline" size="sm" className="h-7 flex-1 text-xs"
                              onClick={async () => setData(await api.put<LogoList>("/api/logos/default",
                                { path: l.path, pos: def?.pos || "tr", size: def?.size || 12, opacity: def?.opacity || 90 }))}>
                              <Star className="size-3.5" /> Đặt mặc định
                            </Button>
                          )}
                          <Button variant="ghost" size="sm" className="h-7 px-2 text-red-700" title="Xoá" onClick={() => remove(l.name)}>
                            <Trash2 className="size-3.5" />
                          </Button>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}

function DefaultCard({ list, admin, onSaved }: { list: LogoList; admin: boolean; onSaved: (l: LogoList) => void }) {
  const d = list.default;
  const [cfg, setCfg] = useState<LogoCfg>({ path: "", pos: "tr", size: 12, opacity: 90, ...(d || {}) });
  const [busy, setBusy] = useState(false);
  const dirty = JSON.stringify(cfg) !== JSON.stringify({ path: "", pos: "tr", size: 12, opacity: 90, ...(d || {}) });

  async function save() {
    setBusy(true);
    try {
      onSaved(await api.put<LogoList>("/api/logos/default", cfg));
      toast.success(cfg.path ? "Đã lưu logo mặc định — áp dụng cho job mới" : "Đã tắt logo mặc định");
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Logo mặc định cho mọi job</CardTitle>
        <CardDescription>
          Áp dụng ở bước “Dò logo” của job mới. Bộ phim đã có mẫu riêng (đã duyệt khung hình) thì dùng logo trong mẫu đó.
          Job đang chạy dở: mở job → “Sửa vùng” để chọn logo.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-wrap items-start gap-5">
        <div className="relative aspect-video w-full max-w-sm overflow-hidden rounded-lg border bg-gradient-to-br from-slate-700 to-slate-900">
          <span className="absolute inset-0 flex items-center justify-center text-xs text-white/40">khung video</span>
          {cfg.path && (
            <img src={logoUrl(cfg.path)} alt="Logo" className={cn("absolute object-contain",
              cfg.pos[0] === "t" ? "top-[3%]" : "bottom-[3%]", cfg.pos[1] === "l" ? "left-[2%]" : "right-[2%]")}
              style={{ width: `${cfg.size}%`, opacity: (cfg.opacity ?? 90) / 100 }} />
          )}
        </div>
        <div className="grid min-w-64 flex-1 gap-3 sm:grid-cols-2">
          <Field label="Logo" className="sm:col-span-2">
            <NativeSelect className="w-full" value={cfg.path} disabled={!admin} onChange={(e) => setCfg({ ...cfg, path: e.target.value })}>
              <NativeSelectOption value="">Không chèn logo</NativeSelectOption>
              {list.logos.map((l) => <NativeSelectOption key={l.path} value={l.path}>{l.name}</NativeSelectOption>)}
            </NativeSelect>
          </Field>
          <Field label="Vị trí">
            <NativeSelect className="w-full" value={cfg.pos} disabled={!admin} onChange={(e) => setCfg({ ...cfg, pos: e.target.value as LogoCfg["pos"] })}>
              {(["tr", "tl", "br", "bl"] as const).map((p) => <NativeSelectOption key={p} value={p}>{POS_TEXT[p]}</NativeSelectOption>)}
            </NativeSelect>
          </Field>
          <Field label={`Cỡ: ${cfg.size}% chiều ngang`}>
            <Input type="range" min={2} max={40} value={cfg.size} disabled={!admin} onChange={(e) => setCfg({ ...cfg, size: Number(e.target.value) })} />
          </Field>
          <Field label={`Độ đậm: ${cfg.opacity ?? 90}%`}>
            <Input type="range" min={10} max={100} step={5} value={cfg.opacity ?? 90} disabled={!admin}
              onChange={(e) => setCfg({ ...cfg, opacity: Number(e.target.value) })} />
          </Field>
          {admin && (
            <div className="flex items-end">
              <Button disabled={busy || !dirty} onClick={save}>{busy && <Loader2 className="animate-spin" />} Lưu mặc định</Button>
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

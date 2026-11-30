// Key AI: lấy key miễn phí, dán vào, engine thử gọi AI rồi lưu + bật. Key nằm trong settings.json của engine
// (mã hoá theo tài khoản Windows), dashboard chỉ thấy 4 ký tự cuối.
import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { CheckCircle2, ExternalLink, FlaskConical, KeyRound, Loader2, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Switch } from "@/components/ui/switch";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ErrorAlert, Field, PageHeader, StatusBadge } from "@/components/common";
import { usePoll } from "@/lib/hooks";
import { api } from "@/api";
import { isAdmin, useUser } from "@/auth";

interface Provider {
  name: string; kind: string; free: boolean; signup: string; note: string; local: boolean;
  enabled: boolean; model: string; model_retired: boolean; models: string[];
  keys: { n: number; tail: string }[]; selected: boolean; undecryptable: boolean; in_use: boolean;
}
interface KeyState { providers: Provider[]; in_use: string[]; problem: string }
interface TestRes { results: { provider: string; n: number; tail: string; ok: boolean; msg: string }[]; ok: number; total: number }

// Các bước lấy key (trang của nhà cung cấp có thể đổi chữ một chút).
const STEPS: Record<string, string[]> = {
  "Groq (miễn phí)": ["Đăng nhập bằng Google / GitHub", "Bấm “Create API Key”, đặt tên bất kỳ", "Copy key (bắt đầu bằng gsk_) dán vào ô trên"],
  "NVIDIA NIM (miễn phí)": ["Đăng nhập / tạo tài khoản NVIDIA (miễn phí)", "Bấm “Generate API Key”", "Copy key (bắt đầu bằng nvapi-) dán vào ô trên"],
  "Cerebras (miễn phí)": ["Đăng nhập bằng Google / email", "Vào mục API Keys, tạo key", "Copy key (bắt đầu bằng csk-) dán vào ô trên"],
  "Gemini": ["Đăng nhập tài khoản Google", "Bấm “Create API key”", "Copy key (bắt đầu bằng AIza) dán vào ô trên"],
  "OpenRouter": ["Đăng nhập", "Bấm “Create Key”", "Copy key (sk-or-v1-…) — chỉ model có đuôi :free là miễn phí"],
  "SiliconFlow (miễn phí)": ["Đăng ký (cần số điện thoại)", "Vào mục API 密钥 → 新建 (tạo key)", "Copy key (sk-…) dán vào ô trên"],
  "Zhipu GLM (miễn phí)": ["Đăng ký / đăng nhập", "Vào mục API Keys → 添加 (thêm key)", "Copy key dán vào ô trên"],
};

const short = (n: string) => n.replace(" (miễn phí)", "");

export default function AiKeysPage() {
  const { user } = useUser();
  const admin = isAdmin(user);
  const { data, error, reload, setData } = usePoll(() => api.get<KeyState>("/api/ai-keys"), []);
  const [testing, setTesting] = useState(false);
  const [test, setTest] = useState<TestRes | null>(null);

  async function testAll() {
    setTesting(true);
    try {
      const r = await api.post<TestRes>("/api/ai-keys/test");
      setTest(r);
      if (!r.total) toast.warning("Chưa có key nào đang dùng để thử");
      else if (r.ok === r.total) toast.success(`Cả ${r.total} key đều gọi được AI`);
      else toast.error(`${r.total - r.ok}/${r.total} key lỗi — xem bên dưới`);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setTesting(false);
    }
  }

  const free = data?.providers.filter((p) => p.free) ?? [];
  const other = data?.providers.filter((p) => !p.free && !p.local) ?? [];
  const onState = (s: KeyState) => setData(s);

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-5 p-6 md:p-8">
      <PageHeader title="Key AI"
        desc="Key dùng để dịch phụ đề và gợi ý tiêu đề. Lấy key miễn phí ở các nhà bên dưới, dán vào là engine tự thử rồi bật. Có nhiều key thì engine xoay vòng, nhà nào hết lượt tự chuyển nhà khác.">
        {admin && (
          <Button variant="outline" size="lg" className="h-9" onClick={testAll} disabled={testing}>
            {testing ? <Loader2 className="animate-spin" /> : <FlaskConical />} Thử các key đang dùng
          </Button>
        )}
      </PageHeader>
      <ErrorAlert msg={error} />
      {data && (data.problem
        ? <ErrorAlert msg={data.problem + ". Thêm ít nhất một key bên dưới."} />
        : (
          <Alert className="border-emerald-200 bg-emerald-50 text-emerald-900">
            <CheckCircle2 />
            <AlertDescription className="text-emerald-900">Job đang dùng: {data.in_use.map(short).join(", ")}</AlertDescription>
          </Alert>
        ))}
      {test && test.total > 0 && (
        <Card>
          <CardHeader><CardTitle>Kết quả thử key ({test.ok}/{test.total} được)</CardTitle></CardHeader>
          <CardContent className="flex flex-col gap-1 text-sm">
            {test.results.map((r, i) => (
              <div key={i} className="flex flex-wrap items-center gap-2">
                <StatusBadge tone={r.ok ? "ok" : "err"}>{r.ok ? "Được" : "Lỗi"}</StatusBadge>
                <span className="font-medium">{short(r.provider)}</span>
                {r.tail && <span className="font-mono text-xs text-muted-foreground">key {r.n} …{r.tail}</span>}
                <span className="text-muted-foreground">{r.msg}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      )}
      {admin && data && <AddKey providers={data.providers} onDone={onState} />}
      {data && (
        <>
          <h2 className="pt-2 text-lg font-semibold">Nhà có gói miễn phí</h2>
          <div className="grid gap-4 lg:grid-cols-2">
            {free.map((p) => <ProviderCard key={p.name} p={p} admin={admin} onState={onState} />)}
          </div>
          {other.length > 0 && (
            <details className="group">
              <summary className="cursor-pointer pt-2 text-lg font-semibold">Nhà trả phí / khác ({other.length})</summary>
              <div className="mt-3 grid gap-4 lg:grid-cols-2">
                {other.map((p) => <ProviderCard key={p.name} p={p} admin={admin} onState={onState} />)}
              </div>
            </details>
          )}
          <p className="text-xs text-muted-foreground">
            Key lưu trong file cài đặt của engine (mã hoá theo tài khoản Windows), dashboard chỉ hiện 4 ký tự cuối.
            Nếu app Subtitle Translator đang mở, hãy tắt app rồi mở lại sau khi sửa key ở đây — app đang mở có thể ghi đè lại cài đặt cũ khi đóng.
            Vertex AI service account và Base URL tùy chỉnh vẫn chỉnh trong app.
          </p>
          <Button variant="ghost" size="sm" className="self-start" onClick={() => reload()}>Tải lại</Button>
        </>
      )}
    </div>
  );
}

function AddKey({ providers, onDone }: { providers: Provider[]; onDone: (s: KeyState) => void }) {
  const [key, setKey] = useState("");
  const [prov, setProv] = useState("auto");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!key.trim()) return;
    setBusy(true);
    setErr("");
    try {
      const r = await api.post<{ provider: string; check: string; state: KeyState }>("/api/ai-keys", { key: key.trim(), provider: prov });
      toast.success(`Đã thêm key ${short(r.provider)} và bật — ${r.check}`);
      setKey("");
      onDone(r.state);
    } catch (ex) {
      setErr((ex as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><KeyRound className="size-4" /> Thêm key</CardTitle>
        <CardDescription>Dán key vừa copy. Để “Tự nhận” thì engine đoán nhà theo đầu key (gsk_, nvapi-, csk-, AIza…), thử gọi AI một câu rồi mới lưu.</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
          <Field label="API key" className="min-w-72 flex-[3_1_18rem]">
            <Input type="password" autoComplete="off" spellCheck={false} placeholder="dán key vào đây…" value={key}
              onChange={(e) => setKey(e.target.value)} />
          </Field>
          <Field label="Nhà cung cấp" className="flex-[1_1_12rem]">
            <NativeSelect value={prov} onChange={(e) => setProv(e.target.value)} className="w-full">
              <NativeSelectOption value="auto">Tự nhận theo key</NativeSelectOption>
              {providers.filter((p) => !p.local && p.kind !== "vertex_sa").map((p) => (
                <NativeSelectOption key={p.name} value={p.name}>{p.name}</NativeSelectOption>
              ))}
            </NativeSelect>
          </Field>
          <Button type="submit" size="lg" className="h-9" disabled={busy || !key.trim()}>
            {busy ? <><Loader2 className="animate-spin" /> Đang thử…</> : "Kiểm tra & lưu"}
          </Button>
        </form>
        <ErrorAlert msg={err} className="mt-3" />
      </CardContent>
    </Card>
  );
}

function ProviderCard({ p, admin, onState }: { p: Provider; admin: boolean; onState: (s: KeyState) => void }) {
  const [busy, setBusy] = useState(false);
  const [testMsg, setTestMsg] = useState<TestRes | null>(null);

  async function patch(body: Record<string, unknown>, ok?: string) {
    setBusy(true);
    try {
      const r = await api.patch<{ state: KeyState }>(`/api/ai-keys/${encodeURIComponent(p.name)}`, body);
      onState(r.state);
      if (ok) toast.success(ok);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function testOne() {
    setBusy(true);
    try {
      setTestMsg(await api.post<TestRes>(`/api/ai-keys/test?provider=${encodeURIComponent(p.name)}`));
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const has = p.keys.length > 0;
  const tone = p.in_use ? "ok" : has ? "warn" : "queued";
  const label = p.in_use ? "Đang dùng" : has ? (p.enabled ? "Bật nhưng thiếu model" : "Có key, đang tắt") : "Chưa có key";
  const steps = STEPS[p.name];
  const models = Array.from(new Set([p.model, ...p.models].filter(Boolean)));

  return (
    <Card className={p.in_use ? "border-emerald-300" : undefined}>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          {short(p.name)}
          {p.free && <Badge variant="outline">Miễn phí</Badge>}
          <StatusBadge tone={tone}>{label}</StatusBadge>
          {admin && has && (
            <Switch className="ml-auto" checked={p.enabled} disabled={busy} aria-label="Bật / tắt"
              onCheckedChange={(v) => patch({ enabled: v }, v ? `Đã bật ${short(p.name)}` : `Đã tắt ${short(p.name)}`)} />
          )}
        </CardTitle>
        {p.note && <CardDescription>{p.note}</CardDescription>}
      </CardHeader>
      <CardContent className="flex flex-col gap-3 text-sm">
        {p.undecryptable && <ErrorAlert msg="Key cũ không mở được trên tài khoản Windows này — hãy thêm lại key." />}
        {p.signup && (
          <div className="flex flex-col gap-1.5 rounded-md bg-muted/60 p-3">
            <a href={p.signup} target="_blank" rel="noreferrer noopener"
              className="inline-flex items-center gap-1 self-start font-medium text-primary hover:underline">
              Lấy key {p.free ? "miễn phí" : ""} <ExternalLink className="size-3.5" />
            </a>
            {steps && (
              <ol className="list-decimal pl-5 text-xs text-muted-foreground">
                {steps.map((s) => <li key={s}>{s}</li>)}
              </ol>
            )}
          </div>
        )}
        {has && (
          <div className="flex flex-col gap-1">
            <span className="text-xs font-semibold text-muted-foreground uppercase">Key đã lưu</span>
            {p.keys.map((k) => (
              <div key={k.n} className="flex items-center gap-2">
                <span className="font-mono text-xs">key {k.n} · …{k.tail}</span>
                {admin && (
                  <Button variant="ghost" size="sm" className="h-7 px-2 text-red-700" disabled={busy} title="Xoá key này"
                    onClick={() => confirm(`Xoá key …${k.tail} của ${short(p.name)}?`) && patch({ remove: [k.n] }, "Đã xoá key")}>
                    <Trash2 className="size-3.5" />
                  </Button>
                )}
              </div>
            ))}
          </div>
        )}
        {has && (
          <div className="flex flex-wrap items-end gap-2">
            <Field label="Model" className="min-w-56 flex-1"
              hint={p.model_retired ? "Model cũ đã bị nhà cung cấp tắt — engine tự dùng model này thay." : undefined}>
              <NativeSelect value={p.model} disabled={!admin || busy} className="w-full"
                onChange={(e) => patch({ model: e.target.value }, "Đã đổi model")}>
                {models.map((m) => <NativeSelectOption key={m} value={m}>{m}</NativeSelectOption>)}
              </NativeSelect>
            </Field>
            {admin && (
              <Button variant="outline" size="sm" className="h-9" disabled={busy} onClick={testOne}>
                {busy ? <Loader2 className="animate-spin" /> : <FlaskConical />} Thử key
              </Button>
            )}
          </div>
        )}
        {testMsg && testMsg.results.map((r, i) => (
          <div key={i} className={r.ok ? "text-emerald-700" : "text-red-700"}>
            {r.ok ? "✔" : "✖"} {r.tail ? `key ${r.n} …${r.tail}: ` : ""}{r.msg}
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

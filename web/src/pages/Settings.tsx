// Cài đặt: tình trạng engine / AI / Telegram (chỉ xem — sửa trong file .env và app Subtitle Translator) + đổi mật khẩu.
import { useState, type FormEvent, type ReactNode } from "react";
import { toast } from "sonner";
import { RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ErrorAlert, Field, PageHeader, StatusBadge } from "@/components/common";
import { usePoll } from "@/lib/hooks";
import { api } from "@/api";
import { useUser } from "@/auth";

interface System {
  engine: {
    ok: boolean; error?: string; protocol?: number; data_dir?: string; providers?: { name: string; keys: number; model: string }[];
    keys_undecryptable?: string[]; bili_login?: boolean; ffmpeg?: string; source_lang?: string; target_lang?: string;
  };
  engine_dir: string;
  media_dir: string;
  workers: number;
  running: number;
  telegram: { configured: boolean; chats: number; bot_running: boolean; last_error: string };
  webhook_signed: boolean;
}

export default function SettingsPage() {
  const { data, error, reload } = usePoll(() => api.get<System>("/api/system"), []);
  const [checking, setChecking] = useState(false);
  async function recheck() {
    setChecking(true);
    try {
      await api.get("/api/system?refresh=true");
      await reload();
    } finally {
      setChecking(false);
    }
  }
  const e = data?.engine;
  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-5 p-6 md:p-8">
      <PageHeader title="Cài đặt"
        desc={<>Key AI thêm ở trang <a href="#/ai-keys" className="underline">Key AI</a>. Kiểu chữ, che chữ, logo… chỉnh trong app Subtitle Translator (engine). Đường dẫn và Telegram chỉnh trong file <code className="font-mono">.env</code> của dashboard.</>}>
        <Button variant="outline" size="lg" className="h-9" onClick={recheck} disabled={checking}><RefreshCw className={checking ? "animate-spin" : ""} /> Kiểm tra lại engine</Button>
      </PageHeader>
      <ErrorAlert msg={error} />
      {data && (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader><CardTitle>Engine vietsub_video</CardTitle></CardHeader>
            <CardContent className="flex flex-col gap-2.5">
              <Row k="Trạng thái" v={<StatusBadge tone={e?.ok ? "ok" : "err"}>{e?.ok ? "Sẵn sàng" : "Lỗi"}</StatusBadge>} />
              {!e?.ok && <ErrorAlert msg={e?.error} />}
              <Row k="Thư mục engine" v={<code className="font-mono text-xs break-all">{data.engine_dir}</code>} />
              <Row k="Thư mục lưu job" v={<code className="font-mono text-xs break-all">{data.media_dir}</code>} />
              <Row k="Chạy song song" v={`${data.workers} job (đang chạy ${data.running})`} />
              {e?.ok && (
                <>
                  <Row k="Dịch" v={`${e.source_lang} → ${e.target_lang}`} />
                  <Row k="Nguồn AI" v={e.providers?.length
                    ? e.providers.map((p) => `${p.name} (${p.keys} key, ${p.model})`).join(" · ")
                    : <span className="text-red-700">Chưa có key — <a href="#/ai-keys" className="underline">thêm ở trang Key AI</a></span>} />
                  {!!e.keys_undecryptable?.length && <Row k="Key không mở được" v={<span className="text-red-700">{e.keys_undecryptable.join(", ")}</span>} />}
                  <Row k="Đăng nhập Bilibili" v={e.bili_login ? "Có (lấy được phụ đề có sẵn)" : "Chưa (đăng nhập trong app để lấy phụ đề)"} />
                  <Row k="ffmpeg" v={<code className="font-mono text-xs break-all">{e.ffmpeg || "không thấy"}</code>} />
                </>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Telegram &amp; webhook</CardTitle></CardHeader>
            <CardContent className="flex flex-col gap-2.5">
              <Row k="Bot Telegram" v={data.telegram.configured ? (data.telegram.bot_running ? "Đang chạy" : "Có token, chưa chạy (thiếu TELEGRAM_CHAT_IDS?)") : "Chưa cài (TELEGRAM_BOT_TOKEN)"} />
              <Row k="Chat được phép" v={`${data.telegram.chats} chat (TELEGRAM_CHAT_IDS)`} />
              {data.telegram.last_error && <Row k="Lỗi gần nhất" v={<span className="text-red-700">{data.telegram.last_error}</span>} />}
              <Row k="Ký webhook" v={data.webhook_signed ? "Có (HMAC SHA-256)" : "Chưa (đặt WEBHOOK_SECRET)"} />
            </CardContent>
          </Card>
          <ChangePassword />
        </div>
      )}
    </div>
  );
}

function Row({ k, v }: { k: string; v: ReactNode }) {
  return (
    <div className="grid grid-cols-[150px_minmax(0,1fr)] gap-3 text-sm">
      <span className="text-muted-foreground">{k}</span>
      <span>{v}</span>
    </div>
  );
}

function ChangePassword() {
  const { logout, user } = useUser();
  const [f, setF] = useState({ old: "", new: "", new2: "" });
  const [err, setErr] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault();
    setErr("");
    if (f.new !== f.new2) return setErr("Hai mật khẩu mới không khớp");
    try {
      await api.post("/api/auth/password", { old: f.old, new: f.new });
      toast.success("Đã đổi mật khẩu. Hãy đăng nhập lại.");
      logout();
    } catch (e2) {
      setErr((e2 as Error).message);
    }
  }
  if (user.source === "env") {
    return (
      <Card>
        <CardHeader><CardTitle>Đổi mật khẩu</CardTitle></CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          Tài khoản <b className="text-foreground">{user.username}</b> đang khai trong file <code className="font-mono">.env</code> (tạm thời).
          Muốn đổi mật khẩu: sửa <code className="font-mono">ADMIN_PASSWORD</code> trong <code className="font-mono">.env</code> rồi khởi động lại dashboard.
        </CardContent>
      </Card>
    );
  }
  return (
    <Card>
      <CardHeader><CardTitle>Đổi mật khẩu</CardTitle></CardHeader>
      <CardContent>
        <form className="flex flex-col gap-4" onSubmit={submit}>
          <ErrorAlert msg={err} />
          <Field label="Mật khẩu hiện tại"><Input type="password" autoComplete="current-password" required value={f.old} onChange={(e) => setF({ ...f, old: e.target.value })} /></Field>
          <Field label="Mật khẩu mới"><Input type="password" autoComplete="new-password" required minLength={8} value={f.new} onChange={(e) => setF({ ...f, new: e.target.value })} /></Field>
          <Field label="Nhập lại mật khẩu mới"><Input type="password" autoComplete="new-password" required value={f.new2} onChange={(e) => setF({ ...f, new2: e.target.value })} /></Field>
          <Button className="self-start">Đổi mật khẩu</Button>
        </form>
      </CardContent>
    </Card>
  );
}

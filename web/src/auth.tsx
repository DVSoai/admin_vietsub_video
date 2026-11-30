// Trạng thái đăng nhập + trang Đăng nhập / Tạo tài khoản admin đầu tiên.
import { createContext, useContext, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ErrorAlert, Field } from "@/components/common";
import { api, type User } from "@/api";

export const UserCtx = createContext<{ user: User; logout: () => void } | null>(null);

export function useUser() {
  const c = useContext(UserCtx);
  if (!c) throw new Error("useUser ngoài UserCtx");
  return c;
}

export const isAdmin = (u: User) => u.role === "admin";

export function Brand({ dark = false }: { dark?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <div className="flex size-9 items-center justify-center rounded-lg bg-primary text-sm font-bold text-primary-foreground">SP</div>
      <div className="leading-tight">
        <div className={dark ? "font-semibold text-white" : "font-semibold"}>S Phim Hay</div>
        <div className={dark ? "text-xs text-sidebar-foreground/70" : "text-xs text-muted-foreground"}>Admin Vietsub</div>
      </div>
    </div>
  );
}

export function LoginPage({ needsSetup, onDone }: { needsSetup: boolean; onDone: (u: User) => void }) {
  const [f, setF] = useState({ username: "", password: "", password2: "", display_name: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });

  async function submit(e: FormEvent) {
    e.preventDefault();
    setErr("");
    if (needsSetup && f.password !== f.password2) return setErr("Hai mật khẩu không khớp");
    setBusy(true);
    try {
      const r = needsSetup
        ? await api.post<{ user: User }>("/api/auth/setup", { username: f.username, password: f.password, display_name: f.display_name })
        : await api.post<{ user: User }>("/api/auth/login", { username: f.username, password: f.password });
      onDone(r.user);
    } catch (e2) {
      setErr((e2 as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-svh items-center justify-center bg-muted/60 p-4">
      <Card className="w-full max-w-sm">
        <CardHeader className="gap-4">
          <Brand />
          <div>
            <CardTitle className="text-xl">{needsSetup ? "Tạo tài khoản admin" : "Đăng nhập"}</CardTitle>
            <CardDescription>
              {needsSetup
                ? "Lần đầu chạy dashboard: tạo tài khoản quản trị. Sau đó admin thêm người khác ở trang Người dùng."
                : "Đăng nhập để quản lý job, quy trình và hook."}
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent>
          <form onSubmit={submit} className="flex flex-col gap-4">
            <ErrorAlert msg={err} />
            <Field label="Tên đăng nhập">
              <Input autoFocus autoComplete="username" value={f.username} onChange={set("username")} required />
            </Field>
            {needsSetup && (
              <Field label="Tên hiển thị">
                <Input value={f.display_name} onChange={set("display_name")} placeholder="vd Dev" />
              </Field>
            )}
            <Field label="Mật khẩu">
              <Input type="password" autoComplete={needsSetup ? "new-password" : "current-password"} value={f.password}
                onChange={set("password")} required minLength={needsSetup ? 8 : 1} />
            </Field>
            {needsSetup && (
              <Field label="Nhập lại mật khẩu" hint="Ít nhất 8 ký tự, có cả chữ và số.">
                <Input type="password" autoComplete="new-password" value={f.password2} onChange={set("password2")} required />
              </Field>
            )}
            <Button size="lg" className="h-10" disabled={busy}>
              {busy ? "Đang xử lý…" : needsSetup ? "Tạo tài khoản và vào dashboard" : "Đăng nhập"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}

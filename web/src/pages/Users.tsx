// Quản lý tài khoản (chỉ admin): thêm, đổi vai trò, khoá, đặt lại mật khẩu, liên kết Telegram ID.
import { useState, type FormEvent } from "react";
import { toast } from "sonner";
import { KeyRound, Lock, LockOpen, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ErrorAlert, Field, LabelChip, PageHeader, StatusBadge } from "@/components/common";
import { ago } from "@/lib/format";
import { usePoll } from "@/lib/hooks";
import { api, type User } from "@/api";
import { useUser } from "@/auth";

export default function UsersPage() {
  const { user: me } = useUser();
  const { data, error, reload } = usePoll(() => api.get<User[]>("/api/users"), []);
  const [adding, setAdding] = useState(false);
  const [resetFor, setResetFor] = useState<User | null>(null);
  const [tgFor, setTgFor] = useState<User | null>(null);

  async function patch(u: User, body: Record<string, unknown>, ok = "") {
    try {
      await api.patch(`/api/users/${u.id}`, body);
      if (ok) toast.success(ok);
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  }
  async function remove(u: User) {
    if (!window.confirm(`Xoá tài khoản ${u.username}?`)) return;
    try {
      await api.del(`/api/users/${u.id}`);
      reload();
    } catch (e) {
      toast.error((e as Error).message);
    }
  }

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-5 p-6 md:p-8">
      <PageHeader title="Người dùng" desc="Admin: sửa quy trình, hook, người dùng. Thành viên: xem, tạo job, duyệt, bình luận.">
        <Button size="lg" className="h-9" onClick={() => setAdding(true)}><Plus /> Thêm người</Button>
      </PageHeader>
      <ErrorAlert msg={error} />
      <Card className="gap-0 py-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Tài khoản</TableHead><TableHead>Vai trò</TableHead><TableHead>Telegram ID</TableHead>
              <TableHead>Đăng nhập gần nhất</TableHead><TableHead>Trạng thái</TableHead><TableHead className="pr-4 text-right">Thao tác</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {(data || []).map((u) => (
              <TableRow key={u.id}>
                <TableCell className="pl-4">
                  <b>{u.display_name}</b> <span className="font-mono text-xs text-muted-foreground">@{u.username}</span>{" "}
                  {u.id === me.id && <LabelChip>bạn</LabelChip>}{" "}
                  {u.source === "env" && <span title="Tài khoản khai trong file .env — đổi mật khẩu ở .env rồi khởi động lại"><LabelChip>.env</LabelChip></span>}
                </TableCell>
                <TableCell>
                  <NativeSelect size="sm" aria-label={`Vai trò của ${u.username}`} value={u.role} disabled={u.source === "env"}
                    onChange={(e) => patch(u, { role: e.target.value }, "Đã đổi vai trò")}>
                    <NativeSelectOption value="admin">Admin</NativeSelectOption>
                    <NativeSelectOption value="member">Thành viên</NativeSelectOption>
                  </NativeSelect>
                </TableCell>
                <TableCell><Button variant="ghost" size="sm" onClick={() => setTgFor(u)}>{u.telegram_id || "Liên kết…"}</Button></TableCell>
                <TableCell className="text-muted-foreground">{ago(u.last_login)}</TableCell>
                <TableCell><StatusBadge tone={u.active ? "ok" : "off"}>{u.active ? "Hoạt động" : "Đã khoá"}</StatusBadge></TableCell>
                <TableCell className="pr-4">
                  <div className="flex justify-end gap-1.5">
                    {u.source === "env" ? (
                      <span className="text-xs text-muted-foreground">Sửa trong file .env</span>
                    ) : (
                      <Button variant="outline" size="sm" onClick={() => setResetFor(u)}><KeyRound /> Đặt mật khẩu</Button>
                    )}
                    {u.id !== me.id && u.source !== "env" && (
                      <Button variant="outline" size="sm" onClick={() => patch(u, { active: !u.active }, u.active ? "Đã khoá tài khoản" : "Đã mở khoá")}>
                        {u.active ? <><Lock /> Khoá</> : <><LockOpen /> Mở khoá</>}
                      </Button>
                    )}
                    {u.id !== me.id && u.source !== "env" && <Button variant="ghost" size="icon-sm" aria-label={`Xoá ${u.username}`} onClick={() => remove(u)}><Trash2 /></Button>}
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
      <AddUser open={adding} onOpenChange={setAdding} onDone={reload} />
      <ResetPw user={resetFor} onClose={() => setResetFor(null)} />
      <TelegramId user={tgFor} onClose={() => setTgFor(null)} onSave={(u, v) => patch(u, { telegram_id: v }, "Đã lưu Telegram ID")} />
    </div>
  );
}

function AddUser({ open, onOpenChange, onDone }: { open: boolean; onOpenChange: (v: boolean) => void; onDone: () => void }) {
  const empty = { username: "", display_name: "", password: "", role: "member" };
  const [f, setF] = useState(empty);
  const [err, setErr] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault();
    try {
      await api.post("/api/users", f);
      toast.success(`Đã thêm ${f.username}`);
      setF(empty);
      onOpenChange(false);
      onDone();
    } catch (e2) {
      setErr((e2 as Error).message);
    }
  }
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader><DialogTitle>Thêm người dùng</DialogTitle>
          <DialogDescription>Gửi mật khẩu ban đầu riêng cho người đó, nhắc họ đổi ở trang Cài đặt.</DialogDescription></DialogHeader>
        <form className="flex flex-col gap-4" onSubmit={submit}>
          <ErrorAlert msg={err} />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Tên đăng nhập"><Input required autoFocus value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} /></Field>
            <Field label="Tên hiển thị"><Input value={f.display_name} onChange={(e) => setF({ ...f, display_name: e.target.value })} /></Field>
          </div>
          <Field label="Mật khẩu ban đầu" hint="Ít nhất 8 ký tự, có chữ và số.">
            <Input type="password" autoComplete="new-password" required minLength={8} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
          </Field>
          <Field label="Vai trò">
            <NativeSelect className="w-full" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>
              <NativeSelectOption value="member">Thành viên</NativeSelectOption>
              <NativeSelectOption value="admin">Admin</NativeSelectOption>
            </NativeSelect>
          </Field>
          <DialogFooter><Button type="button" variant="outline" onClick={() => onOpenChange(false)}>Huỷ</Button><Button>Thêm</Button></DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function ResetPw({ user, onClose }: { user: User | null; onClose: () => void }) {
  const [pw, setPw] = useState("");
  const [err, setErr] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!user) return;
    try {
      await api.post(`/api/users/${user.id}/password`, { new: pw });
      toast.success("Đã đặt mật khẩu mới");
      setPw("");
      onClose();
    } catch (e2) {
      setErr((e2 as Error).message);
    }
  }
  return (
    <Dialog open={!!user} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader><DialogTitle>Đặt mật khẩu mới cho {user?.username}</DialogTitle>
          <DialogDescription>Người này sẽ bị đăng xuất khỏi mọi nơi.</DialogDescription></DialogHeader>
        <form className="flex flex-col gap-4" onSubmit={submit}>
          <ErrorAlert msg={err} />
          <Field label="Mật khẩu mới">
            <Input type="password" autoComplete="new-password" autoFocus required minLength={8} value={pw} onChange={(e) => setPw(e.target.value)} />
          </Field>
          <DialogFooter><Button type="button" variant="outline" onClick={onClose}>Huỷ</Button><Button>Lưu</Button></DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function TelegramId({ user, onClose, onSave }: { user: User | null; onClose: () => void; onSave: (u: User, v: number) => void }) {
  const [v, setV] = useState("");
  const [err, setErr] = useState("");
  const shown = user ? (v === "" && user.telegram_id ? String(user.telegram_id) : v) : "";
  function submit(e: FormEvent) {
    e.preventDefault();
    if (!user) return;
    const t = shown.trim();
    if (t && !/^-?\d+$/.test(t)) return setErr("Telegram ID phải là số");
    onSave(user, t ? Number(t) : 0);
    setV("");
    onClose();
  }
  return (
    <Dialog open={!!user} onOpenChange={(o) => { if (!o) { setV(""); onClose(); } }}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader><DialogTitle>Telegram ID của {user?.username}</DialogTitle>
          <DialogDescription>ID dạng số (không phải @username). Liên kết rồi thì người này bấm được nút Duyệt trên Telegram. Để trống = bỏ liên kết.</DialogDescription></DialogHeader>
        <form className="flex flex-col gap-4" onSubmit={submit}>
          <ErrorAlert msg={err} />
          <Field label="Telegram ID" hint="Lấy bằng cách nhắn @userinfobot trên Telegram.">
            <Input inputMode="numeric" autoFocus value={shown} onChange={(e) => setV(e.target.value)} />
          </Field>
          <DialogFooter><Button type="button" variant="outline" onClick={onClose}>Huỷ</Button><Button>Lưu</Button></DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

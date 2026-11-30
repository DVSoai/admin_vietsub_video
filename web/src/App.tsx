// Khung app: kiểm tra đăng nhập → thanh bên + các trang.
import { useCallback, useEffect, useState } from "react";
import { HashRouter, NavLink, Navigate, Route, Routes } from "react-router-dom";
import { CircleDot, FileText, Image, KeyRound, LogOut, Settings, Users, Workflow, Zap } from "lucide-react";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { api, setUnauthorizedHandler, type User } from "@/api";
import { Brand, LoginPage, UserCtx, isAdmin } from "@/auth";
import JobsPage from "@/pages/Jobs";
import JobPage from "@/pages/Job";
import WorkflowsPage from "@/pages/Workflows";
import WorkflowEditor from "@/pages/WorkflowEditor";
import HooksPage from "@/pages/Hooks";
import UsersPage from "@/pages/Users";
import SettingsPage from "@/pages/Settings";
import AiKeysPage from "@/pages/AiKeys";
import LogosPage from "@/pages/Logos";
import PromptsPage from "@/pages/Prompts";

interface AuthState {
  needs_setup: boolean;
  user: User | null;
}

export default function App() {
  const [st, setSt] = useState<AuthState | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    api.get<AuthState>("/api/auth/state").then(setSt).catch((e) => setErr((e as Error).message));
    setUnauthorizedHandler(() => setSt((s) => (s ? { ...s, user: null } : s)));
  }, []);

  const logout = useCallback(async () => {
    await api.post("/api/auth/logout").catch(() => undefined);
    setSt((s) => (s ? { ...s, user: null } : s));
  }, []);

  if (err) return <div className="p-10 text-center text-muted-foreground">Không kết nối được server: {err}</div>;
  if (!st) return <div className="p-10 text-center text-muted-foreground">Đang tải…</div>;
  if (!st.user) {
    return (
      <>
        <LoginPage needsSetup={st.needs_setup} onDone={(u) => setSt({ needs_setup: false, user: u })} />
        <Toaster richColors position="top-right" />
      </>
    );
  }

  const user = st.user;
  return (
    <UserCtx.Provider value={{ user, logout }}>
      <TooltipProvider>
        <HashRouter>
          <div className="flex min-h-svh flex-wrap">
            <Sidebar user={user} onLogout={logout} />
            <main className="min-w-0 flex-[999_1_560px]">
              <Routes>
                <Route path="/" element={<Navigate to="/jobs" replace />} />
                <Route path="/jobs" element={<JobsPage />} />
                <Route path="/jobs/:id" element={<JobPage />} />
                <Route path="/workflows" element={<WorkflowsPage />} />
                <Route path="/workflows/:id" element={<WorkflowEditor />} />
                <Route path="/hooks" element={<HooksPage />} />
                <Route path="/users" element={isAdmin(user) ? <UsersPage /> : <Navigate to="/jobs" replace />} />
                <Route path="/ai-keys" element={<AiKeysPage />} />
                <Route path="/logos" element={<LogosPage />} />
                <Route path="/prompts" element={<PromptsPage />} />
                <Route path="/settings" element={<SettingsPage />} />
                <Route path="*" element={<Navigate to="/jobs" replace />} />
              </Routes>
            </main>
          </div>
        </HashRouter>
        <Toaster richColors position="top-right" />
      </TooltipProvider>
    </UserCtx.Provider>
  );
}

function Sidebar({ user, onLogout }: { user: User; onLogout: () => void }) {
  const items = [
    { to: "/jobs", icon: CircleDot, label: "Job", show: true },
    { to: "/workflows", icon: Workflow, label: "Quy trình", show: true },
    { to: "/hooks", icon: Zap, label: "Hook", show: true },
    { to: "/users", icon: Users, label: "Người dùng", show: isAdmin(user) },
    { to: "/prompts", icon: FileText, label: "Prompt dịch", show: true },
    { to: "/ai-keys", icon: KeyRound, label: "Key AI", show: true },
    { to: "/logos", icon: Image, label: "Logo kênh", show: true },
    { to: "/settings", icon: Settings, label: "Cài đặt", show: true },
  ];
  const name = user.display_name || user.username;
  return (
    <nav aria-label="Điều hướng chính"
      className="flex flex-[1_1_220px] flex-col gap-1 bg-sidebar px-3 py-5 text-sidebar-foreground md:max-w-60 md:min-h-svh">
      <div className="px-2 pb-5"><Brand dark /></div>
      {items.filter((i) => i.show).map(({ to, icon: Icon, label }) => (
        <NavLink key={to} to={to}
          className={({ isActive }) => cn(
            "flex min-h-10 items-center gap-2.5 rounded-lg px-2.5 text-sm transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground",
            isActive && "bg-sidebar-accent font-medium text-sidebar-accent-foreground",
          )}>
          <Icon className="size-4.5" aria-hidden="true" />
          {label}
        </NavLink>
      ))}
      <div className="mt-auto flex items-center gap-2.5 border-t border-sidebar-border px-1 pt-4">
        <Avatar className="size-8"><AvatarFallback className="bg-primary text-xs text-primary-foreground">{name.slice(0, 2).toUpperCase()}</AvatarFallback></Avatar>
        <div className="min-w-0 flex-1 leading-tight">
          <div className="truncate text-sm font-medium text-white">{name}</div>
          <div className="text-xs text-sidebar-foreground/70">{isAdmin(user) ? "Admin" : "Thành viên"}</div>
        </div>
        <Button variant="ghost" size="icon" aria-label="Đăng xuất" title="Đăng xuất" onClick={onLogout}
          className="text-sidebar-foreground hover:bg-sidebar-accent hover:text-white">
          <LogOut />
        </Button>
      </div>
    </nav>
  );
}

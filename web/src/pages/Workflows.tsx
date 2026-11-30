// Danh sách quy trình.
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Copy, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorAlert, PageHeader, StatusBadge } from "@/components/common";
import { ago } from "@/lib/format";
import { usePoll } from "@/lib/hooks";
import { api, type Workflow, type WorkflowBrief } from "@/api";
import { isAdmin, useUser } from "@/auth";

export default function WorkflowsPage() {
  const { user } = useUser();
  const admin = isAdmin(user);
  const nav = useNavigate();
  const { data, error } = usePoll(() => api.get<WorkflowBrief[]>("/api/workflows"), []);

  async function create() {
    try {
      const wf = await api.post<Workflow>("/api/workflows", {
        name: "Quy trình mới", description: "", active: false,
        graph: { nodes: [{ id: "start", type: "trigger.manual", name: "Job mới", x: 60, y: 160, params: {} }], edges: [], notes: [] },
      });
      nav(`/workflows/${wf.id}`);
    } catch (e) {
      toast.error((e as Error).message);
    }
  }

  async function duplicate(id: number) {
    try {
      const src = await api.get<Workflow>(`/api/workflows/${id}`);
      const wf = await api.post<Workflow>("/api/workflows", { name: `${src.name} (bản sao)`, description: src.description, graph: src.graph, active: false });
      nav(`/workflows/${wf.id}`);
    } catch (e) {
      toast.error((e as Error).message);
    }
  }

  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-5 p-6 md:p-8">
      <PageHeader title="Quy trình" desc="Sơ đồ node: mỗi node là một bước (tải, dịch, kiểm tra, cổng duyệt, xuất…), nối dây để chọn thứ tự và nhánh.">
        {admin && <Button size="lg" className="h-9" onClick={create}><Plus /> Quy trình mới</Button>}
      </PageHeader>
      <ErrorAlert msg={error} />
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {(data || []).map((w) => (
          <Card key={w.id}>
            <CardHeader>
              <CardTitle><Link to={`/workflows/${w.id}`} className="hover:text-primary hover:underline">{w.name}</Link></CardTitle>
              <CardDescription>{w.description || "—"}</CardDescription>
              <CardAction><StatusBadge tone={w.active ? "ok" : "off"}>{w.active ? "Đang bật" : "Tắt"}</StatusBadge></CardAction>
            </CardHeader>
            <CardContent className="text-sm text-muted-foreground">{w.nodes} node · {w.jobs} job · sửa {ago(w.updated_at)}</CardContent>
            <CardFooter className="gap-2">
              <Button variant="outline" asChild><Link to={`/workflows/${w.id}`}>{admin ? "Mở trình sửa" : "Xem sơ đồ"}</Link></Button>
              {admin && <Button variant="ghost" onClick={() => duplicate(w.id)}><Copy /> Nhân bản</Button>}
            </CardFooter>
          </Card>
        ))}
      </div>
    </div>
  );
}

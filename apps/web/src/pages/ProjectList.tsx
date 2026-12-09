import { useEffect, useState } from "react";
import { ArrowRight, BookOpen, Plus, Workflow } from "lucide-react";
import { api, Project } from "../api";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  Skeleton,
  StatusBadge,
  TD,
  TH,
  THead,
  TR,
  Table,
} from "../components/ui";

export function ProjectList({ onOpen }: { onOpen: (project: Project) => void }) {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [form, setForm] = useState({ name: "", idea: "", background: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = () => {
    setError("");
    api.listProjects().then(setProjects).catch((e) => setError(String(e)));
  };
  useEffect(load, []);

  const create = async () => {
    if (!form.name.trim()) {
      setError("请先填写项目名称");
      return;
    }
    setBusy(true);
    try {
      const project = await api.createProject(form);
      setForm({ name: "", idea: "", background: "" });
      await api.listProjects().then(setProjects);
      onOpen(project);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const completed = projects?.filter((p) => p.status === "COMPLETED").length ?? 0;
  const running = projects?.filter((p) => p.status.includes("RUNNING") || p.status.includes("WAITING")).length ?? 0;

  return (
    <>
      <header className="flex items-center justify-between border-b border-border px-6 py-4">
        <div>
          <div className="flex items-center gap-2 text-[13px] font-semibold">
            <Workflow className="h-4 w-4 text-primary" />
            科研工作区
          </div>
          <p className="mt-0.5 text-[11px] text-muted-foreground">
            输入研究 Idea，平台调度 IDEA / RESEARCH / WRITING / REVIEW 四个插件完成科研闭环
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge tone="neutral">项目 {projects?.length ?? "-"}</Badge>
          <Badge tone="success">完成 {completed}</Badge>
          <Badge tone="warning">进行中 {running}</Badge>
        </div>
      </header>

      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto grid max-w-6xl gap-5 px-6 py-6 lg:grid-cols-[380px_1fr]">
          <Card className="h-fit">
            <CardHeader>
              <CardTitle>新建科研项目</CardTitle>
              <CardDescription>一句话 Idea 即可启动；阶段确认时可补充意见</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <label className="block space-y-1">
                <span className="text-[11px] text-muted-foreground">项目名称</span>
                <input
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="maximization-bias-study"
                  className="h-9 w-full rounded-md border border-input bg-background px-3 text-[13px] outline-none focus:ring-2 focus:ring-ring"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-[11px] text-muted-foreground">研究 Idea</span>
                <textarea
                  rows={3}
                  value={form.idea}
                  onChange={(e) => setForm({ ...form, idea: e.target.value })}
                  placeholder="动作价值估计存在随机误差时，最大值运算会产生多大正偏差？"
                  className="w-full rounded-md border border-input bg-background px-3 py-2 text-[13px] outline-none focus:ring-2 focus:ring-ring"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-[11px] text-muted-foreground">背景 / 约束</span>
                <textarea
                  rows={2}
                  value={form.background}
                  onChange={(e) => setForm({ ...form, background: e.target.value })}
                  placeholder="两阶段 MDP，K=10，sigma=1.0，episodes=300"
                  className="w-full rounded-md border border-input bg-background px-3 py-2 text-[13px] outline-none focus:ring-2 focus:ring-ring"
                />
              </label>
              <Button className="w-full" onClick={create} loading={busy}>
                <Plus className="h-4 w-4" />
                创建并进入
              </Button>
              {error && <p className="text-[11px] text-destructive">{error}</p>}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex-row items-center justify-between">
              <div>
                <CardTitle>项目</CardTitle>
                <CardDescription>点击进入运行轨迹</CardDescription>
              </div>
              <Button variant="outline" size="sm" onClick={load}>
                刷新
              </Button>
            </CardHeader>
            <CardContent>
              {projects === null ? (
                <div className="space-y-2">
                  {[0, 1, 2].map((i) => (
                    <Skeleton key={i} className="h-12 w-full" />
                  ))}
                </div>
              ) : projects.length === 0 ? (
                <EmptyState title="还没有项目" description="在左侧创建第一个科研项目。" icon={<BookOpen className="h-5 w-5" />} />
              ) : (
                <Table>
                  <THead>
                    <TR>
                      <TH>项目</TH>
                      <TH>状态</TH>
                      <TH>更新时间</TH>
                      <TH />
                    </TR>
                  </THead>
                  <tbody>
                    {projects.map((project) => (
                      <TR key={project.project_id} className="cursor-pointer" onClick={() => onOpen(project)}>
                        <TD>
                          <div className="text-[13px] font-medium">{project.name}</div>
                          <div className="mt-0.5 line-clamp-1 text-[11px] text-muted-foreground">
                            {project.idea || project.project_id}
                          </div>
                        </TD>
                        <TD>
                          <StatusBadge status={project.status} />
                        </TD>
                        <TD className="whitespace-nowrap mono text-[11px] text-muted-foreground">
                          {(project.updated_at || "").replace("T", " ").slice(0, 16)}
                        </TD>
                        <TD>
                          <ArrowRight className="h-3.5 w-3.5 text-muted-foreground" />
                        </TD>
                      </TR>
                    ))}
                  </tbody>
                </Table>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}

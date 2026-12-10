import { useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  BarChart3,
  FileCode2,
  FileJson,
  FileText,
  Pencil,
  Save,
  Search,
  Sparkles,
  X,
} from "lucide-react";
import { api, Artifact, artifactEdit, pluginApi, ProjectDetail } from "../api";
import { ExperimentChart, BenchmarkMetrics } from "../components/Chart";
import { Markdown } from "../components/Markdown";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
  ScrollArea,
  Separator,
  Skeleton,
  TD,
  TH,
  THead,
  TR,
  Table,
} from "../components/ui";
import { cn, shortId } from "../lib/utils";

const TYPE_ICON: Record<string, React.ReactNode> = {
  idea_audit_report: <FileJson className="h-3.5 w-3.5" />,
  idea_brief: <FileText className="h-3.5 w-3.5" />,
  research_proposal: <FileText className="h-3.5 w-3.5" />,
  manuscript: <FileText className="h-3.5 w-3.5" />,
  review_report: <FileText className="h-3.5 w-3.5" />,
  review_decision: <FileJson className="h-3.5 w-3.5" />,
  experiment_results: <BarChart3 className="h-3.5 w-3.5" />,
  raw_data: <FileCode2 className="h-3.5 w-3.5" />,
};

function sectionNames(content: string): string[] {
  return Array.from(content.matchAll(/^##\s+(.+)$/gm)).map((match) => match[1].trim());
}

function sectionBody(content: string, section: string): string {
  const escaped = section.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = content.match(new RegExp(`^##\\\\s+${escaped}\\\\s*$([\\\\s\\\\S]*?)(?=^##\\\\s+|$)`, "m"));
  return match ? match[1].trim() : "";
}

export function Editor({
  project,
  initialArtifactId,
  onBack,
  onNavigate,
}: {
  project: ProjectDetail;
  initialArtifactId?: string;
  onBack: () => void;
  onNavigate: (artifactId: string) => void;
}) {
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [loading, setLoading] = useState(true);
  const [selected, setSelected] = useState<Artifact | null>(null);
  const [versions, setVersions] = useState<Artifact[]>([]);
  const [filter, setFilter] = useState("");
  const [error, setError] = useState("");
  const [mode, setMode] = useState<"view" | "edit" | "rewrite">("view");
  const [draft, setDraft] = useState("");
  const [section, setSection] = useState("");
  const [instruction, setInstruction] = useState("");
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [renderers, setRenderers] = useState<Record<string, string>>({});

  useEffect(() => {
    const pluginId = selected?.created_by_plugin;
    if (!pluginId) return;
    let alive = true;
    pluginApi
      .get(pluginId)
      .then((detail) => {
        if (!alive) return;
        const list = detail.ui_contributions?.editor?.renderers ?? [];
        const map: Record<string, string> = {};
        for (const item of list) {
          if (item && typeof item.artifact_type === "string" && typeof item.renderer === "string") {
            map[item.artifact_type] = item.renderer;
          }
        }
        setRenderers(map);
      })
      .catch(() => {
        if (alive) setRenderers({});
      });
    return () => {
      alive = false;
    };
  }, [selected?.created_by_plugin]);

  useEffect(() => {
    setLoading(true);
    api
      .listArtifacts(project.project_id)
      .then((items) => {
        setArtifacts(items);
        const target = initialArtifactId
          ? items.find((item) => item.artifact_id === initialArtifactId)
          : items[0];
        if (target) void open(target);
      })
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false));
  }, [project.project_id, initialArtifactId]);

  const open = async (artifact: Artifact) => {
    setError("");
    setFeedback("");
    setMode("view");
    try {
      const detail = await api.getArtifact(artifact.artifact_id);
      setSelected(detail);
      setDraft(detail.content ?? "");
      setVersions(await api.artifactVersions(artifact.artifact_id));
    } catch (e) {
      setError(String(e));
    }
  };

  const reload = async () => {
    if (!selected) return;
    const detail = await api.getArtifact(selected.artifact_id);
    setSelected(detail);
    setDraft(detail.content ?? "");
    setVersions(await api.artifactVersions(selected.artifact_id));
  };

  const save = async () => {
    if (!selected) return;
    setBusy(true);
    setError("");
    try {
      const ref = await artifactEdit.update(selected.artifact_id, draft, "用户编辑");
      await reload();
      await api.listArtifacts(project.project_id).then(setArtifacts);
      setMode("view");
      setFeedback(`已保存为新版本 v${ref.version}`);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const rewrite = async () => {
    if (!selected || !instruction.trim()) {
      setError("请填写重写要求");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const data = await artifactEdit.rewriteSection(selected.artifact_id, section, instruction);
      await reload();
      await api.listArtifacts(project.project_id).then(setArtifacts);
      setMode("view");
      setInstruction("");
      setFeedback(`已重写「${data.section}」，保存为 v${data.version}`);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const isMarkdown = (artifact: Artifact | null) =>
    !!artifact && ((artifact.filename ?? "").endsWith(".md") || artifact.media_type === "text/markdown");
  const sections = useMemo(() => (selected?.content ? sectionNames(selected.content) : []), [selected]);

  const groups = useMemo(() => {
    const map: Record<string, Artifact[]> = {};
    for (const artifact of artifacts) {
      if (filter && !`${artifact.artifact_type} ${artifact.filename ?? ""}`.includes(filter)) continue;
      (map[artifact.artifact_type] = map[artifact.artifact_type] ?? []).push(artifact);
    }
    return map;
  }, [artifacts, filter]);

  const renderContent = (artifact: Artifact) => {
    const content = artifact.content ?? "";
    const filename = artifact.filename ?? "";
    // Manifest 的 editor.renderers 优先；未声明的类型退回按格式推断
    const forced = renderers[artifact.artifact_type];
    if (forced === "code") {
      return (
        <pre className="mono overflow-auto rounded-md bg-secondary/40 p-3 text-[11.5px] leading-relaxed">
          {content}
        </pre>
      );
    }
    if (forced === "json") {
      let pretty = content;
      try {
        pretty = JSON.stringify(JSON.parse(content), null, 2);
      } catch {
        /* 非 JSON 时保持原文 */
      }
      return (
        <pre className="mono overflow-auto rounded-md bg-secondary/40 p-3 text-[11.5px] leading-relaxed">
          {pretty}
        </pre>
      );
    }
    if (forced === "image" && (artifact.media_type ?? "").startsWith("image/")) {
      return (
        <img
          src={`/api/v1/artifacts/${artifact.artifact_id}/raw`}
          alt={artifact.artifact_type}
          className="max-w-full rounded-md border border-border"
        />
      );
    }
    if (filename.endsWith(".md") || artifact.media_type === "text/markdown") {
      return <Markdown content={content} />;
    }
    if (filename.endsWith(".json") || artifact.media_type === "application/json") {
      let parsed: unknown = null;
      try {
        parsed = JSON.parse(content);
      } catch {
        parsed = null;
      }
      const record = parsed as Record<string, any> | null;
      let metrics: BenchmarkMetrics | null = record?.metrics ?? null;
      if (!metrics && Array.isArray(record?.algorithms)) {
        const normalized: BenchmarkMetrics = {
          theory_bias: record?.theory_bias_static_max ?? record?.theory_bias ?? null,
        };
        for (const item of record.algorithms as Array<Record<string, any>>) {
          const value = {
            optimal_action_rate: Number(item.optimal_action_rate ?? 0),
            mean_bias: Number(item.mean_bias ?? 0),
          };
          if (item.algorithm === "q_learning") normalized.q_learning = value;
          if (item.algorithm === "double_q_learning") normalized.double_q_learning = value;
        }
        metrics = normalized;
      }
      return (
        <div className="space-y-4">
          {metrics && (metrics.q_learning || metrics.double_q_learning) && (
            <Card>
              <CardHeader>
                <CardTitle>实验指标可视化</CardTitle>
                <CardDescription>来自 experiment 真实执行的 metrics</CardDescription>
              </CardHeader>
              <CardContent>
                <ExperimentChart metrics={metrics} />
              </CardContent>
            </Card>
          )}
          <pre className="max-h-[560px] overflow-auto rounded-lg border border-border bg-[#0a0c10] p-4 mono text-[12px] leading-6 text-slate-200">
            {parsed ? JSON.stringify(parsed, null, 2) : content}
          </pre>
        </div>
      );
    }
    if (filename.endsWith(".csv")) {
      const rows = content
        .split("\n")
        .filter(Boolean)
        .slice(0, 60)
        .map((line) => line.split(","));
      const [head, ...body] = rows;
      return (
        <Table>
          <THead>
            <TR>
              {(head ?? []).map((cell, index) => (
                <TH key={index}>{cell}</TH>
              ))}
            </TR>
          </THead>
          <tbody>
            {body.map((row, rowIndex) => (
              <TR key={rowIndex}>
                {row.map((cell, cellIndex) => (
                  <TD key={cellIndex} className="mono text-[11px]">
                    {cell}
                  </TD>
                ))}
              </TR>
            ))}
          </tbody>
        </Table>
      );
    }
    return (
      <pre className="max-h-[560px] overflow-auto rounded-lg border border-border bg-[#0a0c10] p-4 mono text-[12px] leading-6 text-slate-200">
        {content}
      </pre>
    );
  };

  return (
    <div className="flex h-full flex-col">
      <header className="border-b border-border px-6 py-3">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Button variant="ghost" size="icon" onClick={onBack} title="返回工作区">
              <ArrowLeft className="h-4 w-4" />
            </Button>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-[13px] font-semibold">Research Editor</h1>
                <Badge tone="neutral">{project.name}</Badge>
              </div>
              <div className="text-[11px] text-muted-foreground">
                共 {artifacts.length} 个科研产物 · 支持版本、编辑与按小节定向重写
              </div>
            </div>
          </div>
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
            <input
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder="按类型/文件名过滤"
              className="h-8 w-56 rounded-md border border-input bg-background pl-8 pr-3 text-xs outline-none focus:ring-2 focus:ring-ring"
            />
          </div>
        </div>
      </header>

      <div className="flex-1 overflow-y-auto">
        <main className="mx-auto grid max-w-7xl grid-cols-1 gap-5 px-6 py-6 lg:grid-cols-[300px_1fr]">
          <Card className="h-fit">
            <CardHeader>
              <CardTitle>科研产物</CardTitle>
              <CardDescription>按类型分组，点击查看内容</CardDescription>
            </CardHeader>
            <CardContent className="p-2">
              {loading ? (
                <div className="space-y-2 p-2">
                  {[0, 1, 2, 3].map((i) => (
                    <Skeleton key={i} className="h-8 w-full" />
                  ))}
                </div>
              ) : Object.keys(groups).length === 0 ? (
                <div className="p-2">
                  <EmptyState title="暂无产物" />
                </div>
              ) : (
                <ScrollArea className="max-h-[calc(100vh-220px)] pr-1">
                  {Object.entries(groups).map(([type, items]) => (
                    <div key={type} className="mb-3">
                      <div className="mb-1 px-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                        {type} · {items.length}
                      </div>
                      {items.map((artifact) => (
                        <button
                          key={artifact.artifact_id}
                          onClick={() => {
                            void open(artifact);
                            onNavigate(artifact.artifact_id);
                          }}
                          className={cn(
                            "flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs transition-colors",
                            selected?.artifact_id === artifact.artifact_id
                              ? "bg-accent text-accent-foreground"
                              : "hover:bg-muted",
                          )}
                        >
                          <span className="text-muted-foreground">
                            {TYPE_ICON[artifact.artifact_type] ?? <FileText className="h-3.5 w-3.5" />}
                          </span>
                          <span className="min-w-0 flex-1 truncate">{artifact.filename ?? artifact.artifact_id}</span>
                          <span className="mono text-[10px] text-muted-foreground">v{artifact.version}</span>
                        </button>
                      ))}
                    </div>
                  ))}
                </ScrollArea>
              )}
            </CardContent>
          </Card>

          <div className="min-w-0 space-y-5">
            {error && <p className="text-xs text-destructive">{error}</p>}
            {feedback && <p className="text-xs text-emerald-400">{feedback}</p>}
            {!selected ? (
              <Card>
                <CardContent className="py-16">
                  <EmptyState
                    title="选择左侧产物查看内容"
                    description="Markdown 会渲染为文档，JSON 会展示指标图表，CSV 会渲染为表格。"
                  />
                </CardContent>
              </Card>
            ) : (
              <>
                <Card>
                  <CardHeader className="flex-row items-start justify-between gap-3">
                    <div>
                      <CardTitle className="flex items-center gap-2">
                        {selected.artifact_type}
                        <Badge tone="info">v{selected.version}</Badge>
                        {selected.created_by_plugin === "arp.user" && <Badge tone="warning">用户编辑</Badge>}
                      </CardTitle>
                      <CardDescription className="mt-1 mono">
                        {selected.artifact_id} · {selected.filename} · {selected.size_bytes} B
                      </CardDescription>
                    </div>
                    <div className="flex flex-wrap items-center justify-end gap-1.5">
                      {isMarkdown(selected) && mode === "view" && (
                        <>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => {
                              setDraft(selected.content ?? "");
                              setMode("edit");
                            }}
                          >
                            <Pencil className="h-3.5 w-3.5" />
                            编辑章节
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => {
                              setSection(sections[0] ?? "");
                              setMode("rewrite");
                            }}
                          >
                            <Sparkles className="h-3.5 w-3.5" />
                            定向重写
                          </Button>
                        </>
                      )}
                      {mode !== "view" && (
                        <Button size="sm" variant="ghost" onClick={() => setMode("view")}>
                          <X className="h-3.5 w-3.5" />
                          取消
                        </Button>
                      )}
                      <div className="text-right text-[11px] text-muted-foreground">
                        <div>{selected.created_by_plugin}</div>
                        <div>{(selected.created_at || "").replace("T", " ").slice(0, 19)}</div>
                      </div>
                    </div>
                  </CardHeader>
                  <CardContent>
                    {mode === "edit" ? (
                      <div className="space-y-2">
                        <textarea
                          value={draft}
                          onChange={(e) => setDraft(e.target.value)}
                          rows={22}
                          className="w-full rounded-md border border-input bg-background p-3 mono text-[12px] leading-6 outline-none focus:ring-2 focus:ring-ring"
                        />
                        <div className="flex items-center justify-between">
                          <span className="text-[11px] text-muted-foreground">
                            保存后生成新版本，旧版本保留可回溯
                          </span>
                          <Button size="sm" onClick={save} loading={busy}>
                            <Save className="h-3.5 w-3.5" />
                            保存为新版本
                          </Button>
                        </div>
                      </div>
                    ) : mode === "rewrite" ? (
                      <div className="space-y-3">
                        <div className="grid gap-2 sm:grid-cols-[200px_1fr]">
                          <label className="space-y-1">
                            <span className="text-[11px] text-muted-foreground">选择小节</span>
                            <select
                              value={section}
                              onChange={(e) => setSection(e.target.value)}
                              className="h-9 w-full rounded-md border border-input bg-background px-2 text-[12px] outline-none focus:ring-2 focus:ring-ring"
                            >
                              {sections.map((name) => (
                                <option key={name} value={name}>
                                  {name}
                                </option>
                              ))}
                            </select>
                          </label>
                          <label className="space-y-1">
                            <span className="text-[11px] text-muted-foreground">重写要求</span>
                            <input
                              value={instruction}
                              onChange={(e) => setInstruction(e.target.value)}
                              placeholder="例如：把 Limitations 拆成独立小节并补充统计局限"
                              className="h-9 w-full rounded-md border border-input bg-background px-2 text-[12px] outline-none focus:ring-2 focus:ring-ring"
                            />
                          </label>
                        </div>
                        <div className="rounded-md border border-border bg-secondary/40 p-3">
                          <div className="mb-1 text-[10px] uppercase tracking-wider text-muted-foreground">
                            当前小节正文
                          </div>
                          <pre className="max-h-40 overflow-auto mono text-[11px] whitespace-pre-wrap text-muted-foreground">
                            {(selected.content ?? "").split(new RegExp(`^##\\s+${section}\\s*$`, "m"))[1]?.split(/^##\s+/m)[0]?.trim() ||
                              "（空）"}
                          </pre>
                        </div>
                        <div className="flex justify-end">
                          <Button size="sm" onClick={rewrite} loading={busy} disabled={!instruction.trim()}>
                            <Sparkles className="h-3.5 w-3.5" />
                            执行重写并保存新版本
                          </Button>
                        </div>
                      </div>
                    ) : (
                      renderContent(selected)
                    )}
                  </CardContent>
                </Card>

                <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
                  <Card>
                    <CardHeader>
                      <CardTitle>版本</CardTitle>
                      <CardDescription>同一 Artifact 的新版本不覆盖旧版本</CardDescription>
                    </CardHeader>
                    <CardContent>
                      <Table>
                        <THead>
                          <TR>
                            <TH>版本</TH>
                            <TH>来源</TH>
                            <TH>大小</TH>
                            <TH>SHA256</TH>
                          </TR>
                        </THead>
                        <tbody>
                          {versions.map((version) => (
                            <TR key={`${version.artifact_id}-${version.version}`}>
                              <TD>v{version.version}</TD>
                              <TD className="text-[11px] text-muted-foreground">{version.created_by_plugin}</TD>
                              <TD>{version.size_bytes} B</TD>
                              <TD className="mono text-[11px]">{(version.sha256 ?? "").slice(0, 12)}…</TD>
                            </TR>
                          ))}
                        </tbody>
                      </Table>
                    </CardContent>
                  </Card>

                  <Card>
                    <CardHeader>
                      <CardTitle>元数据</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-2 text-xs">
                      <div className="flex justify-between gap-4">
                        <span className="text-muted-foreground">URI</span>
                        <span className="truncate mono">{selected.uri}</span>
                      </div>
                      <Separator />
                      <div className="flex justify-between gap-4">
                        <span className="text-muted-foreground">创建插件</span>
                        <span>{selected.created_by_plugin}</span>
                      </div>
                      <Separator />
                      <div className="flex justify-between gap-4">
                        <span className="text-muted-foreground">媒体类型</span>
                        <span>{selected.media_type}</span>
                      </div>
                      <Separator />
                      <div className="flex justify-between gap-4">
                        <span className="text-muted-foreground">短 ID</span>
                        <span className="mono">{shortId(selected.artifact_id)}</span>
                      </div>
                    </CardContent>
                  </Card>
                </div>
              </>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}

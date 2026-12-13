import { useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowUpRight,
  Check,
  CircleDot,
  FileText,
  Flag,
  Plug,
  Play,
  RefreshCw,
  RotateCcw,
  Square,
  Wrench,
  X,
} from "lucide-react";
import { api, AWAITING, EventRow, ProjectDetail, Run, STAGE_LABELS } from "../api";
import { MafPanel } from "../components/MafPanel";
import { PluginActions } from "../components/PluginActions";
import { SpecRunsPanel } from "../components/SpecRunsPanel";
import {
  Badge,
  Button,
  Card,
  CardContent,
  EmptyState,
  StatusBadge,
} from "../components/ui";
import { cn, formatTime } from "../lib/utils";

const STAGE_ICON: Record<string, React.ReactNode> = {
  IDEA: <Plug className="h-3.5 w-3.5" />,
  RESEARCH: <Wrench className="h-3.5 w-3.5" />,
  WRITING: <FileText className="h-3.5 w-3.5" />,
  REVIEW: <Flag className="h-3.5 w-3.5" />,
};

const EVENT_STYLE: Record<string, { label: string; className: string; icon: React.ReactNode }> = {
  "run.started": { label: "RUN", className: "text-sky-400", icon: <CircleDot className="h-3 w-3" /> },
  "stage.started": { label: "STAGE", className: "text-sky-400", icon: <CircleDot className="h-3 w-3" /> },
  "stage.completed": { label: "DONE", className: "text-emerald-400", icon: <Check className="h-3 w-3" /> },
  "stage.failed": { label: "FAIL", className: "text-red-400", icon: <X className="h-3 w-3" /> },
  "tool.started": { label: "TOOL", className: "text-indigo-400", icon: <Wrench className="h-3 w-3" /> },
  "tool.completed": { label: "TOOL", className: "text-indigo-400", icon: <Wrench className="h-3 w-3" /> },
  "artifact.created": { label: "FILE", className: "text-violet-400", icon: <FileText className="h-3 w-3" /> },
  "approval.required": { label: "GATE", className: "text-amber-400", icon: <Flag className="h-3 w-3" /> },
  "approval.resolved": { label: "GATE", className: "text-emerald-400", icon: <Check className="h-3 w-3" /> },
  "review.decision": { label: "REVIEW", className: "text-fuchsia-400", icon: <Flag className="h-3 w-3" /> },
  "revision.created": { label: "REV", className: "text-amber-400", icon: <RotateCcw className="h-3 w-3" /> },
  "run.completed": { label: "DONE", className: "text-emerald-400", icon: <Check className="h-3 w-3" /> },
  "run.failed": { label: "FAIL", className: "text-red-400", icon: <X className="h-3 w-3" /> },
  "agent.status": { label: "AGENT", className: "text-slate-400", icon: <CircleDot className="h-3 w-3" /> },
};

export function Workspace({
  project,
  onRefresh,
  onEditor,
  onBack,
  onOpenPlugins,
}: {
  project: ProjectDetail;
  onRefresh: () => void;
  onEditor: (artifactId?: string) => void;
  onBack: () => void;
  onOpenPlugins: () => void;
}) {
  const run: Run | undefined = project.runs[project.runs.length - 1];
  const [events, setEvents] = useState<EventRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const stickRef = useRef(true);

  const awaiting = run ? AWAITING[run.status] : undefined;

  const refreshRef = useRef(onRefresh);
  refreshRef.current = onRefresh;
  const [live, setLive] = useState(false);

  useEffect(() => {
    if (!run) return;
    let source: EventSource | null = null;
    const merge = (payload: EventRow) =>
      setEvents((prev) =>
        prev.some((item) => item.event_id === payload.event_id) ? prev : [...prev, payload].slice(-2000),
      );

    try {
      source = new EventSource(`/api/v1/runs/${run.run_id}/events/stream`);
      source.onopen = () => setLive(true);
      source.onmessage = (message) => {
        try {
          merge(JSON.parse(message.data) as EventRow);
        } catch {
          /* ignore malformed frame */
        }
      };
      source.onerror = () => setLive(false);
    } catch {
      setLive(false);
    }

    // 兜底：SSE 不可用时每 8 秒全量拉取；同时每 5 秒刷新项目状态（阶段/审批）
    const poll = window.setInterval(() => {
      api
        .listEvents(run.run_id)
        .then((rows) => setEvents(rows))
        .catch(() => undefined);
    }, 8000);
    const refreshTimer = window.setInterval(() => refreshRef.current(), 5000);

    return () => {
      source?.close();
      window.clearInterval(poll);
      window.clearInterval(refreshTimer);
    };
  }, [run?.run_id]);

  useEffect(() => {
    if (stickRef.current && scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [events.length]);

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError("");
    try {
      await fn();
      onRefresh();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const stageStatus = useMemo(() => {
    const map: Record<string, string> = {};
    for (const stage of ["IDEA", "RESEARCH", "WRITING", "REVIEW"]) {
      const runs = run?.stages.filter((item) => item.stage === stage) ?? [];
      map[stage] = runs.length ? runs[runs.length - 1].status : "PENDING";
    }
    return map;
  }, [run]);

  const visibleEvents = events.filter((event) => event.event_type !== "agent.status");

  return (
    <div className="flex h-full flex-col">
      <header className="border-b border-border px-6 py-3">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Button variant="ghost" size="icon" onClick={onBack} title="返回项目列表">
              <ArrowLeft className="h-4 w-4" />
            </Button>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-[13px] font-semibold">{project.name}</h1>
                <StatusBadge status={project.status} />
              </div>
              <div className="mono text-[10.5px] text-muted-foreground">
                {project.project_id} · revision {run?.revision_round ?? 0} · artifacts {run?.artifact_count ?? 0}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="outline" size="sm" onClick={onOpenPlugins}>
              <Plug className="h-3.5 w-3.5" />
              插件
            </Button>
            <Button variant="outline" size="sm" onClick={() => onEditor()}>
              <FileText className="h-3.5 w-3.5" />
              Editor
            </Button>
            <Button variant="ghost" size="icon" onClick={onRefresh} title="刷新">
              <RefreshCw className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
        <div className="mx-auto mt-3 flex max-w-4xl items-center gap-1.5">
          {["IDEA", "RESEARCH", "WRITING", "REVIEW"].map((stage, index) => {
            const status = stageStatus[stage];
            const done = status === "COMPLETED";
            const active = run?.current_stage === stage && !done;
            return (
              <div key={stage} className="flex flex-1 items-center gap-1.5">
                <div
                  className={cn(
                    "flex flex-1 items-center gap-1.5 rounded-md border px-2 py-1.5 text-[11px]",
                    done
                      ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                      : active
                        ? "border-primary/40 bg-primary/10 text-primary"
                        : "border-border bg-secondary/40 text-muted-foreground",
                  )}
                >
                  {STAGE_ICON[stage]}
                  <span className="truncate">{STAGE_LABELS[stage]}</span>
                </div>
                {index < 3 && <span className="text-muted-foreground">›</span>}
              </div>
            );
          })}
        </div>
      </header>

      <div
        ref={scrollRef}
        onScroll={(e) => {
          const el = e.currentTarget;
          stickRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
        }}
        className="flex-1 overflow-y-auto"
      >
        <div className="mx-auto max-w-4xl px-6 py-5">
          <SpecRunsPanel
            projectId={project.project_id}
            defaultIdea={project.idea}
            onOpenArtifact={(artifactId) => onEditor(artifactId)}
          />
          <MafPanel
            projectId={project.project_id}
            defaultIdea={project.idea}
            onOpenArtifact={(artifactId) => onEditor(artifactId)}
          />
          {!run ? (
            <Card>
              <CardContent className="py-12">
                <EmptyState
                  title="还没有运行"
                  description="点击下方「开始科研」按钮，平台将依次调度四个插件；每个阶段结束会请求你确认。"
                  icon={<Play className="h-5 w-5" />}
                />
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-1.5">
              <div className="mb-3 rounded-lg border border-border bg-card px-4 py-3">
                <div className="mono text-[10px] uppercase tracking-wider text-muted-foreground">research idea</div>
                <div className="mt-1 text-[13px]">{project.idea || "（未填写）"}</div>
                {project.background && (
                  <div className="mt-2 text-[11.5px] text-muted-foreground">{project.background}</div>
                )}
              </div>

              {visibleEvents.map((event) => {
                const meta = EVENT_STYLE[event.event_type] ?? {
                  label: event.event_type.slice(0, 6).toUpperCase(),
                  className: "text-slate-400",
                  icon: <CircleDot className="h-3 w-3" />,
                };
                const payload = event.payload ?? {};
                const isArtifact = event.event_type === "artifact.created";
                const isStageDone = event.event_type === "stage.completed";
                const artifactId = isArtifact ? String(payload.artifact_id ?? "") : "";
                return (
                  <div
                    key={event.event_id}
                    className="flex items-start gap-3 rounded-md px-2 py-1.5 hover:bg-secondary/40"
                  >
                    <span className="mono mt-0.5 w-[52px] shrink-0 text-[10px] text-muted-foreground">
                      {formatTime(event.timestamp)}
                    </span>
                    <span className={cn("mt-0.5 flex w-[56px] shrink-0 items-center gap-1 mono text-[10px]", meta.className)}>
                      {meta.icon}
                      {meta.label}
                    </span>
                    <div className="min-w-0 flex-1">
                      {isArtifact ? (
                        <button
                          onClick={() => onEditor(artifactId)}
                          className="group inline-flex items-center gap-1.5 text-[12px] text-violet-300 hover:underline"
                        >
                          <FileText className="h-3 w-3" />
                          {String(payload.artifact_type ?? "artifact")}
                          <span className="mono text-[10px] text-muted-foreground">
                            {artifactId} · v{String(payload.version ?? 1)}
                          </span>
                          <ArrowUpRight className="h-3 w-3 opacity-0 transition-opacity group-hover:opacity-100" />
                        </button>
                      ) : isStageDone ? (
                        <div className="text-[12px]">
                          <span className="text-foreground/90">{String(payload.summary ?? "")}</span>
                          {event.stage && (
                            <Badge tone="neutral" className="ml-2">
                              {event.plugin_id?.replace("arp.", "") ?? event.stage}
                            </Badge>
                          )}
                        </div>
                      ) : event.event_type === "review.decision" ? (
                        <div className="text-[12px] text-fuchsia-300">
                          decision: <span className="mono">{String(payload.decision ?? "")}</span>
                        </div>
                      ) : event.event_type === "revision.created" ? (
                        <div className="text-[12px] text-amber-300">
                          返工任务 → {String(payload.target ?? "")}{" "}
                          <span className="mono text-[10px] text-muted-foreground">{String(payload.revision_id ?? "")}</span>
                        </div>
                      ) : (
                        <div className="truncate mono text-[11px] text-muted-foreground">
                          {event.plugin_id ? `${event.plugin_id} ` : ""}
                          {JSON.stringify(payload).slice(0, 160)}
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}

              {awaiting && run && (
                <Card className="mt-3 border-amber-500/30 bg-amber-500/5">
                  <CardContent className="py-3">
                    <div className="flex items-start gap-2">
                      <Flag className="mt-0.5 h-4 w-4 text-amber-400" />
                      <div>
                        <div className="text-[12.5px] font-medium text-amber-200">{awaiting.label}</div>
                        <div className="text-[11px] text-muted-foreground">{awaiting.hint}</div>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              )}

              {run && (
                <PluginActions
                  projectId={project.project_id}
                  runId={run.run_id}
                  stage={run.current_stage}
                  onDone={onRefresh}
                />
              )}

              {run.status === "FAILED_RETRYABLE" && (
                <Card className="mt-3 border-destructive/30 bg-destructive/5">
                  <CardContent className="py-3">
                    <div className="text-[12.5px] font-medium text-destructive">执行中断</div>
                    <div className="text-[11px] text-muted-foreground">
                      {run.error || "执行线程已丢失，可从当前阶段重试"}
                    </div>
                    <Button
                      size="sm"
                      className="mt-2"
                      loading={busy}
                      onClick={() => act(() => api.retryRun(run.run_id))}
                    >
                      从当前阶段重试
                    </Button>
                  </CardContent>
                </Card>
              )}

              {run.status === "COMPLETED" && (
                <Card className="mt-3 border-emerald-500/30 bg-emerald-500/5">
                  <CardContent className="flex items-center justify-between py-3">
                    <div className="flex items-center gap-2 text-[12.5px] text-emerald-300">
                      <Check className="h-4 w-4" />
                      科研流程已完成，共 {run.stages.length} 次阶段执行、{run.artifact_count} 个产物
                    </div>
                    <Button size="sm" variant="outline" onClick={() => onEditor()}>
                      查看产物
                    </Button>
                  </CardContent>
                </Card>
              )}
            </div>
          )}
          {error && <p className="mt-2 text-[11px] text-destructive">{error}</p>}
        </div>
      </div>

      <footer className="border-t border-border bg-[hsl(222,20%,7%)] px-6 py-3">
        <div className="mx-auto flex max-w-4xl items-end gap-2">
          {awaiting && run ? (
            <>
              <textarea
                rows={1}
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder={`给 ${awaiting.label} 留个意见（可选）`}
                className="min-h-[38px] flex-1 resize-none rounded-md border border-input bg-background px-3 py-2 text-[12.5px] outline-none focus:ring-2 focus:ring-ring"
              />
              <Button
                size="sm"
                loading={busy}
                onClick={() =>
                  act(async () => {
                    await api.approve(run.run_id, awaiting.stage, "approve", note);
                    setNote("");
                  })
                }
              >
                <Check className="h-3.5 w-3.5" />
                批准
              </Button>
              <Button
                size="sm"
                variant="destructive"
                loading={busy}
                onClick={() =>
                  act(async () => {
                    await api.approve(run.run_id, awaiting.stage, "reject", note);
                    setNote("");
                  })
                }
              >
                <X className="h-3.5 w-3.5" />
                驳回
              </Button>
            </>
          ) : !run ? (
            <>
              <div className="flex-1 text-[11.5px] text-muted-foreground">
                按 Enter 无法提交；点击右侧按钮启动四阶段科研流程
              </div>
              <Button size="sm" onClick={() => act(() => api.startRun(project.project_id))} loading={busy}>
                <Play className="h-3.5 w-3.5" />
                开始科研
              </Button>
            </>
          ) : (
            <>
              <div className="flex-1 mono text-[11px] text-muted-foreground">
                {run.status.includes("RUNNING") ? "执行中…" : `状态：${run.status}`}
                <span className="ml-2 text-[10px] text-muted-foreground">{live ? "SSE 实时" : "轮询中"}</span>
              </div>
              {run.status.includes("RUNNING") && (
                <Button size="sm" variant="outline" onClick={() => act(() => api.cancelRun(run.run_id))} loading={busy}>
                  <Square className="h-3 w-3" />
                  取消运行
                </Button>
              )}
              <Button size="sm" variant="secondary" onClick={() => onEditor()}>
                打开 Editor
              </Button>
            </>
          )}
        </div>
      </footer>
    </div>
  );
}

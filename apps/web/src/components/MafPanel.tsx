import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowUpRight, Bot, FileText, Loader2, Play, Sparkles } from "lucide-react";
import { EventRow, MafRun, mafApi } from "../api";
import { Badge, Button, Card, CardContent } from "./ui";
import { cn } from "../lib/utils";

const AGENT_STYLE: Record<string, { label: string; text: string; ring: string }> = {
  QUEUED: { label: "排队", text: "text-muted-foreground", ring: "border-border bg-secondary/30" },
  RUNNING: { label: "执行中", text: "text-sky-300", ring: "border-sky-500/40 bg-sky-500/5" },
  COMPLETED: { label: "完成", text: "text-emerald-300", ring: "border-emerald-500/30 bg-emerald-500/5" },
  FAILED: { label: "失败", text: "text-red-300", ring: "border-red-500/30 bg-red-500/5" },
};

/**
 * MAF 多 Agent 工作流面板。
 *
 * 在 Workspace 里直接输入 Idea → 后端用 MAF 建 3 个专业 Agent 并行分析 →
 * 汇总成 idea_brief 产物，一键跳到 Research Editor 查看/编辑。
 * 执行状态来自平台既有 SSE（agent.status 事件），与四阶段流程共用一条事件流。
 */
export function MafPanel({
  projectId,
  defaultIdea,
  onOpenArtifact,
}: {
  projectId: string;
  defaultIdea: string;
  onOpenArtifact: (artifactId: string) => void;
}) {
  const [idea, setIdea] = useState(defaultIdea);
  const [run, setRun] = useState<MafRun | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [live, setLive] = useState(false);
  const [version, setVersion] = useState("");
  const runRef = useRef<string>("");

  const refresh = useCallback(
    async (runId?: string) => {
      try {
        const detail = runId ? await mafApi.get(runId) : (await mafApi.list(projectId))[0] ?? null;
        if (detail) {
          setRun(detail);
          setVersion(detail.maf_version);
          setIdea((prev) => prev || detail.idea);
        }
      } catch {
        /* 轮询失败不打扰用户，SSE 仍可能送达 */
      }
    },
    [projectId],
  );

  useEffect(() => {
    void refresh();
    mafApi
      .runtime()
      .then((info) => setVersion((prev) => prev || info.maf_version))
      .catch(() => undefined);
  }, [refresh]);

  const runningId = run && run.status === "RUNNING" ? run.maf_run_id : "";
  runRef.current = runningId;

  useEffect(() => {
    if (!runningId) {
      setLive(false);
      return;
    }
    let source: EventSource | null = null;
    try {
      source = new EventSource(`/api/v1/runs/${runningId}/events/stream`);
      source.onopen = () => setLive(true);
      source.onmessage = (message) => {
        let event: EventRow;
        try {
          event = JSON.parse(message.data) as EventRow;
        } catch {
          return;
        }
        if (event.event_type === "agent.status") {
          const payload = (event.payload ?? {}) as Record<string, unknown>;
          setRun((prev) => {
            if (!prev || prev.maf_run_id !== runningId) return prev;
            return {
              ...prev,
              agents: prev.agents.map((agent) =>
                agent.agent_id === payload.agent_id ? { ...agent, ...(payload as object) } : agent,
              ),
            };
          });
        }
        if (
          event.event_type === "artifact.created" ||
          event.event_type === "run.completed" ||
          event.event_type === "run.failed"
        ) {
          void refresh(runningId);
        }
      };
      source.onerror = () => setLive(false);
    } catch {
      setLive(false);
    }
    // SSE 不可用时的兜底
    const timer = window.setInterval(() => {
      void refresh(runningId);
    }, 2500);
    return () => {
      source?.close();
      window.clearInterval(timer);
    };
  }, [runningId, refresh]);

  const start = async () => {
    if (!idea.trim()) {
      setError("请先写下要分析的研究 Idea");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const created = await mafApi.start(projectId, { idea: idea.trim() });
      setRun(created);
      setVersion(created.maf_version);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const parallel = run?.agents.filter((agent) => agent.role !== "synthesis") ?? [];
  const synthesis = run?.agents.find((agent) => agent.role === "synthesis");
  const isRunning = run?.status === "RUNNING";
  const done = parallel.filter((agent) => agent.status === "COMPLETED").length;
  const parallelWall = Math.max(0, ...parallel.map((agent) => agent.latency_ms || 0));

  return (
    <Card className="mb-3">
      <CardContent className="py-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Bot className="h-4 w-4 text-sky-300" />
            <span className="text-[12.5px] font-medium">多 Agent 工作流</span>
            <Badge tone="info">MAF {version || "1.27.0"}</Badge>
            <span className="text-[11px] text-muted-foreground">3 个专业 Agent 并行，再汇总为可编辑产物</span>
          </div>
          <div className="flex items-center gap-2 text-[10.5px]">
            {isRunning && (
              <span className={cn("mono flex items-center gap-1", live ? "text-emerald-300" : "text-amber-300")}>
                <Loader2 className="h-3 w-3 animate-spin" />
                {live ? "SSE 实时" : "轮询中"} · {done}/{parallel.length}
              </span>
            )}
            {run?.status === "COMPLETED" && (
              <span className="mono text-emerald-300">
                并行 {parallelWall} ms{ synthesis?.latency_ms ? ` · 汇总 ${synthesis.latency_ms} ms` : ""}
              </span>
            )}
            {run?.status === "FAILED" && <span className="mono text-red-300">运行失败</span>}
          </div>
        </div>

        <div className="mt-2.5 flex items-end gap-2">
          <textarea
            rows={2}
            value={idea}
            onChange={(e) => setIdea(e.target.value)}
            disabled={busy || !!isRunning}
            placeholder="从 Workspace 输入一个 Idea，例如：用多智能体协作完成课程论文的实验复现"
            className="min-h-[44px] flex-1 resize-none rounded-md border border-input bg-background px-3 py-2 text-[12.5px] outline-none focus:ring-2 focus:ring-ring disabled:opacity-60"
          />
          <Button size="sm" onClick={start} loading={busy} disabled={!!isRunning || !idea.trim()}>
            {isRunning ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            {isRunning ? "执行中…" : run ? "再做一次" : "并行分析"}
          </Button>
        </div>
        {error && <p className="mt-1.5 text-[11px] text-destructive">{error}</p>}
        {run?.error && <p className="mt-1.5 text-[11px] text-destructive">{run.error}</p>}

        {run && run.agents.length > 0 && (
          <div className="mt-3 space-y-2">
            <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
              {parallel.map((agent) => {
                const style = AGENT_STYLE[agent.status] ?? AGENT_STYLE.QUEUED;
                return (
                  <div key={agent.agent_id} className={cn("rounded-md border px-2.5 py-2 transition-colors", style.ring)}>
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-[11.5px] font-medium">{agent.name}</span>
                      <span className={cn("mono shrink-0 text-[10px]", style.text)}>
                        {style.label}
                        {agent.latency_ms ? ` ${agent.latency_ms}ms` : ""}
                      </span>
                    </div>
                    <div className="mono mt-0.5 truncate text-[10px] text-muted-foreground">{agent.agent_id}</div>
                    <div className="mt-1 line-clamp-2 text-[10.5px] leading-4 text-muted-foreground">
                      {agent.preview ||
                        agent.error ||
                        (agent.status === "RUNNING" ? "已派发，等待模型返回…" : "等待并行调度…")}
                    </div>
                  </div>
                );
              })}
            </div>

            {synthesis && (
              <div
                className={cn(
                  "flex items-start gap-2 rounded-md border px-2.5 py-2",
                  (AGENT_STYLE[synthesis.status] ?? AGENT_STYLE.QUEUED).ring,
                )}
              >
                <Sparkles className="mt-0.5 h-3.5 w-3.5 shrink-0 text-indigo-300" />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11.5px] font-medium">{synthesis.name}</span>
                    <span className={cn("mono text-[10px]", (AGENT_STYLE[synthesis.status] ?? AGENT_STYLE.QUEUED).text)}>
                      {(AGENT_STYLE[synthesis.status] ?? AGENT_STYLE.QUEUED).label}
                      {synthesis.latency_ms ? ` ${synthesis.latency_ms}ms` : ""}
                    </span>
                  </div>
                  <div className="mt-0.5 line-clamp-2 text-[10.5px] leading-4 text-muted-foreground">
                    {synthesis.preview || synthesis.error || "等待三路并行结果…"}
                  </div>
                </div>
              </div>
            )}

            {run.artifact_id && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-violet-500/30 bg-violet-500/5 px-2.5 py-2">
                <div className="flex items-center gap-2 text-[11.5px] text-violet-200">
                  <FileText className="h-3.5 w-3.5" />
                  idea_brief 已生成并入库
                  <span className="mono text-[10px] text-muted-foreground">{run.artifact_id}</span>
                </div>
                <Button size="sm" variant="outline" onClick={() => onOpenArtifact(run.artifact_id)}>
                  在 Research Editor 查看
                  <ArrowUpRight className="h-3 w-3" />
                </Button>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

import { useCallback, useEffect, useMemo, useState } from "react";
import { Check, FileText, Flag, GitBranch, Loader2, Play, Workflow, X } from "lucide-react";
import { EventRow, WorkflowRun, WorkflowSpecSummary, workflowApi } from "../api";
import { Badge, Button, Card, CardContent } from "./ui";
import { cn } from "../lib/utils";

type NodeState = "PENDING" | "RUNNING" | "DONE" | "FAILED" | "WAITING";

const NODE_STYLE: Record<NodeState, { ring: string; text: string; label: string }> = {
  PENDING: { ring: "border-border bg-secondary/30", text: "text-muted-foreground", label: "待执行" },
  RUNNING: { ring: "border-sky-500/40 bg-sky-500/5", text: "text-sky-300", label: "执行中" },
  DONE: { ring: "border-emerald-500/30 bg-emerald-500/5", text: "text-emerald-300", label: "完成" },
  FAILED: { ring: "border-red-500/30 bg-red-500/5", text: "text-red-300", label: "失败" },
  WAITING: { ring: "border-amber-500/40 bg-amber-500/5", text: "text-amber-300", label: "待审批" },
};

/** 按 DAG 深度分层，让拓扑在 UI 上按列排开（不引入图形库）。 */
function layers(nodes: { id: string }[], edges: { source: string; target: string }[]) {
  const preds = new Map<string, string[]>();
  for (const node of nodes) preds.set(node.id, []);
  for (const edge of edges) preds.get(edge.target)?.push(edge.source);
  const memo = new Map<string, number>();
  const depth = (id: string, guard = new Set<string>()): number => {
    if (memo.has(id)) return memo.get(id)!;
    if (guard.has(id)) return 0;
    guard.add(id);
    const upstream = preds.get(id) ?? [];
    const value = upstream.length ? Math.max(...upstream.map((item) => depth(item, guard))) + 1 : 0;
    memo.set(id, value);
    return value;
  };
  const buckets = new Map<number, string[]>();
  for (const node of nodes) {
    const level = depth(node.id);
    buckets.set(level, [...(buckets.get(level) ?? []), node.id]);
  }
  return Array.from(buckets.entries())
    .sort((a, b) => a[0] - b[0])
    .map(([, ids]) => ids);
}

export function SpecRunsPanel({
  projectId,
  defaultIdea,
  onOpenArtifact,
}: {
  projectId: string;
  defaultIdea: string;
  onOpenArtifact: (artifactId: string) => void;
}) {
  const [specs, setSpecs] = useState<WorkflowSpecSummary[]>([]);
  const [specId, setSpecId] = useState("");
  const [idea, setIdea] = useState(defaultIdea);
  const [run, setRun] = useState<WorkflowRun | null>(null);
  const [states, setStates] = useState<Record<string, NodeState>>({});
  const [artifacts, setArtifacts] = useState<{ id: string; type: string }[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [live, setLive] = useState(false);

  const spec = useMemo(() => specs.find((item) => item.id === specId) ?? null, [specs, specId]);

  const applyRun = useCallback((next: WorkflowRun | null) => {
    setRun(next);
    if (!next) return;
    if (next.status === "WAITING_APPROVAL") {
      const waiting = Object.fromEntries((next.pending ?? []).map((item) => [item.request_id, "WAITING" as NodeState]));
      setStates((prev) => ({ ...prev, ...waiting }));
    }
    if (next.status === "COMPLETED") {
      setStates((prev) =>
        Object.fromEntries(Object.keys(prev).map((key) => [key, prev[key] === "FAILED" ? "FAILED" : "DONE"])),
      );
    }
  }, []);

  useEffect(() => {
    workflowApi
      .specs()
      .then((list) => {
        setSpecs(list);
        setSpecId((prev) => prev || list[0]?.id || "");
      })
      .catch((e) => setError(String(e)));
  }, []);

  const runningId = run && ["RUNNING", "WAITING_APPROVAL"].includes(run.status) ? run.run_id : "";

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
        const payload = (event.payload ?? {}) as Record<string, unknown>;
        const nodeId = String(payload.node_id ?? "");
        if (event.event_type === "stage.started" && nodeId) {
          setStates((prev) => ({ ...prev, [nodeId]: "RUNNING" }));
        } else if (event.event_type === "stage.completed" && nodeId) {
          setStates((prev) => ({ ...prev, [nodeId]: "DONE" }));
        } else if (event.event_type === "stage.failed" && nodeId) {
          setStates((prev) => ({ ...prev, [nodeId]: "FAILED" }));
        } else if (event.event_type === "approval.required" && nodeId) {
          setStates((prev) => ({ ...prev, [nodeId]: "WAITING" }));
        } else if (event.event_type === "approval.resolved" && nodeId) {
          setStates((prev) => ({ ...prev, [nodeId]: "RUNNING" }));
        } else if (event.event_type === "artifact.created") {
          const artifactId = String(payload.artifact_id ?? "");
          if (artifactId) {
            setArtifacts((prev) =>
              prev.some((item) => item.id === artifactId)
                ? prev
                : [...prev, { id: artifactId, type: String(payload.artifact_type ?? "artifact") }],
            );
          }
        }
        if (["run.completed", "run.failed", "approval.required"].includes(event.event_type)) {
          void workflowApi.get(runningId).then(applyRun).catch(() => undefined);
        }
      };
      source.onerror = () => setLive(false);
    } catch {
      setLive(false);
    }
    const timer = window.setInterval(() => {
      void workflowApi.get(runningId).then(applyRun).catch(() => undefined);
    }, 3000);
    return () => {
      source?.close();
      window.clearInterval(timer);
    };
  }, [runningId, applyRun]);

  const start = async () => {
    if (!spec) return;
    setBusy(true);
    setError("");
    setStates({});
    setArtifacts([]);
    try {
      const created = await workflowApi.start(projectId, { spec_id: spec.id, input: { idea: idea.trim() } });
      applyRun(created);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const decide = async (decision: "approve" | "reject") => {
    if (!run) return;
    const pending = run.pending?.[0];
    if (!pending) return;
    setBusy(true);
    setError("");
    try {
      const updated = await workflowApi.approve(run.run_id, pending.request_id, decision);
      applyRun(updated);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };

  const graph = spec?.graph;
  const columns = graph ? layers(graph.nodes, graph.edges) : [];
  const byId = new Map((graph?.nodes ?? []).map((node) => [node.id, node]));
  const isRunning = !!runningId;

  return (
    <Card className="mb-3">
      <CardContent className="py-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Workflow className="h-4 w-4 text-indigo-300" />
            <span className="text-[12.5px] font-medium">工作流运行</span>
            <Badge tone="info">Spec</Badge>
            <span className="text-[11px] text-muted-foreground">
              平台按 Spec 建图，节点状态与门禁都来自产品事件
            </span>
          </div>
          {isRunning && (
            <span className={cn("mono flex items-center gap-1 text-[10.5px]", live ? "text-emerald-300" : "text-amber-300")}>
              <Loader2 className="h-3 w-3 animate-spin" />
              {live ? "SSE 实时" : "轮询中"} · {run?.status}
            </span>
          )}
        </div>

        <div className="mt-2.5 flex flex-wrap items-end gap-2">
          <select
            value={specId}
            onChange={(e) => setSpecId(e.target.value)}
            disabled={isRunning}
            className="h-9 rounded-md border border-input bg-background px-2 text-[12px] outline-none focus:ring-2 focus:ring-ring"
          >
            {specs.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name || item.id} · {item.id}
              </option>
            ))}
          </select>
          <input
            value={idea}
            onChange={(e) => setIdea(e.target.value)}
            disabled={isRunning}
            placeholder="这次运行的 Idea"
            className="h-9 flex-1 rounded-md border border-input bg-background px-3 text-[12px] outline-none focus:ring-2 focus:ring-ring"
          />
          <Button size="sm" onClick={start} loading={busy} disabled={isRunning || !spec}>
            <Play className="h-3.5 w-3.5" />
            运行
          </Button>
        </div>

        {error && <p className="mt-1.5 text-[11px] text-destructive">{error}</p>}

        {graph && (
          <div className="mt-3 flex flex-wrap items-stretch gap-2">
            {columns.map((ids, index) => (
              <div key={index} className="flex items-center gap-2">
                <div className="flex flex-col gap-1.5">
                  {ids.map((id) => {
                    const node = byId.get(id);
                    const state = (states[id] ?? "PENDING") as NodeState;
                    const style = NODE_STYLE[state];
                    return (
                      <div key={id} className={cn("rounded-md border px-2.5 py-1.5 transition-colors", style.ring)}>
                        <div className="flex items-center gap-1.5">
                          {node?.kind === "gate" ? (
                            <Flag className="h-3 w-3 text-amber-300" />
                          ) : (
                            <GitBranch className="h-3 w-3 text-muted-foreground" />
                          )}
                          <span className="text-[11.5px]">{node?.title ?? id}</span>
                          <span className={cn("mono text-[9.5px]", style.text)}>{style.label}</span>
                        </div>
                        <div className="mono mt-0.5 text-[9.5px] text-muted-foreground">
                          {id} · {node?.kind}
                        </div>
                      </div>
                    );
                  })}
                </div>
                {index < columns.length - 1 && <span className="text-muted-foreground">›</span>}
              </div>
            ))}
          </div>
        )}

        {run?.status === "WAITING_APPROVAL" && run.pending?.[0] && (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-md border border-amber-500/30 bg-amber-500/5 px-3 py-2">
            <div className="text-[11.5px] text-amber-200">
              <Flag className="mr-1 inline h-3 w-3" />
              {run.pending[0].prompt || "等待审批"} <span className="mono text-[10px] opacity-70">{run.pending[0].request_id}</span>
            </div>
            <div className="flex gap-2">
              <Button size="sm" loading={busy} onClick={() => decide("approve")}>
                <Check className="h-3.5 w-3.5" />
                批准
              </Button>
              <Button size="sm" variant="destructive" loading={busy} onClick={() => decide("reject")}>
                <X className="h-3.5 w-3.5" />
                驳回
              </Button>
            </div>
          </div>
        )}

        {run?.status === "COMPLETED" && (
          <div className="mt-3 rounded-md border border-emerald-500/30 bg-emerald-500/5 px-3 py-2">
            <div className="flex items-center gap-1.5 text-[11.5px] text-emerald-300">
              <Check className="h-3.5 w-3.5" />
              运行完成（{run.workflow_id}）
            </div>
            <div className="mt-1 line-clamp-4 text-[11px] leading-5 text-muted-foreground">
              {String((run.output as Record<string, unknown>)?.text ?? JSON.stringify(run.output)).slice(0, 400)}
            </div>
            {artifacts.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-2">
                {artifacts.map((item) => (
                  <button
                    key={item.id}
                    onClick={() => onOpenArtifact(item.id)}
                    className="inline-flex items-center gap-1 rounded border border-violet-500/30 bg-violet-500/10 px-2 py-1 text-[11px] text-violet-200 hover:underline"
                  >
                    <FileText className="h-3 w-3" />
                    {item.type}
                    <span className="mono text-[9.5px] opacity-70">{item.id}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
        {run?.status === "FAILED" && <p className="mt-2 text-[11px] text-destructive">{run.error}</p>}
      </CardContent>
    </Card>
  );
}

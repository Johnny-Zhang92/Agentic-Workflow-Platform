export type Project = {
  project_id: string;
  name: string;
  idea: string;
  background: string;
  status: string;
  created_at?: string;
  updated_at?: string;
};

export type StageRun = {
  stage_id: string;
  stage: string;
  plugin_id: string;
  plugin_version: string;
  status: string;
  started_at?: string;
  finished_at?: string;
};

export type Run = {
  run_id: string;
  project_id: string;
  status: string;
  current_stage: string;
  revision_round: number;
  error?: string;
  created_at?: string;
  updated_at?: string;
  stages: StageRun[];
  artifact_count: number;
};

export type Revision = {
  revision_id: string;
  target_plugin_id: string;
  issue_category: string;
  severity: string;
  description: string;
  required_actions: string[];
  acceptance_criteria: string[];
  status: string;
  created_at?: string;
};

export type ProjectDetail = Project & { runs: Run[]; revisions: Revision[] };

export type Artifact = {
  artifact_id: string;
  artifact_type: string;
  version: number;
  filename?: string;
  media_type?: string;
  size_bytes?: number;
  created_by_plugin: string;
  created_at: string;
  uri: string;
  sha256?: string;
  content?: string;
};

export type EventRow = {
  event_id: string;
  timestamp: string;
  run_id?: string;
  stage?: string;
  plugin_id?: string;
  agent_id?: string;
  event_type: string;
  payload?: Record<string, unknown>;
};

/* ------------------------------------------------------- MAF 多 Agent 工作流 */
export type MafAgent = {
  agent_id: string;
  name: string;
  role: string;
  status: string;
  latency_ms: number;
  preview: string;
  error: string;
};

export type MafRun = {
  maf_run_id: string;
  project_id: string;
  idea: string;
  background: string;
  status: string;
  artifact_id: string;
  agents: MafAgent[];
  error: string;
  created_at: string;
  updated_at: string;
  maf_version: string;
};

export const mafApi = {
  runtime: () =>
    req<{ maf_version: string; parallel_agents: number; agents: MafAgent[]; llm_mode: string }>(
      "/maf-runtime",
    ),
  start: (projectId: string, body: { idea: string; background?: string }) =>
    req<MafRun>(`/projects/${projectId}/maf-runs`, { method: "POST", body: JSON.stringify(body) }),
  list: (projectId: string) => req<MafRun[]>(`/projects/${projectId}/maf-runs`),
  get: (mafRunId: string) => req<MafRun>(`/maf-runs/${mafRunId}`),
};

/* ------------------------------------------------- Workflow Spec（平台主线） */
export type SpecNode = { id: string; kind: string; title: string; plugin_id?: string | null };
export type SpecEdge = { source: string; target: string };

export type WorkflowSpecSummary = {
  id: string;
  name: string;
  version: string;
  graph: { id: string; name: string; version: string; entry: string; nodes: SpecNode[]; edges: SpecEdge[] };
  spec: Record<string, unknown>;
  created_at?: string;
  updated_at?: string;
};

export type PendingRequest = { request_id: string; prompt: string };

export type WorkflowRun = {
  run_id: string;
  project_id: string;
  workflow_id: string;
  status: string;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  pending: PendingRequest[];
  checkpoint_id: string;
  error: string;
  created_at?: string;
  updated_at?: string;
};

export const workflowApi = {
  specs: () => req<WorkflowSpecSummary[]>("/workflow-specs"),
  start: (projectId: string, body: { spec_id: string; input: Record<string, unknown> }) =>
    req<WorkflowRun>(`/projects/${projectId}/workflow-runs`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  get: (runId: string) => req<WorkflowRun>(`/workflow-runs/${runId}`),
  approve: (runId: string, requestId: string, decision: "approve" | "reject") =>
    req<WorkflowRun>(`/workflow-runs/${runId}/approvals`, {
      method: "POST",
      body: JSON.stringify({ request_id: requestId, decision }),
    }),
};

export type Plugin = {
  plugin_id: string;
  display_name: string;
  version: string;
  plugin_api_version: string;
  capabilities: string[];
  healthy: boolean | null;
  enabled?: boolean;
};

const BASE = "/api/v1";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(`${response.status}: ${text.slice(0, 200)}`);
  }
  return (await response.json()) as T;
}

export const api = {
  listProjects: () => req<Project[]>("/projects"),
  createProject: (payload: { name: string; idea: string; background: string }) =>
    req<Project>("/projects", { method: "POST", body: JSON.stringify(payload) }),
  getProject: (id: string) => req<ProjectDetail>(`/projects/${id}`),
  startRun: (projectId: string) => req<Run>(`/projects/${projectId}/runs`, { method: "POST" }),
  getRun: (runId: string) => req<Run>(`/runs/${runId}`),
  approve: (runId: string, stage: string, decision: string, note = "") =>
    req<unknown>(`/runs/${runId}/approvals`, {
      method: "POST",
      body: JSON.stringify({ stage, decision, note }),
    }),
  cancelRun: (runId: string) => req<unknown>(`/runs/${runId}/cancel`, { method: "POST" }),
  retryRun: (runId: string) => req<{ run_id: string; status: string }>(`/runs/${runId}/retry`, { method: "POST" }),
  listEvents: (runId: string, after = 0) => req<EventRow[]>(`/runs/${runId}/events?after=${after}`),
  listArtifacts: (projectId: string) => req<Artifact[]>(`/projects/${projectId}/artifacts`),
  getArtifact: (artifactId: string) => req<Artifact>(`/artifacts/${artifactId}`),
  artifactVersions: (artifactId: string) => req<Artifact[]>(`/artifacts/${artifactId}/versions`),
  listPlugins: () => req<{ plugins: Plugin[]; invalid: Record<string, string> }>("/plugins"),
};

export const AWAITING: Record<string, { stage: string; label: string; hint: string }> = {
  WAITING_IDEA_APPROVAL: {
    stage: "IDEA",
    label: "确认研究方案",
    hint: "IDEA 插件已完成文献核查与方案优化，确认后进入研究执行。",
  },
  WAITING_EXPERIMENT_APPROVAL: {
    stage: "EXPERIMENT",
    label: "确认实验方案",
    hint: "实验协议已生成，确认后启动 Experiment Runner。",
  },
  WAITING_RESEARCH_APPROVAL: {
    stage: "RESEARCH",
    label: "确认研究结果",
    hint: "实验已执行完成，确认后进入论文撰写。",
  },
  FINAL_APPROVAL: {
    stage: "FINAL",
    label: "确认最终论文",
    hint: "模拟审稿已通过，确认后项目完成。",
  },
};

export const STAGE_LABELS: Record<string, string> = {
  IDEA: "Idea 核查",
  RESEARCH: "研究执行",
  WRITING: "论文撰写",
  REVIEW: "模拟审稿",
};

export type PluginDetail = {
  manifest: {
    plugin_id: string;
    display_name: string;
    version: string;
    plugin_api_version: string;
    description: string;
    entrypoint: string;
    capabilities: string[];
    permissions: string[];
    ui_contributions: Record<string, any>;
  };
  ui_contributions: Record<string, any>;
};

export type PluginAction = {
  id: string;
  label: string;
  action_kind: string | null;
  scope: "workspace" | "editor";
  available: boolean;
  endpoint?: string | null;
  reason?: string;
};

export const pluginApi = {
  get: (pluginId: string) => req<PluginDetail>(`/plugins/${pluginId}`),
  listActions: (pluginId: string) =>
    req<{ plugin_id: string; actions: PluginAction[] }>(`/plugins/${pluginId}/actions`),
  runAction: (
    pluginId: string,
    actionId: string,
    body: { project_id: string; run_id?: string; note?: string },
  ) =>
    req<{ ok: boolean; detail?: string; run_id?: string; revision_id?: string }>(
      `/plugins/${pluginId}/actions/${actionId}`,
      { method: "POST", body: JSON.stringify(body) },
    ),
};

export const pluginAdmin = {
  enable: (pluginId: string) => req<{ ok: boolean }>(`/plugins/${pluginId}/enable`, { method: "POST" }),
  disable: (pluginId: string) => req<{ ok: boolean }>(`/plugins/${pluginId}/disable`, { method: "POST" }),
  reload: (pluginId: string) =>
    req<{ ok: boolean; version: string }>(`/plugins/${pluginId}/reload`, { method: "POST" }),
};

export const artifactEdit = {
  update: (artifactId: string, content: string, note = "") =>
    req<Artifact>(`/artifacts/${artifactId}`, {
      method: "PATCH",
      body: JSON.stringify({ content, note }),
    }),
  rewriteSection: (artifactId: string, section: string, instruction: string) =>
    req<{ artifact_id: string; version: number; section: string; content: string }>(
      `/artifacts/${artifactId}/rewrite`,
      { method: "POST", body: JSON.stringify({ section, instruction }) },
    ),
};
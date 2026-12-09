import { useEffect, useState } from "react";
import { Activity, Blocks, Boxes, FileText, KeyRound, Play, Power, Puzzle, RefreshCw, Zap } from "lucide-react";
import { api, pluginAdmin, pluginApi, PluginDetail, Plugin as PluginSummary, Project } from "../api";
import { Badge, Button, Card, CardContent, EmptyState, Skeleton } from "../components/ui";

const PLUGIN_ICON: Record<string, React.ReactNode> = {
  "arp.idea": <Zap className="h-4 w-4" />,
  "arp.research": <Boxes className="h-4 w-4" />,
  "arp.writing": <FileText className="h-4 w-4" />,
  "arp.review": <Activity className="h-4 w-4" />,
};

type ActionResult = { ok: boolean; message: string };

export function Plugins({ onOpenProject }: { onOpenProject: (id: string) => void }) {
  const [plugins, setPlugins] = useState<PluginSummary[] | null>(null);
  const [details, setDetails] = useState<Record<string, PluginDetail>>({});
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState("");
  const [note, setNote] = useState("");
  const [result, setResult] = useState<ActionResult | null>(null);
  const [running, setRunning] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const data = await api.listPlugins();
      setPlugins(data.plugins);
      const loaded: Record<string, PluginDetail> = {};
      for (const plugin of data.plugins) {
        try {
          loaded[plugin.plugin_id] = await pluginApi.get(plugin.plugin_id);
        } catch {
          /* ignore single plugin */
        }
      }
      setDetails(loaded);
    } catch (e) {
      setError(String(e));
    }
  };

  useEffect(() => {
    load();
    api
      .listProjects()
      .then((items) => {
        setProjects(items);
        setProjectId((current) => current || items[0]?.project_id || "");
      })
      .catch(() => undefined);
  }, []);

  const invoke = async (pluginId: string, actionId: string) => {
    if (!projectId) {
      setResult({ ok: false, message: "请先选择一个项目" });
      return;
    }
    setRunning(`${pluginId}/${actionId}`);
    setResult(null);
    try {
      const data = await pluginApi.runAction(pluginId, actionId, { project_id: projectId, note });
      setResult({ ok: true, message: data.detail ?? "已执行" });
      if (data.run_id) onOpenProject(projectId);
    } catch (e) {
      setResult({ ok: false, message: String(e) });
    } finally {
      setRunning("");
    }
  };

  const admin = async (pluginId: string, op: "enable" | "disable" | "reload") => {
    setRunning(`${pluginId}/${op}`);
    setResult(null);
    try {
      const data = await pluginAdmin[op](pluginId);
      await load();
      const label = op === "reload" ? `已重载 v${data.version}` : op === "enable" ? "已启用" : "已停用";
      setResult({ ok: true, message: `${pluginId}: ${label}` });
    } catch (e) {
      setResult({ ok: false, message: String(e) });
    } finally {
      setRunning("");
    }
  };

  return (
    <>
      <header className="border-b border-border px-6 py-4">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-[13px] font-semibold">
              <Blocks className="h-4 w-4 text-primary" />
              能力插件
            </div>
            <p className="mt-0.5 text-[11px] text-muted-foreground">
              四个科研能力包可独立启停、热重载与替换；action 由平台校验 Manifest 后执行
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
              className="h-8 rounded-md border border-input bg-background px-2 text-[12px] outline-none focus:ring-2 focus:ring-ring"
            >
              {projects.length === 0 && <option value="">（无项目）</option>}
              {projects.map((project) => (
                <option key={project.project_id} value={project.project_id}>
                  {project.name}
                </option>
              ))}
            </select>
            <input
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="action 备注（可选）"
              className="h-8 w-56 rounded-md border border-input bg-background px-2 text-[12px] outline-none focus:ring-2 focus:ring-ring"
            />
            <Badge tone="info">{plugins?.length ?? "-"} / 4 registered</Badge>
          </div>
        </div>
        {result && (
          <div className="mx-auto mt-2 max-w-6xl">
            <span
              className={`rounded border px-2 py-1 text-[11px] ${
                result.ok
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : "border-red-500/30 bg-red-500/10 text-red-300"
              }`}
            >
              {result.message}
            </span>
          </div>
        )}
      </header>

      <div className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-6xl px-6 py-6">
          {error && <p className="mb-3 text-[11px] text-destructive">{error}</p>}
          {plugins === null ? (
            <div className="grid gap-4 md:grid-cols-2">
              {[0, 1, 2, 3].map((i) => (
                <Skeleton key={i} className="h-60 w-full" />
              ))}
            </div>
          ) : plugins.length === 0 ? (
            <EmptyState title="没有已注册插件" description="检查 plugins/*/manifest.yaml 与 entrypoint。" />
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {plugins.map((plugin) => {
                const detail = details[plugin.plugin_id];
                const manifest = detail?.manifest;
                const ui = manifest?.ui_contributions ?? {};
                const editorTypes: string[] = ui?.editor?.artifact_types ?? [];
                const renderers: Array<{ artifact_type: string; renderer: string }> = ui?.editor?.renderers ?? [];
                const actions: Array<{ id: string; label?: string }> = [
                  ...(ui?.workspace?.actions ?? []),
                  ...(ui?.editor?.actions ?? []),
                ];
                return (
                  <Card key={plugin.plugin_id} className="flex flex-col">
                    <CardContent className="flex-1 py-4">
                      <div className="flex items-start justify-between">
                        <div className="flex items-center gap-2.5">
                          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-primary/15 text-primary">
                            {PLUGIN_ICON[plugin.plugin_id] ?? <Puzzle className="h-4 w-4" />}
                          </div>
                          <div>
                            <div className="text-[13px] font-semibold">{plugin.display_name}</div>
                            <div className="mono text-[10.5px] text-muted-foreground">{plugin.plugin_id}</div>
                          </div>
                        </div>
                        <div className="flex items-center gap-1">
                          <Badge tone={plugin.enabled === false ? "danger" : plugin.healthy ? "success" : "warning"}>
                            {plugin.enabled === false ? "disabled" : plugin.healthy ? "healthy" : "unhealthy"}
                          </Badge>
                          <Button
                            size="sm"
                            variant="ghost"
                            title="热重载（不重启 API）"
                            loading={running === `${plugin.plugin_id}/reload`}
                            onClick={() => admin(plugin.plugin_id, "reload")}
                          >
                            <RefreshCw className="h-3.5 w-3.5" />
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            title={plugin.enabled === false ? "启用" : "停用"}
                            loading={running === `${plugin.plugin_id}/${plugin.enabled === false ? "enable" : "disable"}`}
                            onClick={() => admin(plugin.plugin_id, plugin.enabled === false ? "enable" : "disable")}
                          >
                            <Power className="h-3.5 w-3.5" />
                          </Button>
                        </div>
                      </div>

                      <div className="mt-3 flex flex-wrap items-center gap-1.5">
                        <Badge tone="neutral">v{plugin.version}</Badge>
                        <Badge tone="neutral">api {plugin.plugin_api_version}</Badge>
                        {manifest?.entrypoint && (
                          <span className="mono truncate text-[10px] text-muted-foreground">{manifest.entrypoint}</span>
                        )}
                      </div>

                      <div className="mt-3">
                        <div className="mb-1 flex items-center gap-1 text-[10px] uppercase tracking-wider text-muted-foreground">
                          <Zap className="h-3 w-3" /> capabilities
                        </div>
                        <div className="flex flex-wrap gap-1">
                          {plugin.capabilities.map((capability) => (
                            <span
                              key={capability}
                              className="rounded border border-border bg-secondary/60 px-1.5 py-0.5 mono text-[10px] text-foreground/80"
                            >
                              {capability}
                            </span>
                          ))}
                        </div>
                      </div>

                      <div className="mt-3">
                        <div className="mb-1 flex items-center gap-1 text-[10px] uppercase tracking-wider text-muted-foreground">
                          <KeyRound className="h-3 w-3" /> permissions
                        </div>
                        <div className="flex flex-wrap gap-1">
                          {(manifest?.permissions ?? []).map((permission) => (
                            <span key={permission} className="mono text-[10px] text-muted-foreground">
                              {permission}
                            </span>
                          ))}
                        </div>
                      </div>

                      <div className="mt-3 grid gap-3 sm:grid-cols-2">
                        <div>
                          <div className="mb-1 text-[10px] uppercase tracking-wider text-muted-foreground">
                            ui · artifact types
                          </div>
                          <div className="space-y-0.5">
                            {editorTypes.length === 0 && <span className="text-[11px] text-muted-foreground">-</span>}
                            {editorTypes.map((type) => {
                              const renderer = renderers.find((item) => item.artifact_type === type)?.renderer;
                              return (
                                <div key={type} className="mono flex items-center justify-between text-[10.5px]">
                                  <span>{type}</span>
                                  <span className="text-muted-foreground">{renderer ?? "default"}</span>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                        <div>
                          <div className="mb-1 text-[10px] uppercase tracking-wider text-muted-foreground">
                            ui · actions（可执行）
                          </div>
                          <div className="flex flex-wrap gap-1.5">
                            {actions.length === 0 && <span className="text-[11px] text-muted-foreground">-</span>}
                            {actions.map((action) => (
                              <Button
                                key={action.id}
                                size="sm"
                                variant="outline"
                                disabled={plugin.enabled === false}
                                loading={running === `${plugin.plugin_id}/${action.id}`}
                                onClick={() => invoke(plugin.plugin_id, action.id)}
                                title={`${plugin.plugin_id}/${action.id}`}
                              >
                                <Play className="h-3 w-3" />
                                {action.label ?? action.id}
                              </Button>
                            ))}
                          </div>
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}

          <Card className="mt-4">
            <CardContent className="flex flex-wrap items-center justify-between gap-3 py-3 text-[11.5px] text-muted-foreground">
              <div>
                管接口：<span className="mono">POST /plugins/{"{id}"}/enable|disable|reload</span>；停用后该阶段调度会直接失败，
                历史 Run 仍绑定执行时的插件版本。
              </div>
              <Badge tone="neutral">replacement: 保持 plugin_id + api 版本不变</Badge>
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}

import { useEffect, useState } from "react";

import { pluginApi, PluginAction } from "../api";
import { Button, Card, CardContent } from "./ui";

const STAGE_PLUGIN: Record<string, string> = {
  IDEA: "arp.idea",
  RESEARCH: "arp.research",
  WRITING: "arp.writing",
  REVIEW: "arp.review",
};

type Props = {
  projectId: string;
  runId?: string;
  stage?: string;
  onDone: () => void;
};

/**
 * 由 Manifest 的 ui_contributions.workspace.actions 驱动的插件操作条。
 * 平台按 action_kind 映射到固定端点；未实现的 kind 显示为禁用并给出原因。
 */
export function PluginActions({ projectId, runId, stage, onDone }: Props) {
  const [actions, setActions] = useState<PluginAction[]>([]);
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const pluginId = stage ? STAGE_PLUGIN[stage] ?? "" : "";

  useEffect(() => {
    let alive = true;
    if (!pluginId) {
      setActions([]);
      return;
    }
    pluginApi
      .listActions(pluginId)
      .then((data) => {
        if (alive) setActions(data.actions.filter((item) => item.scope === "workspace"));
      })
      .catch(() => {
        if (alive) setActions([]);
      });
    return () => {
      alive = false;
    };
  }, [pluginId]);

  if (!pluginId || actions.length === 0) return null;

  const run = async (action: PluginAction) => {
    setBusy(action.id);
    setMessage("");
    try {
      const result = await pluginApi.runAction(pluginId, action.id, {
        project_id: projectId,
        run_id: runId,
      });
      setMessage(result.detail ?? `已执行：${action.label}`);
      onDone();
    } catch (error) {
      setMessage(String(error));
    } finally {
      setBusy("");
    }
  };

  return (
    <Card className="mt-3">
      <CardContent className="py-3">
        <div className="mb-2 flex items-center justify-between">
          <div className="text-[12.5px] font-medium">插件操作</div>
          <span className="mono text-[10px] text-muted-foreground">{pluginId}</span>
        </div>
        <div className="flex flex-wrap gap-2">
          {actions.map((action) => (
            <Button
              key={action.id}
              size="sm"
              variant={action.action_kind === "reject_gate" ? "destructive" : "outline"}
              disabled={!action.available}
              loading={busy === action.id}
              title={action.available ? action.endpoint ?? "" : action.reason ?? "未实现"}
              onClick={() => run(action)}
            >
              {action.label}
            </Button>
          ))}
        </div>
        {message && <p className="mt-2 text-[11px] text-muted-foreground">{message}</p>}
      </CardContent>
    </Card>
  );
}

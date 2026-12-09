import { useEffect, useState } from "react";
import { Blocks, BookOpen, FlaskConical, TerminalSquare } from "lucide-react";
import { api, Project } from "../api";
import { Badge, StatusBadge } from "./ui";
import { cn, shortId } from "../lib/utils";

export function Shell({
  active,
  onNavigate,
  children,
}: {
  active: "workspace" | "plugins";
  onNavigate: (path: string) => void;
  children: React.ReactNode;
}) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [health, setHealth] = useState<{ plugins: number; llm_mode: string } | null>(null);

  useEffect(() => {
    api.listProjects().then(setProjects).catch(() => undefined);
    fetch("/healthz")
      .then((resp) => resp.json())
      .then(setHealth)
      .catch(() => undefined);
  }, [active]);

  return (
    <div className="flex h-screen overflow-hidden">
      <aside className="flex w-[248px] shrink-0 flex-col border-r border-border bg-[hsl(222,20%,7%)]">
        <div className="flex items-center gap-2.5 px-4 py-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-primary/15 text-primary">
            <FlaskConical className="h-4.5 w-4.5" />
          </div>
          <div>
            <div className="text-[13px] font-semibold tracking-tight">ARP-Lite</div>
            <div className="mono text-[10px] text-muted-foreground">autonomous research</div>
          </div>
        </div>

        <nav className="space-y-0.5 px-2">
          <button
            onClick={() => onNavigate("/")}
            className={cn(
              "flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-[12.5px]",
              active === "workspace" ? "bg-secondary text-foreground" : "text-muted-foreground hover:bg-secondary/60",
            )}
          >
            <TerminalSquare className="h-3.5 w-3.5" />
            科研工作区
          </button>
          <button
            onClick={() => onNavigate("/plugins")}
            className={cn(
              "flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-[12.5px]",
              active === "plugins" ? "bg-secondary text-foreground" : "text-muted-foreground hover:bg-secondary/60",
            )}
          >
            <Blocks className="h-3.5 w-3.5" />
            能力插件
            <span className="ml-auto mono text-[10px] text-muted-foreground">{health?.plugins ?? "-"}</span>
          </button>
        </nav>

        <div className="mt-5 flex items-center justify-between px-4 pb-1">
          <span className="mono text-[10px] uppercase tracking-wider text-muted-foreground">projects</span>
          <BookOpen className="h-3 w-3 text-muted-foreground" />
        </div>
        <div className="flex-1 space-y-0.5 overflow-y-auto px-2 pb-4">
          {projects.map((project) => (
            <button
              key={project.project_id}
              onClick={() => onNavigate(`/project/${project.project_id}`)}
              className="flex w-full items-start gap-2 rounded-md px-2.5 py-2 text-left hover:bg-secondary/60"
            >
              <span
                className={cn(
                  "mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full",
                  project.status === "COMPLETED"
                    ? "bg-emerald-400"
                    : project.status.includes("FAILED")
                      ? "bg-red-400"
                      : "bg-amber-400",
                )}
              />
              <span className="min-w-0 flex-1">
                <span className="block truncate text-[12.5px]">{project.name}</span>
                <span className="mono block truncate text-[10px] text-muted-foreground">
                  {shortId(project.project_id, 12)}
                </span>
              </span>
            </button>
          ))}
          {projects.length === 0 && <div className="px-2.5 py-2 text-[11px] text-muted-foreground">暂无项目</div>}
        </div>

        <div className="border-t border-border px-4 py-3">
          <div className="flex items-center justify-between text-[10px] text-muted-foreground">
            <span className="mono">runtime</span>
            <Badge tone={health?.llm_mode === "real" ? "success" : "info"}>
              {health?.llm_mode === "real" ? "real model" : "mock"}
            </Badge>
          </div>
        </div>
      </aside>

      <main className="flex min-w-0 flex-1 flex-col overflow-hidden">{children}</main>
    </div>
  );
}

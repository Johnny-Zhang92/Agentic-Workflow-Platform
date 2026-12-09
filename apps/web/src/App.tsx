import { useEffect, useState } from "react";
import { api, ProjectDetail } from "./api";
import { Shell } from "./components/Shell";
import { ProjectList } from "./pages/ProjectList";
import { Workspace } from "./pages/Workspace";
import { Editor } from "./pages/Editor";
import { Plugins } from "./pages/Plugins";

type Route =
  | { name: "list" }
  | { name: "plugins" }
  | { name: "workspace"; projectId: string }
  | { name: "editor"; projectId: string; artifactId?: string };

function parseHash(): Route {
  const hash = window.location.hash.replace(/^#\/?/, "");
  const parts = hash.split("/").filter(Boolean);
  if (parts[0] === "plugins") return { name: "plugins" };
  if (parts[0] === "project" && parts[1]) {
    if (parts[2] === "editor") return { name: "editor", projectId: parts[1], artifactId: parts[3] };
    return { name: "workspace", projectId: parts[1] };
  }
  return { name: "list" };
}

export default function App() {
  const [route, setRoute] = useState<Route>(parseHash());
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const onHash = () => setRoute(parseHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const needsProject = route.name === "workspace" || route.name === "editor";

  useEffect(() => {
    if (!needsProject) {
      setProject(null);
      return;
    }
    let alive = true;
    setError("");
    api
      .getProject((route as { projectId: string }).projectId)
      .then((data) => alive && setProject(data))
      .catch((e) => alive && setError(String(e)));
    return () => {
      alive = false;
    };
  }, [route]);

  const go = (path: string) => {
    window.location.hash = path;
  };

  const shellPage = (children: React.ReactNode, active: "workspace" | "plugins") => (
    <Shell active={active} onNavigate={go}>
      {children}
    </Shell>
  );

  if (route.name === "plugins") {
    return shellPage(<Plugins onOpenProject={(id) => go(`/project/${id}`)} />, "plugins");
  }

  if (route.name === "list") {
    return shellPage(<ProjectList onOpen={(item) => go(`/project/${item.project_id}`)} />, "workspace");
  }

  if (error) {
    return shellPage(
      <div className="flex flex-1 flex-col items-center justify-center gap-2 text-sm">
        <div className="text-destructive">加载失败</div>
        <div className="text-xs text-muted-foreground">{error}</div>
        <button className="mt-2 text-xs text-primary underline" onClick={() => go("/")}>
          返回工作区
        </button>
      </div>,
      "workspace",
    );
  }

  if (!project) {
    return shellPage(
      <div className="flex flex-1 items-center justify-center mono text-xs text-muted-foreground">
        loading project…
      </div>,
      "workspace",
    );
  }

  if (route.name === "editor") {
    return shellPage(
      <Editor
        project={project}
        initialArtifactId={route.artifactId}
        onBack={() => go(`/project/${project.project_id}`)}
        onNavigate={(artifactId) => go(`/project/${project.project_id}/editor/${artifactId}`)}
      />,
      "workspace",
    );
  }

  return shellPage(
    <Workspace
      project={project}
      onRefresh={() => api.getProject(project.project_id).then(setProject).catch(() => undefined)}
      onEditor={(artifactId) =>
        go(`/project/${project.project_id}/editor${artifactId ? `/${artifactId}` : ""}`)
      }
      onBack={() => go("/")}
      onOpenPlugins={() => go("/plugins")}
    />,
    "workspace",
  );
}

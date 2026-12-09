from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

import pytest

from arp_lite.platform import build_platform
from arp_lite.web.console import ConsoleApp

ALL_MOCK = ["IDEA", "RESEARCH", "WRITING", "REVIEW"]


@pytest.fixture()
def project(config):
    import asyncio

    platform = build_platform(config, use_mock=ALL_MOCK, approval_mode="auto")
    asyncio.run(platform["orchestrator"].run_pipeline("proj_web"))
    return platform


def _get(url: str) -> tuple[int, str]:
    with urllib.request.urlopen(url, timeout=10) as resp:
        return resp.status, resp.read().decode("utf-8")


@pytest.fixture()
def base_url(config):
    from http.server import ThreadingHTTPServer

    from arp_lite.web.console import Handler

    app = ConsoleApp(config)
    handler = type("BoundHandler", (Handler,), {"app": app})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    yield f"http://{host}:{port}"
    server.shutdown()
    server.server_close()


def test_index_lists_project(project, base_url: str) -> None:
    status, body = _get(base_url + "/")
    assert status == 200
    assert "proj_web" in body


def test_project_page_has_sections_and_status(project, base_url: str) -> None:
    status, body = _get(base_url + "/project/proj_web")
    assert status == 200
    assert "模块执行" in body
    assert "科研产物" in body
    assert "COMPLETED" in body


def test_artifact_page_renders_content(project, base_url: str) -> None:
    metas = project["artifacts"].list_by_project("proj_web")
    target = next(m for m in metas if m["artifact_type"] == "MANUSCRIPT")
    status, body = _get(base_url + f"/project/proj_web/artifact/{target['artifact_id']}")
    assert status == 200
    assert "内容预览" in body


def test_api_status(project, base_url: str) -> None:
    status, body = _get(base_url + "/api/project/proj_web")
    assert status == 200
    data = json.loads(body)
    assert data["status"] == "COMPLETED"
    assert data["project_id"] == "proj_web"


def test_unknown_project_404(project, base_url: str) -> None:
    with pytest.raises(urllib.error.HTTPError) as exc:
        _get(base_url + "/project/nope")
    assert exc.value.code == 404

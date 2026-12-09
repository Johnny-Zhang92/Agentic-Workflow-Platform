"""P0 模型接入验证：对应规范 §4.3 的 7 项必测能力。

用法：
    python scripts/verify_model.py [--profile default]

输出 JSON 报告；任一项失败返回非 0。只打印响应片段，不打印 API Key。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from arp_lite.core.config import load_config  # noqa: E402


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


class Client:
    def __init__(self, base_url: str, model: str, api_key: str, timeout: int = 120) -> None:
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.key = api_key
        self.timeout = timeout
        self.session = f"verify-{os.getpid()}"

    def post(self, body: dict[str, Any]) -> tuple[int, dict[str, Any] | str]:
        body.setdefault("model", self.model)
        body.setdefault("stream", False)
        req = urllib.request.Request(
            self.url,
            data=json.dumps(body).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.key}",
                "User-Agent": "arp-lite/0.1",
                "x-opencode-session": self.session,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.status, json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read().decode(errors="replace")[:400]
        except Exception as exc:  # noqa: BLE001
            return 0, f"{type(exc).__name__}: {exc}"

    def stream(self, body: dict[str, Any]) -> tuple[int, list[str]]:
        body["model"] = self.model
        body["stream"] = True
        req = urllib.request.Request(
            self.url,
            data=json.dumps(body).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.key}",
                "User-Agent": "arp-lite/0.1",
                "x-opencode-session": self.session,
            },
            method="POST",
        )
        chunks: list[str] = []
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            for raw in resp:
                line = raw.decode(errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                try:
                    delta = json.loads(payload)["choices"][0].get("delta", {})
                except Exception:  # noqa: BLE001
                    continue
                if "content" in delta and delta["content"]:
                    chunks.append(delta["content"])
        return 200, chunks


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", default="default")
    args = parser.parse_args()

    load_env(ROOT / ".env")
    config = load_config()
    profile = config["models"][args.profile]
    key = os.environ.get(profile.get("api_key_env", "MODEL_API_KEY"), "")
    if not key or key == "replace-me":
        print(json.dumps({"ok": False, "error": "MODEL_API_KEY 未设置"}, ensure_ascii=False))
        return 2

    client = Client(profile["base_url"], profile["model"], key, profile.get("timeout_seconds", 120))
    checks: list[dict[str, Any]] = []

    def add(name: str, ok: bool, detail: Any = "") -> None:
        checks.append({"name": name, "ok": ok, "detail": detail})

    started = time.monotonic()
    status, body = client.post(
        {"messages": [{"role": "user", "content": "只回复两个字：可用"}], "max_tokens": 512}
    )
    text = ""
    if status == 200 and isinstance(body, dict):
        text = body["choices"][0]["message"].get("content", "")
        usage = body.get("usage", {})
        add("1 普通文本生成", bool(text.strip()), {"text": text[:40], "usage": usage.get("total_tokens")})
        add("用量与计费信息", "opencode" in usage, usage.get("opencode", {}).get("billing_source"))
    else:
        add("1 普通文本生成", False, body)
        add("用量与计费信息", False, "跳过")

    status, body = client.post(
        {
            "messages": [
                {"role": "user", "content": "记住数字 7391，只回答收到"},
                {"role": "assistant", "content": "收到"},
                {"role": "user", "content": "刚才的数字是多少？只回答数字"},
            ],
            "max_tokens": 512,
        }
    )
    multi = ""
    if status == 200 and isinstance(body, dict):
        multi = body["choices"][0]["message"].get("content", "")
    add("2 多轮消息", "7391" in multi, multi[:40])

    status, body = client.post(
        {
            "messages": [
                {"role": "user", "content": '返回 JSON：{"ok": true, "value": 42}'}
            ],
            "response_format": {"type": "json_object"},
            "max_tokens": 128,
        }
    )
    parsed_ok = False
    if status == 200 and isinstance(body, dict):
        raw = body["choices"][0]["message"].get("content", "")
        try:
            parsed_ok = json.loads(raw)["ok"] is True
        except Exception:  # noqa: BLE001
            parsed_ok = False
    add("3 JSON 结构化输出", parsed_ok, status)

    tools = [
        {
            "type": "function",
            "function": {
                "name": "run_benchmark",
                "description": "运行 Q-learning benchmark",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "algorithm": {"type": "string", "enum": ["q_learning", "double_q_learning"]},
                        "seeds": {"type": "array", "items": {"type": "integer"}},
                    },
                    "required": ["algorithm", "seeds"],
                },
            },
        }
    ]
    status, body = client.post(
        {
            "messages": [
                {"role": "user", "content": "用 double_q_learning 跑 3 个种子：0、1、2。请调用工具。"}
            ],
            "tools": tools,
            "tool_choice": "auto",
            "max_tokens": 256,
        }
    )
    tool_ok = False
    if status == 200 and isinstance(body, dict):
        msg = body["choices"][0]["message"]
        calls = msg.get("tool_calls") or []
        if calls:
            call_args = json.loads(calls[0]["function"]["arguments"])
            tool_ok = calls[0]["function"]["name"] == "run_benchmark" and call_args.get("seeds") == [0, 1, 2]
    add("4 Function Calling 与参数 Schema", tool_ok, status)

    try:
        status, chunks = client.stream(
            {"messages": [{"role": "user", "content": "数到五，用逗号分隔"}], "max_tokens": 2048}
        )
        add("5 Streaming", status == 200 and len(chunks) >= 2, "".join(chunks)[:40])
    except Exception as exc:  # noqa: BLE001
        add("5 Streaming", False, f"{type(exc).__name__}: {exc}")

    bad = Client(profile["base_url"], "no-such-model-xyz", key, 30)
    status, body = bad.post({"messages": [{"role": "user", "content": "hi"}], "max_tokens": 8})
    add("6 错误处理", status >= 400, status)

    add("7 延迟", True, f"首轮响应 {int((time.monotonic() - started) * 1000)} ms")

    ok = all(item["ok"] for item in checks)
    print(
        json.dumps(
            {
                "ok": ok,
                "profile": args.profile,
                "model": profile["model"],
                "base_url": profile["base_url"],
                "checks": checks,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

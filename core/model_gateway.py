"""模型网关：mock 模式离线可测；real 模式走 OpenAI 兼容接口（HTTP/1.1）。"""

from __future__ import annotations

import json
import os
import time
import uuid
from typing import Any

import httpx

from core.settings import Settings


class ModelGateway:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @property
    def mode(self) -> str:
        if self.settings.llm_mode == "real" and self.settings.model_api_key:
            return "real"
        return "mock"

    def complete(self, prompt: str, *, system: str = "", json_mode: bool = False) -> str:
        if self.mode == "mock":
            return self._mock(prompt, json_mode=json_mode)
        return self._remote(prompt, system=system, json_mode=json_mode)

    # ------------------------------------------------------------------ mock
    def _mock(self, prompt: str, *, json_mode: bool) -> str:
        digest = f"{hash(prompt) & 0xFFFFFFFF:08x}"
        if json_mode:
            return json.dumps(
                {
                    "mock": True,
                    "digest": digest,
                    "claim": "mock 模式：内容由平台占位生成，不代表真实科研结论",
                },
                ensure_ascii=False,
            )
        return f"[mock:{digest}] 基于给定的研究材料，本节内容为离线占位文本，用于验证平台流程。"

    # ------------------------------------------------------------------ real
    def _remote(self, prompt: str, *, system: str, json_mode: bool) -> str:
        base = self.settings.model_base_url.rstrip("/")
        url = base + ("/chat/completions" if base.endswith("/v1") else "/v1/chat/completions")
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        body: dict[str, Any] = {
            "model": self.settings.model_name,
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 4096,
            "stream": False,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {
            "Authorization": f"Bearer {self.settings.model_api_key}",
            "Content-Type": "application/json",
            "User-Agent": "arp-lite-platform/0.1",
            # OpenCode Go 网关要求稳定会话标识，缺失会返回 400 MissingSessionID
            "x-opencode-session": f"arp-{os.getpid()}-{uuid.uuid4().hex[:8]}",
        }
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                with httpx.Client(timeout=180) as client:
                    response = client.post(url, json=body, headers=headers)
                    response.raise_for_status()
                    data = response.json()
                return data["choices"][0]["message"].get("content") or ""
            except Exception as exc:  # noqa: BLE001
                detail = ""
                if isinstance(exc, httpx.HTTPStatusError):
                    detail = f" body={exc.response.text[:300]}"
                last_error = RuntimeError(f"{type(exc).__name__}: {exc}{detail}")
                time.sleep(1 + attempt)
        raise RuntimeError(f"模型调用失败：{last_error}")

"""Model Gateway：统一模型配置与客户端创建。

- 模块只通过 context.models 获取客户端，不允许各自 new 模型对象；
- provider=mock 时返回确定性的本地客户端，保证离线测试；
- provider=openai-compatible 时使用标准库发请求，避免引入额外 SDK；
- API Key 只从环境变量读取，不写入日志、Artifact 或 Prompt。
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.error
import urllib.request
from typing import Any, Protocol

from pydantic import BaseModel, Field

from arp_lite.core.exceptions import ConfigError


class ModelProfile(BaseModel):
    provider: str = "mock"
    model: str = "mock-model"
    base_url: str = ""
    temperature: float = 0.2
    timeout_seconds: int = Field(default=120, ge=1, le=3600)
    max_output_tokens: int = Field(default=2048, ge=1, le=65536)
    api_key_env: str = "MODEL_API_KEY"
    user_agent: str = "arp-lite/0.1"
    extra_headers: dict[str, str] = Field(default_factory=dict)


class ChatClient(Protocol):
    name: str

    def complete(
        self, prompt: str, *, system: str | None = None, json_mode: bool = False
    ) -> str: ...


class MockChatClient:
    """离线客户端：输出可预期的确定性文本，便于 Contract Test 和 E2E。"""

    def __init__(self, profile: ModelProfile) -> None:
        self.profile = profile
        self.name = f"mock:{profile.model}"

    def complete(
        self, prompt: str, *, system: str | None = None, json_mode: bool = False
    ) -> str:
        digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:8]
        head = (system or "").strip().splitlines()[0] if (system or "").strip() else ""
        if json_mode:
            return json.dumps(
                {"mock": True, "digest": digest, "echo": prompt.strip()[:80]},
                ensure_ascii=False,
            )
        return (
            f"[mock:{self.profile.model}#{digest}] "
            f"{head or 'response'} :: {prompt.strip()[:120]}"
        )


class OpenAICompatibleClient:
    """最小 OpenAI Chat Completions 客户端（标准库实现）。"""

    def __init__(self, profile: ModelProfile, api_key: str) -> None:
        self.profile = profile
        self._api_key = api_key
        self.name = f"{profile.provider}:{profile.model}"
        self._session_id = f"arp-{os.getpid()}-{id(self) % 100000}"

    def complete(
        self, prompt: str, *, system: str | None = None, json_mode: bool = False
    ) -> str:
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        body = {
            "model": self.profile.model,
            "messages": messages,
            "temperature": self.profile.temperature,
            "max_tokens": self.profile.max_output_tokens,
            "stream": False,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        base = self.profile.base_url.rstrip("/")
        url = base + ("/chat/completions" if base.endswith("/v1") else "/v1/chat/completions")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
            "User-Agent": self.profile.user_agent,
            # 多数网关要求稳定的会话标识，便于路由与缓存
            "x-opencode-session": self._session_id,
        }
        headers.update(self.profile.extra_headers)
        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.profile.timeout_seconds) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise ConfigError(f"模型请求失败（{self.name}）：{exc}") from exc
        except json.JSONDecodeError as exc:
            raise ConfigError(f"模型返回非 JSON（{self.name}）") from exc
        try:
            return payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as exc:
            raise ConfigError(f"模型返回结构不符合预期（{self.name}）：{payload}") from exc


class ModelGateway:
    def __init__(self, models_config: dict[str, Any] | None = None) -> None:
        self._profiles = {
            str(name): ModelProfile(**cfg) for name, cfg in (models_config or {}).items()
        }
        if "default" not in self._profiles:
            self._profiles["default"] = ModelProfile()
        self._clients: dict[str, ChatClient] = {}

    def profiles(self) -> list[str]:
        return sorted(self._profiles)

    def get_chat_client(self, profile_name: str = "default") -> ChatClient:
        if profile_name in self._clients:
            return self._clients[profile_name]
        profile = self._profiles.get(profile_name)
        if profile is None:
            raise ConfigError(
                f"未知模型配置 {profile_name!r}；可用：{self.profiles()}"
            )
        client: ChatClient
        if profile.provider == "mock":
            client = MockChatClient(profile)
        elif profile.provider in {"openai", "openai-compatible", "deepseek"}:
            api_key = os.environ.get(profile.api_key_env, "")
            if not api_key or api_key == "replace-me":
                raise ConfigError(
                    f"模型配置 {profile_name} 需要环境变量 {profile.api_key_env}；"
                    "离线测试请使用 provider=mock"
                )
            client = OpenAICompatibleClient(profile, api_key)
        else:
            raise ConfigError(f"不支持的 provider：{profile.provider}")
        self._clients[profile_name] = client
        return client

    def complete(
        self,
        prompt: str,
        *,
        profile_name: str = "default",
        system: str | None = None,
        json_mode: bool = False,
    ) -> str:
        return self.get_chat_client(profile_name).complete(
            prompt, system=system, json_mode=json_mode
        )

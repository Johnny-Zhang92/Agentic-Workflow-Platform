"""插件注册：扫描 plugins/*/manifest.yaml，校验并实例化。"""

from __future__ import annotations

import asyncio
import importlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from core.contracts import HealthStatus, PluginManifest
from core.db import PluginRegistration, utcnow
from core.settings import Settings


@dataclass
class LoadedPlugin:
    manifest: PluginManifest
    instance: Any
    path: Path


class PluginRegistry:
    def __init__(self, settings: Settings, session_factory) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.plugins: dict[str, LoadedPlugin] = {}
        self.invalid: dict[str, str] = {}
        self.disabled: set[str] = set()

    def load_all(self) -> None:
        for manifest_path in sorted(self.settings.plugins_dir.glob("*/manifest.yaml")):
            self._load_one(manifest_path)
        self._persist()

    def _load_one(self, manifest_path: Path) -> None:
        try:
            raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8")) or {}
            manifest = PluginManifest(**raw)
        except (ValidationError, yaml.YAMLError) as exc:
            self.invalid[manifest_path.parent.name] = f"manifest 校验失败：{exc}"
            return
        try:
            module_path, class_name = manifest.entrypoint.split(":", 1)
            module = importlib.import_module(module_path)
            cls = getattr(module, class_name)
            instance = cls()
            if not hasattr(instance, "run"):
                raise TypeError("插件未实现 run()")
        except Exception as exc:  # noqa: BLE001
            self.invalid[manifest.plugin_id] = f"入口加载失败：{type(exc).__name__}: {exc}"
            return
        self.plugins[manifest.plugin_id] = LoadedPlugin(
            manifest=manifest, instance=instance, path=manifest_path
        )

    def _persist(self) -> None:
        with self.session_factory() as session:
            for plugin_id, loaded in self.plugins.items():
                row = session.get(PluginRegistration, plugin_id)
                if row is None:
                    row = PluginRegistration(plugin_id=plugin_id)
                    session.add(row)
                row.version = loaded.manifest.version
                row.status = "DISABLED" if plugin_id in self.disabled else "ACTIVE"
                row.manifest_json = loaded.manifest.model_dump()
                row.registered_at = utcnow()
            for plugin_id, reason in self.invalid.items():
                row = session.get(PluginRegistration, plugin_id)
                if row is None:
                    row = PluginRegistration(plugin_id=plugin_id, version="-")
                    session.add(row)
                row.status = "INVALID"
                row.manifest_json = {"error": reason}
            session.commit()

    # ------------------------------------------------------------------ 查询
    def get(self, plugin_id: str) -> LoadedPlugin:
        if plugin_id in self.disabled:
            raise KeyError(f"插件已停用：{plugin_id}")
        loaded = self.plugins.get(plugin_id)
        if loaded is None:
            reason = self.invalid.get(plugin_id, "未注册")
            raise KeyError(f"插件不可用：{plugin_id}（{reason}）")
        return loaded

    # ------------------------------------------------------------------ 管理
    def set_enabled(self, plugin_id: str, enabled: bool) -> PluginManifest:
        loaded = self.plugins.get(plugin_id)
        if loaded is None:
            raise KeyError(f"插件未注册：{plugin_id}")
        if enabled:
            self.disabled.discard(plugin_id)
        else:
            self.disabled.add(plugin_id)
        self._persist()
        return loaded.manifest

    def reload(self, plugin_id: str) -> PluginManifest:
        """重新读取 manifest 并 reload 模块，实现不重启 API 的插件热重载。"""
        loaded = self.plugins.get(plugin_id)
        if loaded is None:
            raise KeyError(f"插件未注册：{plugin_id}")
        raw = yaml.safe_load(loaded.path.read_text(encoding="utf-8")) or {}
        manifest = PluginManifest(**raw)
        module_path, class_name = manifest.entrypoint.split(":", 1)
        module = importlib.reload(importlib.import_module(module_path))
        instance = getattr(module, class_name)()
        self.plugins[plugin_id] = LoadedPlugin(manifest=manifest, instance=instance, path=loaded.path)
        self._persist()
        return manifest

    def manifests(self) -> list[PluginManifest]:
        return [item.manifest for item in self.plugins.values()]

    def health(self) -> dict[str, HealthStatus]:
        result: dict[str, HealthStatus] = {}
        for plugin_id, loaded in self.plugins.items():
            try:
                status = loaded.instance.health_check()
                if asyncio.iscoroutine(status):
                    status = asyncio.run(status)
                if not isinstance(status, HealthStatus):
                    status = HealthStatus(healthy=bool(status))
            except Exception as exc:  # noqa: BLE001
                status = HealthStatus(healthy=False, detail=str(exc))
            result[plugin_id] = status
        return result

    def actions(self, plugin_id: str) -> dict[str, Any]:
        loaded = self.get(plugin_id)
        return loaded.manifest.ui_contributions

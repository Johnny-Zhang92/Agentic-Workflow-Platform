"""契约校验：把"接口不合规"变成可枚举的问题列表，而不是异常栈。"""

from __future__ import annotations

import hashlib
from typing import Any, Iterable

from pydantic import ValidationError

from arp_lite.core.contracts import (
    MODULE_IDS,
    ModuleManifest,
    ModuleRequest,
    ModuleResult,
)
from arp_lite.core.events import REQUIRED_EVENT_FIELDS


def _errors(exc: ValidationError) -> list[str]:
    return [
        f"{'.'.join(str(p) for p in item['loc']) or '<root>'}: {item['msg']}"
        for item in exc.errors()
    ]


def validate_request(payload: dict[str, Any] | ModuleRequest) -> list[str]:
    if isinstance(payload, ModuleRequest):
        return []
    try:
        ModuleRequest(**payload)
    except ValidationError as exc:
        return _errors(exc)
    return []


def validate_result(payload: dict[str, Any] | ModuleResult) -> list[str]:
    if isinstance(payload, ModuleResult):
        return []
    try:
        ModuleResult(**payload)
    except ValidationError as exc:
        return _errors(exc)
    return []


def check_manifest(manifest: Any) -> list[str]:
    issues: list[str] = []
    if not isinstance(manifest, ModuleManifest):
        return ["manifest 不是 ModuleManifest"]
    if manifest.module_id not in MODULE_IDS:
        issues.append(f"module_id 非法：{manifest.module_id}")
    if not manifest.version:
        issues.append("version 为空")
    if manifest.contract_version != "0.1":
        issues.append(f"contract_version 应为 0.1，实际 {manifest.contract_version}")
    if not manifest.enabled:
        issues.append("manifest.enabled=false，模块不会被执行")
    return issues


def check_artifacts(refs: Iterable[Any], store: Any) -> list[str]:
    issues: list[str] = []
    for ref in refs:
        try:
            path = store.get_path_sync(ref.artifact_id, version=ref.version)
        except Exception as exc:  # noqa: BLE001
            issues.append(f"{ref.artifact_id}: 文件不可读（{exc}）")
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != ref.sha256:
            issues.append(f"{ref.artifact_id}: sha256 与元数据不一致")
    return issues


def check_events(events: Iterable[dict[str, Any]]) -> list[str]:
    issues: list[str] = []
    for index, event in enumerate(events):
        missing = [field for field in REQUIRED_EVENT_FIELDS if not event.get(field)]
        if missing:
            issues.append(f"第 {index} 条事件缺少字段 {missing}")
    return issues

"""配置加载：configs/*.yaml + 环境变量覆盖，路径统一落到仓库根目录下。"""

from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any

import yaml

from arp_lite.core.exceptions import ConfigError

DEFAULT_CONFIG_NAME = "default.yaml"


def repo_root() -> Path:
    env = os.environ.get("ARP_REPO_ROOT")
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parents[3]


def load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"配置文件不存在：{path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:  # noqa: BLE001 - 转成平台异常
        raise ConfigError(f"配置文件解析失败：{path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"配置文件顶层必须是 mapping：{path}")
    return data


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(config_path: Path | str | None = None) -> dict[str, Any]:
    root = repo_root()
    path = Path(config_path) if config_path else root / "configs" / DEFAULT_CONFIG_NAME
    if not path.is_absolute():
        path = root / path
    config = load_yaml(path)

    models_file = config.get("models_file", "configs/models.yaml")
    models_path = Path(models_file)
    if not models_path.is_absolute():
        models_path = root / models_path
    config["models"] = load_yaml(models_path).get("models", {})

    overrides: dict[str, Any] = {}
    env_map = {
        "ARP_DATA_DIR": ("paths", "data_dir"),
        "ARP_LOG_DIR": ("paths", "log_dir"),
        "ARP_ARTIFACT_DIR": ("paths", "artifact_dir"),
        "ARP_STATE_DIR": ("paths", "state_dir"),
        "ARP_DEFAULT_TIMEOUT_SECONDS": ("runtime", "default_timeout_seconds"),
        "ARP_MAX_MODULE_RETRIES": ("runtime", "max_module_retries"),
        "ARP_MAX_REVISION_ROUNDS": ("revision", "max_rounds"),
        "ARP_APPROVAL_MODE": ("runtime", "approval_mode"),
    }
    for env_name, (section, key) in env_map.items():
        raw = os.environ.get(env_name)
        if raw is None or raw == "":
            continue
        value: Any = raw
        if raw.isdigit():
            value = int(raw)
        overrides.setdefault(section, {})[key] = value
    config = deep_merge(config, overrides)

    config["repo_root"] = str(root)
    for key in ("data_dir", "artifact_dir", "state_dir", "log_dir"):
        config.setdefault("paths", {})[key] = str(
            (root / config["paths"][key]).resolve()
            if not Path(config["paths"][key]).is_absolute()
            else Path(config["paths"][key])
        )
    return config


def project_dir(config: dict[str, Any], project_id: str) -> Path:
    return Path(config["paths"]["state_dir"]) / "projects" / project_id

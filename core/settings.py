"""运行配置（全部来自环境变量，便于 compose 注入）。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str
    artifact_root: Path
    upload_root: Path
    experiment_root: Path
    plugins_dir: Path
    corpus_dir: Path
    configs_dir: Path
    runner_url: str
    llm_mode: str
    model_base_url: str
    model_api_key: str
    model_name: str
    max_revisions: int
    gate_timeout_seconds: int


@lru_cache()
def get_settings() -> Settings:
    root = Path(os.environ.get("ARP_HOME", Path(__file__).resolve().parents[1]))
    return Settings(
        database_url=os.environ.get("DATABASE_URL", f"sqlite:///{root / 'data' / 'arp.db'}"),
        artifact_root=Path(os.environ.get("ARTIFACT_ROOT", root / "data" / "artifacts")),
        upload_root=Path(os.environ.get("UPLOAD_ROOT", root / "data" / "uploads")),
        experiment_root=Path(os.environ.get("EXPERIMENT_ROOT", root / "data" / "experiments")),
        plugins_dir=Path(os.environ.get("PLUGINS_DIR", root / "plugins")),
        corpus_dir=Path(os.environ.get("CORPUS_DIR", root / "corpus")),
        configs_dir=Path(os.environ.get("CONFIGS_DIR", root / "configs")),
        runner_url=os.environ.get("RUNNER_URL", ""),
        llm_mode=os.environ.get("ARP_LLM_MODE", "mock").lower(),
        model_base_url=os.environ.get("MODEL_BASE_URL", ""),
        model_api_key=os.environ.get("MODEL_API_KEY", ""),
        model_name=os.environ.get("MODEL_NAME", "deepseek-v4.1-flash"),
        max_revisions=int(os.environ.get("ARP_MAX_REVISIONS", "2")),
        gate_timeout_seconds=int(os.environ.get("ARP_GATE_TIMEOUT", "1800")),
    )

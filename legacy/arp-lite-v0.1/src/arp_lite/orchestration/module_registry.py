"""模块注册：V0.1 使用显式 Python 注册，不做动态插件扫描。"""

from __future__ import annotations

import importlib
from typing import Any, Iterable

from arp_lite.core.contracts import ModuleManifest
from arp_lite.core.exceptions import ConfigError, ModuleDisabled, ModuleNotRegistered
from arp_lite.core.module import ResearchModule

STUDENT_MODULE_CLASSES = {
    "IDEA": ("modules.idea.module", "IdeaModule"),
    "RESEARCH": ("modules.research.module", "ResearchModule"),
    "WRITING": ("modules.writing.module", "WritingModule"),
    "REVIEW": ("modules.review.module", "ReviewModule"),
}


class ModuleRegistry:
    def __init__(self, modules: Iterable[ResearchModule] | None = None) -> None:
        self._modules: dict[str, ResearchModule] = {}
        for module in modules or []:
            self.register(module)

    def register(self, module: ResearchModule) -> None:
        manifest = getattr(module, "manifest", None)
        if not isinstance(manifest, ModuleManifest):
            raise ConfigError(f"{type(module).__name__} 缺少合法的 ModuleManifest")
        if manifest.module_id in self._modules:
            raise ConfigError(f"模块重复注册：{manifest.module_id}")
        if not callable(getattr(module, "run", None)):
            raise ConfigError(f"{type(module).__name__} 未实现 run()")
        self._modules[manifest.module_id] = module

    def get(self, module_id: str) -> ResearchModule:
        module = self._modules.get(module_id)
        if module is None:
            raise ModuleNotRegistered(
                f"模块 {module_id} 未注册；已注册：{sorted(self._modules)}"
            )
        if not module.manifest.enabled:
            raise ModuleDisabled(f"模块 {module_id} 已在 manifest 中禁用")
        return module

    def replace(self, module: ResearchModule) -> None:
        self._modules[module.manifest.module_id] = module

    def ids(self) -> list[str]:
        return list(self._modules)

    def manifests(self) -> list[ModuleManifest]:
        return [m.manifest for m in self._modules.values()]

    def __contains__(self, module_id: object) -> bool:
        return module_id in self._modules

    def __len__(self) -> int:
        return len(self._modules)


def load_student_module(module_id: str) -> ResearchModule:
    module_path, class_name = STUDENT_MODULE_CLASSES[module_id]
    try:
        mod = importlib.import_module(module_path)
    except ModuleNotFoundError as exc:
        raise ConfigError(
            f"无法导入 {module_path}。请确认仓库根目录在 sys.path 中，"
            f"且 modules/{module_id.lower()}/module.py 存在：{exc}"
        ) from exc
    except Exception as exc:  # noqa: BLE001 - 学生代码可能任意出错
        raise ConfigError(f"导入 {module_path} 失败：{exc}") from exc
    cls = getattr(mod, class_name, None)
    if cls is None:
        raise ConfigError(f"{module_path} 中缺少类 {class_name}")
    return cls()


def build_module_registry(
    module_ids: Iterable[str],
    *,
    mock_ids: Iterable[str] = (),
) -> ModuleRegistry:
    """按需装配模块；mock_ids 中的模块用 Mock 实现替代。"""
    from arp_lite.mock_modules import MOCK_MODULE_CLASSES

    mock_set = set(mock_ids)
    modules: list[Any] = []
    for module_id in module_ids:
        if module_id in mock_set:
            modules.append(MOCK_MODULE_CLASSES[module_id]())
        else:
            modules.append(load_student_module(module_id))
    return ModuleRegistry(modules)

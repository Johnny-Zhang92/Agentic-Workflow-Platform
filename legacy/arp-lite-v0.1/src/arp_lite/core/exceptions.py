"""公共异常：平台错误必须可区分、可记录，不允许裸 Exception 穿透 CLI。"""

from __future__ import annotations


class ArpError(Exception):
    """所有平台异常的基类。"""

    code = "arp_error"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code:
            self.code = code

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "message": self.message}


class ContractViolation(ArpError):
    code = "contract_violation"


class ModuleNotRegistered(ArpError):
    code = "module_not_registered"


class ModuleDisabled(ArpError):
    code = "module_disabled"


class StateTransitionError(ArpError):
    code = "invalid_state_transition"


class ArtifactError(ArpError):
    code = "artifact_error"


class ArtifactNotFound(ArtifactError):
    code = "artifact_not_found"


class ApprovalRequired(ArpError):
    code = "approval_required"


class RevisionLimitReached(ArpError):
    code = "revision_limit_reached"


class ToolPermissionError(ArpError):
    code = "tool_permission_denied"


class ConfigError(ArpError):
    code = "config_error"

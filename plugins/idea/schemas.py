"""IDEA 插件对外声明的表单 Schema（契约 §6.4）。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class IdeaSubmission(BaseModel):
    idea: str = Field(..., description="一句话研究想法")
    background: str = Field("", description="研究背景与动机")
    constraints: list[str] = Field(default_factory=list, description="研究约束（可多条）")

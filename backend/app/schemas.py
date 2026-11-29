"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class ChangeoverAcceptPayload(BaseModel):
    """办理换线：工单 + 目标产线 + 换线窗口。"""

    model_config = ConfigDict(populate_by_name=True)

    order_id: int = Field(alias="工单ID")
    line: str = Field(alias="产线")
    window: str = Field(alias="换线窗口")


class ChangeoverOrderPayload(BaseModel):
    """实际开工 / 取消换线：只需要工单号。"""

    model_config = ConfigDict(populate_by_name=True)

    order_id: int = Field(alias="工单ID")

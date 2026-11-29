"""设备点检领域服务：按产线+瓶型+封口规格+班次记录点检，补签生成新记录，不覆盖历史证据。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class LineInspectionService(BaseModuleService):
    MODULE = "line_inspection"
    ENTITY = "点检记录"
    OPERATION_TERM = "登记点检"
    LIST_FIELDS = ["产线", "适用瓶型", "封口规格", "班次", "点检时间", "点检人", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["产线", "适用瓶型", "封口规格", "班次", "点检时间"]
    STATUS_ORDER = ["有效", "须重检", "已收回"]
    ACTION_RULES = {"更正重检": "须重检", "收回点检": "已收回"}
    NEGATIVE_ACTIONS = ["更正重检", "收回点检"]

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        """新登记（含补签）的点检直接生效，不列入待处理。"""
        entry, missing = super().create_entry(values)
        if entry is not None:
            entry["pending"] = False
        return entry, missing

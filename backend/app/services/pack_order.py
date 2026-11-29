"""包装工单领域服务：灌装负责人准备的开工任务，换线流转由灌装产线的换线办理接口驱动。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class PackOrderService(BaseModuleService):
    MODULE = "pack_order"
    ENTITY = "包装工单"
    OPERATION_TERM = "登记工单"
    LIST_FIELDS = ["瓶型规格", "封口规格", "班次", "计划数量", "目标产线", "换线窗口", "换线凭证", "开工点检", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["瓶型规格", "封口规格", "班次", "计划数量"]
    STATUS_ORDER = ["待办理", "待开工", "已开工", "已取消"]
    ACTION_RULES = {"取消工单": "已取消"}
    NEGATIVE_ACTIONS = ["取消工单"]

    def validate_action(self, entry: dict[str, Any], action: str) -> tuple[bool, str]:
        if action == "取消工单" and entry.get("status") != "待办理":
            return False, (
                f"包装工单当前状态为「{entry.get('status')}」，仅待办理工单可直接取消；"
                "已受理换线的请先在换线办理区取消换线"
            )
        return True, ""

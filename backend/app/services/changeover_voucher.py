"""换线凭证领域服务：凭证只能由灌装产线的办理换线生成，这里提供查询与导出。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class ChangeoverVoucherService(BaseModuleService):
    MODULE = "changeover_voucher"
    ENTITY = "换线凭证"
    OPERATION_TERM = "办理换线"
    LIST_FIELDS = ["凭证编号", "关联工单", "产线", "换线窗口", "瓶型规格", "封口规格", "班次", "受理时间", "开工点检"]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = ["待开工", "已开工", "已作废"]
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS: list[str] = []

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        return False, "换线受理凭证只能通过包装工单的「办理换线」生成，请在包装工单页办理"

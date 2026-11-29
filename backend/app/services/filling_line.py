"""灌装产线领域服务：承接调配后的蜂蜜进行灌装，上游调配批次必须已确认；灌装批次是标签审核和质量检测的前置输入。

换线办理：按封口规格和班次检索最近一次设备点检的产线，办理换线受理凭证，
实际开工时把凭证与当前有效点检和开工请求关联；失效点检不能授权新开工，
同一条线同一换线窗口只接一份开工任务，已开工工单保留当时点检编号。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

INSPECTION_MODULE = "line_inspection"
PACK_ORDER_MODULE = "pack_order"
VOUCHER_MODULE = "changeover_voucher"


class FillingLineService(BaseModuleService):
    MODULE = "filling_line"
    ENTITY = "灌装批次"
    OPERATION_TERM = "确认灌装"
    LIST_FIELDS = ["瓶型规格", "灌装量", "封口方式", "喷码信息", "关联调配批次", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["瓶型规格", "灌装量", "封口方式", "关联调配批次"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认灌装": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def validate_create(self, values: dict[str, Any]) -> tuple[bool, str]:
        blend_id = values.get("关联调配批次")
        if blend_id is not None:
            try:
                bid = int(blend_id)
            except (ValueError, TypeError):
                return False, f"关联调配批次 ID 无效：{blend_id}"
            if not store.exists("blending_honey", bid):
                return False, f"关联调配批次 {bid} 不存在或已被撤回"
        return True, ""

    def validate_action(self, entry: dict[str, Any], action: str) -> tuple[bool, str]:
        if action == "确认灌装":
            blend_id = entry.get("关联调配批次")
            if blend_id is not None:
                try:
                    bid = int(blend_id)
                except (ValueError, TypeError):
                    return False, f"关联调配批次 ID 无效：{blend_id}"
                if not store.exists_confirmed("blending_honey", bid):
                    return False, f"关联调配批次 {bid} 未确认，请先确认调配批次后再灌装"
        return True, ""

    # ========== 换线办理：检索已点检产线 → 办理换线受理 → 实际开工 ==========

    @staticmethod
    def _latest_inspection(
        line: str, bottle: str, sealing: str, shift: str
    ) -> dict[str, Any] | None:
        """取（产线, 适用瓶型, 封口规格, 班次）维度上最近一次点检，点检补办只增不改。"""
        matches = [
            row for row in store.rows(INSPECTION_MODULE)
            if row.get("产线") == line
            and row.get("适用瓶型") == bottle
            and row.get("封口规格") == sealing
            and row.get("班次") == shift
        ]
        if not matches:
            return None
        return max(matches, key=lambda row: (str(row.get("点检时间", "")), int(row.get("id", 0))))

    def search_inspected_lines(self, sealing: str, shift: str) -> list[dict[str, Any]]:
        """按封口规格和班次检索已点检产线：每条候选给最近一次点检，区分适用瓶型和封口规格。"""
        latest: dict[tuple[str, str, str, str], dict[str, Any]] = {}
        for row in store.rows(INSPECTION_MODULE):
            if sealing and row.get("封口规格") != sealing:
                continue
            if shift and row.get("班次") != shift:
                continue
            key = (
                str(row.get("产线", "")), str(row.get("适用瓶型", "")),
                str(row.get("封口规格", "")), str(row.get("班次", "")),
            )
            current = latest.get(key)
            if current is None or (
                (str(row.get("点检时间", "")), int(row.get("id", 0)))
                >= (str(current.get("点检时间", "")), int(current.get("id", 0)))
            ):
                latest[key] = row
        candidates = []
        for (line, bottle, seal, work_shift) in sorted(latest):
            inspection = latest[(line, bottle, seal, work_shift)]
            occupied = [
                str(voucher.get("换线窗口", ""))
                for voucher in store.rows(VOUCHER_MODULE)
                if voucher.get("产线") == line and voucher.get("status") in ("待开工", "已开工")
            ]
            candidates.append({
                "产线": line,
                "适用瓶型": bottle,
                "封口规格": seal,
                "班次": work_shift,
                "点检编号": inspection.get("登记编号", ""),
                "点检时间": inspection.get("点检时间", ""),
                "点检状态": inspection.get("status", ""),
                "可办理": inspection.get("status") == "有效",
                "已占用窗口": occupied,
            })
        return candidates

    def accept_changeover(
        self, order_id: int, line: str, window: str
    ) -> tuple[dict[str, Any] | None, str]:
        """办理换线：为待办理工单在目标产线的换线窗口生成受理凭证。

        受理只校验产线是否有实际适用的点检记录（瓶型+封口规格+班次），
        点检是否有效在实际开工时核验；同线同窗口只接一份开工任务。
        """
        order = store.find(PACK_ORDER_MODULE, order_id)
        if order is None:
            return None, f"包装工单 {order_id} 不存在或已归档"
        if order.get("status") != "待办理":
            return None, f"包装工单 {order_id} 当前状态为「{order.get('status')}」，仅待办理工单可办理换线"
        if not str(line or "").strip() or not str(window or "").strip():
            return None, "办理换线必须指定目标产线和换线窗口"

        bottle = str(order.get("瓶型规格", ""))
        sealing = str(order.get("封口规格", ""))
        shift = str(order.get("班次", ""))
        inspection = self._latest_inspection(line, bottle, sealing, shift)
        if inspection is None:
            return None, (
                f"产线 {line} 没有适用于「{bottle}／{sealing}／{shift}」的点检记录，"
                "该规格在此线不受理"
            )
        for voucher in store.rows(VOUCHER_MODULE):
            if (
                voucher.get("产线") == line
                and voucher.get("换线窗口") == window
                and voucher.get("status") in ("待开工", "已开工")
            ):
                return None, (
                    f"产线 {line} 的换线窗口「{window}」已受理包装工单 {voucher.get('关联工单')}，"
                    "同一窗口只能接一份开工任务，请重新安排"
                )

        vouchers = store.rows(VOUCHER_MODULE)
        voucher_id = max((int(v.get("id", 0)) for v in vouchers), default=0) + 1
        voucher = {
            "id": voucher_id,
            "凭证编号": f"CHG-2026-{voucher_id:03d}",
            "关联工单": order_id,
            "产线": line,
            "换线窗口": window,
            "瓶型规格": bottle,
            "封口规格": sealing,
            "班次": shift,
            "受理时间": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "开工点检": "",
            "status": "待开工",
            "pending": True,
            "abnormal": False,
        }
        vouchers.append(voucher)

        order["status"] = "待开工"
        order["pending"] = True
        order["目标产线"] = line
        order["换线窗口"] = window
        order["换线凭证"] = voucher["凭证编号"]
        return voucher, f"已受理：包装工单 {order_id} 取得产线 {line} 窗口「{window}」，凭证 {voucher['凭证编号']}"

    def start_filling(self, order_id: int) -> tuple[dict[str, Any] | None, str]:
        """实际开工：把换线受理凭证与当前有效点检和开工请求关联。

        凭证规格必须与工单一致（完成换线后不沿用另一规格的放行）；
        最近一次点检必须有效，失效（须重检/已收回）点检不能授权新开工；
        开工后工单与凭证都保留当次点检编号，点检补办不覆盖已发生的证据。
        """
        order = store.find(PACK_ORDER_MODULE, order_id)
        if order is None:
            return None, f"包装工单 {order_id} 不存在或已归档"
        if order.get("status") != "待开工":
            return None, f"包装工单 {order_id} 当前状态为「{order.get('status')}」，不能开工"
        voucher = next(
            (
                v for v in store.rows(VOUCHER_MODULE)
                if v.get("凭证编号") == order.get("换线凭证")
                and int(v.get("关联工单", 0)) == order_id
            ),
            None,
        )
        if voucher is None or voucher.get("status") != "待开工":
            return None, "换线受理凭证不存在或已失效，请重新办理换线"
        if (
            voucher.get("瓶型规格") != order.get("瓶型规格")
            or voucher.get("封口规格") != order.get("封口规格")
            or voucher.get("班次") != order.get("班次")
        ):
            return None, "工单规格与换线凭证不一致，完成换线后不能沿用另一规格的放行，请重新办理换线"

        line = str(order.get("目标产线", ""))
        inspection = self._latest_inspection(
            line, str(order.get("瓶型规格", "")),
            str(order.get("封口规格", "")), str(order.get("班次", "")),
        )
        if inspection is None:
            return None, f"产线 {line} 没有适用的点检记录，不能开工"
        if inspection.get("status") != "有效":
            return None, (
                f"产线 {line} 最近一次点检 {inspection.get('登记编号')} 状态为「{inspection.get('status')}」，"
                "失效点检不能授权新开工，请等待补检后重新提交"
            )

        order["status"] = "已开工"
        order["pending"] = False
        order["开工点检"] = inspection.get("登记编号", "")
        voucher["status"] = "已开工"
        voucher["pending"] = False
        voucher["开工点检"] = inspection.get("登记编号", "")
        return order, (
            f"包装工单 {order_id} 已在产线 {line} 开工，"
            f"换线凭证 {voucher.get('凭证编号')} 关联当次有效点检 {inspection.get('登记编号')}"
        )

    def cancel_changeover(self, order_id: int) -> tuple[dict[str, Any] | None, str]:
        """取消换线：作废待开工凭证并释放窗口，工单回到待办理可重新提交。"""
        order = store.find(PACK_ORDER_MODULE, order_id)
        if order is None:
            return None, f"包装工单 {order_id} 不存在或已归档"
        if order.get("status") != "待开工":
            return None, f"包装工单 {order_id} 当前状态为「{order.get('status')}」，无需取消换线"
        voucher = next(
            (
                v for v in store.rows(VOUCHER_MODULE)
                if v.get("凭证编号") == order.get("换线凭证")
                and int(v.get("关联工单", 0)) == order_id
            ),
            None,
        )
        if voucher is not None and voucher.get("status") == "待开工":
            voucher["status"] = "已作废"
            voucher["pending"] = False
            voucher["abnormal"] = True
        order["status"] = "待办理"
        order["pending"] = True
        order["目标产线"] = ""
        order["换线窗口"] = ""
        order["换线凭证"] = ""
        return order, f"包装工单 {order_id} 已取消换线并释放窗口，可重新办理"

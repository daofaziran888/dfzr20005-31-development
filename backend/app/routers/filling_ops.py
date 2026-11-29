"""灌装换线办理接口：按最近点检检索产线、办理换线受理凭证、实际开工、取消换线。

路由挂在 /api/filling_line/changeover 下，业务判断全部在 FillingLineService。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.schemas import ActionResult, ChangeoverAcceptPayload, ChangeoverOrderPayload
from app.services import service_for
from app.services.filling_line import FillingLineService

router = APIRouter(prefix="/api/filling_line/changeover", tags=["灌装换线办理"])


def _service() -> FillingLineService:
    service = service_for("filling_line")
    assert isinstance(service, FillingLineService)
    return service


@router.get("/candidates")
def changeover_candidates(
    sealing: str = Query(alias="封口规格"),
    shift: str = Query(alias="班次"),
) -> dict[str, Any]:
    """按封口规格和班次检索已点检产线，结果区分适用瓶型和封口规格。"""
    items = _service().search_inspected_lines(sealing.strip(), shift.strip())
    return {"items": items, "total": len(items)}


@router.post("/accept", response_model=ActionResult)
def accept_changeover(payload: ChangeoverAcceptPayload) -> ActionResult:
    """办理换线：为待办理工单生成换线受理凭证，同线同窗口只接一份。"""
    voucher, message = _service().accept_changeover(
        payload.order_id, payload.line.strip(), payload.window.strip())
    return ActionResult(ok=voucher is not None, message=message, entry=voucher)


@router.post("/start", response_model=ActionResult)
def start_filling(payload: ChangeoverOrderPayload) -> ActionResult:
    """实际开工：凭证关联当前有效点检，失效点检不能授权新开工。"""
    order, message = _service().start_filling(payload.order_id)
    return ActionResult(ok=order is not None, message=message, entry=order)


@router.post("/cancel", response_model=ActionResult)
def cancel_changeover(payload: ChangeoverOrderPayload) -> ActionResult:
    """取消换线：作废凭证释放窗口，工单回到待办理可重新提交。"""
    order, message = _service().cancel_changeover(payload.order_id)
    return ActionResult(ok=order is not None, message=message, entry=order)

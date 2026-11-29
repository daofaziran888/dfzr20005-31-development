"""灌装换线办理场景测试。

场景：L1 通过 500 克点检，L2 只能生产 250 克，两张 500 克包装工单都在等 L1。
甲按检索页面备好包材后，L1 点检被更正为须重检；乙班正提交，维修补签新点检。
核对：补检前甲、乙办理同一候选的换线，补检后实际开工——哪个工单取得新窗口、
谁要重新安排、已在 L1 开工的旧工单仍能找到哪个旧点检。
"""
from __future__ import annotations

import copy
from datetime import date

import pytest

from app.services import service_for
from app.services.filling_line import FillingLineService
from app.store import store

TODAY = date.today().strftime("%Y-%m-%d")
SEALING_500 = "铝箔感应封口+旋盖"
SEALING_250 = "铝箔感应封口+木盖"
BOTTLE_500 = "500g六角玻璃瓶"
BOTTLE_250 = "250g圆肩玻璃瓶"


def filling_svc() -> FillingLineService:
    svc = service_for("filling_line")
    assert isinstance(svc, FillingLineService)
    return svc


@pytest.fixture()
def preserve_changeover_state():
    """三张换线相关表在每个用例前后快照还原，保证用例互不污染。"""
    tables = ("line_inspection", "pack_order", "changeover_voucher")
    snapshot = {name: copy.deepcopy(store.rows(name)) for name in tables}
    yield
    for name, rows in snapshot.items():
        store.rows(name)[:] = rows


def new_pack_order(svc, **overrides):
    values = {
        "瓶型规格": BOTTLE_500, "封口规格": SEALING_500, "班次": "乙班",
        "计划数量": "600瓶", "登记编号": "PACK-2026-900",
    }
    values.update(overrides)
    order, missing = svc.create_entry(values)
    assert order is not None, f"工单登记失败：{missing}"
    return order


class TestInspectedLineSearch:
    """检索入口：按封口规格和班次找已点检产线，结果区分瓶型与封口规格。"""

    def test_search_distinguishes_bottle_and_sealing(self, preserve_changeover_state):
        svc = filling_svc()
        candidates = svc.search_inspected_lines(SEALING_500, "乙班")
        by_line = {item["产线"]: item for item in candidates}
        # L1 命中：500g六角瓶 + 旋盖 + 乙班，最近点检有效
        assert by_line["L1"]["适用瓶型"] == BOTTLE_500
        assert by_line["L1"]["封口规格"] == SEALING_500
        assert by_line["L1"]["点检编号"] == "INSP-2026-L1-01"
        assert by_line["L1"]["可办理"] is True
        # L2 是木盖规格，不出现在旋盖检索里
        assert "L2" not in by_line
        # 换木盖规格检索只能找到 L2 的 250g
        wood = svc.search_inspected_lines(SEALING_250, "乙班")
        assert [(item["产线"], item["适用瓶型"]) for item in wood] == [("L2", BOTTLE_250)]

    def test_invalid_inspection_is_marked_not_bookable(self, preserve_changeover_state):
        svc = filling_svc()
        candidates = svc.search_inspected_lines(SEALING_500, "甲班")
        l1 = next(item for item in candidates if item["产线"] == "L1")
        assert l1["点检状态"] == "已收回"
        assert l1["可办理"] is False

    def test_search_shows_occupied_windows(self, preserve_changeover_state):
        svc = filling_svc()
        candidates = svc.search_inspected_lines(SEALING_500, "乙班")
        l1 = next(item for item in candidates if item["产线"] == "L1")
        assert f"{TODAY}-乙班-W1" in l1["已占用窗口"]


class TestChangeoverScenario:
    """完整场景：更正重检 → 补检前办理换线 → 补签 → 补检后开工。"""

    def test_recheck_window_competition_and_evidence(self, preserve_changeover_state):
        svc = filling_svc()
        insp_svc = service_for("line_inspection")
        order_svc = service_for("pack_order")
        window = f"{TODAY}-乙班-W2"

        # 1. 甲按封口规格+班次检索：L1 候选有效，L2 只能生产 250 克不在结果里
        candidates = svc.search_inspected_lines(SEALING_500, "乙班")
        l1 = next(item for item in candidates if item["产线"] == "L1")
        assert l1["可办理"] is True and l1["点检编号"] == "INSP-2026-L1-01"
        assert all(item["产线"] != "L2" for item in candidates)

        # 2. 甲备好包材后，L1 点检被更正为须重检
        inspection = next(
            row for row in store.rows("line_inspection")
            if row["登记编号"] == "INSP-2026-L1-01"
        )
        entry, _ = insp_svc.run_action(inspection["id"], "更正重检")
        assert entry is not None and entry["status"] == "须重检"

        # 3. 补检之前，甲、乙分别打开同一候选 L1 办理换线：同窗口只接一份
        voucher_a, msg = svc.accept_changeover(2, "L1", window)
        assert voucher_a is not None, f"甲办理应成功：{msg}"
        assert voucher_a["status"] == "待开工"
        voucher_b, msg = svc.accept_changeover(3, "L1", window)
        assert voucher_b is None and "同一窗口只能接一份" in msg

        # 4. 失效（须重检）点检不能授权新开工
        started, msg = svc.start_filling(2)
        assert started is None and "须重检" in msg and "不能授权新开工" in msg

        # 5. 维修补签新点检：补办生成新记录，不覆盖旧记录
        new_insp, missing = insp_svc.create_entry({
            "产线": "L1", "适用瓶型": BOTTLE_500, "封口规格": SEALING_500,
            "班次": "乙班", "点检时间": f"{TODAY} 09:10", "点检人": "维修-钱工",
            "登记编号": "INSP-2026-L1-02", "负责人": "维修-钱工",
        })
        assert new_insp is not None, f"补签失败：{missing}"
        assert new_insp["status"] == "有效"

        # 6. 补检后立刻实际开工：甲的工单取得新窗口，关联当前有效点检
        started, msg = svc.start_filling(2)
        assert started is not None, f"补检后开工应成功：{msg}"
        assert started["status"] == "已开工"
        assert started["开工点检"] == "INSP-2026-L1-02"
        voucher = next(
            row for row in store.rows("changeover_voucher")
            if row["凭证编号"] == started["换线凭证"]
        )
        assert voucher["status"] == "已开工" and voucher["开工点检"] == "INSP-2026-L1-02"

        # 7. 乙的工单要重新安排：换到下一窗口办理并开工
        assert store.find("pack_order", 3)["status"] == "待办理"
        voucher_b2, msg = svc.accept_changeover(3, "L1", f"{TODAY}-乙班-W3")
        assert voucher_b2 is not None, f"乙重新安排应成功：{msg}"
        started_b, msg = svc.start_filling(3)
        assert started_b is not None and started_b["开工点检"] == "INSP-2026-L1-02"

        # 8. 以前已在 L1 开工的工单仍保留当时点检编号，旧点检记录仍可查到
        old_order = store.find("pack_order", 1)
        assert old_order["status"] == "已开工"
        assert old_order["开工点检"] == "INSP-2026-L1-01"
        old_insp = next(
            row for row in store.rows("line_inspection")
            if row["登记编号"] == "INSP-2026-L1-01"
        )
        assert old_insp["status"] == "须重检"  # 补办没有覆盖已发生的工单证据


class TestChangeoverRules:
    """换线办理的边界规则。"""

    def test_accept_requires_applicable_inspection(self, preserve_changeover_state):
        svc = filling_svc()
        order_svc = service_for("pack_order")
        order = new_pack_order(
            order_svc, 瓶型规格=BOTTLE_250, 封口规格=SEALING_250, 登记编号="PACK-2026-901")
        # L1 没有 250g 点检 → 不受理
        voucher, msg = svc.accept_changeover(order["id"], "L1", f"{TODAY}-乙班-W9")
        assert voucher is None and "没有适用于" in msg
        # L2 有 250g 点检 → 受理
        voucher, msg = svc.accept_changeover(order["id"], "L2", f"{TODAY}-乙班-W9")
        assert voucher is not None, f"L2 受理应成功：{msg}"

    def test_finished_window_stays_occupied(self, preserve_changeover_state):
        svc = filling_svc()
        order_svc = service_for("pack_order")
        order = new_pack_order(order_svc, 登记编号="PACK-2026-902")
        # W1 已被已开工的旧工单占用
        voucher, msg = svc.accept_changeover(order["id"], "L1", f"{TODAY}-乙班-W1")
        assert voucher is None and "同一窗口只能接一份" in msg

    def test_start_rejects_spec_change_after_accept(self, preserve_changeover_state):
        svc = filling_svc()
        order_svc = service_for("pack_order")
        order = new_pack_order(order_svc, 登记编号="PACK-2026-903")
        voucher, _ = svc.accept_changeover(order["id"], "L1", f"{TODAY}-乙班-W8")
        assert voucher is not None
        # 受理后工单规格被改成另一规格 → 不能沿用原放行
        order["瓶型规格"] = BOTTLE_250
        order["封口规格"] = SEALING_250
        started, msg = svc.start_filling(order["id"])
        assert started is None and "不能沿用另一规格的放行" in msg

    def test_consumed_voucher_cannot_start_twice(self, preserve_changeover_state):
        svc = filling_svc()
        order_svc = service_for("pack_order")
        order = new_pack_order(order_svc, 登记编号="PACK-2026-904")
        voucher, _ = svc.accept_changeover(order["id"], "L1", f"{TODAY}-乙班-W7")
        assert voucher is not None
        started, msg = svc.start_filling(order["id"])
        assert started is not None, f"首次开工应成功：{msg}"
        again, msg = svc.start_filling(order["id"])
        assert again is None  # 已开工工单不能凭同一凭证重复开工

    def test_cancel_changeover_releases_window(self, preserve_changeover_state):
        svc = filling_svc()
        order_svc = service_for("pack_order")
        order = new_pack_order(order_svc, 登记编号="PACK-2026-905")
        voucher, _ = svc.accept_changeover(order["id"], "L1", f"{TODAY}-乙班-W6")
        assert voucher is not None
        cancelled, msg = svc.cancel_changeover(order["id"])
        assert cancelled is not None and cancelled["status"] == "待办理"
        voucher_row = next(
            row for row in store.rows("changeover_voucher")
            if row["凭证编号"] == voucher["凭证编号"]
        )
        assert voucher_row["status"] == "已作废"
        # 窗口释放后，另一工单可取得同一窗口
        other = new_pack_order(order_svc, 登记编号="PACK-2026-906")
        voucher2, msg = svc.accept_changeover(other["id"], "L1", f"{TODAY}-乙班-W6")
        assert voucher2 is not None, f"窗口释放后应可重新受理：{msg}"

    def test_resubmit_after_inspection_revoked(self, preserve_changeover_state):
        """点检收回后，尚未开工的工单可在补检后重新提交开工。"""
        svc = filling_svc()
        insp_svc = service_for("line_inspection")
        order_svc = service_for("pack_order")
        insp_svc.create_entry({
            "产线": "L3", "适用瓶型": BOTTLE_500, "封口规格": SEALING_500,
            "班次": "丙班", "点检时间": f"{TODAY} 08:00", "点检人": "维修-钱工",
            "登记编号": "INSP-2026-L3-01", "负责人": "维修-钱工",
        })
        order = new_pack_order(order_svc, 班次="丙班", 登记编号="PACK-2026-907")
        voucher, msg = svc.accept_changeover(order["id"], "L3", f"{TODAY}-丙班-W1")
        assert voucher is not None, f"受理应成功：{msg}"
        # 点检被收回 → 开工被拒
        inspection = next(
            row for row in store.rows("line_inspection")
            if row["登记编号"] == "INSP-2026-L3-01"
        )
        insp_svc.run_action(inspection["id"], "收回点检")
        started, msg = svc.start_filling(order["id"])
        assert started is None and "已收回" in msg
        # 补签后重新提交 → 开工成功并关联新点检
        insp_svc.create_entry({
            "产线": "L3", "适用瓶型": BOTTLE_500, "封口规格": SEALING_500,
            "班次": "丙班", "点检时间": f"{TODAY} 08:40", "点检人": "维修-钱工",
            "登记编号": "INSP-2026-L3-02", "负责人": "维修-钱工",
        })
        started, msg = svc.start_filling(order["id"])
        assert started is not None and started["开工点检"] == "INSP-2026-L3-02"

    def test_voucher_module_rejects_direct_create(self, preserve_changeover_state):
        voucher_svc = service_for("changeover_voucher")
        entry, missing = voucher_svc.create_entry({"凭证编号": "CHG-2026-999"})
        assert entry is None
        assert "办理换线" in missing[0]

    def test_pack_order_cancel_guard(self, preserve_changeover_state):
        svc = filling_svc()
        order_svc = service_for("pack_order")
        order = new_pack_order(order_svc, 登记编号="PACK-2026-908")
        voucher, _ = svc.accept_changeover(order["id"], "L1", f"{TODAY}-乙班-W5")
        assert voucher is not None
        # 已受理换线的工单不能直接取消，要先取消换线
        entry, msg = order_svc.run_action(order["id"], "取消工单")
        assert entry is None and "取消换线" in msg

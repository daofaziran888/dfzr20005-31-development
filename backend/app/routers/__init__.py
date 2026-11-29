"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import filling_ops, resource

# 换线办理是 /api/filling_line/changeover 下的固定路径，注册在通用资源路由之前。
ROUTERS = [filling_ops, resource]

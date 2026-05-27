"""
Nexent 12306 火车查询 MCP Server。

启动方式：
    python mcp_server.py

启动后 MCP endpoint：
    http://127.0.0.1:8001/mcp
"""

from __future__ import annotations

from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException
from fastmcp import FastMCP

from main import (
    HealthResponse,
    SearchTravelPlanResponse,
    TrainSearchRequest,
    health as fastapi_health,
    search_train as fastapi_search_train,
)


# 创建 FastMCP 实例。这里暴露的是 MCP 工具，不是普通 REST API。
mcp = FastMCP(
    name="Nexent 12306 火车班次查询 MCP Server",
    instructions=(
        "提供 12306 公开火车班次和余票查询能力。"
        "仅用于公开出行信息查询，不支持登录、抢票或下单。"
    ),
)


@mcp.tool(
    name="search_train",
    description="查询火车出行方案；优先返回直达车，没有直达时自动返回中转方案。",
)
def search_train(
    from_city: str,
    to_city: str,
    date: str,
    only_high_speed: bool = False,
) -> dict[str, Any]:
    """
    MCP 工具：查询火车出行方案。

    参数：
    - from_city：出发城市或车站名，例如“重庆”“重庆北”
    - to_city：到达城市或车站名，例如“上海”“上海虹桥”
    - date：出发日期，格式 YYYY-MM-DD
    - only_high_speed：是否只返回 G/D/C 开头车次

    返回：
    - type=direct 时，direct 为直达车列表，plans 为 null。
    - type=transfer 时，direct 为 null，plans 为中转方案列表。
    """

    try:
        # 复用 main.py 中已有的 Pydantic 请求模型，保持校验逻辑一致。
        request = TrainSearchRequest(
            from_city=from_city,
            to_city=to_city,
            date=date,
            only_high_speed=only_high_speed,
        )

        # 直接调用原 FastAPI 接口函数，避免复制 12306 查询逻辑。
        result = fastapi_search_train(request)

        # FastMCP 工具返回普通 dict，便于 MCP 客户端序列化。
        return result.model_dump()
    except HTTPException as exc:
        # FastAPI 逻辑中抛出的清晰错误，在 MCP 工具里也返回清晰信息。
        return {
            "ok": False,
            "error": exc.detail,
            "status_code": exc.status_code,
        }
    except Exception as exc:
        # 兜底保护：避免 MCP Server 因异常直接崩溃。
        return {
            "ok": False,
            "error": f"查询火车班次失败：{exc}",
            "status_code": 500,
        }


# 创建 FastMCP 的 streamable-http ASGI 应用，只负责 /mcp。
mcp_http_app = mcp.http_app(
    path="/mcp",
    transport="streamable-http",
)

# 创建组合应用：同一个 8001 服务同时提供普通 HTTP 接口和 MCP endpoint。
app = FastAPI(
    title="Nexent 12306 Train Search HTTP + MCP Server",
    description="同时提供 /health、/search_train 和 /mcp 的火车班次查询服务。",
    version="1.0.0",
    lifespan=mcp_http_app.lifespan,
)


@app.get(
    "/health",
    response_model=HealthResponse,
    operation_id="health_check",
    summary="健康检查",
    description="检查火车查询服务是否正常运行",
)
def health() -> HealthResponse:
    """HTTP 健康检查接口，复用 main.py 中已有逻辑。"""

    return fastapi_health()


@app.post(
    "/search_train",
    response_model=SearchTravelPlanResponse,
    operation_id="search_train_http",
    summary="查询火车出行方案",
    description="优先返回直达车；没有直达时自动返回中转方案",
)
def http_search_train(request: TrainSearchRequest) -> SearchTravelPlanResponse:
    """HTTP 火车出行方案接口，直接复用 main.py 中新的统一查询函数。"""

    try:
        return fastapi_search_train(request)
    except HTTPException:
        # 保留 main.py 中已经整理好的 HTTP 错误，让客户端拿到清晰 JSON。
        raise
    except Exception as exc:
        # 兜底保护：未知异常也返回 JSON 错误，不让服务直接崩溃。
        raise HTTPException(status_code=500, detail=f"查询火车班次失败：{exc}") from exc


# 将 FastMCP 的 ASGI 应用挂载进组合服务。
# 注意：普通 HTTP 路由先注册，最后再挂载 MCP，避免 /search_train 被 MCP 路由接管。
app.mount("/", mcp_http_app)


if __name__ == "__main__":
    # 启动组合服务：/health、/search_train 和 /mcp 共用 8001 端口。
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8001,
    )

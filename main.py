"""
12306 实时火车班次查询 API。

说明：
- 本服务只查询 12306 公开班次/余票数据，不做登录、抢票、下单等操作。
- 站点编码从 12306 station_name.js 实时获取并解析。
"""

from __future__ import annotations

import re
from datetime import date as Date
from datetime import datetime, time, timedelta
from typing import Any

import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field


STATION_URL = "https://kyfw.12306.cn/otn/resources/js/framework/station_name.js"
QUERY_URLS = [
    "https://kyfw.12306.cn/otn/leftTicket/queryO",
    "https://kyfw.12306.cn/otn/leftTicket/queryG",
    "https://kyfw.12306.cn/otn/leftTicket/query",
]

TRANSFER_CITIES = [
    "北京",
    "上海",
    "广州",
    "武汉",
    "郑州",
    "西安",
    "成都",
    "长沙",
    "杭州",
    "南京",
]

# 12306 对请求头比较敏感，设置常见浏览器请求头能减少被拒绝概率。
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Referer": "https://kyfw.12306.cn/otn/leftTicket/init",
    "Accept": "application/json, text/plain, */*",
}


class TrainSearchRequest(BaseModel):
    """查询请求体。"""

    model_config = ConfigDict(
        title="火车班次查询请求",
        json_schema_extra={
            "description": "根据出发城市、到达城市、出发日期和是否只看高铁来查询 12306 实时班次。",
            "examples": [
                {
                    "from_city": "重庆",
                    "to_city": "上海",
                    "date": "2026-05-28",
                    "only_high_speed": False,
                }
            ],
        },
    )

    from_city: str = Field(..., description="出发城市或车站名，例如：重庆、重庆北")
    to_city: str = Field(..., description="到达城市或车站名，例如：上海、上海虹桥")
    date: Date = Field(..., description="出发日期，格式：YYYY-MM-DD")
    only_high_speed: bool = Field(False, description="是否只保留 G/D/C 开头车次")


class HealthResponse(BaseModel):
    """健康检查响应。"""

    model_config = ConfigDict(
        title="健康检查响应",
        json_schema_extra={
            "description": "服务健康状态响应。",
            "examples": [{"status": "ok"}],
        },
    )

    status: str = Field(..., description="服务状态，正常时返回 ok")


class TrainInfo(BaseModel):
    """单趟列车信息。"""

    train_code: str = Field(..., description="车次号，例如 G1339")
    from_station: str = Field(..., description="本次查询的出发站")
    to_station: str = Field(..., description="本次查询的到达站")
    start_time: str = Field(..., description="出发时间")
    arrive_time: str = Field(..., description="到达时间")
    duration: str = Field(..., description="历时")
    business_seat: str = Field(..., description="商务座/特等座余票")
    first_class: str = Field(..., description="一等座余票")
    second_class: str = Field(..., description="二等座余票")
    soft_sleeper: str = Field(..., description="软卧余票")
    hard_sleeper: str = Field(..., description="硬卧余票")
    hard_seat: str = Field(..., description="硬座余票")
    no_seat: str = Field(..., description="无座余票")
    raw: dict[str, Any] = Field(..., description="12306 原始字段，便于排查和扩展")


class SearchQueryInfo(BaseModel):
    """查询条件和站点解析结果。"""

    from_city: str = Field(..., description="用户输入的出发城市或车站")
    to_city: str = Field(..., description="用户输入的到达城市或车站")
    date: str = Field(..., description="出发日期")
    only_high_speed: bool = Field(..., description="是否只返回 G/D/C 开头车次")
    resolved_from_station: str = Field(..., description="解析后的出发站名")
    resolved_to_station: str = Field(..., description="解析后的到达站名")
    from_station_code: str = Field(..., description="12306 出发站编码")
    to_station_code: str = Field(..., description="12306 到达站编码")


class SearchTrainResponse(BaseModel):
    """火车班次查询响应。"""

    model_config = ConfigDict(
        title="火车班次查询响应",
        json_schema_extra={
            "description": "12306 实时火车班次结构化查询结果。",
            "examples": [
                {
                    "query": {
                        "from_city": "重庆",
                        "to_city": "上海",
                        "date": "2026-05-28",
                        "only_high_speed": False,
                        "resolved_from_station": "重庆",
                        "resolved_to_station": "上海",
                        "from_station_code": "CQW",
                        "to_station_code": "SHH",
                    },
                    "source": "https://kyfw.12306.cn/otn/leftTicket/queryO",
                    "count": 1,
                    "trains": [
                        {
                            "train_code": "G1339",
                            "from_station": "重庆",
                            "to_station": "上海",
                            "start_time": "08:36",
                            "arrive_time": "20:54",
                            "duration": "12:18",
                            "business_seat": "--",
                            "first_class": "有",
                            "second_class": "有",
                            "soft_sleeper": "--",
                            "hard_sleeper": "--",
                            "hard_seat": "--",
                            "no_seat": "无",
                            "raw": {
                                "train_no": "示例数据",
                                "from_station_code": "CQW",
                                "to_station_code": "SHH",
                            },
                        }
                    ],
                }
            ],
        },
    )

    query: SearchQueryInfo = Field(..., description="查询条件和站点编码解析结果")
    source: str = Field(..., description="本次成功使用的 12306 查询接口")
    count: int = Field(..., description="返回车次数量")
    trains: list[TrainInfo] = Field(..., description="车次列表")


class TransferPlan(BaseModel):
    """中转方案。"""

    transfer_city: str = Field(..., description="中转城市")
    train_1: TrainInfo = Field(..., description="第一段车次")
    train_2: TrainInfo = Field(..., description="第二段车次")
    total_duration: str = Field(..., description="总耗时，格式 HH:MM")
    transfer_wait: str = Field(..., description="中转等待时间，格式 HH:MM")


class SearchTransferTrainResponse(BaseModel):
    """直达优先的火车中转查询响应。"""

    model_config = ConfigDict(
        title="火车中转查询响应",
        json_schema_extra={
            "description": "先查询直达列车；如果没有直达，则自动搜索中转方案。",
            "examples": [
                {
                    "success": True,
                    "type": "transfer",
                    "plans": [
                        {
                            "transfer_city": "广州",
                            "train_1": {
                                "train_code": "G123",
                                "from_station": "重庆",
                                "to_station": "广州",
                                "start_time": "08:00",
                                "arrive_time": "13:00",
                                "duration": "05:00",
                                "business_seat": "--",
                                "first_class": "有",
                                "second_class": "有",
                                "soft_sleeper": "--",
                                "hard_sleeper": "--",
                                "hard_seat": "--",
                                "no_seat": "有",
                                "raw": {},
                            },
                            "train_2": {
                                "train_code": "G456",
                                "from_station": "广州",
                                "to_station": "上海",
                                "start_time": "15:00",
                                "arrive_time": "22:00",
                                "duration": "07:00",
                                "business_seat": "--",
                                "first_class": "有",
                                "second_class": "有",
                                "soft_sleeper": "--",
                                "hard_sleeper": "--",
                                "hard_seat": "--",
                                "no_seat": "有",
                                "raw": {},
                            },
                            "total_duration": "14:00",
                            "transfer_wait": "02:00",
                        }
                    ],
                }
            ],
        },
    )

    success: bool = Field(..., description="是否找到直达或中转结果")
    type: str = Field(..., description="结果类型：direct、transfer 或 none")
    plans: list[TransferPlan] = Field(default_factory=list, description="中转方案列表")
    direct: SearchTrainResponse | None = Field(None, description="存在直达列车时返回直达查询结果")
    message: str | None = Field(None, description="补充说明或错误提示")


class SearchTravelPlanResponse(BaseModel):
    """统一出行方案响应：优先直达，无直达时返回中转。"""

    model_config = ConfigDict(
        title="火车出行方案响应",
        json_schema_extra={
            "description": "统一返回直达或中转火车出行方案，适合作为智能体主查询工具。",
            "examples": [
                {
                    "success": True,
                    "type": "transfer",
                    "query": {
                        "from_city": "乌鲁木齐",
                        "to_city": "海口",
                        "date": "2026-05-28",
                        "only_high_speed": False,
                        "resolved_from_station": "乌鲁木齐",
                        "resolved_to_station": "海口",
                        "from_station_code": "WAR",
                        "to_station_code": "VUQ",
                    },
                    "direct": None,
                    "plans": [],
                    "message": "未找到直达列车，已返回中转方案。",
                }
            ],
        },
    )

    success: bool = Field(..., description="是否查询到直达或合适中转方案")
    type: str = Field(..., description="结果类型：direct、transfer 或 none")
    query: SearchQueryInfo = Field(..., description="查询条件和站点编码解析结果")
    direct: list[TrainInfo] | None = Field(None, description="直达车列表；中转结果时为 null")
    plans: list[TransferPlan] | None = Field(None, description="中转方案列表；直达结果时为 null")
    message: str = Field(..., description="结果说明")


app = FastAPI(
    title="Nexent 12306 Train Search API",
    description="为 Nexent 智能体提供 12306 实时火车班次查询工具。",
    version="1.0.0",
)


# 简单内存缓存：服务启动后第一次查询会拉取站点表，后续请求复用。
station_cache: dict[str, Any] = {
    "stations": {},
    "code_to_name": {},
}


def fetch_station_map() -> tuple[dict[str, str], dict[str, str]]:
    """从 12306 获取站点 JS，并解析出 站名 -> 编码、编码 -> 站名。"""

    try:
        response = requests.get(STATION_URL, headers=HEADERS, timeout=10)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise HTTPException(
            status_code=502,
            detail=f"获取 12306 站点编码失败：{exc}",
        ) from exc

    # station_name.js 里站点格式类似：
    # @bjb|北京北|VAP|beijingbei|bjb|0@bjd|北京东|BOP|...
    station_text = response.text
    stations: dict[str, str] = {}
    code_to_name: dict[str, str] = {}

    for item in station_text.split("@"):
        parts = item.split("|")
        if len(parts) < 3:
            continue
        station_name = parts[1].strip()
        station_code = parts[2].strip()
        if not station_name or not station_code:
            continue
        stations[station_name] = station_code
        code_to_name[station_code] = station_name

    if not stations:
        raise HTTPException(status_code=502, detail="解析 12306 站点编码失败：站点列表为空")

    return stations, code_to_name


def get_station_map() -> tuple[dict[str, str], dict[str, str]]:
    """读取缓存的站点表；如果缓存为空，则实时拉取。"""

    if not station_cache["stations"]:
        stations, code_to_name = fetch_station_map()
        station_cache["stations"] = stations
        station_cache["code_to_name"] = code_to_name

    return station_cache["stations"], station_cache["code_to_name"]


def resolve_station(user_input: str, stations: dict[str, str]) -> tuple[str, str]:
    """
    将中文城市名/车站名转换成 12306 站点编码。

    规则：
    1. 如果输入与某个车站完全同名，优先使用该站，例如“上海” -> 上海站。
    2. 如果没有完全同名，则选择以该城市名开头的第一个车站，例如某城市下的 xx北/xx南。
    3. 再兜底尝试包含该输入的车站。
    """

    normalized = user_input.strip()
    if not normalized:
        raise HTTPException(status_code=400, detail="城市/车站名不能为空")

    if normalized in stations:
        return normalized, stations[normalized]

    prefix_matches = [(name, code) for name, code in stations.items() if name.startswith(normalized)]
    if prefix_matches:
        return prefix_matches[0]

    contains_matches = [(name, code) for name, code in stations.items() if normalized in name]
    if contains_matches:
        return contains_matches[0]

    raise HTTPException(status_code=400, detail=f"未找到车站或城市：{user_input}")


def seat_value(value: str) -> str:
    """12306 空字段通常代表无信息，这里统一转成 '--'，方便前端或智能体展示。"""

    return value if value else "--"


def parse_train_row(row: str, code_to_name: dict[str, str]) -> dict[str, Any]:
    """把 12306 返回的 pipe 分隔字符串解析成结构化 JSON。"""

    fields = row.split("|")

    def field(index: int) -> str:
        return fields[index] if index < len(fields) else ""

    train_code = field(3)
    from_code = field(6)
    to_code = field(7)

    return {
        "train_code": train_code,
        "from_station": code_to_name.get(from_code, from_code),
        "to_station": code_to_name.get(to_code, to_code),
        "start_time": field(8),
        "arrive_time": field(9),
        "duration": field(10),
        "business_seat": seat_value(field(32)),
        "first_class": seat_value(field(31)),
        "second_class": seat_value(field(30)),
        "soft_sleeper": seat_value(field(23)),
        "hard_sleeper": seat_value(field(28)),
        "hard_seat": seat_value(field(29)),
        "no_seat": seat_value(field(26)),
        "raw": {
            "secret_str": field(0),
            "train_no": field(2),
            "start_station_code": field(4),
            "end_station_code": field(5),
            "from_station_code": from_code,
            "to_station_code": to_code,
            "can_web_buy": field(11),
            "raw_text": row,
        },
    }


def query_12306(train_date: str, from_code: str, to_code: str) -> tuple[list[str], str]:
    """按 queryO -> queryG -> query 的顺序请求 12306，返回原始车次列表和成功接口。"""

    params = {
        "leftTicketDTO.train_date": train_date,
        "leftTicketDTO.from_station": from_code,
        "leftTicketDTO.to_station": to_code,
        "purpose_codes": "ADULT",
    }
    errors: list[str] = []

    with requests.Session() as session:
        session.headers.update(HEADERS)

        # 12306 查询接口依赖会话状态。先访问初始化页，让服务端下发必要 Cookie，
        # 再调用 leftTicket 查询接口，可以减少空响应、HTML 响应和风控页导致的 JSON 解析失败。
        try:
            session.get("https://kyfw.12306.cn/otn/leftTicket/init", timeout=15)
        except requests.RequestException as exc:
            errors.append(f"初始化 12306 查询会话失败：{exc}")

        for url in QUERY_URLS:
            try:
                response = session.get(url, params=params, timeout=15)
                response.raise_for_status()
                payload = response.json()
            except ValueError as exc:
                response_text = response.text[:200] if "response" in locals() else ""
                errors.append(
                    f"{url} 返回非 JSON 数据：{exc}；"
                    f"HTTP {getattr(response, 'status_code', 'unknown')}；"
                    f"响应片段：{response_text!r}"
                )
                continue
            except requests.RequestException as exc:
                errors.append(f"{url} 请求失败：{exc}")
                continue

            if not payload.get("status", False):
                errors.append(f"{url} 返回失败：{payload.get('messages') or payload.get('message')}")
                continue

            result = payload.get("data", {}).get("result", [])
            if isinstance(result, list):
                return result, url

            errors.append(f"{url} 返回结构异常：data.result 不是列表")

    raise HTTPException(status_code=502, detail="；".join(errors) or "12306 查询失败")


def parse_clock(clock_text: str) -> time:
    """把 12306 的 HH:MM 时间转换为 time 对象。"""

    try:
        return datetime.strptime(clock_text, "%H:%M").time()
    except ValueError as exc:
        raise ValueError(f"无法解析车次时间：{clock_text}") from exc


def parse_duration_minutes(duration_text: str) -> int:
    """把 12306 的历时字段 HH:MM 转换为分钟，支持 48:39 这种超过 24 小时的长途车。"""

    try:
        hours_text, minutes_text = duration_text.split(":", 1)
        return int(hours_text) * 60 + int(minutes_text)
    except (ValueError, AttributeError) as exc:
        raise ValueError(f"无法解析车次历时：{duration_text}") from exc


def train_start_and_arrive(train: TrainInfo, travel_date: Date) -> tuple[datetime, datetime]:
    """根据出发日期和历时，计算真实出发/到达 datetime，支持跨多天长途车。"""

    start_dt = datetime.combine(travel_date, parse_clock(train.start_time))
    arrive_dt = start_dt + timedelta(minutes=parse_duration_minutes(train.duration))
    return start_dt, arrive_dt


def second_leg_start_and_arrive(
    train: TrainInfo,
    travel_date: Date,
    first_arrive_dt: datetime,
) -> tuple[datetime, datetime]:
    """计算第二段车的真实出发/到达时间，确保第二段发车晚于第一段到达。"""

    second_start_dt = datetime.combine(travel_date, parse_clock(train.start_time))
    while second_start_dt <= first_arrive_dt:
        second_start_dt += timedelta(days=1)

    second_arrive_dt = second_start_dt + timedelta(minutes=parse_duration_minutes(train.duration))

    return second_start_dt, second_arrive_dt


def format_minutes(total_minutes: int) -> str:
    """把分钟数格式化为 HH:MM，超过 24 小时也保留累计小时数。"""

    hours, minutes = divmod(total_minutes, 60)
    return f"{hours:02d}:{minutes:02d}"


def search_transfer_train(request: TrainSearchRequest) -> SearchTransferTrainResponse:
    """先查直达；如果没有直达，则在固定中转城市池中搜索最优中转方案。"""

    # 第一步：先查直达。有直达时直接返回，避免不必要的中转搜索。
    direct_result = search_direct_train(request)
    if direct_result.count > 0:
        return SearchTransferTrainResponse(
            success=True,
            type="direct",
            direct=direct_result,
            message="已找到直达列车，无需中转。",
        )

    plans_with_minutes: list[tuple[int, TransferPlan]] = []
    skipped_errors: list[str] = []

    for transfer_city in TRANSFER_CITIES:
        # 中转城市与出发地/目的地相同没有意义，直接跳过。
        if transfer_city in {request.from_city.strip(), request.to_city.strip()}:
            continue

        try:
            first_leg = search_direct_train(
                TrainSearchRequest(
                    from_city=request.from_city,
                    to_city=transfer_city,
                    date=request.date,
                    only_high_speed=request.only_high_speed,
                )
            )
            second_leg = search_direct_train(
                TrainSearchRequest(
                    from_city=transfer_city,
                    to_city=request.to_city,
                    date=request.date,
                    only_high_speed=request.only_high_speed,
                )
            )
        except HTTPException as exc:
            # 某个中转城市查询失败不影响其它城市，记录后继续尝试。
            skipped_errors.append(f"{transfer_city}: {exc.detail}")
            continue

        if first_leg.count == 0 or second_leg.count == 0:
            continue

        for train_1 in first_leg.trains:
            first_start_dt, first_arrive_dt = train_start_and_arrive(train_1, request.date)

            for train_2 in second_leg.trains:
                second_start_dt, second_arrive_dt = second_leg_start_and_arrive(
                    train_2,
                    request.date,
                    first_arrive_dt,
                )
                wait_minutes = int((second_start_dt - first_arrive_dt).total_seconds() // 60)

                # 中转规则：第二段发车晚于第一段到达，等待 1 到 12 小时。
                if wait_minutes < 60 or wait_minutes > 12 * 60:
                    continue

                total_minutes = int((second_arrive_dt - first_start_dt).total_seconds() // 60)
                plan = TransferPlan(
                    transfer_city=transfer_city,
                    train_1=train_1,
                    train_2=train_2,
                    total_duration=format_minutes(total_minutes),
                    transfer_wait=format_minutes(wait_minutes),
                )
                plans_with_minutes.append((total_minutes, plan))

    plans_with_minutes.sort(key=lambda item: item[0])
    best_plans = [plan for _, plan in plans_with_minutes[:5]]

    if not best_plans:
        message = "未找到符合 1-12 小时中转间隔的方案。"
        if skipped_errors:
            message += " 部分中转城市查询失败：" + "；".join(skipped_errors[:3])
        return SearchTransferTrainResponse(success=False, type="none", plans=[], message=message)

    return SearchTransferTrainResponse(success=True, type="transfer", plans=best_plans)


@app.get(
    "/health",
    response_model=HealthResponse,
    operation_id="health_check",
    summary="健康检查",
    description="检查火车查询服务是否正常运行",
)
def health() -> HealthResponse:
    """健康检查接口。"""

    return HealthResponse(status="ok")


def search_direct_train(request: TrainSearchRequest) -> SearchTrainResponse:
    """查询 12306 直达班次，并返回结构化数据。"""

    stations, code_to_name = get_station_map()
    from_station_name, from_code = resolve_station(request.from_city, stations)
    to_station_name, to_code = resolve_station(request.to_city, stations)

    rows, source_url = query_12306(request.date.isoformat(), from_code, to_code)
    trains = [parse_train_row(row, code_to_name) for row in rows]

    if request.only_high_speed:
        trains = [
            train
            for train in trains
            if re.match(r"^[GDC]", train.get("train_code", ""), flags=re.IGNORECASE)
        ]

    # 默认按出发时间排序。空时间排到最后，避免异常数据影响整体结果。
    trains.sort(key=lambda train: train.get("start_time") or "99:99")

    return SearchTrainResponse(
        query=SearchQueryInfo(
            from_city=request.from_city,
            to_city=request.to_city,
            date=request.date.isoformat(),
            only_high_speed=request.only_high_speed,
            resolved_from_station=from_station_name,
            resolved_to_station=to_station_name,
            from_station_code=from_code,
            to_station_code=to_code,
        ),
        source=source_url,
        count=len(trains),
        trains=[TrainInfo(**train) for train in trains],
    )


@app.post(
    "/search_train",
    response_model=SearchTravelPlanResponse,
    operation_id="search_train",
    summary="查询火车出行方案",
    description="优先查询直达火车；如果没有直达，则自动返回符合中转间隔规则的中转方案",
)
def search_train(request: TrainSearchRequest) -> SearchTravelPlanResponse:
    """统一火车出行方案查询：优先直达，无直达时自动中转。"""

    direct_result = search_direct_train(request)
    if direct_result.count > 0:
        return SearchTravelPlanResponse(
            success=True,
            type="direct",
            query=direct_result.query,
            direct=direct_result.trains,
            plans=None,
            message="已找到直达列车。",
        )

    transfer_result = search_transfer_train(request)
    if transfer_result.success and transfer_result.plans:
        return SearchTravelPlanResponse(
            success=True,
            type="transfer",
            query=direct_result.query,
            direct=None,
            plans=transfer_result.plans,
            message="未找到直达列车，已返回中转方案。",
        )

    return SearchTravelPlanResponse(
        success=False,
        type="none",
        query=direct_result.query,
        direct=[],
        plans=[],
        message="未查询到直达或合适中转方案",
    )


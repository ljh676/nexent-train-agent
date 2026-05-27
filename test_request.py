"""本地接口测试脚本：查询明天乌鲁木齐到海口的直达或中转方案。"""

from datetime import date, timedelta

import requests


# 乌鲁木齐到海口通常更适合测试中转查询能力。
API_URL = "http://127.0.0.1:8001/search_transfer_train"


def main() -> None:
    """调用本地 FastAPI/MCP 组合服务并打印结果。"""

    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    payload = {
        "from_city": "乌鲁木齐",
        "to_city": "海口",
        "date": tomorrow,
        "only_high_speed": False,
    }

    try:
        response = requests.post(API_URL, json=payload, timeout=120)
        response.raise_for_status()
    except requests.RequestException as exc:
        print(f"请求失败：{exc}")
        if getattr(exc, "response", None) is not None:
            print(exc.response.text)
        return

    data = response.json()
    print(f"查询日期：{tomorrow}")
    print(f"结果类型：{data.get('type')}")
    print(f"是否成功：{data.get('success')}")

    if data.get("type") == "direct":
        direct = data.get("direct") or {}
        print(f"直达车次数量：{direct.get('count', 0)}")
        for train in direct.get("trains", [])[:10]:
            print_train(train)
        return

    plans = data.get("plans", [])
    print(f"中转方案数量：{len(plans)}")
    for index, plan in enumerate(plans, start=1):
        print(f"\n方案 {index}：经 {plan['transfer_city']}")
        print(f"总耗时：{plan['total_duration']}，中转等待：{plan['transfer_wait']}")
        print("第一段：", end="")
        print_train(plan["train_1"])
        print("第二段：", end="")
        print_train(plan["train_2"])

    if data.get("message"):
        print(f"说明：{data['message']}")


def print_train(train: dict) -> None:
    """打印单趟列车的核心信息。"""

    print(
        train["train_code"],
        train["from_station"],
        "->",
        train["to_station"],
        train["start_time"],
        train["arrive_time"],
        train["duration"],
        "二等座:",
        train["second_class"],
    )


if __name__ == "__main__":
    main()

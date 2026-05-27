# Nexent 12306 实时火车班次查询工具

这是一个本地 FastAPI 服务，用于给 Nexent 智能体提供 12306 公开余票/班次查询能力。

服务只做公开班次和余票数据查询，不包含抢票、登录、自动下单等功能。

## 接口

- `GET /health`
- `POST /search_train`

`/search_train` 是主查询接口：优先返回直达车；如果没有直达，会自动返回中转方案。

`/search_train` 请求示例：

```json
{
  "from_city": "重庆",
  "to_city": "上海",
  "date": "2026-05-28",
  "only_high_speed": false
}
```

## 启动方式

### 启动原 FastAPI HTTP 接口

```bat
cd /d D:\nexent\train_api_service
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8001
```

### 启动 MCP + HTTP 组合服务

组合服务使用 `fastmcp` 的 `streamable-http` 模式，并在同一个 8001 端口同时提供：

- `GET /health`
- `POST /search_train`
- `POST /mcp`

MCP endpoint 为：

```text
http://127.0.0.1:8001/mcp
```

启动命令：

```bat
cd /d D:\nexent\train_api_service
.venv\Scripts\activate
pip install -r requirements.txt
python mcp_server.py
```

启动后，在 Nexent 或其他 MCP 平台中配置 MCP 地址：

```text
http://127.0.0.1:8001/mcp
```

## curl 测试

健康检查：

```bat
curl http://127.0.0.1:8001/health
```

查询重庆到上海：

```bat
curl -X POST http://127.0.0.1:8001/search_train ^
  -H "Content-Type: application/json" ^
  -d "{\"from_city\":\"重庆\",\"to_city\":\"上海\",\"date\":\"2026-05-28\",\"only_high_speed\":false}"
```

只看高铁/动车/城际：

```bat
curl -X POST http://127.0.0.1:8001/search_train ^
  -H "Content-Type: application/json" ^
  -d "{\"from_city\":\"重庆\",\"to_city\":\"上海\",\"date\":\"2026-05-28\",\"only_high_speed\":true}"
```

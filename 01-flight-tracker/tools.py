import json
import os
import random
import requests
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)

# 城市名 → IATA 机场代码
CITY_TO_IATA = {
    "北京": "PEK",
    "上海": "PVG",
    "广州": "CAN",
    "深圳": "SZX",
    "成都": "CTU",
    "东京": "TYO",   # Tokyo 区域代码，覆盖 NRT + HND
    "大阪": "KIX",
    "首尔": "ICN",
    "香港": "HKG",
    "新加坡": "SIN",
    "曼谷": "BKK",
    "纽约": "JFK",
    "洛杉矶": "LAX",
    "伦敦": "LHR",
    "悉尼": "SYD",
    "珀斯": "PER",
    "墨尔本": "MEL",
    "布里斯班": "BNE",
    "台北": "TPE",
    "吉隆坡": "KUL",
    "迪拜": "DXB",
    "巴黎": "CDG",
    "法兰克福": "FRA",
    "多伦多": "YYZ",
    "温哥华": "YVR",
}

# ── Tool schemas (for Claude API) ──────────────────────────────────────────────

TOOL_SCHEMAS = [
    {
        "name": "search_flights",
        "description": "查询某航线机票报价列表，并自动保存到历史记录。支持单程和往返。",
        "input_schema": {
            "type": "object",
            "properties": {
                "route": {"type": "string", "description": "航线，格式如'北京-东京'"},
                "date": {"type": "string", "description": "出发日期，格式 YYYY-MM-DD"},
                "return_date": {"type": "string", "description": "返程日期，格式 YYYY-MM-DD。提供此参数则查询往返票价，否则查单程。"},
            },
            "required": ["route", "date"],
        },
    },
    {
        "name": "get_price_history",
        "description": "获取某航线的历史最低价记录",
        "input_schema": {
            "type": "object",
            "properties": {
                "route": {"type": "string", "description": "航线，格式如'北京-东京'"},
                "days": {"type": "integer", "description": "获取最近几条记录，默认 7"},
            },
            "required": ["route"],
        },
    },
    {
        "name": "analyze_trend",
        "description": "计算某航线的价格趋势统计数据，返回均价、涨跌幅等，供 LLM 判断是否值得买票",
        "input_schema": {
            "type": "object",
            "properties": {
                "route": {"type": "string", "description": "航线，格式如'北京-东京'"},
            },
            "required": ["route"],
        },
    },
    {
        "name": "send_recommendation",
        "description": "输出最终购票建议。Agent 完成所有分析后调用此工具结束流程",
        "input_schema": {
            "type": "object",
            "properties": {
                "recommendation": {
                    "type": "string",
                    "description": "完整的购票建议，包含当前价格评估、趋势判断和具体行动建议",
                },
            },
            "required": ["recommendation"],
        },
    },
]

# ── Tool implementations ───────────────────────────────────────────────────────

def _history_file(route: str) -> Path:
    safe_name = route.replace(" ", "_").replace("→", "-").replace("->", "-")
    return DATA_DIR / f"{safe_name}.json"


def search_flights(route: str, date: str, return_date: str = None) -> dict:
    """查询当前报价（SerpAPI Google Flights），并作为 side effect 自动追加写入历史文件"""
    # 解析路线 "新加坡-珀斯" → departure/arrival
    parts = route.split("-")
    if len(parts) != 2:
        return {"error": f"路线格式错误，应为'出发地-目的地'，收到：{route}"}

    dep_city, arr_city = parts[0].strip(), parts[1].strip()
    dep_iata = CITY_TO_IATA.get(dep_city)
    arr_iata = CITY_TO_IATA.get(arr_city)

    if not dep_iata or not arr_iata:
        unknown = dep_city if not dep_iata else arr_city
        return {"error": f"不支持的城市：{unknown}，目前支持：{', '.join(CITY_TO_IATA.keys())}"}

    api_key = os.getenv("SERPAPI_KEY")
    if not api_key:
        return {"error": "未配置 SERPAPI_KEY"}

    params = {
        "engine": "google_flights",
        "departure_id": dep_iata,
        "arrival_id": arr_iata,
        "outbound_date": date,
        "currency": "SGD",
        "hl": "zh-cn",
        "api_key": api_key,
    }
    if return_date:
        params["type"] = "1"           # 往返
        params["return_date"] = return_date
    else:
        params["type"] = "2"           # 单程

    resp = requests.get(
        "https://serpapi.com/search",
        params=params,
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()

    # 提取价格列表
    raw_flights = data.get("best_flights", []) + data.get("other_flights", [])
    if not raw_flights:
        return {"error": "未找到航班数据", "raw": data.get("error", "")}

    prices = []
    for f in raw_flights[:10]:   # 最多取10条
        airline = f.get("flights", [{}])[0].get("airline", "未知航空")
        price = f.get("price")
        if price:
            prices.append({"airline": airline, "price": int(price)})

    if not prices:
        return {"error": "航班数据中无价格信息"}

    result = {
        "route": route,
        "date": date,
        "return_date": return_date,
        "trip_type": "往返" if return_date else "单程",
        "currency": "SGD",
        "queried_at": datetime.now().isoformat(),
        "prices": prices,
        "lowest": min(p["price"] for p in prices),
    }

    # Auto-save to history
    history_file = _history_file(route)
    history = json.loads(history_file.read_text(encoding="utf-8")) if history_file.exists() else []
    history.append(result)
    history_file.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")

    return result


def get_price_history(route: str, days: int = 7) -> dict:
    """读取历史最低价记录（纯读取，不写入）"""
    history_file = _history_file(route)
    if not history_file.exists():
        return {"route": route, "history": [], "message": "暂无历史数据，请先调用 search_flights"}

    history = json.loads(history_file.read_text(encoding="utf-8"))
    recent = history[-days:]

    return {
        "route": route,
        "count": len(recent),
        "history": [
            {"queried_at": h["queried_at"][:10], "lowest": h["lowest"]}
            for h in recent
        ],
    }


def analyze_trend(route: str) -> dict:
    """计算价格趋势统计数据，供 LLM 做判断"""
    history_file = _history_file(route)
    if not history_file.exists():
        return {"error": "暂无历史数据，无法分析趋势"}

    history = json.loads(history_file.read_text(encoding="utf-8"))
    prices = [h["lowest"] for h in history]

    if len(prices) < 2:
        return {"error": "历史数据不足（至少需要 2 条记录）"}

    avg = sum(prices) / len(prices)
    recent_avg = sum(prices[-3:]) / min(len(prices), 3)
    current = prices[-1]

    return {
        "route": route,
        "data_points": len(prices),
        "lowest_ever": min(prices),
        "highest_ever": max(prices),
        "historical_average": round(avg, 0),
        "recent_3_average": round(recent_avg, 0),
        "current_lowest": current,
        "vs_historical_avg_pct": round((current - avg) / avg * 100, 1),
        "trend_direction": "上涨" if current > recent_avg * 1.03 else "下跌" if current < recent_avg * 0.97 else "平稳",
        "price_series": prices,
    }


def send_recommendation(recommendation: str) -> dict:
    """打印最终建议并发送 Telegram 通知"""
    print(f"\n{'═' * 50}")
    print("✈️  购票建议")
    print('═' * 50)
    print(recommendation)
    print('═' * 50)

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if token and chat_id:
        try:
            resp = requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": f"✈️ 购票建议\n\n{recommendation}"},
                timeout=10,
            )
            telegram_status = "ok" if resp.ok else f"failed ({resp.status_code})"
        except Exception as e:
            telegram_status = f"error: {e}"
        print(f"📱 Telegram: {telegram_status}")
    else:
        telegram_status = "skipped (no token)"

    return {"status": "sent", "telegram": telegram_status}


TOOL_MAP = {
    "search_flights": search_flights,
    "get_price_history": get_price_history,
    "analyze_trend": analyze_trend,
    "send_recommendation": send_recommendation,
}

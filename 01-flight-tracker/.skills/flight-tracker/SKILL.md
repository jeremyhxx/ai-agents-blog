---
name: flight-tracker
description: >
  机票价格追踪 Agent：查询指定航线的当前票价（通过 SerpAPI Google Flights），
  自动写入历史 JSON 文件，分析价格趋势，给出"现在买 / 再等等"的判断。
  当用户说"查机票"、"追踪票价"、"现在买票合适吗"、"帮我看看某某航线"时触发。
  项目目录：~/Documents/Projects/01-flight-tracker（或用户指定路径）。
---

# Flight Tracker Skill

帮用户查询机票价格、写入历史记录、分析趋势、给出购票建议。

## 运行环境要求

- Python 3 + `requests` 库（已在 requirements.txt 中）
- `.env` 文件中配置了 `SERPAPI_KEY`（必须）和 `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID`（可选）
- 项目结构：`tools.py`（工具函数）+ `data/` 目录（历史 JSON）

---

## Step 1：确定项目路径

如果用户没有指定，先找项目目录：

```bash
find ~ -name "tools.py" -path "*/flight-tracker/*" 2>/dev/null | head -5
```

确认后，设置变量 `PROJECT_DIR` 为该目录。

---

## Step 2：调用 SerpAPI 查询当前价格并写入 JSON

运行以下 Python 片段（在项目目录下执行）：

```python
import os, sys, json
sys.path.insert(0, 'PROJECT_DIR')
os.chdir('PROJECT_DIR')

# 加载 .env
with open('PROJECT_DIR/.env') as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            k, v = line.split('=', 1)
            os.environ[k.strip()] = v.strip().strip('"')

from tools import search_flights

# 把用户的查询参数填进去
result = search_flights(
    route='新加坡-珀斯',      # 格式：'出发城市-目的城市'
    date='2026-11-28',        # 出发日期
    return_date='2026-12-07'  # 返程日期（单程则省略）
)
print(json.dumps(result, ensure_ascii=False, indent=2))
```

`search_flights` 会自动把结果 append 写入 `data/<路线名>.json`，不需要手动写文件。

如果 SerpAPI 调用失败（网络错误、key 过期等），跳到 **Step 2b**。

### Step 2b：SerpAPI 不可用时的手动写入

用 WebSearch 搜索当前价格，格式：`{出发地} {目的地} flight price {日期} {返程日期} SGD cheapest`

把搜索结果整理成以下格式，然后用 `mcp__filesystem__edit_file` 或 Python 追加到 JSON 文件：

```json
{
  "route": "新加坡-珀斯",
  "date": "2026-11-28",
  "return_date": "2026-12-07",
  "trip_type": "往返",
  "currency": "SGD",
  "queried_at": "<当前 ISO 时间>",
  "prices": [
    {"airline": "酷航", "price": <价格>},
    {"airline": "亚航", "price": <价格>}
  ],
  "lowest": <最低价>,
  "source": "web_search_fallback"
}
```

用 Python 追加（避免手写 JSON 出错）：

```python
import json, datetime
history_file = 'PROJECT_DIR/data/新加坡-珀斯.json'
history = json.loads(open(history_file).read()) if os.path.exists(history_file) else []
history.append({ ...上面的字典... })
open(history_file, 'w').write(json.dumps(history, ensure_ascii=False, indent=2))
```

---

## Step 3：读取历史数据

```python
import json
history = json.loads(open('PROJECT_DIR/data/新加坡-珀斯.json').read())
for h in history:
    print(h['queried_at'][:10], '最低:', h['lowest'], 'SGD')
    for p in h.get('prices', []):
        print(f"  {p['airline']}: {p['price']}")
```

---

## Step 4：分析趋势

基于历史数据，计算并输出：

| 指标 | 计算方式 |
|------|---------|
| 历史最低价 | `min(h['lowest'] for h in history)` |
| 历史最高价 | `max(h['lowest'] for h in history)` |
| 历史均价 | `mean(h['lowest'] for h in history)` |
| 近 3 次均价 | 最近 3 条记录的 lowest 均值 |
| 当前价 vs 均价 | 百分比差异 |
| 趋势方向 | 当前价比近 3 次均价高 >3% → 上涨；低 >3% → 下跌；否则平稳 |

---

## Step 5：给出购票建议

综合以下维度判断，输出明确的建议（不要模糊）：

**倾向立即买：**
- 当前价格 ≤ 目标价格
- 当前价格低于历史均价 5% 以上
- 距出发日期不足 3 个月
- 价格趋势持续上涨超过 2 次

**倾向再等等：**
- 当前价格高于目标价格
- 距出发日期超过 5 个月
- 历史数据显示曾有更低价（Flash Sale 空间存在）
- 当前正处于价格下跌通道

**设置截止日期：** 告诉用户"如果到 X 月 X 日还没到目标价，建议接受当前价格直接购买"——给出一个具体日期，不要模糊说"以后"。

---

## Step 6：发送 Telegram 通知（可选）

如果 `.env` 里有 `TELEGRAM_BOT_TOKEN` 和 `TELEGRAM_CHAT_ID`，调用：

```python
import os, requests
token = os.environ.get('TELEGRAM_BOT_TOKEN')
chat_id = os.environ.get('TELEGRAM_CHAT_ID')
if token and chat_id:
    msg = f"""✈️ 机票追踪报告
航线：新加坡→珀斯（11/28 - 12/07）
当前最低：SGD {current_lowest}
目标价格：SGD 400
趋势：{trend}
建议：{recommendation}"""
    requests.post(
        f'https://api.telegram.org/bot{token}/sendMessage',
        json={'chat_id': chat_id, 'text': msg},
        timeout=10
    )
```

---

## 输出格式

每次运行后，在对话中输出：

```
✈️ 新加坡 → 珀斯 往返（11/28 出发 / 12/07 返程）
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

📊 当前价格
  酷航：SGD XXX
  亚航：SGD XXX
  ...

📈 价格趋势（N 条历史记录）
  历史最低：SGD XXX（YYYY-MM-DD）
  历史均价：SGD XXX
  当前 vs 均价：+/-X%
  方向：上涨 / 下跌 / 平稳

🎯 目标：SGD 400
   差距：SGD +/-XX（X%）

💡 建议：立即购买 / 再等等
   理由：[具体说明]
   截止日期：[如果再等，等到什么时候就不再等了]
```

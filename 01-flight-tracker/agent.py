import json
import anthropic
from tools import TOOL_SCHEMAS, TOOL_MAP

client = anthropic.Anthropic()
MODEL = "claude-opus-4-6"

SYSTEM_PROMPT = """你是一个机票价格分析 Agent。你的目标不是机械地触发价格提醒，而是真正判断"现在是否值得买票"。

分析时请综合考虑：
- 当前价格与历史均价的对比
- 近期价格趋势（涨 / 跌 / 平稳）
- 用户提到的目标价格（如有）
- 价格处于历史区间的位置

最终通过 send_recommendation 给出明确行动建议：立即买 / 再等等 / 设置价格提醒。

推荐的工具调用顺序：
1. search_flights — 获取当前报价（同时自动记录历史）
2. get_price_history — 了解历史价格走势
3. analyze_trend — 计算统计数据
4. send_recommendation — 给出最终判断

你可以根据实际情况灵活调整顺序，但必须以 send_recommendation 结束。"""


def run_agent(user_request: str):
    messages = [{"role": "user", "content": user_request}]
    print(f"\n🤖 Agent 开始分析...\n")

    while True:
        response = client.messages.create(
            model=MODEL,
            max_tokens=4096,
            system=SYSTEM_PROMPT,
            tools=TOOL_SCHEMAS,
            messages=messages,
        )

        # Append assistant turn to conversation history
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason == "end_turn":
            for block in response.content:
                if hasattr(block, "text") and block.text:
                    print(block.text)
            break

        if response.stop_reason != "tool_use":
            print(f"[意外的 stop_reason: {response.stop_reason}]")
            break

        # Execute all tool calls in this turn
        tool_results = []
        for block in response.content:
            if block.type != "tool_use":
                continue

            print(f"🔧 {block.name}({json.dumps(block.input, ensure_ascii=False)})")
            tool_fn = TOOL_MAP.get(block.name)

            if tool_fn:
                result = tool_fn(**block.input)
                preview = json.dumps(result, ensure_ascii=False)
                print(f"   ↳ {preview[:120]}{'...' if len(preview) > 120 else ''}\n")
            else:
                result = {"error": f"未知工具: {block.name}"}

            tool_results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": json.dumps(result, ensure_ascii=False),
            })

        # Feed results back into the conversation
        messages.append({"role": "user", "content": tool_results})

    print("\n✅ Agent 完成")

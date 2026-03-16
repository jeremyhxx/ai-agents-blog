import os
import time
import requests
from dotenv import load_dotenv

load_dotenv()

from agent import run_agent

TRIGGER = "/查"


def get_updates(token: str, offset: int) -> list:
    try:
        resp = requests.get(
            f"https://api.telegram.org/bot{token}/getUpdates",
            params={"offset": offset, "timeout": 10},
            timeout=15,
        )
        return resp.json().get("result", []) if resp.ok else []
    except Exception:
        return []


def send_message(token: str, chat_id: str, text: str):
    try:
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            timeout=10,
        )
    except Exception:
        pass


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        print("❌ 缺少 TELEGRAM_BOT_TOKEN 或 TELEGRAM_CHAT_ID")
        return

    print("🤖 Bot 启动，等待指令...")
    print(f"   用法：{TRIGGER} <你的查询需求>")
    offset = 0

    while True:
        updates = get_updates(token, offset)

        for update in updates:
            offset = update["update_id"] + 1
            text = update.get("message", {}).get("text", "").strip()

            if text.startswith(TRIGGER):
                request = text[len(TRIGGER):].strip()
                if not request:
                    send_message(token, chat_id, f"用法：{TRIGGER} 帮我查新加坡到珀斯的往返机票...")
                    continue
                print(f"\n📨 收到查询：{request}")
                send_message(token, chat_id, "⏳ 开始分析，请稍候...")
                try:
                    run_agent(request)
                except Exception as e:
                    send_message(token, chat_id, f"❌ 分析出错：{e}")

        time.sleep(2)


if __name__ == "__main__":
    main()

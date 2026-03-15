import sys
from dotenv import load_dotenv
load_dotenv()

from agent import run_agent

EXAMPLES = [
    "帮我查一下新加坡到珀斯的往返机票，出发日期2026-11-28， 返程日期2026-12-07，目标价格400新币，帮我分析一下现在买合适吗？"
]

def main():
    if len(sys.argv) > 1:
        request = " ".join(sys.argv[1:])
    else:
        print("✈️  Flight Tracker Agent")
        print("\n示例请求：")
        for ex in EXAMPLES:
            print(f"  • {ex}")
        print()
        request = input("请输入你的需求：").strip()

    if not request:
        print("请输入查询需求")
        return

    run_agent(request)


if __name__ == "__main__":
    main()

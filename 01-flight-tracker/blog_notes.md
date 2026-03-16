# Flight Tracker Agent — 开发博客笔记

> 这份笔记记录真实的决策过程，最终会整理成一篇中文技术博客。

---

### [架构决策：AI Agent 框架选型]

- **我面临的问题**：需要一个能让 LLM 自主决定调用哪些工具、何时停止的 Agent 循环。选框架还是手写？
- **考虑过的选项**：
  - LangChain/LangGraph：抽象层厚，调试体验差，"魔法"太多
  - 直接用 Anthropic SDK + tool_use：完全透明，可以看到每轮 LLM 的完整推理
  - Claude Agent SDK：官方 Agent SDK，更高层封装
- **最终选择**：**手写 Agent 循环，直接调用 Anthropic SDK 的 tool_use**
- **理由**：博客读者是"还没动手的开发者"，最大的价值是让他们看清楚 Agent 循环的本体——LLM 返回 tool_call → 执行工具 → 把结果喂回 LLM → 重复。这个循环如果藏在框架里，读者就学不到。框架适合生产，裸 SDK 适合教学。

---

### [架构决策：数据源选型]

- **我面临的问题**：需要机票价格数据，但不想被数据源问题卡住 Agent 架构的验证。
- **考虑过的选项**：
  - Skyscanner/Kayak 爬虫：反爬严重，不稳定
  - Amadeus 开发者 API：官方数据，有免费 tier，稳定但需要注册
  - SerpAPI（Google Flights）：按次计费，适合生产
  - 模拟数据（本地生成）：零依赖，快速验证架构
- **最终选择**：**先用模拟数据跑通 Agent 架构，预留真实 API 接口**
- **理由**：架构本身是核心，数据源是可替换模块。先验证"LLM 能不能做出合理判断"比"数据是否来自真实航班"更重要。等架构稳定后，换真实 API 只需改一个函数。

---

### [架构决策：工具（Tools）粒度设计]

- **我面临的问题**：工具粒度直接决定 Agent 的"智能感"。粒度太粗 = 脚本；粒度太细 = 调用链爆炸。
- **考虑过的选项**：
  - 一个大工具"分析并推荐"：LLM 没有灵活性，退化成脚本调用
  - 每个操作一个工具（5+ 个）：过度设计，增加 token 消耗
  - 4 个工具，功能分离但逻辑完整：平衡点
- **最终选择**：**4 个工具**
  - `search_flights`：查询某航线某日期的当前报价列表
  - `get_price_history`：获取该航线过去 N 天的历史均价
  - `analyze_trend`：分析价格走势（LLM 真正做判断的地方）
  - `send_recommendation`：生成并输出最终购票建议
- **理由**：`analyze_trend` 和 `send_recommendation` 是关键——它们让 LLM 在掌握数据之后做主观判断，而不是执行规则引擎。这正是"Agent"和"有 AI 的脚本"的分界线。

---

### [架构决策：历史数据谁来保存？]

- **我面临的问题**：`get_price_history` 要读历史数据，那这些数据是谁来写入的？
- **考虑过的选项**：
  - 加一个 `save_price` 工具，让 Agent 自己决定保存 → LLM 可能某次"忘记"调用，历史数据不完整
  - `search_flights` 内部自动 append 写入 JSON（side effect）→ Agent 不感知持久化细节
- **最终选择**：**`search_flights` 作为 side effect 自动写入历史，`get_price_history` 只做纯读取**
- **理由**：确定性操作不应该交给 LLM 决定。LLM 负责"要不要查询"，"查完是否保存"是业务逻辑，放在工具实现层。这也让工具语义更清晰：search = 获取+记录，history = 纯读取。

---

### [通知方式选型：怎么让 Agent 主动找到我？]

- **我面临的问题**：Agent 跑完分析只是打印到控制台，我不可能一直盯着终端。需要一个推送通知机制。
- **考虑过的选项**：
  - macOS 系统通知：零配置，但只在电脑前才有用
  - Bark（iOS push）：中文开发者圈很流行，一行代码搞定，但只支持 iOS
  - 邮件（SMTP）：通用但有延迟感，配置繁琐
  - Telegram Bot：跨平台，格式丰富，未来可扩展双向交互
- **最终选择**：**Telegram Bot**
- **理由**：我不在中国大陆，Telegram 直接可用。跨平台（手机/电脑都能收），消息支持格式化，而且未来如果想让 Agent "可交互"（比如回复消息触发新查询），Telegram 天然支持。
- **实现**：`send_recommendation` 工具在打印控制台的同时，通过 `POST /sendMessage` 发送 Telegram 消息。TOKEN 和 CHAT_ID 读自 `.env`，没有配置时静默跳过不报错。
- **踩到的坑**：getUpdates URL 里 token 前面必须加 `bot` 前缀，漏掉会 404。chat_id 和 bot token 开头的数字不是同一个东西。

---

### [数据源升级：Mock → SerpAPI 真实数据]

- **我面临的问题**：Mock 数据验证完架构之后，想换成真实机票价格。
- **考虑过的选项**：Amadeus（官方数据，测试环境免费）、SerpAPI Google Flights（更准确，100次/月免费）、Kiwi Tequila（需审核）
- **最终选择**：**SerpAPI Google Flights**
- **理由**：Google Flights 数据准确性最高，SerpAPI 封装好直接调用，注册即用无需审批。
- **关键发现**：换数据源真的只改了一个函数 `search_flights` 的内部实现，工具的输入输出格式、Agent 循环、历史存储全部不需要改。这验证了"数据源是可替换模块"的架构决策是对的。
- **实现细节**：城市名 → IATA 代码需要维护一张映射表；用 `type=2` 参数指定单程；`best_flights` + `other_flights` 合并后取最低价。
- **踩到的坑**：第一次真实测试就发现映射表只覆盖了热门中日韩航线，"珀斯"直接报错。往返票也没支持——设计时只考虑了单程。两个问题都在工具层修复，Agent 层完全不用动。这印证了一个教训：**Mock 数据会掩盖真实场景的复杂性**，用真实请求测试才会暴露边界情况。

---

### [定时执行：Claude Code Scheduled Tasks vs cron]

- **我面临的问题**：Agent 跑通了，但需要每天自动执行，不能靠手动触发。
- **考虑过的选项**：
  - Claude Code Scheduled Tasks：在 Claude Code 里直接配置，界面友好
  - macOS cron：系统原生，零依赖
- **踩到的坑**：先试了 Claude Code Scheduled Tasks——它本质上是让 Claude 来"操作电脑运行脚本"。运行时需要授权 Python 环境、消耗额外 token，等于用 Claude 套了一层来调用 Claude。
- **最终选择**：**macOS cron**
- **理由**：我们的 Python 脚本本身已经是完整的 Agent，不需要再套一层 Claude。用 Claude Code Scheduled Tasks 跑 `python main.py` 就像开叉车搬苹果——工具选错了场景。cron 零额外 token、零授权弹窗，电脑开着就跑。
- **教训**：**工具要用在合适的场景**。Claude Code Scheduled Tasks 适合"让 Claude 定期完成需要推理的任务"，不适合"定期执行一个已经封装好的脚本"。

---

### [架构升级：从单向推送到双向交互]

- **我面临的问题**：cron + main.py 是推送模式——Agent 定时跑，主动发结果给我。但有时候我想临时查一次，不想等下一个 cron 周期。
- **考虑过的选项**：
  - 直接手动跑 `python main.py`：可以，但不优雅，要开终端
  - Telegram Bot 轮询：在 Telegram 直接发指令触发 Agent，结果也回到 Telegram
  - Webhook：需要公网服务器，杀鸡用牛刀
- **最终选择**：**新增 `bot.py`，Telegram 长轮询，收到 `/查` 指令就触发 Agent**
- **理由**：cron 和 bot 两条路径可以并存——定时推送不受影响，随时也可以手动触发。bot.py 和 main.py 共用同一套 `agent.py` 和 `tools.py`，没有重复代码。
- **架构变化**：把 Agent 循环从 main.py 里抽成独立的 `run_agent(request)` 函数，两个入口都调用它。
- **关于消息路由**：轮询对个人使用场景完全够用。真正需要 Webhook 或消息队列的条件是：多用户并发、延迟敏感、需要跨多个渠道接入。现阶段都不满足。

---

### [指令设计：固定请求 → 动态输入]

- **我面临的问题**：最初 `main.py` 里硬编码了一个 `DEFAULT_REQUEST`，每次跑的是同一个查询。接入 Telegram bot 之后，自然希望能查不同航线、不同日期。
- **考虑过的选项**：
  - 保留固定请求，bot 只是触发开关：简单，但失去交互意义
  - 识别特定命令（`/查珀斯`、`/查东京`）：需要维护命令列表，扩展麻烦
  - 直接把用户消息文本传给 `run_agent()`：LLM 自己理解自然语言查询
- **最终选择**：**`/查` 后面跟自然语言，整段文本直接传给 Agent**
- **理由**：LLM 本来就擅长理解自然语言，不需要我来做解析。用户发"帮我查新加坡到珀斯往返，11月28出发，目标400新币"，Agent 直接处理。指令设计越简单越好。

---

### [下一篇博客方向：Claude Cowork 零代码实现同一个 Agent]

- **我面临的问题**：同样的机票追踪 Agent，能不能不写一行代码，用 Claude Cowork 实现？
- **考虑过的选项**：无，这是一个探索性方向
- **初步判断**：**可行，但有明确的能力边界**
  - Cowork 能做到：读写本地 JSON（历史存储）、多步推理、定期调度、分析并给出建议
  - Cowork 做不到：调用自定义 Python 函数；但可用内置 web search 查真实票价（反而比 mock 更真实）
  - Cowork 版架构：定时触发 → web search 查票价 → 写入本地 JSON → 读取历史对比 → 输出建议
- **博客角度**：「同一个 Agent，两种实现——代码版 vs 零代码版，我学到了什么」

| | 手写 SDK 版 | Cowork 版 |
|---|---|---|
| 数据来源 | Mock（可换真实 API）| 真实网页搜索 |
| 可定制性 | 完全掌控 | 有限 |
| 上手门槛 | 需要写代码 | 零代码 |
| 调试透明度 | 完全可见 | 黑盒 |
| 适合场景 | 生产/可复用 | 个人/快速验证 |

---

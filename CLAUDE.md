# Agent Learning Project — 导师上下文

## 项目定位

这是一个"从 0 到 1 学 AI Agent 核心思想"的学习项目。
**目标**：构建一个可嵌入其他项目的 agent 库（非 CLI），核心思路对标 Claude Code，重点在理解机制，不在工程完备性。

**底层模型**：MiniMax（OpenAI-compatible API），通过 `tutorial/common.py` 封装。

---

## 已完成的基础（tutorial/）

| 文件 | 核心概念 | 一句话摘要 |
|------|----------|----------|
| `step01_plain_chat.py` | 最小 API 调用 | messages → API → answer，理解"能调模型 ≠ 能做 Agent" |
| `step02_one_tool_loop.py` | Agent 本质 | `while True` + tool dispatch = agent loop |
| `step03_add_more_tools.py` | 工具扩展 | 加一个工具 = 加一个 handler，loop 本身不变 |
| `step04_plan_then_execute.py` | 计划先行 | 没有计划的 agent 容易漂移；plan 是一次独立的模型调用 |

运行环境：`uv run python tutorial/<file>.py`

---

## 下一步：构建可嵌入的 Agent 库

### 路线图（渐进式，每步只加一个机制）

```
src/
  agent/
    __init__.py
    loop.py          # Step 05 — 核心 agent loop（可复用函数）
    tools.py         # Step 06 — 工具注册表（decorator 风格）
    memory.py        # Step 07 — 对话历史 + 上下文压缩
    planner.py       # Step 08 — plan-first 模式
    subagent.py      # Step 09 — 子 agent（clean context 委托）
    tasks.py         # Step 10 — 任务队列（持久化到磁盘）
```

### 每步的核心问题（学习锚点）

| Step | 要解决的问题 | 对应 Claude Code 概念 |
|------|------------|----------------------|
| 05 | 如何把 loop 封装成可复用的函数/类？ | `agent_loop()` 核心 |
| 06 | 如何让工具注册更优雅，不用手写 dispatch map？ | Tool registry |
| 07 | context window 满了怎么办？ | Context compaction |
| 08 | 如何让 agent 在执行前先想清楚？ | Plan mode |
| 09 | 如何把子任务委托给一个干净的 agent？ | Subagents / Task tool |
| 10 | 如何让任务跨会话持久化？ | TodoWrite / task persistence |

---

## 三个参考项目的借鉴点

### `shareAI-lab/learn-claude-code`（最重要）
- 渐进式教学：每个 session 只加**一个**机制
- 核心 loop 模板（Anthropic SDK 版本，对照学习）：
  ```python
  def agent_loop(messages):
      while True:
          response = client.messages.create(...)
          messages.append({"role": "assistant", "content": response.content})
          if response.stop_reason != "tool_use":
              return
          results = [execute_tool(block) for block in response.content if block.type == "tool_use"]
          messages.append({"role": "user", "content": results})
  ```
- 关键洞察：**loop 不变，工具在变**

### `qwibitai/nanoclaw`（高级参考）
- Skills-over-features：技能是动态加载的，不是硬编码的
- 容器隔离：每个 agent 运行在独立环境（暂不实现，留意架构思路）
- `IDLE_TIMEOUT` 检测：区分 agent 在思考还是在等待

### `Piebald-AI/claude-code-system-prompts`（prompt 分层思想）
- System prompt 不是一个大字符串，而是**分层组合**：
  - `system-prompt-*`：基础行为准则
  - `system-reminder-*`：运行时动态注入的提醒
  - `tool-description-*`：工具描述（独立维护）
  - `agent-prompt-*`：子 agent 专用指令
- 关键准则（直接影响我们的 agent 设计）：
  - 先读代码再改（read before modifying）
  - 不过度工程化（no premature abstractions）
  - 可逆性检查（check reversibility before acting）
  - 最大并行（launch subagents concurrently when possible）

---

## 架构设计原则

1. **最小可用优先**：每个 step 都要能独立跑通，不依赖后续 step
2. **Loop 是核心，其他都是扩展**：所有机制都服务于那个 `while True`
3. **工具是 agent 的手**：agent 的能力边界 = 工具集合
4. **上下文是有限资源**：每个设计决策都要问"这会消耗多少 context？"
5. **库而非 CLI**：函数/类 API，调用方决定 UI 层

---

## 技术栈

- Python 3.10+
- `httpx` + MiniMax OpenAI-compatible API（`tutorial/common.py`）
- `python-dotenv` + `.env`（`MINIMAX_API_KEY`, `MINIMAX_BASE_URL`, `MINIMAX_MODEL`）
- `uv` 包管理

---

## 导师工作方式

- 每次只推进**一个**机制，写完能跑的代码
- 代码写在 `src/agent/` 下，对应 step 编号
- 每步写完，解释"为什么这样设计"而不是"做了什么"
- 遇到 MiniMax 和 Anthropic SDK 的差异时，主动对比说明

# Tutorial First

这个目录是给“从 0 到 1 学 Agent”的，不是给“直接上生产框架”的。

设计思路参考了三个项目：

- `learn-claude-code`：最重要，学它的 **渐进式教学顺序**
- `nanoclaw`：只拿它当“后续高级阶段”的方向感，不在第一阶段照着做
- `claude-code-system-prompts`：只学它的 **prompt stack 分层思想**，不直接复制长提示词

## 推荐阅读顺序

### Step 01 — 先学最小模型调用

```bash
uv run python tutorial/step01_plain_chat.py
```

你会看到：

- 最小 `messages -> API -> answer`
- MiniMax 返回里为什么可能带 `<think>`
- 为什么“能调用模型”和“能做 Agent”不是一回事

### Step 02 — 一条 loop + 一个 tool

```bash
uv run python tutorial/step02_one_tool_loop.py
```

你会看到：

- Agent 的本质就是 `while` 循环
- 模型决定是否调用工具
- 工具结果再喂回模型，直到模型停止调工具

### Step 03 — 加工具，但 loop 不变

```bash
uv run python tutorial/step03_add_more_tools.py
```

你会看到：

- `list_files`
- `read_file`
- `search_text`
- 为什么“加一个工具 = 加一个 handler”

### Step 04 — 先计划，再执行

```bash
uv run python tutorial/step04_plan_then_execute.py
```

你会看到：

- 为什么没有计划的 agent 容易漂移
- 最简单的 plan-first 方式是什么
- 计划不是另一个大系统，先把它当成“多一步模型调用”

### Demo CLI — 小而能跑的最终示例

```bash
uv run python tutorial/demo_cli.py
```

这个文件是本教程的“最小可用 demo”：

- 有 loop
- 有工具
- 能看目录和读文件
- 但仍然足够短，适合你自己 debug

## 学习原则

- 先读 `tutorial/`，再看 `src/agent_foundry/`
- 先理解 loop，再理解规划
- 先理解工具调用，再理解记忆 / MCP / 多代理
- 如果一个功能不能用 100 行左右讲清楚，就先别做

## `src/agent_foundry/` 是什么

这是我前一轮先做出来的“工程化骨架”。它不是最适合起步学习的入口。

你现在可以把它当成：

- 第二阶段参考实现
- 看模块如何拆分的例子
- 等你把 `tutorial/` 都跑通之后再回来看

第一阶段请只盯住 `tutorial/`。


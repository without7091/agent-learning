"""
Step 02 — One loop & Bash is all you need

learn-claude-code s01 的核心洞察：
  真正的 Claude Code 在最底层只有 **一个** 工具 —— bash。
  list_files? → bash: ls
  read_file?  → bash: cat
  search?     → bash: grep
  edit?       → bash: sed / echo > file
  install?    → bash: pip install / npm install

  一个 bash 工具 = 无限能力。后续的 read_file、edit_file 等
  只是为了"更安全、更省 token"才拆出来的专用工具。

  所以学 agent 的第一步不是堆工具，而是理解：
  while True + 一个能执行命令的工具 = agent。
"""

import json
import subprocess

from common import Client, strip_think_blocks

client = Client()

# 改这里来换任务
TASK = "查看当前目录有哪些文件，然后读取 pyproject.toml 的内容，用中文总结这个项目是做什么的。"

# ── 唯一的工具：bash ─────────────────────────────────────────────────────────
# 模型想做任何事，都通过 shell 命令完成。
# 这就是 Claude Code s01 的设计：一个工具打天下。

DANGEROUS = ["rm -rf /", "sudo", "shutdown", "reboot", "> /dev/", "mkfs"]

def run_bash(command: str) -> str:
    if any(d in command for d in DANGEROUS):
        return "Error: dangerous command blocked."
    try:
        r = subprocess.run(
            command, shell=True, cwd=".",
            capture_output=True, timeout=120,
        )
        raw = r.stdout + r.stderr
        # Windows cmd 输出 GBK，先试 utf-8，失败了用 GBK
        try:
            out = raw.decode("utf-8")
        except UnicodeDecodeError:
            out = raw.decode("gbk", errors="replace")
        return out.strip()[:50000] or "(no output)"
    except subprocess.TimeoutExpired:
        return "Error: timeout (120s)"


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": "Run a shell command. Use this for everything: list files, read files, search, install, etc.",
            "parameters": {
                "type": "object",
                "properties": {"command": {"type": "string", "description": "The shell command to run."}},
                "required": ["command"],
                "additionalProperties": False,
            },
        },
    }
]

DISPATCH = {"bash": lambda command: run_bash(command)}

# ── Agent loop ────────────────────────────────────────────────────────────────
# 整个 agent 就是这个 while True：
#   1. 发给模型 → 2. 模型说调工具 → 3. 执行 → 4. 结果喂回 → 重复
#   直到模型说"我说完了"（不再调工具）

messages = [
    {
        "role": "system",
        "content": f"You are a coding agent on Windows. Working directory: {__import__('os').getcwd()}. "
                   f"Use the bash tool to run commands. This is Windows cmd/PowerShell, "
                   f"so use 'dir' instead of 'ls', 'type' instead of 'cat', 'findstr' instead of 'grep'. "
                   f"Act, don't explain.",
    },
    {"role": "user", "content": TASK},
]

step = 0
while True:
    step += 1
    message = client.chat(messages, tools=TOOLS)
    tool_calls = message.get("tool_calls", [])

    # 模型不再调工具 → 输出最终回答，退出循环
    if not tool_calls:
        print(strip_think_blocks(message["content"]))
        break

    messages.append(message)

    # 执行每个工具调用，把结果喂回
    for call in tool_calls:
        cmd = call["function"]["arguments"]
        # arguments 是 JSON 字符串，解析出 command
        args = json.loads(cmd) if isinstance(cmd, str) else cmd
        command = args["command"]
        output = run_bash(command)
        print(f"\033[33m[step {step}] $ {command}\033[0m")
        print(output[:300])
        print()
        messages.append({
            "role": "tool",
            "tool_call_id": call["id"],
            "name": "bash",
            "content": output,
        })

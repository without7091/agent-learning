"""
Step 04 — An agent without a plan drifts

learn-claude-code s03 的核心洞察：
  agent 执行多步任务时会"漂移" —— 做着做着忘了自己在干嘛。
  解决方法：给 agent 一个 todo 工具，让它自己管理任务清单。

  这不是"我们帮 agent 做计划"（step04 旧版的 build_plan），
  而是"agent 自己做计划、自己跟踪进度"。

  三个关键设计：
  ┌──────────────────┬──────────────────────────────────────────┐
  │ TodoManager      │ 一个 Python 对象，存任务列表和状态         │
  │ todo 工具        │ 模型通过 tool_call 更新 TodoManager       │
  │ nag reminder     │ 模型连续 3 轮没更新 todo → 注入提醒       │
  └──────────────────┴──────────────────────────────────────────┘

  为什么不直接让模型"记住"计划？
  → 因为 context window 里的信息会被新内容淹没。
    结构化的 todo 列表让计划"固化"到一个可查看的状态对象里。
"""

import json
import subprocess
from pathlib import Path

from common import Client, parse_tool_arguments, strip_think_blocks

# 改这里来换任务（故意给一个多步任务，让 todo 有用武之地）
TASK = "帮我分析这个项目的结构，然后创建一个 summary.md 文件，用中文写清楚项目的目的、技术栈和学习路径。"

client = Client()
WORKDIR = Path.cwd().resolve()


# ══════════════════════════════════════════════════════════════════════════════
# TodoManager：agent 的"任务看板"
# ══════════════════════════════════════════════════════════════════════════════
# 这是一个纯 Python 对象，不涉及 LLM。
# 模型通过 todo 工具调用它的 update 方法来管理任务。
#
# 状态流转：pending → in_progress → completed
# 约束：同一时间只能有 1 个 in_progress（防止模型同时声称在做多件事）

class TodoManager:
    def __init__(self):
        self.items: list[dict] = []

    def update(self, items: list[dict]) -> str:
        """模型传入完整的任务列表（全量覆盖），返回渲染后的文本。"""
        if len(items) > 20:
            raise ValueError("Max 20 todos allowed.")
        validated = []
        in_progress_count = 0
        for item in items:
            text = str(item.get("text", "")).strip()
            status = str(item.get("status", "pending")).lower()
            item_id = str(item.get("id", str(len(validated) + 1)))
            if not text:
                raise ValueError(f"Item {item_id}: text is required.")
            if status not in ("pending", "in_progress", "completed"):
                raise ValueError(f"Item {item_id}: invalid status '{status}'.")
            if status == "in_progress":
                in_progress_count += 1
            validated.append({"id": item_id, "text": text, "status": status})
        if in_progress_count > 1:
            raise ValueError("Only one task can be in_progress at a time.")
        self.items = validated
        return self.render()

    def render(self) -> str:
        if not self.items:
            return "No todos."
        icons = {"pending": "[ ]", "in_progress": "[>]", "completed": "[x]"}
        lines = [f"{icons[t['status']]} #{t['id']}: {t['text']}" for t in self.items]
        done = sum(1 for t in self.items if t["status"] == "completed")
        lines.append(f"\n({done}/{len(self.items)} completed)")
        return "\n".join(lines)


TODO = TodoManager()


# ══════════════════════════════════════════════════════════════════════════════
# 工具实现（和 step03 相同 + 新增 todo）
# ══════════════════════════════════════════════════════════════════════════════

def safe_path(p: str) -> Path:
    path = (WORKDIR / p).resolve()
    if not path.is_relative_to(WORKDIR):
        raise ValueError(f"Path escapes workspace: {p}")
    return path

DANGEROUS = ["rm -rf /", "sudo", "shutdown", "reboot", "> /dev/", "mkfs", "format"]

def run_bash(command: str) -> str:
    if any(d in command for d in DANGEROUS):
        return "Error: dangerous command blocked."
    try:
        r = subprocess.run(command, shell=True, cwd=WORKDIR, capture_output=True, timeout=120)
        raw = r.stdout + r.stderr
        try:
            out = raw.decode("utf-8")
        except UnicodeDecodeError:
            out = raw.decode("gbk", errors="replace")
        return out.strip()[:50000] or "(no output)"
    except subprocess.TimeoutExpired:
        return "Error: timeout (120s)"

def run_read(path: str, limit: int | None = None) -> str:
    try:
        lines = safe_path(path).read_text(encoding="utf-8").splitlines()
        if limit and limit < len(lines):
            lines = lines[:limit] + [f"... ({len(lines) - limit} more lines)"]
        return "\n".join(lines)[:50000]
    except Exception as e:
        return f"Error: {e}"

def run_write(path: str, content: str) -> str:
    try:
        fp = safe_path(path)
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content, encoding="utf-8")
        return f"Wrote {len(content)} bytes to {path}"
    except Exception as e:
        return f"Error: {e}"

def run_edit(path: str, old_text: str, new_text: str) -> str:
    try:
        fp = safe_path(path)
        content = fp.read_text(encoding="utf-8")
        if old_text not in content:
            return f"Error: text not found in {path}"
        fp.write_text(content.replace(old_text, new_text, 1), encoding="utf-8")
        return f"Edited {path}"
    except Exception as e:
        return f"Error: {e}"

def run_list(path: str = ".") -> str:
    try:
        target = safe_path(path)
        if not target.is_dir():
            return f"Error: not a directory: {path}"
        entries = sorted(
            str(item.relative_to(WORKDIR)) + ("/" if item.is_dir() else "")
            for item in target.iterdir()
        )
        return "\n".join(entries[:100])
    except Exception as e:
        return f"Error: {e}"


DISPATCH = {
    "bash":       lambda **kw: run_bash(kw["command"]),
    "read_file":  lambda **kw: run_read(kw["path"], kw.get("limit")),
    "write_file": lambda **kw: run_write(kw["path"], kw["content"]),
    "edit_file":  lambda **kw: run_edit(kw["path"], kw["old_text"], kw["new_text"]),
    "list_files": lambda **kw: run_list(kw.get("path", ".")),
    "todo":       lambda **kw: TODO.update(kw["items"]),
}

TOOLS = [
    {"type": "function", "function": {
        "name": "bash",
        "description": "Run a shell command. Fallback for anything other tools can't do.",
        "parameters": {"type": "object", "properties": {
            "command": {"type": "string"},
        }, "required": ["command"]},
    }},
    {"type": "function", "function": {
        "name": "read_file",
        "description": "Read file contents.",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"},
            "limit": {"type": "integer", "description": "Max lines to return."},
        }, "required": ["path"]},
    }},
    {"type": "function", "function": {
        "name": "write_file",
        "description": "Write content to a file. Creates parent directories if needed.",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"},
            "content": {"type": "string"},
        }, "required": ["path", "content"]},
    }},
    {"type": "function", "function": {
        "name": "edit_file",
        "description": "Replace the first occurrence of old_text with new_text in a file.",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"},
            "old_text": {"type": "string"},
            "new_text": {"type": "string"},
        }, "required": ["path", "old_text", "new_text"]},
    }},
    {"type": "function", "function": {
        "name": "list_files",
        "description": "List files and folders in a directory.",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"},
        }},
    }},
    {"type": "function", "function": {
        "name": "todo",
        "description": "Update your task list. Call this FIRST to plan multi-step tasks. "
                       "Mark tasks in_progress before starting, completed when done. "
                       "Only one task can be in_progress at a time.",
        "parameters": {"type": "object", "properties": {
            "items": {"type": "array", "items": {"type": "object", "properties": {
                "id":     {"type": "string"},
                "text":   {"type": "string"},
                "status": {"type": "string", "enum": ["pending", "in_progress", "completed"]},
            }, "required": ["id", "text", "status"]}},
        }, "required": ["items"]},
    }},
]


# ══════════════════════════════════════════════════════════════════════════════
# Agent loop + nag reminder 注入
# ══════════════════════════════════════════════════════════════════════════════
# 和 step02/03 相比，loop 结构相同，新增了一个机制：
# 如果模型连续 3 轮没调用 todo 工具 → 在 tool_result 消息里注入提醒。
#
# 为什么不在 system prompt 里写"每轮都更新 todo"？
# → 因为 system prompt 在 context 最前面，越往后模型越容易"忘记"。
#   注入到最近的 user 消息里，效果更强。

messages = [
    {
        "role": "system",
        "content": f"You are a coding agent on Windows. Working directory: {WORKDIR}.\n"
                   f"Use the todo tool to plan before acting. Update todo as you progress.\n"
                   f"Prefer specialized tools over bash. Act, don't explain.",
    },
    {"role": "user", "content": TASK},
]

rounds_since_todo = 0

for step in range(1, 16):
    message = client.chat(messages, tools=TOOLS)
    tool_calls = message.get("tool_calls", [])

    if not tool_calls:
        print(f"\n{strip_think_blocks(message['content'])}")
        break

    messages.append(message)

    used_todo = False
    results = []

    for call in tool_calls:
        name = call["function"]["name"]
        args = parse_tool_arguments(call["function"].get("arguments"))
        handler = DISPATCH.get(name)
        try:
            output = handler(**args) if handler else f"Unknown tool: {name}"
        except Exception as e:
            output = f"Error: {e}"

        # 打印工具调用（todo 调用打印完整看板，其他截断到 200 字符）
        if name == "todo":
            used_todo = True
            print(f"\033[36m[step {step}] todo updated:\033[0m")
            print(output)
        else:
            print(f"\033[33m[step {step}] {name}\033[0m → {str(output)[:200]}")

        results.append({
            "role": "tool",
            "tool_call_id": call["id"],
            "name": name,
            "content": str(output),
        })

    for r in results:
        messages.append(r)

    # nag reminder：连续 3 轮没更新 todo → 在下一轮 messages 末尾追加提醒
    # 用 user 消息注入，而不是伪造 tool_result（API 会校验 tool_call_id）
    rounds_since_todo = 0 if used_todo else rounds_since_todo + 1
    if rounds_since_todo >= 3:
        print(f"\033[31m[nag] 已 {rounds_since_todo} 轮没更新 todo，注入提醒\033[0m")
        messages.append({
            "role": "user",
            "content": "<reminder>Please update your todo list to reflect current progress.</reminder>",
        })

else:
    print("Stopped after 15 steps.")

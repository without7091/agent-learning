"""
Step 03 — Adding a tool means adding one handler

learn-claude-code s02 的核心洞察：
  loop 一行没变，只是 DISPATCH 多了几行。

  Step 02 只有 bash，能做一切，但有三个问题：
  ┌──────────────┬─────────────────────────────────────────────┐
  │ 安全         │ bash 能 rm -rf，专用工具可以限制只读 workspace │
  │ 省 token     │ bash: cat 返回整个文件；read_file 能截断       │
  │ 可控         │ bash: sed 容易出错；edit_file 精确替换一次      │
  └──────────────┴─────────────────────────────────────────────┘

  所以专用工具 = bash 的安全特化版本。
  bash 保底万能，专用工具优先使用。

  对比 step02，改了什么？
  - TOOLS:    1 个 → 5 个
  - DISPATCH: 1 行 → 5 行
  - loop:     一模一样
"""

import json
import os
import subprocess
from pathlib import Path

from common import Client, parse_tool_arguments, strip_think_blocks

# 改这里来换任务
TASK = "帮我在当前目录创建一个 hello.py，内容是打印 hello world，然后读取它确认内容正确。"

client = Client()
WORKDIR = Path.cwd().resolve()

# ── 安全路径检查 ──────────────────────────────────────────────────────────────
# 所有文件操作都要过这个检查，防止路径逃逸（如 ../../etc/passwd）

def safe_path(p: str) -> Path:
    path = (WORKDIR / p).resolve()
    if not path.is_relative_to(WORKDIR):
        raise ValueError(f"Path escapes workspace: {p}")
    return path


# ── 5 个工具实现 ─────────────────────────────────────────────────────────────
# bash:       万能后备，什么都能做
# read_file:  安全读取，可限制行数（省 token）
# write_file: 安全写入，自动创建目录
# edit_file:  精确替换，只换第一次匹配（不像 sed 容易翻车）
# list_files: step02 用 bash: dir 实现，现在有专用版本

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


# ── DISPATCH：工具名 → handler ────────────────────────────────────────────────
# 对比 step02 只有一行，这里有五行。但 loop 没变。

DISPATCH = {
    "bash":       lambda **kw: run_bash(kw["command"]),
    "read_file":  lambda **kw: run_read(kw["path"], kw.get("limit")),
    "write_file": lambda **kw: run_write(kw["path"], kw["content"]),
    "edit_file":  lambda **kw: run_edit(kw["path"], kw["old_text"], kw["new_text"]),
    "list_files": lambda **kw: run_list(kw.get("path", ".")),
}


# ── TOOLS：告诉模型有哪些工具可用 ─────────────────────────────────────────────
# 注意每个工具的 description 很关键，模型靠它决定什么时候用哪个工具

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
        "description": "Read file contents. Safer and more token-efficient than bash cat.",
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
            "path": {"type": "string", "description": "Directory path, defaults to current."},
        }},
    }},
]


# ── Agent loop（和 step02 一模一样）──────────────────────────────────────────

messages = [
    {
        "role": "system",
        "content": f"You are a coding agent on Windows. Working directory: {WORKDIR}. "
                   f"Use tools to solve tasks. Prefer specialized tools over bash. Act, don't explain.",
    },
    {"role": "user", "content": TASK},
]

step = 0
while True:
    step += 1
    message = client.chat(messages, tools=TOOLS)
    tool_calls = message.get("tool_calls", [])

    if not tool_calls:
        print(strip_think_blocks(message["content"]))
        break

    messages.append(message)

    for call in tool_calls:
        name = call["function"]["name"]
        args = parse_tool_arguments(call["function"].get("arguments"))
        handler = DISPATCH.get(name)
        output = handler(**args) if handler else f"Unknown tool: {name}"
        print(f"\033[33m[step {step}] {name}\033[0m → {str(output)[:200]}")
        messages.append({
            "role": "tool",
            "tool_call_id": call["id"],
            "name": name,
            "content": str(output),
        })

    if step >= 10:
        print("Stopped after 10 steps.")
        break

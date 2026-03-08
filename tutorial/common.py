from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Generator

import httpx
from dotenv import load_dotenv


def _load_repo_dotenv() -> None:
    dotenv_path = Path(__file__).resolve().parents[1] / ".env"
    if dotenv_path.is_file():
        load_dotenv(dotenv_path=dotenv_path, override=False)


_load_repo_dotenv()


class Client:
    """MiniMax OpenAI-compatible chat client（stream-first）。"""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 300,
    ):
        self.api_key = api_key or os.environ.get("MINIMAX_API_KEY") or ""
        if not self.api_key:
            raise RuntimeError("Please set MINIMAX_API_KEY before creating a Client.")
        self.base_url = (base_url or os.environ.get("MINIMAX_BASE_URL", "https://api.minimaxi.com/v1")).rstrip("/")
        self.model = model or os.environ.get("MINIMAX_MODEL", "MiniMax-M2.5")
        self._http = httpx.Client(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            timeout=timeout,
        )

    # ── 核心方法：stream + 拼接 ──────────────────────────────────────────────

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str = "auto",
        temperature: float = 0.2,
        max_tokens: int = 4096 * 2,
    ) -> dict[str, Any]:
        """发送请求，用 stream 接收（避免长文本超时），返回完整的 message dict。

        返回格式与 OpenAI 非流式相同：
        {
            "role": "assistant",
            "content": "...",               # 文本回复（可能为 None）
            "tool_calls": [                  # 工具调用列表（可能为空列表）
                {"id": "...", "type": "function", "function": {"name": "...", "arguments": "..."}}
            ]
        }
        """
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice

        content_parts: list[str] = []
        tool_calls: dict[int, dict[str, Any]] = {}  # index -> {id, type, function: {name, arguments}}

        for chunk in self._stream_chunks(payload):
            delta = chunk.get("delta", {})

            # 拼接文本
            if delta.get("content"):
                content_parts.append(delta["content"])

            # 拼接 tool_calls（SSE 分块到达）
            for tc in delta.get("tool_calls", []):
                idx = tc["index"]
                if idx not in tool_calls:
                    tool_calls[idx] = {
                        "id": tc.get("id", ""),
                        "type": "function",
                        "function": {"name": "", "arguments": ""},
                    }
                entry = tool_calls[idx]
                if tc.get("id"):
                    entry["id"] = tc["id"]
                fn = tc.get("function", {})
                if fn.get("name"):
                    entry["function"]["name"] = fn["name"]
                if fn.get("arguments"):
                    entry["function"]["arguments"] += fn["arguments"]

        message: dict[str, Any] = {"role": "assistant"}
        message["content"] = "".join(content_parts) or None
        message["tool_calls"] = [tool_calls[i] for i in sorted(tool_calls)] if tool_calls else []
        return message

    def chat_stream(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str = "auto",
        temperature: float = 0.2,
        max_tokens: int = 4096,
    ) -> Generator[str, None, None]:
        """流式输出文本 token（仅 yield content 部分，供打字机效果使用）。"""
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = tool_choice

        for chunk in self._stream_chunks(payload):
            text = chunk.get("delta", {}).get("content")
            if text:
                yield text

    # ── SSE 解析 ─────────────────────────────────────────────────────────────

    def _stream_chunks(self, payload: dict) -> Generator[dict, None, None]:
        """发送 stream 请求，解析 SSE，yield 每个 choice[0] 对象。"""
        with self._http.stream("POST", "/chat/completions", json=payload) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if not line.startswith("data: "):
                    continue
                data = line[len("data: "):]
                if data.strip() == "[DONE]":
                    return
                try:
                    obj = json.loads(data)
                except json.JSONDecodeError:
                    continue
                choices = obj.get("choices", [])
                if choices:
                    yield choices[0]


# ── 工具函数（保留，各 step 仍需使用）────────────────────────────────────────

def parse_tool_arguments(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError(f"Tool arguments must be a JSON object, got: {parsed!r}")
    return parsed


def strip_think_blocks(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"<think>.*?</think>\s*", "", text, flags=re.DOTALL).strip()

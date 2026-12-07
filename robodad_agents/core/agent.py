"""A small, readable agent loop on top of the Claude Messages API.

An agent here is three things:
  1. a system prompt (who it is and what "done" looks like),
  2. a set of tools it may call (plain Python functions with a JSON schema),
  3. a loop that keeps calling the model until it stops asking for tools.

That's it. No framework magic, so every step is easy to follow and test.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from typing import Any, Callable


class ToolError(Exception):
    """Raised by a tool when the model's input is wrong.

    The message goes back to the model as an error result, so it can correct
    itself on the next turn. This is how agents "self-heal" (see Puzzle Smith).
    """


@dataclass
class Tool:
    name: str
    description: str
    input_schema: dict
    fn: Callable[..., Any]

    def schema(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }

    def call(self, args: dict) -> tuple[str, bool]:
        """Run the tool. Returns (content, is_error)."""
        try:
            out = self.fn(**args)
            return (out if isinstance(out, str) else json.dumps(out, ensure_ascii=False)), False
        except ToolError as e:
            return f"ToolError: {e}", True
        except TypeError as e:  # bad / missing arguments from the model
            return f"Bad arguments for {self.name}: {e}", True


@dataclass
class ToolCall:
    name: str
    input: dict
    output: str
    is_error: bool


@dataclass
class AgentResult:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    messages: list[dict] = field(default_factory=list)
    turns: int = 0
    stopped_early: bool = False


def _block_to_dict(block: Any) -> dict:
    """SDK content blocks -> plain dicts we can send back unchanged."""
    if isinstance(block, dict):
        return block
    if hasattr(block, "model_dump"):
        return block.model_dump(exclude_none=True)
    raise TypeError(f"Unknown content block: {block!r}")


class Tracer:
    """Prints what the agent is doing, so a demo reads like a story."""

    def __init__(self, enabled: bool = True, stream=sys.stderr):
        self.enabled = enabled
        self.stream = stream

    def __call__(self, msg: str) -> None:
        if self.enabled:
            print(msg, file=self.stream, flush=True)


class Agent:
    def __init__(
        self,
        name: str,
        system: str,
        tools: list[Tool],
        client: Any,
        model: str,
        *,
        server_tools: list[dict] | None = None,
        max_turns: int = 10,
        max_tokens: int = 2048,
        trace: Tracer | None = None,
    ):
        self.name = name
        self.system = system
        self.tools = {t.name: t for t in tools}
        self.client = client
        self.model = model
        self.server_tools = server_tools or []
        self.max_turns = max_turns
        self.max_tokens = max_tokens
        self.trace = trace or Tracer(enabled=False)

    def run(self, prompt: str, history: list[dict] | None = None) -> AgentResult:
        messages: list[dict] = list(history or [])
        messages.append({"role": "user", "content": prompt})
        calls: list[ToolCall] = []
        tool_schemas = [t.schema() for t in self.tools.values()] + self.server_tools

        for turn in range(1, self.max_turns + 1):
            resp = self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=self.system,
                tools=tool_schemas,
                messages=messages,
            )
            content = [_block_to_dict(b) for b in resp.content]
            messages.append({"role": "assistant", "content": content})

            for b in content:
                if b.get("type") == "server_tool_use":
                    self.trace(f"  [{self.name}] web: {b.get('input', {}).get('query', '')}")

            if resp.stop_reason == "pause_turn":  # long server-side tool use; just continue
                continue

            if resp.stop_reason != "tool_use":
                text = "\n".join(b["text"] for b in content if b.get("type") == "text").strip()
                return AgentResult(text, calls, messages, turn)

            results = []
            for b in content:
                if b.get("type") != "tool_use":
                    continue
                tool = self.tools.get(b["name"])
                if tool is None:
                    out, err = f"Unknown tool {b['name']}", True
                else:
                    out, err = tool.call(b.get("input", {}))
                calls.append(ToolCall(b["name"], b.get("input", {}), out, err))
                mark = "x" if err else "ok"
                self.trace(f"  [{self.name}] {b['name']} -> {mark}: {_short(out)}")
                results.append(
                    {"type": "tool_result", "tool_use_id": b["id"], "content": out, "is_error": err}
                )
            messages.append({"role": "user", "content": results})

        return AgentResult("(stopped: turn limit reached)", calls, messages, self.max_turns, True)


def _short(s: str, n: int = 110) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"

"""Choosing a model client: the real Claude API, or an offline replay.

Offline mode exists so anyone browsing the repo can run every agent in
seconds, with no API key and no cost. In offline mode the *model's decisions*
are replayed from a script, but every *tool call still runs for real*:
the palindrome checker really checks, the stats really get computed,
the safety gate really screens. Swap in a key and the same code runs live.
"""

from __future__ import annotations

import itertools
import os
from types import SimpleNamespace
from typing import Any, Callable, Union

DEFAULT_MODEL = os.environ.get("ROBODAD_MODEL", "claude-sonnet-5-5")

# Anthropic's server-side web search tool. Version string is configurable
# because Anthropic dates these tool types.
WEB_SEARCH_TOOL = {
    "type": os.environ.get("ROBODAD_WEB_SEARCH_TOOL", "web_search_20250305"),
    "name": "web_search",
    "max_uses": 5,
}


def is_live(force_offline: bool = False) -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY")) and not force_offline


def live_client():
    import anthropic  # imported lazily so offline mode needs no dependency

    return anthropic.Anthropic()


# ---------------------------------------------------------------- offline replay

def text(t: str) -> dict:
    return {"type": "text", "text": t}


_ids = itertools.count(1)


def tool_use(name: str, **args: Any) -> dict:
    return {"type": "tool_use", "id": f"toolu_offline_{next(_ids):03d}", "name": name, "input": args}


Step = Union[list, Callable[[list], list]]


class ScriptedClient:
    """Stands in for anthropic.Anthropic(). Replays one model turn per call.

    Each step is a list of content blocks, or a function(messages) -> blocks,
    so a scripted reply can read the real tool results that came before it.
    """

    def __init__(self, steps: list[Step]):
        self._steps = list(steps)
        self.messages = self  # so callers can write client.messages.create(...)
        self.calls = 0

    def create(self, *, messages: list, **_: Any):
        if self.calls >= len(self._steps):
            raise RuntimeError("Offline script ran out of turns")
        step = self._steps[self.calls]
        self.calls += 1
        blocks = step(messages) if callable(step) else step
        stop = "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn"
        return SimpleNamespace(content=blocks, stop_reason=stop)


def last_tool_results(messages: list) -> list[str]:
    """Contents of the tool results in the latest user turn (for scripts)."""
    last = messages[-1]["content"]
    return [b["content"] for b in last if isinstance(b, dict) and b.get("type") == "tool_result"]

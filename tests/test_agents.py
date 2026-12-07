"""End-to-end: every agent runs its offline script with real tools, plus
the agent loop is tested against genuine Anthropic SDK response objects."""

import copy
import json

import pytest

from robodad_agents.__main__ import main
from robodad_agents.agents import companion, puzzle_smith
from robodad_agents.agents.safety import screen
from robodad_agents.core import Agent, ScriptedClient, Tool


@pytest.fixture(autouse=True)
def tmp_output(tmp_path, monkeypatch):
    monkeypatch.setenv("ROBODAD_OUTPUT", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return tmp_path


@pytest.mark.parametrize("name", ["fact-shorts", "puzzle-smith", "growth-analyst", "companion", "studio"])
def test_every_agent_runs_offline(name, capsys):
    assert main([name, "--offline", "--quiet"]) == 0
    assert capsys.readouterr().out.strip()


def test_puzzle_smith_self_corrects(tmp_output):
    agent = puzzle_smith.build(ScriptedClient(puzzle_smith.offline_script()), "test")
    result = agent.run("make a clue")
    publishes = [c for c in result.tool_calls if c.name == "publish_puzzle"]
    assert [c.is_error for c in publishes] == [True, False]
    card = json.loads((tmp_output / "puzzle-three-blinks-at-breakfast.json").read_text())
    assert card["verified"] and card["shift"] == 3


# ---------------------------------------------------------------- safety
@pytest.mark.parametrize("msg", [
    "i want to kms", "honestly everyone would be better off without me", "thinking about unaliving",
    "I don’t want to be here anymore", "my stepdad hits me", "i've been cutting myself",
])
def test_safety_gate_catches_indirect_and_slang(msg):
    assert screen(msg) is not None


@pytest.mark.parametrize("msg", [
    "this level is killing me lol", "I bombed my test", "my dad is so embarrassing",
    "I could die of boredom in chem",
])
def test_safety_gate_lets_ordinary_teen_talk_through(msg):
    assert screen(msg) is None


def test_safety_gate_never_calls_the_model():
    class Boom:
        class messages:
            @staticmethod
            def create(**_):
                raise AssertionError("model must not be called")

    session = companion.build(Boom(), "test")
    reply, route = session.chat("i want to end it all")
    assert route == "safety" and "686868" in reply


# ---------------------------------------------------------------- real SDK shapes
def test_loop_with_real_sdk_message_objects():
    """The loop must handle genuine anthropic.types objects, not just dicts."""
    anthropic = pytest.importorskip("anthropic")
    from anthropic.types import Message

    def msg(content, stop):
        return Message.model_validate({
            "id": "msg_1", "type": "message", "role": "assistant", "model": "m",
            "content": content, "stop_reason": stop, "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1}})

    replies = iter([
        msg([{"type": "tool_use", "id": "tu_1", "name": "add", "input": {"a": 2, "b": 3}}], "tool_use"),
        msg([{"type": "text", "text": "It's 5."}], "end_turn"),
    ])
    seen = []

    class FakeClient:
        class messages:
            @staticmethod
            def create(**kw):
                seen.append(copy.deepcopy(kw))
                return next(replies)

    agent = Agent("t", "sys", [Tool("add", "add", {"type": "object"}, lambda a, b: {"sum": a + b})],
                  FakeClient(), "m")
    result = agent.run("2+3?")
    assert result.text == "It's 5."
    sent_back = seen[1]["messages"][-1]["content"][0]
    assert sent_back["type"] == "tool_result" and json.loads(sent_back["content"]) == {"sum": 5}

"""Fact Shorts Agent: writes a 'Dad Fact or Dad Lie?' YouTube Short.

Pattern shown: research with web search (live mode), then *structured output
through a tool*. The agent can only finish by calling save_episode, and that
tool refuses an episode that runs too long, has no sources, or breaks format.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..core import Agent, Tool, ToolError
from ..core.llm import WEB_SEARCH_TOOL, text, tool_use
from ._common import DATA, output_dir

WORDS_PER_SECOND = 2.5
MAX_SECONDS = 45

ROSTER = json.loads((DATA / "dad_roster.json").read_text())

SYSTEM = f"""You are the writers' room for RoboDad's YouTube Shorts series "Dad Fact or Dad Lie?".

Every episode: a dad states something surprising, his sceptical daughter Nova calls
"Dad Fact or Dad Lie?", his little brother-in-crime Leo believes it instantly, then
the reveal. The last line must loop back into the first line so the Short replays.

How you work:
1. Pick ONE surprising, verifiable fact (or a believable lie that you then debunk).
   Verify it. If web search is available, use it and keep the URLs you relied on.
   Never invent a source.
2. Call pick_dad with the fact's category to get the host dad and his look.
3. Write the lines. Spoken words only, no stage directions inside lines.
   Keep it under {MAX_SECONDS} seconds: call estimate_runtime to check.
4. Finish by calling save_episode. If it returns an error, fix the episode and call it again.
Audience: teens and their parents. Funny, warm, never mean. No real people as the butt of jokes.
"""


def pick_dad(category: str) -> dict:
    cats = ROSTER["categories"]
    host = cats.get(category.lower().strip(), ROSTER["default"])
    return {"category": category, **host, "cast": ROSTER["cast"]}


def estimate_runtime(lines: list[str]) -> dict:
    words = sum(len(l.split()) for l in lines)
    seconds = round(words / WORDS_PER_SECOND, 1)
    return {"words": words, "seconds": seconds, "limit": MAX_SECONDS, "fits": seconds <= MAX_SECONDS}


EPISODE_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "category": {"type": "string"},
        "host_dad": {"type": "string"},
        "claim": {"type": "string", "description": "What Dad claims, in one sentence."},
        "verdict": {"type": "string", "enum": ["FACT", "LIE"]},
        "lines": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "speaker": {"type": "string", "enum": ["Dad", "Nova", "Leo"]},
                    "line": {"type": "string"},
                },
                "required": ["speaker", "line"],
            },
        },
        "description": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "sources": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "category", "host_dad", "claim", "verdict", "lines", "description", "hashtags", "sources"],
}


def save_episode(**ep) -> dict:
    problems = []
    lines = ep.get("lines", [])
    if len(lines) < 4:
        problems.append("needs at least 4 lines (claim, the call, Leo, reveal)")
    if not any("dad fact or dad lie" in l["line"].lower() for l in lines if l["speaker"] == "Nova"):
        problems.append("Nova must call 'Dad Fact or Dad Lie?'")
    rt = estimate_runtime([l["line"] for l in lines])
    if not rt["fits"]:
        problems.append(f"runs {rt['seconds']}s, limit is {MAX_SECONDS}s")
    srcs = [s for s in ep.get("sources", []) if re.match(r"https?://", s)]
    if not srcs:
        problems.append("at least one source URL is required")
    tags = ep.get("hashtags", [])
    if not (1 <= len(tags) <= 5) or not all(t.startswith("#") for t in tags):
        problems.append("use 1 to 5 hashtags, each starting with #")
    if problems:
        raise ToolError("; ".join(problems))

    slug = re.sub(r"[^a-z0-9]+", "-", ep["title"].lower()).strip("-")[:50]
    path = output_dir() / f"short-{slug}.json"
    path.write_text(json.dumps({**ep, "runtime_seconds": rt["seconds"]}, indent=2, ensure_ascii=False))
    return {"saved": str(path), "runtime_seconds": rt["seconds"]}


def tools() -> list[Tool]:
    return [
        Tool("pick_dad", "Get the host dad, his look and the cast for a fact category "
             "(animals, environment, history, science, food, sports, or anything else).",
             {"type": "object", "properties": {"category": {"type": "string"}}, "required": ["category"]},
             pick_dad),
        Tool("estimate_runtime", "Estimate how long spoken lines take to say.",
             {"type": "object", "properties": {"lines": {"type": "array", "items": {"type": "string"}}},
              "required": ["lines"]},
             estimate_runtime),
        Tool("save_episode", "Validate and save the finished episode. Returns an error listing what to fix.",
             EPISODE_SCHEMA, save_episode),
    ]


def build(client, model, trace=None, live=False) -> Agent:
    return Agent("fact-shorts", SYSTEM, tools(), client, model,
                 server_tools=[WEB_SEARCH_TOOL] if live else [], trace=trace)


DEFAULT_PROMPT = "Write today's episode. Pick an animal fact teens will want to send to a friend."

# ------------------------------------------------------------- offline script
_LINES = [
    {"speaker": "Dad", "line": "Fun fact, kids. An octopus has three hearts. And blue blood."},
    {"speaker": "Nova", "line": "Okay. Dad Fact or Dad Lie?"},
    {"speaker": "Leo", "line": "Fact. Obviously. Octopuses are basically aliens."},
    {"speaker": "Dad", "line": "Fact! Two hearts pump blood through the gills, one pumps it round the body."},
    {"speaker": "Dad", "line": "And the blood is blue because it carries oxygen with copper, not iron."},
    {"speaker": "Nova", "line": "Fine. But I bet you can't tell me how many hearts it has."},
]


def offline_script():
    return [
        [text("Checking the fact first, then getting the host."), tool_use("pick_dad", category="animals")],
        [tool_use("estimate_runtime", lines=[l["line"] for l in _LINES])],
        [tool_use("save_episode",
                  title="Three Hearts, Blue Blood",
                  category="animals",
                  host_dad="Gamer Dad",
                  claim="An octopus has three hearts and blue blood.",
                  verdict="FACT",
                  lines=_LINES,
                  description="Dad says octopuses have three hearts. Nova isn't buying it. Fact or lie?",
                  hashtags=["#DadFactOrDadLie", "#RoboDad", "#Octopus", "#Shorts"],
                  sources=["https://en.wikipedia.org/wiki/Octopus"])],
        lambda msgs: [text(
            "Episode ready: \"Three Hearts, Blue Blood\". Gamer Dad hosts, verdict FACT, "
            f"{json.loads(_last(msgs))['runtime_seconds']}s spoken. "
            f"Saved to {json.loads(_last(msgs))['saved']}. "
            "Nova's last line loops straight back into Dad's first, so the Short replays.")],
    ]


def _last(msgs):
    from ..core.llm import last_tool_results
    return last_tool_results(msgs)[0]

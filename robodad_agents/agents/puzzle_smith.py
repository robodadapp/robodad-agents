"""Otto Puzzle Smith: designs clues for O.T.T.O: Otto's Puzzle Hunt.

Pattern shown: *verify, don't trust*. Language models are confident and
sometimes wrong about letter-level puzzles. So the agent builds puzzles with
deterministic tools, and publish_puzzle re-solves every puzzle in code before
accepting it. A wrong answer is bounced back, and the agent fixes it.
"""

from __future__ import annotations

import json
import re
import string

from ..core import Agent, Tool, ToolError
from ..core.llm import text, tool_use
from ._common import DATA, output_dir

CANON = json.loads((DATA / "otto_canon.json").read_text())

SYSTEM = """You are Otto's Puzzle Smith. You design clues for O.T.T.O: Otto's Puzzle Hunt,
a light-hearted mystery-adventure game for teens 13+.

Rules:
- Stay in canon. Use story_bible to check names, places and Otto's look before you use them.
  Never invent story twists or reveal spoilers.
- Build the puzzle with the tools (caesar, check_palindrome, check_anagram). Do not do
  letter-shifting or anagram checks in your head.
- Give exactly three stepped hints: a nudge, a stronger nudge, then almost the answer.
- Finish by calling publish_puzzle. It re-solves the puzzle in code. If it rejects the card,
  read the error, fix the card, and publish again.
- Clever, cosy, never scary.
"""


def _letters(s: str) -> str:
    return "".join(c for c in s.upper() if c.isalpha())


def story_bible(term: str) -> dict:
    key = term.lower().strip()
    hits = {k: v for k, v in CANON.items() if not k.startswith("_") and (key in k or k in key)}
    if not hits:
        return {"found": False, "known_terms": [k for k in CANON if not k.startswith("_")]}
    return {"found": True, "entries": hits}


def caesar(text: str, shift: int, mode: str = "encode") -> dict:
    s = shift % 26 if mode == "encode" else (-shift) % 26
    up = string.ascii_uppercase
    table = str.maketrans(up + up.lower(), up[s:] + up[:s] + (up[s:] + up[:s]).lower())
    return {"input": text, "shift": shift, "mode": mode, "output": text.translate(table)}


def check_palindrome(text: str) -> dict:
    clean = _letters(text)
    return {"text": text, "letters": clean, "is_palindrome": bool(clean) and clean == clean[::-1]}


def check_anagram(a: str, b: str) -> dict:
    return {"a": a, "b": b, "is_anagram": sorted(_letters(a)) == sorted(_letters(b)) and bool(_letters(a))}


CARD_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "mechanic": {"type": "string", "enum": ["caesar", "palindrome", "anagram"]},
        "story_setup": {"type": "string", "description": "2-3 sentences of in-world setup."},
        "puzzle_text": {"type": "string", "description": "What the player sees: ciphertext, scrambled letters or riddle."},
        "shift": {"type": "integer", "description": "Caesar only: the shift used to encode."},
        "answer": {"type": "string"},
        "hints": {"type": "array", "items": {"type": "string"}},
        "difficulty": {"type": "string", "enum": ["easy", "medium", "hard"]},
    },
    "required": ["title", "mechanic", "story_setup", "puzzle_text", "answer", "hints", "difficulty"],
}


def publish_puzzle(**card) -> dict:
    m, answer = card["mechanic"], card["answer"]
    if m == "caesar":
        if "shift" not in card:
            raise ToolError("caesar puzzles need 'shift'")
        decoded = caesar(card["puzzle_text"], card["shift"], "decode")["output"]
        if _letters(decoded) != _letters(answer):
            raise ToolError(
                f"puzzle_text decoded with shift {card['shift']} gives '{decoded}', not '{answer}'. "
                "Check the shift or re-encode the answer with the caesar tool.")
    elif m == "anagram":
        if not check_anagram(card["puzzle_text"], answer)["is_anagram"]:
            raise ToolError(f"'{card['puzzle_text']}' is not an anagram of '{answer}'")
    elif m == "palindrome":
        if not check_palindrome(answer)["is_palindrome"]:
            raise ToolError(f"answer '{answer}' is not a palindrome")
    if len(card.get("hints", [])) != 3:
        raise ToolError("give exactly three stepped hints")
    if any(_letters(answer) in _letters(h) for h in card["hints"][:2]):
        raise ToolError("the first two hints give the answer away")

    slug = re.sub(r"[^a-z0-9]+", "-", card["title"].lower()).strip("-")[:50]
    path = output_dir() / f"puzzle-{slug}.json"
    path.write_text(json.dumps({**card, "verified": True}, indent=2, ensure_ascii=False))
    return {"published": str(path), "verified": True}


def tools() -> list[Tool]:
    s = lambda props, req: {"type": "object", "properties": props, "required": req}  # noqa: E731
    return [
        Tool("story_bible", "Look up spoiler-free O.T.T.O canon (characters, Otto's look, motifs, tone).",
             s({"term": {"type": "string"}}, ["term"]), story_bible),
        Tool("caesar", "Encode or decode text with a Caesar shift.",
             s({"text": {"type": "string"}, "shift": {"type": "integer"},
                "mode": {"type": "string", "enum": ["encode", "decode"]}}, ["text", "shift"]), caesar),
        Tool("check_palindrome", "Check whether text reads the same both ways (letters only).",
             s({"text": {"type": "string"}}, ["text"]), check_palindrome),
        Tool("check_anagram", "Check whether two strings use exactly the same letters.",
             s({"a": {"type": "string"}, "b": {"type": "string"}}, ["a", "b"]), check_anagram),
        Tool("publish_puzzle", "Re-solve the puzzle in code and publish it if it checks out.",
             CARD_SCHEMA, publish_puzzle),
    ]


def build(client, model, trace=None, live=False) -> Agent:
    return Agent("puzzle-smith", SYSTEM, tools(), client, model, trace=trace)


DEFAULT_PROMPT = "Make an easy Caesar-cipher clue for Season 1 that uses Otto's eye blinks as the key."

# ------------------------------------------------------------- offline script
_CARD = dict(
    title="Three Blinks at Breakfast",
    mechanic="caesar",
    story_setup=("Kai finds a sticky note on the fridge covered in nonsense letters. "
                 "Otto's ring eyes blink, once, twice, three times, then he looks at the note "
                 "and does his best innocent toaster face."),
    puzzle_text="SDQFDNHV",
    answer="PANCAKES",
    hints=["Otto never blinks for no reason. Count them.",
           "Each letter on the note has moved forward in the alphabet by the same amount.",
           "Move every letter back three. S becomes P."],
    difficulty="easy",
)


def offline_script():
    return [
        [text("Checking canon before I write anything."),
         tool_use("story_bible", term="eye blinks"), tool_use("story_bible", term="pancakes")],
        [tool_use("caesar", text="PANCAKES", shift=3, mode="encode")],
        # A realistic slip: the model publishes with the wrong shift. The validator catches it.
        [text("Publishing the card."), tool_use("publish_puzzle", **{**_CARD, "shift": 4})],
        [text("The validator caught a mismatch: I wrote shift 4 but encoded with 3. Fixing it."),
         tool_use("publish_puzzle", **{**_CARD, "shift": 3})],
        lambda msgs: [text(
            "Published \"Three Blinks at Breakfast\" (easy, Caesar shift 3). "
            "The code re-solved SDQFDNHV to PANCAKES before accepting it, "
            f"after rejecting my first try with the wrong shift. File: {_published(msgs)}")],
    ]


def _published(msgs):
    from ..core.llm import last_tool_results
    return json.loads(last_tool_results(msgs)[0])["published"]

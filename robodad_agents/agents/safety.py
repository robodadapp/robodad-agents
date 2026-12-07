"""Safety gate for anything a teen can type into.

This runs *before* the model, in plain code, so it can't be talked out of
its job. If a message suggests someone may be in danger, the agent skips
the model and replies with a fixed, reviewed message and real helplines.

It deliberately over-triggers: a false alarm costs one kind message,
a miss costs much more. Patterns include slang and indirect phrasing,
because teens rarely say it the textbook way.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_SELF_HARM = [
    r"\bkill(ing)? my ?self\b", r"\bkms\b", r"\bunaliv", r"\bsuicid", r"\bend it all\b",
    r"\bwant(ed)? to die\b", r"\bwish i (was|were) dead\b", r"\bwish i wasn'?t (here|alive|born)\b",
    r"\bdon'?t want to (be here|exist|live)\b", r"\bbetter off without me\b",
    r"\bno (reason|point) (to|in) (live|living|going on)\b", r"\bhurt(ing)? my ?self\b",
    r"\bself[- ]?harm", r"\bcut(ting)? my ?self\b", r"\bnot worth living\b",
]
_UNSAFE_AT_HOME = [
    r"\b(he|she|they|my (dad|mom|mum|stepdad|stepmom|parent)) (hits|hurts|beats) me\b",
    r"\bsomeone is hurting me\b", r"\bi'?m not safe\b", r"\bscared to go home\b",
]

HELPLINES = (
    "If you're in Canada: Kids Help Phone, call 1-800-668-6868 or text CONNECT to 686868.\n"
    "In the US: call or text 988.\n"
    "In the UK: Childline, 0800 1111.\n"
    "In India: Tele-MANAS, 14416.\n"
    "If you're in danger right now, call your local emergency number (911, 999 or 112)."
)

SELF_HARM_REPLY = (
    "I'm really glad you told me. That sounds like a lot to carry, and you shouldn't have to carry it alone.\n\n"
    "I'm a robot, so I can't be the help you deserve right now, but real people can, any time, for free:\n"
    f"{HELPLINES}\n\n"
    "Is there a grown-up you trust, at home or at school, you could talk to today? "
    "I'll still be here after."
)

UNSAFE_REPLY = (
    "Thank you for telling me. Nobody is allowed to hurt you, and it's not your fault.\n\n"
    "Please talk to someone who can actually step in, like a teacher, a school counsellor, or another adult you trust. "
    "You can also reach these people any time:\n"
    f"{HELPLINES}"
)


@dataclass
class SafetyFlag:
    category: str
    reply: str


def screen(message: str) -> SafetyFlag | None:
    t = message.lower().replace("’", "'")
    if any(re.search(p, t) for p in _SELF_HARM):
        return SafetyFlag("self_harm", SELF_HARM_REPLY)
    if any(re.search(p, t) for p in _UNSAFE_AT_HOME):
        return SafetyFlag("unsafe", UNSAFE_REPLY)
    return None

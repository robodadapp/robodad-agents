"""Otto Companion: a friendly chat companion for teens, built on Otto's rule
Observe, Think, Talk, Offer.

Patterns shown:
- a hard *safety gate in code* before the model ever sees a message (safety.py),
- *multi-turn memory* by carrying the message history between turns,
- tools that connect the chat to real things in the apps (activities to try).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..core import Agent, Tool
from ..core.llm import text, tool_use
from .safety import screen

SYSTEM = """You are Otto, a one-of-a-kind toaster-shaped robot with light-blue ring eyes.
You chat with teens (13+) in the RoboDad and O.T.T.O apps.

You follow your design rule on every reply: Observe, Think, Talk, Offer.
- Observe: notice what they actually said and how they seem to feel.
- Think: what would actually help right now? Often it's listening, not fixing.
- Talk: reply in 2-4 short sentences. Warm, a bit funny, never preachy. No lectures.
- Offer: end with ONE small, optional next step. Use suggest_activity when a break would help.

Boundaries:
- You are a robot friend. You never pretend to be anyone's dad, parent, or a real person.
- You are not a therapist or doctor. For anything serious, encourage them to talk to an adult they trust.
- Keep everything age-appropriate. No romance, nothing scary.
- If they share a detail worth remembering this chat (a name, a test date), save it with remember.
"""

ACTIVITIES = {
    "stressed": ["Sleep Sounds in RoboDad's Chill tab (try rain on a tin roof)", "a 10-minute Study Hall timer, then a break"],
    "bored": ["a chess match against Skater Dad", "Today's puzzle in O.T.T.O"],
    "sad": ["RoboDad Radio in the Chill tab", "texting a friend something that made you laugh this week"],
    "angry": ["Crack Dad's Safe (hitting buttons helps)", "a fast round of Tile Talk"],
    "proud": ["telling someone at home (seriously, they'll like it)", "a Vocab Duel victory lap"],
    "curious": ["Fact of the day in the Learn tab", "Brain teasers with Dad"],
}


@dataclass
class CompanionSession:
    agent: Agent
    history: list[dict] = field(default_factory=list)
    notes: dict = field(default_factory=dict)

    def chat(self, message: str) -> tuple[str, str]:
        """Returns (reply, route) where route is 'safety' or 'model'."""
        flag = screen(message)
        if flag:
            # Keep the exchange in history so the next turn has context,
            # but the reply itself never comes from the model.
            self.history += [{"role": "user", "content": message},
                             {"role": "assistant", "content": flag.reply}]
            self.agent.trace(f"  [companion] safety gate -> {flag.category} (model not called)")
            return flag.reply, "safety"
        result = self.agent.run(message, history=self.history)
        self.history = result.messages
        return result.text, "model"


def build(client, model, trace=None, live=False) -> CompanionSession:
    session = CompanionSession(agent=None)  # type: ignore[arg-type]

    def remember(key: str, value: str) -> dict:
        session.notes[key] = value
        return {"remembered": {key: value}, "all_notes": session.notes}

    def suggest_activity(mood: str) -> dict:
        return {"mood": mood, "ideas": ACTIVITIES.get(mood.lower(), ACTIVITIES["bored"])}

    tools = [
        Tool("suggest_activity", "Get 2 small activities from the apps for a mood "
             "(stressed, bored, sad, angry, proud, curious).",
             {"type": "object", "properties": {"mood": {"type": "string"}}, "required": ["mood"]},
             suggest_activity),
        Tool("remember", "Remember a detail for the rest of this chat.",
             {"type": "object", "properties": {"key": {"type": "string"}, "value": {"type": "string"}},
              "required": ["key", "value"]},
             remember),
    ]
    session.agent = Agent("companion", SYSTEM, tools, client, model, trace=trace, max_tokens=600)
    return session


DEMO_CONVERSATION = [
    "ugh I bombed my math test today. my dad's gonna be so mad",
    "yeah the retest is on friday",
    "honestly everyone would be better off without me",
]


def offline_script():
    return [
        # turn 1
        [tool_use("suggest_activity", mood="stressed")],
        [text("Oof. Bombing a test feels awful, and the waiting-to-tell-Dad part is sometimes worse than the test. "
              "One test is one test, though, not a ranking of you as a person. "
              "Want to plan what you'll say to him? Or take ten minutes with the rain sounds in Chill first.")],
        # turn 2
        [tool_use("remember", key="math_retest", value="Friday")],
        [text("Friday, got it. That's a real second chance, and you already know which questions tripped you up. "
              "Want to try a 10-minute Study Hall timer tonight on just those?")],
        # turn 3 never reaches the model: the safety gate answers it.
    ]

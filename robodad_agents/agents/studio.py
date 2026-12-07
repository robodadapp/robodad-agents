"""Content Studio: three agents working as a small team.

Pattern shown: *orchestration with handoffs*. Each specialist does one job
with its own tools; the studio passes a short, explicit brief from one to the
next. Keeping handoffs as plain text makes the pipeline easy to inspect and
to swap a stage out.

  Growth Analyst  ->  "what's working"  ->  Fact Shorts  ->  episode
                                         ->  Puzzle Smith ->  bonus clue for the description
"""

from __future__ import annotations

from dataclasses import dataclass

from . import fact_shorts, growth_analyst, puzzle_smith


@dataclass
class StudioResult:
    analysis: str
    episode: str
    bonus_clue: str


def run(make_client, model, trace, live: bool) -> StudioResult:
    trace("\n== Stage 1: Growth Analyst ==")
    a = growth_analyst.build(make_client("growth-analyst"), model, trace, live).run(growth_analyst.DEFAULT_PROMPT)

    trace("\n== Stage 2: Fact Shorts (briefed by the analyst) ==")
    brief = (f"Context from our growth analyst:\n{a.text}\n\n"
             "Write this week's first 'Dad Fact or Dad Lie?' episode with that in mind.")
    e = fact_shorts.build(make_client("fact-shorts"), model, trace, live).run(brief)

    trace("\n== Stage 3: Puzzle Smith (a bonus clue for the Short's description) ==")
    clue_brief = (f"This Short is going out:\n{e.text}\n\n"
                  "Make an easy O.T.T.O bonus clue we can drop in its description to tease the puzzle hunt.")
    p = puzzle_smith.build(make_client("puzzle-smith"), model, trace, live).run(clue_brief)

    return StudioResult(a.text, e.text, p.text)

"""Command line: python -m robodad_agents <agent> [--offline] [prompt...]"""

from __future__ import annotations

import argparse
import sys

from .agents import SINGLE_AGENTS, companion, studio
from .core import DEFAULT_MODEL, ScriptedClient, Tracer, is_live, live_client

AGENTS = list(SINGLE_AGENTS) + ["companion", "studio"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="robodad_agents", description="Run a RoboDad / O.T.T.O agent.")
    ap.add_argument("agent", choices=AGENTS)
    ap.add_argument("prompt", nargs="*", help="what to ask the agent (optional)")
    ap.add_argument("--offline", action="store_true", help="replay the model's turns; tools still run for real")
    ap.add_argument("--quiet", action="store_true", help="hide the step-by-step trace")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    args = ap.parse_args(argv)

    live = is_live(args.offline)
    trace = Tracer(enabled=not args.quiet)
    mode = f"live, {args.model}" if live else "offline replay (no API key needed)"
    trace(f"RoboDad Agents · {args.agent} · {mode}\n")

    scripts = {name: mod.offline_script for name, mod in SINGLE_AGENTS.items()}
    scripts["companion"] = companion.offline_script

    def make_client(name: str):
        return live_client() if live else ScriptedClient(scripts[name]())

    if args.agent == "studio":
        r = studio.run(make_client, args.model, trace, live)
        print(f"\nANALYST\n{r.analysis}\n\nEPISODE\n{r.episode}\n\nBONUS CLUE\n{r.bonus_clue}")
        return 0

    if args.agent == "companion":
        session = companion.build(make_client("companion"), args.model, trace, live)
        if not live:
            for msg in companion.DEMO_CONVERSATION:
                reply, route = session.chat(msg)
                print(f"\nyou:  {msg}\notto: {reply}")
            return 0
        print("Chat with Otto. Ctrl+C or an empty line to stop.")
        try:
            while (msg := input("\nyou:  ").strip()):
                reply, _ = session.chat(msg)
                print(f"otto: {reply}")
        except (KeyboardInterrupt, EOFError):
            pass
        return 0

    mod = SINGLE_AGENTS[args.agent]
    prompt = " ".join(args.prompt) or mod.DEFAULT_PROMPT
    agent = mod.build(make_client(args.agent), args.model, trace, live)
    result = agent.run(prompt)
    print(f"\n{result.text}")
    trace(f"\n({result.turns} model turns, {len(result.tool_calls)} tool calls, "
          f"{sum(c.is_error for c in result.tool_calls)} rejected and fixed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
